"""Utility functions for the MOVER monitoring agent."""

from typing import Optional
from datetime import datetime
import httpx

from ..config import get_settings


def get_httpx_client(timeout: int = 30, follow_redirects: bool = True) -> httpx.AsyncClient:
    """Create an httpx AsyncClient with proxy configuration if available.
    
    Args:
        timeout: Request timeout in seconds
        follow_redirects: Whether to follow redirects
        
    Returns:
        Configured httpx.AsyncClient
    """
    settings = get_settings()
    proxy = settings.httpx_proxy
    
    if proxy:
        print(f"   🌐 Using proxy: {proxy}")
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=follow_redirects,
            proxy=proxy
        )
    else:
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=follow_redirects
        )


def format_brazilian_date(date: Optional[datetime]) -> str:
    """Format datetime to Brazilian date format.
    
    Args:
        date: Datetime to format
        
    Returns:
        Formatted date string (DD/MM/YYYY) or "Data não especificada"
    """
    if date is None:
        return "Data não especificada"
    return date.strftime("%d/%m/%Y")


def truncate_text(text: str, max_length: int = 200) -> str:
    """Truncate text to maximum length.
    
    Args:
        text: Text to truncate
        max_length: Maximum length
        
    Returns:
        Truncated text with ellipsis if needed
    """
    if len(text) <= max_length:
        return text
    return text[:max_length-3] + "..."


def clean_url(url: str) -> str:
    """Clean and normalize URL.
    
    Args:
        url: URL to clean
        
    Returns:
        Cleaned URL
    """
    url = url.strip()
    
    # Remove query parameters that might change
    if "?" in url:
        base_url = url.split("?")[0]
        # Keep important query params like 'id'
        if "id=" in url:
            url = base_url + "?" + [p for p in url.split("?")[1].split("&") if p.startswith("id=")][0]
        else:
            url = base_url
    
    # Remove trailing slashes
    url = url.rstrip("/")
    
    return url


def extract_text_preview(html_or_text: str, max_length: int = 300) -> str:
    """Extract text preview from HTML or plain text.
    
    Args:
        html_or_text: HTML or plain text
        max_length: Maximum preview length
        
    Returns:
        Clean text preview
    """
    # Simple HTML tag removal
    import re
    text = re.sub(r'<[^>]+>', ' ', html_or_text)
    
    # Clean whitespace
    text = ' '.join(text.split())
    
    return truncate_text(text, max_length)
