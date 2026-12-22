"""PDF downloader and processor for public call documents.

Downloads PDF files from Fundep public calls and extracts key information.
"""

import re
import requests
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..config import get_settings


@dataclass
class PublicCallPDF:
    """Information about a public call PDF."""
    title: str
    url: str
    pdf_url: Optional[str]
    pdf_path: Optional[Path]
    deadline: Optional[str]
    funding_amount: Optional[str]
    summary: Optional[str]


class PDFDownloader:
    """Downloads and processes public call PDFs from Fundep."""
    
    def __init__(self):
        self.settings = get_settings()
        self.pdf_dir = self.settings.project_root / "db" / "pdfs"
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
    
    def extract_pdf_links(self, page_url: str) -> list[str]:
        """Extract PDF links from a Fundep page.
        
        Args:
            page_url: URL of the public call page
            
        Returns:
            List of PDF URLs found on the page
        """
        pdf_links = []
        
        try:
            response = requests.get(page_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, "html.parser")
            
            # Find all links
            for link in soup.find_all("a", href=True):
                href = str(link["href"])  # Convert to string
                
                # Check if it's a PDF
                if href.lower().endswith(".pdf"):
                    # Make absolute URL
                    full_url = urljoin(page_url, href)
                    pdf_links.append(full_url)
                
                # Also check for common patterns
                elif "edital" in href.lower() or "chamada" in href.lower():
                    if any(ext in href.lower() for ext in [".pdf", "download", "documento"]):
                        full_url = urljoin(page_url, href)
                        pdf_links.append(full_url)
            
            # Remove duplicates
            pdf_links = list(set(pdf_links))
            
        except Exception as e:
            print(f"   ⚠️ Error extracting PDF links: {e}")
        
        return pdf_links
    
    def download_pdf(self, pdf_url: str, filename: Optional[str] = None) -> Optional[Path]:
        """Download a PDF file.
        
        Args:
            pdf_url: URL of the PDF
            filename: Optional custom filename
            
        Returns:
            Path to downloaded file, or None if failed
        """
        try:
            # Generate filename if not provided
            if not filename:
                parsed = urlparse(pdf_url)
                filename = Path(parsed.path).name
                if not filename.endswith(".pdf"):
                    filename += ".pdf"
            
            # Clean filename
            filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
            filepath = self.pdf_dir / filename
            
            # Download
            print(f"   📥 Downloading: {filename}")
            response = requests.get(pdf_url, timeout=60, stream=True)
            response.raise_for_status()
            
            with open(filepath, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            print(f"   ✅ Saved to: {filepath}")
            return filepath
            
        except Exception as e:
            print(f"   ❌ Download failed: {e}")
            return None
    
    def extract_page_info(self, page_url: str) -> dict:
        """Extract key information from a public call page.
        
        Args:
            page_url: URL of the public call page
            
        Returns:
            Dict with extracted information
        """
        info = {
            "title": "",
            "deadline": "",
            "funding_amount": "",
            "eligibility": "",
            "description": "",
            "pdf_links": []
        }
        
        try:
            response = requests.get(page_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, "html.parser")
            
            # Extract title
            title_tag = soup.find("h1") or soup.find("title")
            if title_tag:
                info["title"] = title_tag.get_text(strip=True)
            
            # Get page text for searching
            page_text = soup.get_text()
            
            # Look for deadline patterns
            deadline_patterns = [
                r"prazo[:\s]+(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})",
                r"até[:\s]+(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})",
                r"(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})",
                r"encerra[:\s]+(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})",
            ]
            
            for pattern in deadline_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    info["deadline"] = match.group(0)
                    break
            
            # Look for funding amount
            funding_patterns = [
                r"R\$\s*[\d.,]+\s*(mil|milhões?|milhão)?",
                r"até\s+R\$\s*[\d.,]+",
                r"aporte\s+de\s+R\$\s*[\d.,]+",
            ]
            
            for pattern in funding_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    info["funding_amount"] = match.group(0)
                    break
            
            # Extract PDF links
            info["pdf_links"] = self.extract_pdf_links(page_url)
            
            # Get first paragraph as description
            first_p = soup.find("article") or soup.find("div", class_=re.compile("content|entry|post"))
            if first_p:
                paragraphs = first_p.find_all("p")
                if paragraphs:
                    info["description"] = " ".join(
                        p.get_text(strip=True) for p in paragraphs[:3]
                    )[:1000]
            
        except Exception as e:
            print(f"   ⚠️ Error extracting page info: {e}")
        
        return info
    
    async def process_public_call(self, page_url: str) -> PublicCallPDF:
        """Process a public call page: extract info and download PDF.
        
        Args:
            page_url: URL of the public call page
            
        Returns:
            PublicCallPDF with all extracted information
        """
        print(f"\n📄 Processing public call: {page_url}")
        
        # Extract page information
        info = self.extract_page_info(page_url)
        
        # Download main PDF if found
        pdf_path = None
        pdf_url = None
        
        if info["pdf_links"]:
            # Try to find the main edital PDF
            for link in info["pdf_links"]:
                if "edital" in link.lower() or "chamada" in link.lower():
                    pdf_url = link
                    break
            
            # If no specific edital found, use first PDF
            if not pdf_url:
                pdf_url = info["pdf_links"][0]
            
            # Download
            pdf_path = self.download_pdf(pdf_url)
        
        return PublicCallPDF(
            title=info["title"],
            url=page_url,
            pdf_url=pdf_url,
            pdf_path=pdf_path,
            deadline=info["deadline"],
            funding_amount=info["funding_amount"],
            summary=info["description"]
        )


async def download_public_call_pdfs(urls: list[str]) -> list[PublicCallPDF]:
    """Download PDFs from multiple public call pages.
    
    Args:
        urls: List of public call page URLs
        
    Returns:
        List of PublicCallPDF objects
    """
    downloader = PDFDownloader()
    results = []
    
    for url in urls:
        result = await downloader.process_public_call(url)
        results.append(result)
    
    return results
