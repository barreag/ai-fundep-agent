"""Web scraping and search tools for MOVER monitoring.

Architecture: 
- Smart Pipeline: Multi-source news search (DDG, Tavily, Serper, Firecrawl) → Conditional deep scrape
- Legacy: Firecrawl Agent mode for autonomous discovery and extraction
"""

from .firecrawl_agent import (
    run_firecrawl_agents,
    get_available_sources,
    FireCrawlAgentScraper,
    AGENT_CONFIGS,
)

from .news_search import (
    NewsSearcher,
    NewsItem,
    search_mover_news,
)

from .pdf_downloader import (
    PDFDownloader,
    PublicCallPDF,
    download_public_call_pdfs,
)

from .date_utils import (
    parse_deadline,
    is_expired,
    format_deadline_status,
    get_current_month_year_pt,
    get_previous_month_year_pt,
)

__all__ = [
    # Firecrawl Agent (legacy/deep scrape)
    "run_firecrawl_agents",
    "get_available_sources",
    "FireCrawlAgentScraper",
    "AGENT_CONFIGS",
    
    # News Search (smart pipeline)
    "NewsSearcher",
    "NewsItem",
    "search_mover_news",
    
    # PDF Downloader
    "PDFDownloader",
    "PublicCallPDF",
    "download_public_call_pdfs",
    
    # Date utilities
    "parse_deadline",
    "is_expired",
    "format_deadline_status",
    "get_current_month_year_pt",
    "get_previous_month_year_pt",
]
