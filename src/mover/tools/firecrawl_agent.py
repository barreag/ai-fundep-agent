"""FireCrawl Agent-based scraper for Fundep news and public calls extraction.

Uses FireCrawl's Agent mode for deep, structured extraction
with Pydantic schemas. Specialized agents for Fundep news and public calls
related to MOVER (Mobilidade Verde e Inovação).
"""

import asyncio
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field

from ..config import get_settings
from ..storage.models import PublicCall
from ..storage.repository import PublicCallRepository


# ============================================================================
# Pydantic Schemas for Structured Extraction
# ============================================================================

class ExtractedCall(BaseModel):
    """Schema for a single extracted public call."""
    title: str = Field(..., description="Title of the public call or funding opportunity")
    url: str = Field(..., description="Direct URL to the call details page")
    full_description: str = Field(..., description="Complete description of the call objectives and scope")
    eligibility_criteria: Optional[str] = Field(None, description="Who can apply: companies, ICTs, universities, etc.")
    submission_deadline: Optional[str] = Field(None, description="Deadline for proposal submission (date format)")
    funding_amount: Optional[str] = Field(None, description="Total funding available or per-project limits")
    status: Optional[str] = Field(None, description="Status: aberta, encerrada, em análise, etc.")
    focus_areas: Optional[str] = Field(None, description="Thematic areas: mobilidade, descarbonização, inovação, etc.")


class ExtractedNews(BaseModel):
    """Schema for a single extracted news article."""
    title: str = Field(..., description="Title of the news article")
    url: str = Field(..., description="Direct URL to the news article")
    summary: str = Field(..., description="Summary or excerpt of the news content")
    publication_date: Optional[str] = Field(None, description="Publication date of the news")
    category: Optional[str] = Field(None, description="Category: MOVER, mobilidade, inovação, etc.")
    related_topics: Optional[str] = Field(None, description="Related topics or tags")


class FundepPublicCallsSchema(BaseModel):
    """Schema for Fundep public calls extraction."""
    public_calls: list[ExtractedCall] = Field(
        ..., 
        description="List of public calls (editais) from Fundep website related to MOVER"
    )


class FundepNewsSchema(BaseModel):
    """Schema for Fundep news extraction."""
    news_articles: list[ExtractedNews] = Field(
        ...,
        description="List of news articles from Fundep related to MOVER and mobility innovation"
    )


class FundepMoverSearchSchema(BaseModel):
    """Schema for Fundep MOVER-specific search results."""
    mover_results: list[ExtractedCall] = Field(
        ...,
        description="Combined results from searching MOVER-related content on Fundep"
    )


# ============================================================================
# Agent Configurations - Specialized for Fundep
# ============================================================================

