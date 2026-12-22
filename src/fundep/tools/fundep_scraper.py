"""Fundep website scraper using Firecrawl with fallback support."""

import asyncio
import structlog
from typing import Optional
from urllib.parse import urljoin, urlparse

from firecrawl import FirecrawlApp

from src.config.settings import get_settings
from src.storage.models import (
    FundepProject,
    FundepProjectExtraction,
    FundepProjectListExtraction,
    ScrapedPage,
)
from src.storage.database import Database
from src.storage.repository import FundepProjectRepository, ScrapedPageRepository
from src.storage.data_manager import get_data_manager


logger = structlog.get_logger(__name__)


# Firecrawl error messages that indicate credit exhaustion
CREDIT_EXHAUSTED_MESSAGES = [
    "Payment Required",
    "Insufficient credits",
    "upgrade your plan",
    "credit limit",
]


def is_credit_exhausted_error(error: str) -> bool:
    """Check if an error indicates Firecrawl credits are exhausted."""
    error_lower = error.lower()
    return any(msg.lower() in error_lower for msg in CREDIT_EXHAUSTED_MESSAGES)


class FundepScraper:
    """Scraper for Fundep websites using Firecrawl with fallback.
    
    Features:
    - Primary: Uses Firecrawl for high-quality scraping
    - Fallback: Uses requests + BeautifulSoup when credits exhausted
    - PDF: Downloads PDFs directly
    
    Targets:
    - fundep.ufmg.br/projetos
    - fundep.ufmg.br/editais
    - fundep.ufmg.br/resultados
    - fundep.com.br and sub-pages
    
    Data is persisted to:
    - SQLite database (structured metadata)
    - data/knowledge_base/projects/ (JSON files)
    - data/knowledge_base/raw_pages/ (Markdown files)
    - data/knowledge_base/pdfs/ (PDF files)
    """
    
    def __init__(self, db: Optional[Database] = None):
        self.settings = get_settings()
        self.db = db
        self.data_manager = get_data_manager()
        self._fallback_scraper = None
        self._firecrawl_credits_exhausted = False
        
        # Initialize Firecrawl client
        if self.settings.firecrawl_api_key:
            self.firecrawl = FirecrawlApp(api_key=self.settings.firecrawl_api_key)
        else:
            self.firecrawl = None
            logger.warning("Firecrawl API key not configured")
    
    @property
    def fallback_scraper(self):
        """Lazy load fallback scraper."""
        if self._fallback_scraper is None:
            from src.tools.fallback_scraper import FallbackScraper
            self._fallback_scraper = FallbackScraper(self.db)
        return self._fallback_scraper
    
    async def _ensure_db(self) -> Database:
        """Ensure database is initialized."""
        if self.db is None:
            self.db = Database()
            await self.db.initialize()
        return self.db
    
    def _build_target_urls(self) -> list[str]:
        """Build list of target URLs to scrape."""
        urls = []
        
        for base_url in self.settings.fundep_base_urls:
            # Add base URL
            urls.append(base_url)
            
            # Add target paths
            for path in self.settings.fundep_target_paths:
                urls.append(urljoin(base_url, path))
        
        return urls
    
    async def scrape_page(self, url: str) -> Optional[ScrapedPage]:
        """Scrape a single page using Firecrawl with fallback.
        
        Args:
            url: URL to scrape
            
        Returns:
            ScrapedPage with content or None if failed
        """
        db = await self._ensure_db()
        page_repo = ScrapedPageRepository(db)
        
        # Check file cache first
        if self.data_manager.page_exists(url):
            logger.debug("Page already scraped (file cache)", url=url)
            return await page_repo.get_by_url(url)
        
        # Check database cache
        if await page_repo.exists(url):
            logger.debug("Page already scraped (db cache)", url=url)
            return await page_repo.get_by_url(url)
        
        # Check if URL is a PDF - use fallback directly
        if url.lower().endswith('.pdf'):
            logger.info("PDF detected, using fallback downloader", url=url)
            success = await self.fallback_scraper.download_pdf(url)
            if success:
                page = ScrapedPage(
                    url=url,
                    title=f"PDF: {url.split('/')[-1]}",
                    content=f"[PDF Document - Downloaded to local storage]",
                    html=None,
                    source="fallback_pdf",
                )
                await page_repo.save(page)
                return page
            return None
        
        logger.info("Scraping page", url=url)
        
        # Try Firecrawl first if available and credits not exhausted
        if self.firecrawl and not self._firecrawl_credits_exhausted:
            try:
                # Scrape with Firecrawl (using v2 API)
                result = self.firecrawl.scrape(
                    url,
                    formats=["markdown", "html"],
                    only_main_content=True,
                )
                
                page = ScrapedPage(
                    url=url,
                    title=result.get("metadata", {}).get("title"),
                    content=result.get("markdown"),
                    html=result.get("html"),
                    source="firecrawl",
                )
                
                # Save to database
                await page_repo.save(page)
                
                # Save to file (on-prem persistence)
                self.data_manager.save_raw_page(page)
                
                logger.info("Page scraped with Firecrawl", 
                           url=url,
                           content_length=len(page.content or ""))
                
                return page
                
            except Exception as e:
                error_str = str(e)
                logger.warning("Firecrawl failed", url=url, error=error_str)
                
                # Check if credits exhausted
                if is_credit_exhausted_error(error_str):
                    logger.warning("Firecrawl credits exhausted, switching to fallback")
                    self._firecrawl_credits_exhausted = True
                # If any other error, also try fallback
        
        # Use fallback scraper
        logger.info("Using fallback scraper", url=url)
        page = await self.fallback_scraper.scrape_html_page(url)
        
        if page:
            # Save to database
            await page_repo.save(page)
            
            # Save to file (on-prem persistence)
            self.data_manager.save_raw_page(page)
            
            logger.info("Page scraped with fallback", 
                       url=url,
                       content_length=len(page.content or ""))
        
        return page
    
    async def extract_projects_from_page(
        self, 
        url: str
    ) -> list[FundepProject]:
        """Extract structured project data from a page.
        
        Uses Firecrawl if available, otherwise uses fallback with regex extraction.
        
        Args:
            url: URL to extract from
            
        Returns:
            List of extracted FundepProject objects
        """
        logger.info("Extracting projects from page", url=url)
        
        # Try Firecrawl extract first (best quality)
        if self.firecrawl and not self._firecrawl_credits_exhausted:
            try:
                # Use Firecrawl's extract method (v2 API)
                result = self.firecrawl.extract(
                    urls=[url],
                    prompt="""
                    Extraia todos os projetos, editais, chamadas públicas ou oportunidades 
                    encontrados nesta página. Para cada item, extraia:
                    - Título
                    - Objetivos
                    - Descrição
                    - Valor de financiamento
                    - Critérios de elegibilidade
                    - Resultados alcançados
                    - Status (aberto, em andamento, concluído, encerrado)
                    - Área temática
                    - Instituição parceira
                    - Datas relevantes
                    
                    Se a informação não estiver disponível, deixe o campo vazio.
                    """,
                    schema=FundepProjectListExtraction.model_json_schema(),
                )
                
                # Extract returns data directly or in a specific format
                extracted = result.get("data", result) if isinstance(result, dict) else result
                
                if extracted:
                    # Parse extraction result
                    try:
                        extraction = FundepProjectListExtraction.model_validate(extracted)
                        projects = [
                            proj.to_fundep_project(source_url=url)
                            for proj in extraction.projetos
                        ]
                        
                        logger.info("Projects extracted with Firecrawl", 
                                   url=url,
                                   count=len(projects))
                        
                        return projects
                        
                    except Exception as e:
                        logger.warning("Failed to parse Firecrawl extraction", 
                                   url=url, 
                                   error=str(e))
                
            except Exception as e:
                error_str = str(e)
                logger.warning("Firecrawl extract failed", url=url, error=error_str)
                
                # Check if credits exhausted
                if is_credit_exhausted_error(error_str):
                    logger.warning("Firecrawl credits exhausted, switching to fallback")
                    self._firecrawl_credits_exhausted = True
        
        # Fallback: Scrape page and use regex extraction
        logger.info("Using fallback extraction", url=url)
        
        # First scrape the page
        page = await self.scrape_page(url)
        
        if not page or not page.content:
            logger.warning("No content to extract from", url=url)
            return []
        
        # Use fallback scraper's regex-based extraction
        projects = self.fallback_scraper.extract_projects_from_content(
            page.content, 
            source_url=url
        )
        
        logger.info("Projects extracted with fallback",
                   url=url,
                   count=len(projects))
        
        return projects
    
    async def crawl_fundep_site(
        self, 
        base_url: str,
        max_pages: int = 50
    ) -> list[str]:
        """Crawl a Fundep site to discover pages.
        
        Uses Firecrawl map if available, otherwise scrapes and extracts links.
        
        Args:
            base_url: Base URL to crawl
            max_pages: Maximum pages to crawl
            
        Returns:
            List of discovered URLs
        """
        logger.info("Crawling site", base_url=base_url, max_pages=max_pages)
        
        urls = []
        
        # Try Firecrawl map first if available
        if self.firecrawl and not self._firecrawl_credits_exhausted:
            try:
                # Use Firecrawl's map function to discover URLs (v2 API)
                result = self.firecrawl.map(
                    base_url,
                    limit=max_pages,
                    include_subdomains=True,
                )
                
                urls = result.get("links", []) if isinstance(result, dict) else result
                
                logger.info("Site mapped with Firecrawl",
                           base_url=base_url,
                           urls_found=len(urls))
                
            except Exception as e:
                error_str = str(e)
                logger.warning("Firecrawl map failed", base_url=base_url, error=error_str)
                
                if is_credit_exhausted_error(error_str):
                    logger.warning("Firecrawl credits exhausted")
                    self._firecrawl_credits_exhausted = True
        
        # Fallback: scrape page and extract links
        if not urls:
            logger.info("Using fallback for URL discovery", base_url=base_url)
            page = await self.scrape_page(base_url)
            
            if page and page.html:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(page.html, 'html.parser')
                
                for link in soup.find_all('a', href=True):
                    href = link['href']
                    
                    # Make absolute URL
                    if href.startswith('/'):
                        href = urljoin(base_url, href)
                    elif not href.startswith('http'):
                        href = urljoin(base_url, href)
                    
                    # Only include URLs from same domain
                    if urlparse(href).netloc in urlparse(base_url).netloc:
                        urls.append(href)
                
                urls = list(set(urls))[:max_pages]
                
                logger.info("Links extracted from page",
                           base_url=base_url,
                           urls_found=len(urls))
        
        # Filter for relevant paths
        relevant_keywords = [
            "projeto", "edital", "resultado", "chamada",
            "oportunidade", "publicacao", "convocatoria",
            "programa", "mover", "fomento"
        ]
        
        filtered_urls = []
        for url in urls:
            url_lower = url.lower()
            if any(kw in url_lower for kw in relevant_keywords):
                filtered_urls.append(url)
        
        logger.info("Site crawled",
                   base_url=base_url,
                   total_discovered=len(urls),
                   relevant=len(filtered_urls))
        
        return filtered_urls
    
    async def scrape_all_targets(self) -> list[FundepProject]:
        """Scrape all target Fundep URLs and extract projects.
        
        Returns:
            List of all extracted projects
        """
        db = await self._ensure_db()
        project_repo = FundepProjectRepository(db)
        
        all_projects = []
        target_urls = self._build_target_urls()
        
        logger.info("Starting full scrape", target_count=len(target_urls))
        
        for base_url in self.settings.fundep_base_urls:
            # First, crawl to discover pages
            discovered_urls = await self.crawl_fundep_site(base_url)
            target_urls.extend(discovered_urls)
        
        # Deduplicate URLs
        target_urls = list(set(target_urls))
        
        logger.info("Total URLs to process", count=len(target_urls))
        
        for url in target_urls:
            # Check if URL already processed (has projects)
            existing = await project_repo.get_by_url(url)
            if existing:
                logger.debug("URL already processed", url=url)
                continue
            
            # Extract projects from page
            projects = await self.extract_projects_from_page(url)
            
            # Save to database
            for project in projects:
                await project_repo.save(project)
                all_projects.append(project)
            
            # Rate limiting
            await asyncio.sleep(1)
        
        logger.info("Full scrape complete", 
                   total_projects=len(all_projects))
        
        return all_projects
    
    async def scrape_url(self, url: str) -> list[FundepProject]:
        """Scrape a single URL and extract projects.
        
        Args:
            url: URL to scrape
            
        Returns:
            List of extracted projects
        """
        db = await self._ensure_db()
        project_repo = FundepProjectRepository(db)
        
        projects = await self.extract_projects_from_page(url)
        
        for project in projects:
            await project_repo.save(project)
        
        return projects
    
    async def scrape_discovered_urls(
        self,
        urls: list[str],
        max_concurrent: int = 3
    ) -> dict:
        """Scrape a list of discovered URLs using fallback-aware scraping.
        
        Optimized for processing many URLs from search results.
        
        Args:
            urls: List of URLs to scrape
            max_concurrent: Maximum concurrent requests (default 3)
            
        Returns:
            Dict with scraping statistics
        """
        db = await self._ensure_db()
        page_repo = ScrapedPageRepository(db)
        project_repo = FundepProjectRepository(db)
        
        stats = {
            "total_urls": len(urls),
            "scraped": 0,
            "skipped_cached": 0,
            "failed": 0,
            "pdfs_downloaded": 0,
            "projects_extracted": 0,
            "firecrawl_used": 0,
            "fallback_used": 0,
        }
        
        logger.info("Starting batch scrape", 
                   total_urls=len(urls),
                   firecrawl_available=not self._firecrawl_credits_exhausted)
        
        # Separate PDFs from HTML pages
        pdf_urls = [u for u in urls if u.lower().endswith('.pdf')]
        html_urls = [u for u in urls if not u.lower().endswith('.pdf')]
        
        logger.info("URLs categorized",
                   html_count=len(html_urls),
                   pdf_count=len(pdf_urls))
        
        # Process HTML pages
        for url in html_urls:
            # Check cache
            if self.data_manager.page_exists(url) or await page_repo.exists(url):
                stats["skipped_cached"] += 1
                continue
            
            try:
                page = await self.scrape_page(url)
                
                if page:
                    stats["scraped"] += 1
                    if page.source == "firecrawl":
                        stats["firecrawl_used"] += 1
                    else:
                        stats["fallback_used"] += 1
                    
                    # Extract projects from content
                    projects = self.fallback_scraper.extract_projects_from_content(
                        page.content or "",
                        source_url=url
                    )
                    
                    for project in projects:
                        await project_repo.save(project)
                        # Save project to file
                        self.data_manager.save_project(project)
                    
                    stats["projects_extracted"] += len(projects)
                else:
                    stats["failed"] += 1
                    
            except Exception as e:
                logger.error("Failed to scrape URL", url=url, error=str(e))
                stats["failed"] += 1
            
            # Rate limiting
            await asyncio.sleep(1)
        
        # Process PDFs
        for url in pdf_urls:
            if self.data_manager.pdf_exists(url):
                stats["skipped_cached"] += 1
                continue
            
            try:
                success = await self.fallback_scraper.download_pdf(url)
                if success:
                    stats["pdfs_downloaded"] += 1
                    stats["scraped"] += 1
                else:
                    stats["failed"] += 1
            except Exception as e:
                logger.error("Failed to download PDF", url=url, error=str(e))
                stats["failed"] += 1
            
            await asyncio.sleep(0.5)
        
        logger.info("Batch scrape complete", **stats)
        
        return stats


async def scrape_fundep_targets() -> list[FundepProject]:
    """Convenience function to scrape all Fundep targets.
    
    Returns:
        List of extracted FundepProject objects
    """
    scraper = FundepScraper()
    return await scraper.scrape_all_targets()


async def scrape_discovered_urls(urls: list[str]) -> dict:
    """Convenience function to scrape discovered URLs.
    
    Args:
        urls: List of URLs from search results
        
    Returns:
        Dict with scraping statistics
    """
    scraper = FundepScraper()
    return await scraper.scrape_discovered_urls(urls)
