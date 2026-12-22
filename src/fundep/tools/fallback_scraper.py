"""Fallback scraper using requests + BeautifulSoup when Firecrawl credits are exhausted."""

import asyncio
import hashlib
import re
import structlog
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import aiohttp
from bs4 import BeautifulSoup
import html2text

from src.config.settings import get_settings
from src.storage.models import FundepProject, ScrapedPage
from src.storage.database import Database
from src.storage.repository import ScrapedPageRepository, FundepProjectRepository
from src.storage.data_manager import get_data_manager


logger = structlog.get_logger(__name__)


class FallbackScraper:
    """Fallback scraper using requests + BeautifulSoup.
    
    Used when Firecrawl credits are exhausted. Provides:
    - HTML page scraping with content extraction
    - PDF file downloading
    - Basic text extraction
    - Rate limiting to avoid being blocked
    """
    
    DEFAULT_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
    }
    
    def __init__(self, db: Optional[Database] = None):
        self.settings = get_settings()
        self.db = db
        self.data_manager = get_data_manager()
        self.html_converter = html2text.HTML2Text()
        self.html_converter.ignore_links = False
        self.html_converter.ignore_images = True
        self.html_converter.body_width = 0  # No wrapping
        
        # Rate limiting
        self._last_request_time = 0
        self._min_delay = 1.0  # Minimum delay between requests in seconds
    
    async def _ensure_db(self) -> Database:
        """Ensure database is initialized."""
        if self.db is None:
            self.db = Database()
            await self.db.initialize()
        return self.db
    
    async def _rate_limit(self) -> None:
        """Apply rate limiting between requests."""
        import time
        now = time.time()
        elapsed = now - self._last_request_time
        if elapsed < self._min_delay:
            await asyncio.sleep(self._min_delay - elapsed)
        self._last_request_time = time.time()
    
    def _is_pdf_url(self, url: str) -> bool:
        """Check if URL points to a PDF file."""
        return url.lower().endswith('.pdf') or '/uploads/' in url.lower()
    
    def _extract_main_content(self, soup: BeautifulSoup) -> str:
        """Extract main content from HTML, removing navigation and footers."""
        # Remove unwanted elements
        for tag in soup.find_all(['nav', 'header', 'footer', 'script', 'style', 'aside', 'form']):
            tag.decompose()
        
        # Try to find main content area
        main_content = None
        
        # Common main content selectors
        selectors = [
            'main',
            'article',
            '[role="main"]',
            '.content',
            '.main-content',
            '#content',
            '#main',
            '.post-content',
            '.entry-content',
        ]
        
        for selector in selectors:
            main_content = soup.select_one(selector)
            if main_content:
                break
        
        # Fallback to body
        if not main_content:
            main_content = soup.body if soup.body else soup
        
        # Convert to markdown
        html_content = str(main_content)
        markdown = self.html_converter.handle(html_content)
        
        # Clean up the markdown
        markdown = re.sub(r'\n{3,}', '\n\n', markdown)
        markdown = markdown.strip()
        
        return markdown
    
    def _extract_title(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract page title."""
        # Try og:title first
        og_title = soup.find('meta', property='og:title')
        if og_title and og_title.get('content'):
            return og_title['content']
        
        # Try title tag
        title_tag = soup.find('title')
        if title_tag:
            return title_tag.get_text(strip=True)
        
        # Try h1
        h1 = soup.find('h1')
        if h1:
            return h1.get_text(strip=True)
        
        return None
    
    async def scrape_html_page(self, url: str) -> Optional[ScrapedPage]:
        """Scrape an HTML page using requests.
        
        Args:
            url: URL to scrape
            
        Returns:
            ScrapedPage with content or None if failed
        """
        await self._rate_limit()
        
        db = await self._ensure_db()
        page_repo = ScrapedPageRepository(db)
        
        # Check cache first
        if self.data_manager.page_exists(url):
            logger.debug("Page already scraped (file cache)", url=url)
            return await page_repo.get_by_url(url)
        
        if await page_repo.exists(url):
            logger.debug("Page already scraped (db cache)", url=url)
            return await page_repo.get_by_url(url)
        
        logger.info("Scraping page (fallback)", url=url)
        
        try:
            async with aiohttp.ClientSession(headers=self.DEFAULT_HEADERS) as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                    if response.status != 200:
                        logger.warning("Non-200 response", url=url, status=response.status)
                        return None
                    
                    content_type = response.headers.get('content-type', '')
                    
                    # Handle PDF
                    if 'application/pdf' in content_type or self._is_pdf_url(url):
                        return await self._handle_pdf(url, response)
                    
                    # Handle HTML
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    title = self._extract_title(soup)
                    markdown_content = self._extract_main_content(soup)
                    
                    page = ScrapedPage(
                        url=url,
                        title=title,
                        content=markdown_content,
                        html=html,
                        source="fallback_scraper",
                    )
                    
                    # Save to database
                    await page_repo.save(page)
                    
                    # Save to file system
                    self.data_manager.save_raw_page(page)
                    
                    logger.info("Page scraped successfully (fallback)",
                               url=url,
                               title=title,
                               content_length=len(markdown_content))
                    
                    return page
                    
        except asyncio.TimeoutError:
            logger.error("Timeout scraping page", url=url)
            return None
        except Exception as e:
            logger.error("Failed to scrape page", url=url, error=str(e))
            return None
    
    async def _handle_pdf(
        self, 
        url: str, 
        response: aiohttp.ClientResponse
    ) -> Optional[ScrapedPage]:
        """Download and save a PDF file.
        
        Args:
            url: PDF URL
            response: aiohttp response object
            
        Returns:
            ScrapedPage with PDF info or None if failed
        """
        logger.info("Downloading PDF", url=url)
        
        try:
            pdf_content = await response.read()
            
            # Save PDF to file system
            pdf_path = self.data_manager.save_pdf(url, pdf_content)
            
            if pdf_path:
                # Extract filename from URL
                filename = urlparse(url).path.split('/')[-1]
                
                # Create a page record with PDF info
                page = ScrapedPage(
                    url=url,
                    title=filename,
                    content=f"[PDF Document: {filename}]\n\nFile saved to: {pdf_path}",
                    html=None,
                    source="fallback_scraper_pdf",
                )
                
                # Save to database
                db = await self._ensure_db()
                page_repo = ScrapedPageRepository(db)
                await page_repo.save(page)
                
                logger.info("PDF downloaded", url=url, path=str(pdf_path), size_kb=len(pdf_content)//1024)
                return page
            
            return None
            
        except Exception as e:
            logger.error("Failed to download PDF", url=url, error=str(e))
            return None
    
    async def download_pdf(self, url: str) -> Optional[Path]:
        """Download a PDF file directly.
        
        Args:
            url: PDF URL
            
        Returns:
            Path to saved PDF or None if failed
        """
        await self._rate_limit()
        
        # Check if already downloaded
        if self.data_manager.pdf_exists(url):
            logger.debug("PDF already downloaded", url=url)
            return self.data_manager.get_pdf_path(url)
        
        logger.info("Downloading PDF", url=url)
        
        try:
            async with aiohttp.ClientSession(headers=self.DEFAULT_HEADERS) as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=60)) as response:
                    if response.status != 200:
                        logger.warning("Failed to download PDF", url=url, status=response.status)
                        return None
                    
                    pdf_content = await response.read()
                    pdf_path = self.data_manager.save_pdf(url, pdf_content)
                    
                    if pdf_path:
                        logger.info("PDF downloaded", url=url, size_kb=len(pdf_content)//1024)
                        return pdf_path
                    
                    return None
                    
        except Exception as e:
            logger.error("Failed to download PDF", url=url, error=str(e))
            return None
    
    async def scrape_url(self, url: str) -> Optional[ScrapedPage]:
        """Scrape any URL (HTML or PDF).
        
        Args:
            url: URL to scrape
            
        Returns:
            ScrapedPage or None if failed
        """
        if self._is_pdf_url(url):
            # For PDFs, download and create a placeholder page
            pdf_path = await self.download_pdf(url)
            if pdf_path:
                return ScrapedPage(
                    url=url,
                    title=Path(url).name,
                    content=f"[PDF Document]\nSaved to: {pdf_path}",
                    source="fallback_scraper_pdf",
                )
            return None
        else:
            return await self.scrape_html_page(url)
    
    async def scrape_batch(
        self, 
        urls: list[str],
        max_concurrent: int = 3
    ) -> list[ScrapedPage]:
        """Scrape multiple URLs with concurrency control.
        
        Args:
            urls: List of URLs to scrape
            max_concurrent: Maximum concurrent requests
            
        Returns:
            List of successfully scraped pages
        """
        semaphore = asyncio.Semaphore(max_concurrent)
        results = []
        
        async def scrape_with_semaphore(url: str) -> Optional[ScrapedPage]:
            async with semaphore:
                return await self.scrape_url(url)
        
        logger.info("Starting batch scrape (fallback)", 
                   total_urls=len(urls),
                   max_concurrent=max_concurrent)
        
        tasks = [scrape_with_semaphore(url) for url in urls]
        pages = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, page in enumerate(pages):
            if isinstance(page, ScrapedPage):
                results.append(page)
            elif isinstance(page, Exception):
                logger.error("Batch scrape error", url=urls[i], error=str(page))
        
        logger.info("Batch scrape complete (fallback)",
                   total=len(urls),
                   successful=len(results))
        
        return results
    
    def extract_project_info_from_text(self, text: str, url: str) -> list[FundepProject]:
        """Extract project information from scraped text using regex patterns.
        
        This is a simple extraction for when LLM extraction is not available.
        
        Args:
            text: Scraped text content
            url: Source URL
            
        Returns:
            List of extracted FundepProject objects
        """
        projects = []
        
        # Look for project patterns in Portuguese
        # Pattern: "Projeto: <title>" or numbered lists
        project_patterns = [
            r'(?:Projeto|Título|Nome):\s*(.+?)(?:\n|$)',
            r'(?:\d+\.|\*|-)\s*(.+?)(?:\n|$)',
        ]
        
        # Extract titles
        titles = []
        for pattern in project_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            titles.extend(matches)
        
        # Create basic project entries
        for title in titles[:20]:  # Limit to first 20
            title = title.strip()
            if len(title) > 10 and len(title) < 500:  # Basic validation
                project = FundepProject(
                    title=title,
                    url=url,
                    source_url=url,
                    thematic_area="Não identificado",
                    status="Não identificado",
                )
                projects.append(project)
        
        return projects
    
    def extract_projects_from_content(
        self, 
        content: str, 
        source_url: str
    ) -> list[FundepProject]:
        """Extract projects from markdown content using regex patterns.
        
        More comprehensive extraction than extract_project_info_from_text.
        
        Args:
            content: Markdown/text content
            source_url: Source URL
            
        Returns:
            List of extracted FundepProject objects
        """
        projects = []
        
        if not content:
            return projects
        
        # Patterns for Fundep-specific content
        patterns = {
            # Edital patterns
            'edital': [
                r'(?:Edital|EDITAL)\s*(?:n[º°]?\s*)?([\d/]+)\s*[-–]\s*(.+?)(?:\n|$)',
                r'(?:Edital|EDITAL):\s*(.+?)(?:\n|$)',
            ],
            # Chamada/convocatória patterns  
            'chamada': [
                r'(?:Chamada|CHAMADA)\s*(?:Pública)?\s*(?:n[º°]?\s*)?([\d/]+)?\s*[-–]?\s*(.+?)(?:\n|$)',
            ],
            # Project title patterns
            'projeto': [
                r'(?:Projeto|PROJETO):\s*(.+?)(?:\n|$)',
                r'\*\*(.+?)\*\*',  # Bold text in markdown
            ],
            # Section headers
            'header': [
                r'^#{1,3}\s+(.+?)$',  # Markdown headers
            ],
        }
        
        seen_titles = set()
        
        for pattern_type, pattern_list in patterns.items():
            for pattern in pattern_list:
                matches = re.findall(pattern, content, re.MULTILINE | re.IGNORECASE)
                
                for match in matches:
                    # Handle tuple matches (from patterns with groups)
                    if isinstance(match, tuple):
                        title = ' - '.join(str(m) for m in match if m).strip()
                    else:
                        title = str(match).strip()
                    
                    # Skip if too short, too long, or already seen
                    if len(title) < 15 or len(title) > 500:
                        continue
                    if title.lower() in seen_titles:
                        continue
                    
                    # Skip navigation/menu items
                    skip_words = ['menu', 'navegação', 'contato', 'home', 'sobre', 'login']
                    if any(word in title.lower() for word in skip_words):
                        continue
                    
                    seen_titles.add(title.lower())
                    
                    project = FundepProject(
                        title=title,
                        url=source_url,
                        source_url=source_url,
                        thematic_area=pattern_type.capitalize(),
                        status="Extraído do conteúdo",
                    )
                    projects.append(project)
        
        # Also try to extract descriptions for found projects
        # by looking for text following the title
        for project in projects[:10]:  # Limit to first 10
            title_pos = content.lower().find(project.title.lower()[:30])
            if title_pos >= 0:
                # Get next 500 chars as potential description
                desc_start = title_pos + len(project.title)
                desc_end = min(desc_start + 500, len(content))
                potential_desc = content[desc_start:desc_end].strip()
                
                # Clean up description
                potential_desc = re.sub(r'\n{2,}', '\n', potential_desc)
                lines = potential_desc.split('\n')
                if lines:
                    # Take first few lines as description
                    project.description = '\n'.join(lines[:3])
        
        logger.info("Projects extracted from content",
                   source_url=source_url,
                   count=len(projects))
        
        return projects


# Singleton instance
_fallback_scraper: Optional[FallbackScraper] = None


def get_fallback_scraper(db: Optional[Database] = None) -> FallbackScraper:
    """Get singleton FallbackScraper instance."""
    global _fallback_scraper
    if _fallback_scraper is None:
        _fallback_scraper = FallbackScraper(db)
    return _fallback_scraper
