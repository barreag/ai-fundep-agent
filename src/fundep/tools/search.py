"""Historical search for Fundep data using Tavily and DuckDuckGo."""

import asyncio
import re
import structlog
from datetime import datetime
from typing import Optional
from dateutil import parser as date_parser

from src.config.settings import get_settings
from src.config.prompts import FUNDEP_SEARCH_QUERIES
from src.storage.models import SearchResult
from src.storage.database import Database
from src.storage.repository import SearchResultRepository
from src.storage.data_manager import get_data_manager


logger = structlog.get_logger(__name__)


class FundepSearcher:
    """Multi-source searcher for historical Fundep data.
    
    Uses:
    - Tavily for semantic search
    - DuckDuckGo for free web search
    - Date filtering for 2024-2026 timeframe
    """
    
    def __init__(self, db: Optional[Database] = None):
        self.settings = get_settings()
        self.db = db
        self.data_manager = get_data_manager()
        
        # Initialize search clients
        self._tavily_client = None
        self._ddg_enabled = True
    
    async def _ensure_db(self) -> Database:
        """Ensure database is initialized."""
        if self.db is None:
            self.db = Database()
            await self.db.initialize()
        return self.db
    
    @property
    def tavily_client(self):
        """Lazy load Tavily client."""
        if self._tavily_client is None and self.settings.tavily_api_key:
            try:
                from tavily import TavilyClient
                self._tavily_client = TavilyClient(api_key=self.settings.tavily_api_key)
            except ImportError:
                logger.warning("Tavily package not installed")
        return self._tavily_client
    
    def _build_queries(self) -> list[str]:
        """Build search queries for each year in the range."""
        queries = []
        
        for year in range(self.settings.search_start_year, self.settings.search_end_year + 1):
            for query_template in FUNDEP_SEARCH_QUERIES:
                query = query_template.format(year=year)
                queries.append(query)
        
        return queries
    
    async def search_tavily(
        self, 
        query: str,
        max_results: int = 10
    ) -> list[SearchResult]:
        """Search using Tavily API.
        
        Args:
            query: Search query
            max_results: Maximum results to return
            
        Returns:
            List of SearchResult objects
        """
        if not self.tavily_client:
            logger.debug("Tavily not configured, skipping")
            return []
        
        logger.debug("Searching Tavily", query=query)
        
        try:
            response = self.tavily_client.search(
                query=query,
                search_depth="advanced",
                max_results=max_results,
                include_domains=["fundep.ufmg.br", "fundep.com.br", "fundep.org.br"],
            )
            
            results = []
            for item in response.get("results", []):
                results.append(SearchResult(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    snippet=item.get("content", ""),
                    published_date=item.get("published_date"),
                    source="tavily",
                ))
            
            logger.debug("Tavily results", query=query, count=len(results))
            return results
            
        except Exception as e:
            logger.error("Tavily search failed", query=query, error=str(e))
            return []
    
    async def search_duckduckgo(
        self,
        query: str,
        max_results: int = 10
    ) -> list[SearchResult]:
        """Search using DuckDuckGo (free).
        
        Args:
            query: Search query
            max_results: Maximum results to return
            
        Returns:
            List of SearchResult objects
        """
        if not self._ddg_enabled:
            return []
        
        logger.debug("Searching DuckDuckGo", query=query)
        
        try:
            from duckduckgo_search import DDGS
            
            with DDGS() as ddgs:
                # Search news
                news_results = list(ddgs.news(
                    query,
                    max_results=max_results // 2,
                    region="br-pt"
                ))
                
                # Search web
                web_results = list(ddgs.text(
                    query,
                    max_results=max_results // 2,
                    region="br-pt"
                ))
            
            results = []
            
            for item in news_results:
                results.append(SearchResult(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    snippet=item.get("body", ""),
                    published_date=item.get("date"),
                    source="duckduckgo_news",
                ))
            
            for item in web_results:
                results.append(SearchResult(
                    title=item.get("title", ""),
                    url=item.get("href", ""),
                    snippet=item.get("body", ""),
                    published_date=None,
                    source="duckduckgo_web",
                ))
            
            logger.debug("DuckDuckGo results", query=query, count=len(results))
            return results
            
        except Exception as e:
            logger.error("DuckDuckGo search failed", query=query, error=str(e))
            self._ddg_enabled = False  # Disable on failure
            return []
    
    async def search_all_sources(
        self,
        query: str,
        max_results_per_source: int = 10
    ) -> list[SearchResult]:
        """Search all available sources and combine results.
        
        Args:
            query: Search query
            max_results_per_source: Max results from each source
            
        Returns:
            Combined list of SearchResult objects
        """
        tasks = [
            self.search_tavily(query, max_results_per_source),
            self.search_duckduckgo(query, max_results_per_source),
        ]
        
        all_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        combined = []
        for result in all_results:
            if isinstance(result, list):
                combined.extend(result)
            elif isinstance(result, Exception):
                logger.error("Search task failed", error=str(result))
        
        return combined
    
    def _filter_fundep_urls(self, results: list[SearchResult]) -> list[SearchResult]:
        """Filter results to only Fundep-related URLs."""
        fundep_domains = ["fundep.ufmg.br", "fundep.com.br", "fundep.org.br"]
        
        filtered = []
        for result in results:
            url_lower = result.url.lower()
            if any(domain in url_lower for domain in fundep_domains):
                filtered.append(result)
        
        return filtered
    
    def _filter_by_date_range(
        self,
        results: list[SearchResult],
        start_year: int,
        end_year: int
    ) -> list[SearchResult]:
        """Filter results by publication date range."""
        filtered = []
        
        for result in results:
            if not result.published_date:
                # Include results without dates (can't verify)
                filtered.append(result)
                continue
            
            try:
                date = date_parser.parse(result.published_date, dayfirst=True)
                if start_year <= date.year <= end_year:
                    filtered.append(result)
            except (ValueError, TypeError):
                # Include if can't parse date
                filtered.append(result)
        
        return filtered
    
    def _deduplicate(self, results: list[SearchResult]) -> list[SearchResult]:
        """Remove duplicate URLs."""
        seen_urls = set()
        unique = []
        
        for result in results:
            if result.url not in seen_urls:
                seen_urls.add(result.url)
                unique.append(result)
        
        return unique
    
    async def run_historical_search(self) -> list[SearchResult]:
        """Run comprehensive historical search for Fundep data.
        
        Executes all query templates across the configured year range.
        
        Returns:
            List of unique SearchResult objects
        """
        db = await self._ensure_db()
        result_repo = SearchResultRepository(db)
        
        queries = self._build_queries()
        all_results = []
        
        logger.info("Starting historical search",
                   query_count=len(queries),
                   year_range=f"{self.settings.search_start_year}-{self.settings.search_end_year}")
        
        for i, query in enumerate(queries):
            logger.info(f"Processing query {i+1}/{len(queries)}", query=query)
            
            results = await self.search_all_sources(query)
            all_results.extend(results)
            
            # Rate limiting
            await asyncio.sleep(0.5)
        
        # Process results
        logger.info("Processing search results", raw_count=len(all_results))
        
        # Filter to Fundep URLs
        filtered = self._filter_fundep_urls(all_results)
        logger.info("After Fundep URL filter", count=len(filtered))
        
        # Filter by date range
        filtered = self._filter_by_date_range(
            filtered,
            self.settings.search_start_year,
            self.settings.search_end_year
        )
        logger.info("After date filter", count=len(filtered))
        
        # Deduplicate
        unique = self._deduplicate(filtered)
        logger.info("After deduplication", count=len(unique))
        
        # Save to database
        saved = await result_repo.save_many(unique)
        
        # Save to file system for on-prem persistence
        file_path = self.data_manager.save_search_results(
            unique, 
            source="historical_search"
        )
        
        logger.info("Historical search complete",
                   total_unique=len(unique),
                   saved_db=saved,
                   saved_file=str(file_path))
        
        return unique
    
    async def get_unprocessed_urls(self, limit: int = 50) -> list[str]:
        """Get URLs from search results that haven't been scraped yet.
        
        Args:
            limit: Maximum URLs to return
            
        Returns:
            List of unprocessed URLs
        """
        db = await self._ensure_db()
        result_repo = SearchResultRepository(db)
        
        results = await result_repo.get_unprocessed(limit)
        return [r.url for r in results]


async def search_fundep_historical() -> list[SearchResult]:
    """Convenience function to run historical search.
    
    Returns:
        List of SearchResult objects
    """
    searcher = FundepSearcher()
    return await searcher.run_historical_search()