def get_agent_configs(news_days: int = 90, calls_days: int = 180, bootstrap: bool = False) -> dict:
    """Generate agent configurations with appropriate time periods.
    
    Args:
        news_days: Number of days to search for news
        calls_days: Number of days to search for public calls
        bootstrap: Whether this is a bootstrap (initial) run
        
    Returns:
        Dictionary of agent configurations
    """
    mode_description = "BOOTSTRAP (full historical scrape)" if bootstrap else "INCREMENTAL (daily update)"
    
    return {
        "fundep_news": {
            "name": "FUNDEP Notícias",
            "urls": [
                "https://www.fundep.ufmg.br/noticias/",
                "https://www.fundep.ufmg.br/?s=mover",
                "https://www.fundep.ufmg.br/?s=mobilidade+verde"
            ],
            "schema": FundepNewsSchema,
            "prompt": f"""Search and extract ALL news articles from Fundep website related to MOVER (Mobilidade Verde e Inovação) program.

**MODE**: {mode_description}
**SEARCH PERIOD**: Last {news_days} days (approximately {news_days // 30} months)

FOCUS: News and announcements about:
- MOVER program updates and developments
- Mobility innovation projects
- Automotive industry partnerships
- Decarbonization initiatives
- Electric vehicles and green mobility
- Research and development projects related to mobility

For each news article, capture:
- Title: exact headline of the news
- URL: direct link to the full article
- Summary: brief description or first paragraphs summarizing the content
- Publication date: when the article was published
- Category: main topic (MOVER, mobilidade, inovação automotiva, etc.)
- Related topics: any tags or related subjects mentioned

IMPORTANT: 
- Search news from the last {news_days} days
- Navigate through multiple pages of news if available
- Prioritize news mentioning MOVER, mobilidade verde, or automotive innovation
- Include news about partnerships, project launches, and program updates
- Ignore generic institutional news not related to MOVER/mobility""",
            "model": "spark-1-mini"
        },
        
        "fundep_public_calls": {
            "name": "FUNDEP Editais",
            "urls": [
                "https://www.fundep.ufmg.br/editais/",
                "https://www.fundep.ufmg.br/?s=edital+mover",
                "https://www.fundep.ufmg.br/?s=chamada+publica"
            ],
            "schema": FundepPublicCallsSchema,
            "prompt": f"""Extract ALL public calls (editais) and opportunities from Fundep website related to MOVER and mobility innovation.

**MODE**: {mode_description}
**SEARCH PERIOD**: Last {calls_days} days (approximately {calls_days // 30} months)

Search for:
1. Open public calls (chamadas públicas abertas)
2. Selection notices (avisos de seleção)
3. Funding opportunities for research
4. Project calls related to MOVER program
5. Partnerships and collaboration opportunities
6. Recently closed calls (for historical reference in bootstrap mode)

For each public call, capture:
- Title: exact name of the call/edital
- URL: direct link to the full call document or page
- Full description: objectives, scope, what the call aims to fund
- Eligibility criteria: who can apply (empresas, ICTs, universidades, pesquisadores, etc.)
- Submission deadline: exact date or period for submissions (prazo)
- Funding amount: available budget or per-project limits (if mentioned)
- Status: aberta (open), em andamento, encerrada (closed)
- Focus areas: MOVER, mobilidade, inovação automotiva, descarbonização, etc.

IMPORTANT: 
- Search public calls from the last {calls_days} days
- Navigate through multiple pages of editais if available
- Include BOTH open AND recently closed calls (for historical tracking)
- Extract complete deadline information
- Note any eligibility requirements""",
            "model": "spark-1-mini"
        },
        
        "fundep_mover_search": {
            "name": "FUNDEP MOVER Search",
            "urls": [
                "https://www.fundep.ufmg.br/?s=mover",
                "https://www.fundep.ufmg.br/?s=mobilidade+verde",
                "https://www.fundep.ufmg.br/?s=veiculo+eletrico",
                "https://www.fundep.ufmg.br/"
            ],
            "schema": FundepMoverSearchSchema,
            "prompt": f"""Perform a comprehensive search on Fundep website for ALL content related to MOVER program and mobility innovation.

**MODE**: {mode_description}
**SEARCH PERIOD**: Up to {max(news_days, calls_days)} days of content

Search Strategy:
1. Use Fundep's search function for "MOVER", "mobilidade verde", "veículo elétrico"
2. Navigate through ALL search result pages (not just the first page)
3. Explore the main page and relevant sections for MOVER-related content
4. {"Perform DEEP CRAWL of all available pages" if bootstrap else "Focus on recent updates"}

Content to Extract:
- Public calls and funding opportunities
- News and announcements
- Project descriptions
- Partnership information
- Event announcements

For each item found, capture:
- Title: name of the content
- URL: direct link to the page
- Full description: what it's about
- Eligibility (for calls): who can participate
- Deadline (for calls): submission dates
- Funding amount (if applicable)
- Status: open, closed, ongoing
- Focus areas: specific topics covered

IMPORTANT:
- {"BOOTSTRAP MODE: Scrape as much historical content as possible" if bootstrap else "INCREMENTAL MODE: Focus on new/updated content"}
- Be thorough - search all variations: MOVER, Mobilidade Verde, mobilidade sustentável
- Include both news and opportunities
- Navigate through ALL pagination
- Link directly to specific pages, not search results""",
            "model": "spark-1-mini"
        }
    }


# Default configs for backward compatibility
AGENT_CONFIGS = get_agent_configs(news_days=90, calls_days=180, bootstrap=False)


