"""MOVER Monitor - Scout → Extract pipeline for Brazilian public funding calls.

Architecture:
- Scout: Multi-engine search (DuckDuckGo, Tavily, Serper, FireCrawl)
- Extract: FireCrawl scraping for structured content
- Store: SQLite database for tracking discovered calls
- Notify: Email/WhatsApp notifications for new calls
"""

__version__ = "2.0.0"