# ============================================================================
# FireCrawl Agent Scraper
# ============================================================================

class FireCrawlAgentScraper:
    """Scraper using FireCrawl Agent mode for deep extraction."""
    
    def __init__(self, news_days: int = 90, calls_days: int = 180, bootstrap: bool = False):
        """Initialize the FireCrawl agent scraper.
        
        Args:
            news_days: Number of days to search for news
            calls_days: Number of days to search for public calls
            bootstrap: Whether this is a bootstrap (initial) run
        """
        self.settings = get_settings()
        self._app = None
        self.news_days = news_days
        self.calls_days = calls_days
        self.bootstrap = bootstrap
        # Generate configs with the specified periods
        self.agent_configs = get_agent_configs(news_days, calls_days, bootstrap)
        
    @property
    def app(self):
        """Lazy-load FirecrawlApp."""
        if self._app is None:
            if not self.settings.firecrawl_api_key:
                raise ValueError("FIRECRAWL_API_KEY not configured in .env")
            from firecrawl import FirecrawlApp
            self._app = FirecrawlApp(
                api_key=self.settings.firecrawl_api_key
            )
        return self._app
    
    async def scrape_source(self, source_id: str) -> list[PublicCall]:
        """Scrape a single source using FireCrawl Agent.
        
        Args:
            source_id: One of 'fundep_news', 'fundep_public_calls', 'fundep_mover_search'
            
        Returns:
            List of PublicCall objects
        """
        if source_id not in self.agent_configs:
            print(f"❌ Unknown source: {source_id}")
            return []
        
        config = self.agent_configs[source_id]
        calls = []
        
        print(f"\n🤖 Running FireCrawl Agent for {config['name']}...")
        print(f"   URLs: {config['urls']}")
        print(f"   Mode: {'BOOTSTRAP' if self.bootstrap else 'INCREMENTAL'}")
        
        try:
            # Build prompt with URLs included
            urls_text = "\n".join(f"- {url}" for url in config["urls"])
            full_prompt = f"""Search and extract data from these URLs:
{urls_text}

{config["prompt"]}"""
            
            # Run the agent with structured extraction (correct API: prompt + schema only)
            result = self.app.agent(
                prompt=full_prompt,
                schema=config["schema"]
            )
            
            # Debug: Print what Firecrawl actually returns
            print(f"\n   🔍 DEBUG - Result type: {type(result)}")
            print(f"   🔍 DEBUG - Result dir: {[attr for attr in dir(result) if not attr.startswith('_')][:15]}") if hasattr(result, '__dict__') else None
            
            # If result has a 'data' or 'output' attribute, check that
            if hasattr(result, 'data'):
                print(f"   🔍 DEBUG - result.data type: {type(result.data)}")
                if isinstance(result.data, dict):
                    print(f"   🔍 DEBUG - result.data keys: {list(result.data.keys())}")
            if hasattr(result, 'output'):
                print(f"   🔍 DEBUG - result.output type: {type(result.output)}")
            if hasattr(result, 'extracted_data'):
                print(f"   🔍 DEBUG - result.extracted_data: {type(result.extracted_data)}")
            
            # Extract calls from the result
            # The result structure depends on the schema used
            extracted_list = self._get_extracted_list(result, source_id)
            
            print(f"   ✅ Agent found {len(extracted_list)} items")
            
            for item in extracted_list:
                call = self._convert_to_public_call(item, config["name"])
                if call:
                    calls.append(call)
                    
        except Exception as e:
            print(f"   ❌ Agent failed for {config['name']}: {e}")
        
        return calls
    
    def _get_extracted_list(self, result, source_id: str) -> list:
        """Extract the list of calls/news from agent result based on schema."""
        if result is None:
            return []
        
        # Handle dict result
        if isinstance(result, dict):
            # Try different field names based on Fundep schemas
            for key in ['public_calls', 'news_articles', 'mover_results']:
                if key in result:
                    return result[key]
        
        # Handle Pydantic model result
        if hasattr(result, 'public_calls'):
            return result.public_calls
        if hasattr(result, 'news_articles'):
            return result.news_articles
        if hasattr(result, 'mover_results'):
            return result.mover_results
        
        return []
    
    def _convert_to_public_call(self, item: dict | ExtractedCall | ExtractedNews, agency: str) -> Optional[PublicCall]:
        """Convert extracted item to PublicCall model."""
        try:
            # Handle both dict and Pydantic model
            if isinstance(item, dict):
                title = item.get('title', '')
                url = item.get('url', '')
                description = item.get('full_description', '') or item.get('summary', '')
                eligibility = item.get('eligibility_criteria', '')
                deadline = item.get('submission_deadline', '') or item.get('publication_date', '')
                funding = item.get('funding_amount', '')
                status = item.get('status', '')
                focus = item.get('focus_areas', '') or item.get('category', '') or item.get('related_topics', '')
            elif hasattr(item, 'full_description'):
                # ExtractedCall
                title = item.title
                url = item.url
                description = item.full_description
                eligibility = item.eligibility_criteria or ''
                deadline = item.submission_deadline or ''
                funding = item.funding_amount or ''
                status = item.status or ''
                focus = item.focus_areas or ''
            else:
                # ExtractedNews
                title = item.title
                url = item.url
                description = item.summary if hasattr(item, 'summary') else ''
                eligibility = ''
                deadline = item.publication_date if hasattr(item, 'publication_date') else ''
                funding = ''
                status = 'notícia'
                focus = (item.category or '') + (' ' + item.related_topics if hasattr(item, 'related_topics') and item.related_topics else '')
            
            if not title or not url:
                return None
            
            # Build comprehensive description
            full_desc = description
            if eligibility:
                full_desc += f"\n\nElegibilidade: {eligibility}"
            if deadline:
                full_desc += f"\n\nPrazo: {deadline}"
            if funding:
                full_desc += f"\n\nValor: {funding}"
            if focus:
                full_desc += f"\n\nÁreas: {focus}"
            
            # Try to parse deadline date
            published_date = self._parse_date(deadline)
            
            return PublicCall(
                id=PublicCallRepository.generate_id(agency, url),
                agency=agency,
                title=title,
                url=url,
                description=full_desc[:2000],  # Limit description length
                published_date=published_date,
                status=status if status else None,
                deadline=deadline if deadline else None,
                funding_amount=funding if funding else None,
                eligibility=eligibility if eligibility else None,
                focus_areas=focus if focus else None,
            )
            
        except Exception as e:
            print(f"   ⚠️  Error converting item: {e}")
            return None
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Try to parse a date string."""
        if not date_str:
            return None
        
        import re
        
        # Look for DD/MM/YYYY pattern
        match = re.search(r'(\d{1,2})/(\d{1,2})/(\d{4})', date_str)
        if match:
            try:
                day, month, year = match.groups()
                return datetime(int(year), int(month), int(day))
            except:
                pass
        
        return None
    
    async def scrape_all(self, sources: list[str] = None) -> list[PublicCall]:
        """Scrape all Fundep sources (or specified ones).
        
        Args:
            sources: List of source IDs to scrape, or None for all Fundep sources
            
        Returns:
            Combined list of PublicCall objects
        """
        if sources is None:
            sources = list(self.agent_configs.keys())
        
        all_calls = []
        
        mode_str = "BOOTSTRAP" if self.bootstrap else "INCREMENTAL"
        print(f"\n{'='*60}")
        print(f"🔥 FireCrawl Agent - Fundep Scraper ({len(sources)} sources)")
        print(f"   Mode: {mode_str}")
        if self.bootstrap:
            print(f"   News period: {self.news_days} days | Calls period: {self.calls_days} days")
        print(f"{'='*60}")
        
        for source_id in sources:
            calls = await self.scrape_source(source_id)
            all_calls.extend(calls)
            print(f"   📊 {self.agent_configs[source_id]['name']}: {len(calls)} items found")
        
        print(f"\n{'='*60}")
        print(f"📊 Total: {len(all_calls)} items discovered from Fundep")
        print(f"{'='*60}\n")
        
        return all_calls
    
    async def scrape_specific_urls(self, urls: list[str]) -> list[PublicCall]:
        """Scrape specific URLs using Firecrawl Agent.
        
        This is the quota-efficient method - uses 1 agent run for specific pages
        discovered during the free search phase.
        
        Args:
            urls: List of specific URLs to scrape (e.g., from DDG/Tavily search results)
            
        Returns:
            List of PublicCall objects with extracted data
        """
        if not urls:
            return []
        
        print(f"\n{'='*60}")
        print(f"🔥 FireCrawl Agent - Targeted Scrape ({len(urls)} URLs)")
        print(f"   💡 Using 1 agent run (saves quota)")
        print(f"{'='*60}")
        
        for url in urls[:5]:  # Show first 5 URLs
            print(f"   • {url[:80]}...")
        if len(urls) > 5:
            print(f"   ... and {len(urls) - 5} more")
        
        calls = []
        
        try:
            # Build prompt for specific URLs
            urls_text = "\n".join(f"- {url}" for url in urls)
            prompt = f"""Extract detailed information from these specific Fundep/MOVER pages:

{urls_text}

For each page, extract:
- Title: exact name of the public call or news
- URL: the page URL
- Full description: objectives, scope, what the call aims to fund
- Eligibility criteria: who can apply (empresas, ICTs, universidades, etc.)
- Submission deadline: exact date for submissions (prazo)
- Funding amount: available budget or per-project limits
- Status: aberta (open), em andamento, encerrada (closed)
- Focus areas: MOVER, mobilidade, inovação automotiva, etc.

IMPORTANT: Extract ALL available information from each page. Include deadline dates."""
            
            # Run single agent call with all URLs
            result = self.app.agent(
                prompt=prompt,
                schema=FundepPublicCallsSchema
            )
            
            # Extract calls from result
            extracted_list = self._get_extracted_list(result, "targeted")
            
            print(f"   ✅ Agent extracted {len(extracted_list)} items")
            
            for item in extracted_list:
                call = self._convert_to_public_call(item, "Fundep (targeted)")
                if call:
                    calls.append(call)
                    
        except Exception as e:
            print(f"   ❌ Targeted scrape failed: {e}")
        
        print(f"\n{'='*60}")
        print(f"📊 Total: {len(calls)} items extracted from specific URLs")
        print(f"{'='*60}\n")
        
        return calls


# ============================================================================
# Convenience Functions
# ============================================================================

async def run_firecrawl_agents(
    sources: list[str] = None,
    news_days: int = 3,
    calls_days: int = 3,
    bootstrap: bool = False,
) -> list[PublicCall]:
    """Run FireCrawl agents for Fundep sources.
    
    Args:
        sources: List of source IDs ('fundep_news', 'fundep_public_calls', 'fundep_mover_search')
                 or None to run all 3 Fundep agents
        news_days: Number of days to search for news (default: 3 for incremental)
        calls_days: Number of days to search for public calls (default: 3 for incremental)
        bootstrap: If True, use extended periods (90 days news, 180 days calls)
    
    Returns:
        List of discovered PublicCall objects (both news and calls)
    """
    scraper = FireCrawlAgentScraper(
        news_days=news_days,
        calls_days=calls_days,
        bootstrap=bootstrap
    )
    return await scraper.scrape_all(sources)


async def scrape_specific_urls(urls: list[str]) -> list[PublicCall]:
    """Scrape specific URLs using a single Firecrawl Agent run.
    
    This is the quota-efficient method for the smart pipeline:
    1. Free search (DDG, Tavily, Serper) finds relevant URLs
    2. Firecrawl Agent scrapes only those specific pages (1 run)
    
    Args:
        urls: List of URLs to scrape (from search results)
        
    Returns:
        List of PublicCall objects with extracted data
    """
    scraper = FireCrawlAgentScraper(news_days=3, calls_days=3, bootstrap=False)
    return await scraper.scrape_specific_urls(urls)


def get_available_sources() -> dict[str, str]:
    """Get dictionary of available Fundep sources and their descriptions."""
    return {
        source_id: config["name"] 
        for source_id, config in AGENT_CONFIGS.items()
    }
