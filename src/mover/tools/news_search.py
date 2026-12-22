"""Multi-source news search for MOVER/Fundep monitoring.

Searches across multiple providers:
- DuckDuckGo (DDG) - Free
- Tavily - AI-powered search
- Serper - Google search results
- Firecrawl - Web scraping with search
"""

import json
import re
from datetime import datetime, timedelta
from typing import Optional
from dataclasses import dataclass, asdict

import requests

from ..config import get_settings


@dataclass
class NewsItem:
    """Standardized news item from any source."""
    title: str
    url: str
    snippet: str
    source: str  # ddg, tavily, serper, firecrawl
    published_date: Optional[str] = None
    relevance_score: Optional[float] = None
    is_recent: bool = True  # Flag to indicate if within date range
    deadline: Optional[str] = None  # Submission deadline extracted from snippet or editais KB
    
    def to_dict(self) -> dict:
        return asdict(self)


def extract_deadline_from_text(text: str) -> Optional[str]:
    """Extract a submission deadline from text content.

    Looks for dates near deadline-specific keywords like
    'prazo', 'submissão', 'inscrição', 'até', 'encerramento'.
    Returns the deadline as a DD/MM/YYYY string, or None.
    """
    if not text:
        return None

    text_lower = text.lower()

    # Keywords that signal a deadline date
    deadline_keywords = [
        r"prazo[^.]{0,40}",
        r"submiss[ãa]o[^.]{0,40}",
        r"inscri[çc][ãa]o[^.]{0,40}",
        r"at[ée][^.]{0,40}",
        r"encerramento[^.]{0,40}",
        r"data\s+limit[e]?[^.]{0,40}",
    ]

    # Date patterns to find near keywords
    date_dd_mm_yyyy = re.compile(r"(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{4})")
    months_pt = {
        'janeiro': 1, 'fevereiro': 2, 'março': 3, 'marco': 3,
        'abril': 4, 'maio': 5, 'junho': 6, 'julho': 7,
        'agosto': 8, 'setembro': 9, 'outubro': 10,
        'novembro': 11, 'dezembro': 12
    }
    date_pt = re.compile(
        r"(\d{1,2})\s+de\s+(" + "|".join(months_pt.keys()) + r")\s+de\s+(\d{4})"
    )

    for kw_pattern in deadline_keywords:
        for m in re.finditer(kw_pattern, text_lower):
            window = text_lower[m.start():m.start() + 120]

            # Try DD/MM/YYYY
            dm = date_dd_mm_yyyy.search(window)
            if dm:
                day, month, year = int(dm.group(1)), int(dm.group(2)), int(dm.group(3))
                try:
                    datetime(year, month, day)  # validate
                    return f"{day:02d}/{month:02d}/{year}"
                except ValueError:
                    pass

            # Try Portuguese date
            pm = date_pt.search(window)
            if pm:
                day = int(pm.group(1))
                month = months_pt.get(pm.group(2))
                year = int(pm.group(3))
                if month:
                    try:
                        datetime(year, month, day)
                        return f"{day:02d}/{month:02d}/{year}"
                    except ValueError:
                        pass

    return None


def extract_date_from_text(text: str) -> Optional[datetime]:
    """Extract date from text content (Portuguese format).
    
    Supports formats like:
    - 06 de novembro de 2025
    - 23/01/2026
    - janeiro de 2026
    """
    if not text:
        return None
    
    # Pattern: DD de MONTH de YYYY
    months_pt = {
        'janeiro': 1, 'fevereiro': 2, 'março': 3, 'marco': 3,
        'abril': 4, 'maio': 5, 'junho': 6, 'julho': 7,
        'agosto': 8, 'setembro': 9, 'outubro': 10,
        'novembro': 11, 'dezembro': 12
    }
    
    # Try "DD de MONTH de YYYY"
    pattern = r'(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})'
    match = re.search(pattern, text.lower())
    if match:
        day, month_name, year = match.groups()
        month = months_pt.get(month_name)
        if month:
            try:
                return datetime(int(year), month, int(day))
            except:
                pass
    
    # Try "DD/MM/YYYY"
    pattern = r'(\d{1,2})/(\d{1,2})/(\d{4})'
    match = re.search(pattern, text)
    if match:
        day, month, year = match.groups()
        try:
            return datetime(int(year), int(month), int(day))
        except:
            pass
    
    return None


def is_within_days(date: datetime, days: int) -> bool:
    """Check if date is within the last N days."""
    if not date:
        return False
    cutoff = datetime.now() - timedelta(days=days)
    return date >= cutoff


def _jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    """Compute Jaccard similarity between two token sets."""
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(intersection) / len(union)


def _tokenize_title(title: str) -> set[str]:
    """Tokenize and normalize a title for similarity comparison."""
    import re as _re
    title = title.lower().strip()
    title = _re.sub(r'[^\w\s]', ' ', title)
    # Remove stop-words (Portuguese tiny list)
    stop = {'de', 'da', 'do', 'das', 'dos', 'e', 'em', 'para', 'a', 'o', 'as', 'os', 'um', 'uma', 'no', 'na', 'com', 'por', 'que', 'se'}
    return {w for w in title.split() if w and w not in stop}


class NewsSearcher:
    """Multi-source news searcher for MOVER/Fundep content."""
    
    # Keywords that indicate a new public call
    PUBLIC_CALL_KEYWORDS = [
        "chamada pública",
        "edital aberto",
        "inscrições abertas",
        "nova chamada",
        "lançamento de edital",
        "chamada de projetos",
        "seleção de propostas",
        "prazo de submissão",
        "financiamento disponível",
        "prazo até",
    ]

    # --- Relevance gate: at least one must match in title+snippet ---
    RELEVANCE_KEYWORDS = [
        "mover", "fundep", "mobilidade verde", "mobilidade elétrica",
        "descarbonização", "veículo elétrico", "veículos elétricos",
        "bndes", "fndit", "embrapii", "finep",
        "automotiv",  # matches automotiva, automotivo, automotivos...
        "eletrificação", "biocombustível", "biocombustíveis",
        "mobilidade sustentável", "inovação automotiva",
        "hidrogênio verde", "célula de combustível",
        "programa rota 2030", "rota2030",
        "linha iv", "linha v", "linha vi",
        "pd&i", "p&d", "pesquisa e desenvolvimento",
    ]

    # --- False-positive blocklist: if any matches AND no RELEVANCE_KEYWORD, drop ---
    NEGATIVE_KEYWORDS = [
        "fuvest", "fies", "enem", "sisu", "prouni", "vestibular",
        "matrícula", "pré-matrícula", "nota de corte",
        "concurso público", "processo seletivo simplificado",
    ]

    # --- Signals that a news item is about a past/completed event ---
    PAST_REFERENCE_SIGNALS = [
        "resultado da chamada", "resultado do edital",
        "lista de aprovados", "aprovados na chamada",
        "encerrada", "encerrado", "prazo encerrado",
        "foi realizado", "foi concluíd", "já encerrou",
        "resultado final", "homologação do resultado",
        "chamada encerrada", "edital encerrado",
        "inscrições encerradas",
    ]
    
    def __init__(self, days_back: int = 7):
        """Initialize searcher.
        
        Args:
            days_back: Only include news from the last N days
        """
        from .date_utils import get_current_month_year_pt
        
        self.settings = get_settings()
        self.results_dir = self.settings.project_root / "db" / "news_results"
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.days_back = days_back
        self.cutoff_date = datetime.now() - timedelta(days=days_back)
        
        # Generate dynamic search queries with current year
        current_year = datetime.now().year
        self.SEARCH_QUERIES = [
            f"Fundep MOVER chamada pública {current_year}",
            f"Fundep edital mobilidade verde {current_year}",
            f"MOVER Mobilidade Verde Inovação {current_year}",
            f"Fundep programa MOVER {current_year}",
            f"Fundep Linha IV V VI MOVER {current_year}",
        ]
    
    def _is_relevant(self, item: NewsItem) -> bool:
        """Check if a news item is topically relevant to MOVER/Fundep.
        
        Returns True if the item passes the relevance gate.
        """
        text = f"{item.title} {item.snippet}".lower()
        
        # First check negative keywords — strong false-positive signal
        has_negative = any(kw in text for kw in self.NEGATIVE_KEYWORDS)
        has_relevance = any(kw in text for kw in self.RELEVANCE_KEYWORDS)
        
        if has_negative and not has_relevance:
            return False
        
        # Must match at least one relevance keyword
        return has_relevance

    def _has_past_reference_signal(self, item: NewsItem) -> bool:
        """Check if a news item is about a past/completed event.
        
        Returns True if past-reference language is detected.
        """
        text = f"{item.title} {item.snippet}".lower()
        return any(sig in text for sig in self.PAST_REFERENCE_SIGNALS)

    def _filter_by_relevance(self, items: list[NewsItem]) -> list[NewsItem]:
        """Filter items by topical relevance to MOVER/Fundep.
        
        This is the first filtering pass — runs before date filtering.
        Drops items that are clearly off-topic (e.g. FUVEST, FIES, ENEM).
        """
        filtered = []
        for item in items:
            if self._is_relevant(item):
                filtered.append(item)
            else:
                print(f"   ⏭️ Dropped (irrelevant): {item.title[:60]}")
        return filtered

    def _filter_by_date(self, items: list[NewsItem]) -> list[NewsItem]:
        """Filter items to only include recent ones.
        
        Extracts dates from snippets and filters out old content.
        Also detects past-reference signals (e.g. 'resultado da chamada')
        and drops items that discuss past events even if recently published.
        """
        from .date_utils import get_current_month_year_pt, get_previous_month_year_pt
        
        # Get current and previous month/year for dynamic filtering
        current_month, current_year = get_current_month_year_pt()
        prev_month, prev_year = get_previous_month_year_pt()
        
        # Tighter date references: month-level, NOT just year
        month_level_refs = [
            f"{current_month} de {current_year}",
            f"{prev_month} de {prev_year}",
        ]
        
        filtered = []
        
        for item in items:
            text_lower = f"{item.title} {item.snippet}".lower()
            is_past_ref = self._has_past_reference_signal(item)
            
            # Skip PDF links (usually static documents)
            if item.url and item.url.endswith('.pdf'):
                # Keep PDFs only if they mention current/recent month references
                if any(ref.lower() in text_lower for ref in month_level_refs):
                    if not is_past_ref:
                        item.is_recent = True
                        filtered.append(item)
                    else:
                        print(f"   ⏭️ Dropped (past reference in PDF): {item.title[:60]}")
                continue
            
            # Try to extract date from snippet
            extracted_date = extract_date_from_text(item.snippet)
            
            if extracted_date:
                if is_within_days(extracted_date, self.days_back):
                    # Date is recent — but check for past-reference signals
                    if is_past_ref:
                        # Recently published article about a past event → drop
                        print(f"   ⏭️ Dropped (past event reference): {item.title[:60]}")
                    else:
                        item.is_recent = True
                        item.published_date = extracted_date.strftime("%d/%m/%Y")
                        filtered.append(item)
                else:
                    # Old news - skip
                    print(f"   ⏭️ Skipping old: {item.title[:50]}... ({extracted_date.strftime('%d/%m/%Y')})")
            else:
                # No date found — stricter fallback:
                # Must mention current/previous month AND not be a past reference
                mentions_recent_month = any(ref.lower() in text_lower for ref in month_level_refs)
                mentions_public_call = any(kw in text_lower for kw in self.PUBLIC_CALL_KEYWORDS)
                
                if is_past_ref:
                    print(f"   ⏭️ Dropped (past reference, no date): {item.title[:60]}")
                elif mentions_recent_month:
                    item.is_recent = True
                    filtered.append(item)
                elif mentions_public_call:
                    # Keep public call items even without month reference
                    item.is_recent = True
                    filtered.append(item)
                else:
                    # No month reference and no public call keywords — drop
                    print(f"   ⏭️ Dropped (no recent date signal): {item.title[:60]}")
        
        return filtered
    
    def _load_editais_deadlines(self) -> list[dict]:
        """Load known deadlines from the editais knowledge-base JSON.

        Returns a list of dicts with keys: url, edital_url, deadline (str), title.
        """
        editais_dir = self.settings.project_root / "data" / "knowledge_base" / "editais"
        entries: list[dict] = []

        if not editais_dir.exists():
            return entries

        for fp in sorted(editais_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                for call in data.get("project_calls", []):
                    deadline = call.get("deadline")
                    if not deadline:
                        continue
                    entries.append({
                        "title": call.get("title", ""),
                        "url": (call.get("url") or "").rstrip("/").lower(),
                        "edital_url": (call.get("edital_url") or "").rstrip("/").lower(),
                        "deadline": deadline,  # ISO-8601 or DD/MM/YYYY
                    })
            except Exception:
                continue

        return entries

    def _enrich_with_deadlines(self, items: list[NewsItem]) -> list[NewsItem]:
        """Populate the `deadline` field from snippet text or editais KB."""
        from .date_utils import parse_deadline

        editais = self._load_editais_deadlines()

        for item in items:
            # 1. Try cross-reference against editais KB by URL
            item_url = item.url.rstrip("/").lower()
            for ed in editais:
                if (
                    (ed["url"] and ed["url"] in item_url)
                    or (ed["edital_url"] and ed["edital_url"] in item_url)
                    or (item_url and item_url in ed["url"])
                    or (item_url and item_url in ed.get("edital_url", ""))
                ):
                    # Parse ISO-8601 deadline to DD/MM/YYYY
                    parsed = parse_deadline(ed["deadline"])
                    if parsed:
                        item.deadline = parsed.strftime("%d/%m/%Y")
                        print(f"   📅 Matched editais KB deadline {item.deadline}: {item.title[:50]}")
                    break

            # 2. If no KB match, try extracting from snippet text
            if not item.deadline:
                extracted = extract_deadline_from_text(f"{item.title} {item.snippet}")
                if extracted:
                    item.deadline = extracted
                    print(f"   📅 Extracted deadline {item.deadline}: {item.title[:50]}")

        return items

    def _filter_expired_calls(self, items: list[NewsItem]) -> list[NewsItem]:
        """Drop news items about public calls whose deadline has passed.

        Only applies to items that mention public-call keywords AND have a
        parseable deadline in the past.
        """
        from .date_utils import is_expired

        filtered = []
        for item in items:
            if item.deadline and is_expired(item.deadline):
                text_lower = f"{item.title} {item.snippet}".lower()
                is_call = any(kw in text_lower for kw in self.PUBLIC_CALL_KEYWORDS)
                is_edital = any(kw in text_lower for kw in [
                    "edital", "chamada", "linha iv", "linha v", "linha vi",
                    "nucleação", "impulsionamento", "agentes de ia",
                ])
                if is_call or is_edital:
                    print(f"   ⏭️ Dropped (deadline expired {item.deadline}): {item.title[:60]}")
                    continue
            filtered.append(item)
        return filtered

    async def search_all_sources(self) -> dict[str, list[NewsItem]]:
        """Search all configured sources for MOVER news.
        
        Returns:
            Dict with source name as key and list of NewsItems as value
        """
        results = {}
        
        print("\n" + "=" * 60)
        print("🔍 MULTI-SOURCE NEWS SEARCH")
        print(f"📅 Date filter: Last {self.days_back} days (since {self.cutoff_date.strftime('%d/%m/%Y')})")
        print("=" * 60)
        
        # Run searches with relevance → date filtering pipeline
        source_searches = [
            ("DDG", "ddg", await self._search_ddg()),
            ("Tavily", "tavily", await self._search_tavily()),
            ("Serper", "serper", await self._search_serper()),
            ("Firecrawl", "firecrawl", await self._search_firecrawl()),
        ]
        
        for label, key, raw_items in source_searches:
            if raw_items:
                relevant = self._filter_by_relevance(raw_items)
                recent = self._filter_by_date(relevant)
                # Enrich with deadlines + drop expired public calls
                enriched = self._enrich_with_deadlines(recent)
                alive = self._filter_expired_calls(enriched)
                results[key] = alive
                print(f"   📊 {label}: {len(raw_items)} raw → {len(relevant)} relevant → {len(recent)} recent → {len(alive)} alive")
        
        # Save results to JSON files
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        for source, items in results.items():
            self._save_results(source, items, timestamp)
        
        total = sum(len(items) for items in results.values())
        print(f"\n📊 Total RECENT news items: {total}")
        
        return results
    
    async def _search_ddg(self) -> list[NewsItem]:
        """Search DuckDuckGo for news (FREE)."""
        print("\n🦆 Searching DuckDuckGo...")
        
        try:
            from ddgs import DDGS
        except ImportError:
            try:
                from duckduckgo_search import DDGS
            except ImportError:
                print("   ⚠️ ddgs not installed. Run: pip install ddgs")
                return []
        
        items = []
        try:
            with DDGS() as ddgs:
                for query in self.SEARCH_QUERIES[:2]:  # Limit queries to avoid rate limits
                    results = ddgs.news(
                        query,
                        region="br-pt",
                        safesearch="moderate",
                        timelimit="w",  # Last week
                        max_results=10
                    )
                    
                    for r in results:
                        items.append(NewsItem(
                            title=r.get("title", ""),
                            url=r.get("url", ""),
                            snippet=r.get("body", ""),
                            source="ddg",
                            published_date=r.get("date"),
                        ))
            
            print(f"   ✅ Found {len(items)} news items")
            
        except Exception as e:
            print(f"   ❌ DDG search failed: {e}")
        
        return items
    
    async def _search_tavily(self) -> list[NewsItem]:
        """Search using Tavily API."""
        print("\n🔎 Searching Tavily...")
        
        if not self.settings.tavily_api_key:
            print("   ⚠️ TAVILY_API_KEY not configured")
            return []
        
        items = []
        try:
            from tavily import TavilyClient
            client = TavilyClient(api_key=self.settings.tavily_api_key)
            
            for query in self.SEARCH_QUERIES[:2]:
                response = client.search(
                    query=query,
                    search_depth="advanced",
                    include_domains=["fundep.ufmg.br", "gov.br", "mover.fundep.ufmg.br"],
                    max_results=5
                )
                
                for r in response.get("results", []):
                    items.append(NewsItem(
                        title=r.get("title", ""),
                        url=r.get("url", ""),
                        snippet=r.get("content", "")[:500],
                        source="tavily",
                        published_date=r.get("published_date"),
                        relevance_score=r.get("score"),
                    ))
            
            print(f"   ✅ Found {len(items)} news items")
            
        except ImportError:
            print("   ⚠️ tavily-python not installed. Run: pip install tavily-python")
        except Exception as e:
            print(f"   ❌ Tavily search failed: {e}")
        
        return items
    
    async def _search_serper(self) -> list[NewsItem]:
        """Search using Serper API (Google results)."""
        print("\n🔍 Searching Serper (Google)...")
        
        if not self.settings.serper_api_key:
            print("   ⚠️ SERPER_API_KEY not configured")
            return []
        
        items = []
        try:
            headers = {
                "X-API-KEY": self.settings.serper_api_key,
                "Content-Type": "application/json"
            }
            
            for query in self.SEARCH_QUERIES[:2]:
                response = requests.post(
                    "https://google.serper.dev/news",
                    headers=headers,
                    json={
                        "q": query,
                        "gl": "br",
                        "hl": "pt-br",
                        "num": 10,
                        "tbs": "qdr:w"  # Last week
                    },
                    timeout=30
                )
                
                if response.status_code == 200:
                    data = response.json()
                    for r in data.get("news", []):
                        items.append(NewsItem(
                            title=r.get("title", ""),
                            url=r.get("link", ""),
                            snippet=r.get("snippet", ""),
                            source="serper",
                            published_date=r.get("date"),
                        ))
            
            print(f"   ✅ Found {len(items)} news items")
            
        except Exception as e:
            print(f"   ❌ Serper search failed: {e}")
        
        return items
    
    async def _search_firecrawl(self) -> list[NewsItem]:
        """Search using Firecrawl's search feature."""
        print("\n🔥 Searching Firecrawl...")
        
        if not self.settings.firecrawl_api_key:
            print("   ⚠️ FIRECRAWL_API_KEY not configured")
            return []
        
        items = []
        try:
            from firecrawl import FirecrawlApp
            app = FirecrawlApp(api_key=self.settings.firecrawl_api_key)
            
            # Use Firecrawl search
            for query in self.SEARCH_QUERIES[:1]:  # Limit to save credits
                response = app.search(
                    query=query,
                    limit=10
                )
                
                # Handle both dict and object response types
                if hasattr(response, 'data'):
                    results = response.data
                elif isinstance(response, dict):
                    results = response.get("data", [])
                else:
                    results = []
                
                for r in results:
                    # Handle both dict and object
                    if hasattr(r, 'title'):
                        title = r.title or ""
                        url = r.url or ""
                        markdown = getattr(r, 'markdown', "") or ""
                    else:
                        title = r.get("title", "") or r.get("metadata", {}).get("title", "")
                        url = r.get("url", "")
                        markdown = r.get("markdown", "") or ""
                    
                    # Try to extract publication date from markdown
                    fc_date = None
                    if markdown:
                        fc_dt = extract_date_from_text(markdown[:500])
                        if fc_dt:
                            fc_date = fc_dt.strftime("%d/%m/%Y")

                    items.append(NewsItem(
                        title=title,
                        url=url,
                        snippet=markdown[:500] if markdown else "",
                        source="firecrawl",
                        published_date=fc_date,
                    ))
            
            print(f"   ✅ Found {len(items)} news items")
            
        except Exception as e:
            print(f"   ❌ Firecrawl search failed: {e}")
        
        return items
    
    def _save_results(self, source: str, items: list[NewsItem], timestamp: str):
        """Save search results to JSON file."""
        filepath = self.results_dir / f"news_{source}_{timestamp}.json"
        
        data = {
            "source": source,
            "timestamp": timestamp,
            "count": len(items),
            "items": [item.to_dict() for item in items]
        }
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        print(f"   💾 Saved to {filepath.name}")
    
    def detect_public_call_news(self, items: list[NewsItem]) -> list[NewsItem]:
        """Filter news items that mention public calls.
        
        Args:
            items: List of news items to filter
            
        Returns:
            Items that likely announce new public calls
        """
        public_call_news = []
        
        for item in items:
            text = f"{item.title} {item.snippet}".lower()
            
            # Check if any public call keyword is present
            if any(keyword in text for keyword in self.PUBLIC_CALL_KEYWORDS):
                public_call_news.append(item)
        
        return public_call_news
    
    def get_all_unique_items(self, results: dict[str, list[NewsItem]]) -> list[NewsItem]:
        """Deduplicate news items from all sources.
        
        Uses URL-based dedup AND title-similarity dedup (Jaccard >= 0.7)
        to catch reformulated duplicates under different URLs.
        
        Args:
            results: Dict of source -> items
            
        Returns:
            Deduplicated list of items
        """
        seen_urls = set()
        seen_title_tokens: list[set[str]] = []
        unique_items = []
        
        # Prioritize by source: tavily > serper > firecrawl > ddg
        priority_order = ["tavily", "serper", "firecrawl", "ddg"]
        
        for source in priority_order:
            if source in results:
                for item in results[source]:
                    # Normalize URL for comparison
                    url_key = item.url.rstrip("/").lower()
                    if url_key in seen_urls:
                        continue
                    
                    # Title-similarity check
                    item_tokens = _tokenize_title(item.title)
                    is_dup = False
                    for existing_tokens in seen_title_tokens:
                        if _jaccard_similarity(item_tokens, existing_tokens) >= 0.7:
                            print(f"   🔁 Skipping title-similar duplicate: {item.title[:60]}")
                            is_dup = True
                            break
                    
                    if not is_dup:
                        seen_urls.add(url_key)
                        seen_title_tokens.append(item_tokens)
                        unique_items.append(item)
        
        return unique_items


async def search_mover_news(days_back: int = 7) -> tuple[list[NewsItem], list[NewsItem]]:
    """Main function to search for MOVER news.
    
    Args:
        days_back: Only include news from the last N days
    
    Returns:
        Tuple of (all_news, public_call_news)
    """
    searcher = NewsSearcher(days_back=days_back)
    results = await searcher.search_all_sources()
    
    # Get unique items
    all_items = searcher.get_all_unique_items(results)
    
    # Detect public call announcements
    public_call_items = searcher.detect_public_call_news(all_items)
    
    if public_call_items:
        print(f"\n🚨 Detected {len(public_call_items)} news about PUBLIC CALLS:")
        for item in public_call_items:
            print(f"   • {item.title[:60]}...")
    
    return all_items, public_call_items


def filter_by_sent_titles(
    news_items: list[dict],
    sent_titles: list[str],
    threshold: float = 0.7,
) -> list[dict]:
    """Filter out news items whose titles are very similar to previously sent titles.
    
    Uses Jaccard similarity on word-level tokens to catch reformulated duplicates
    that the URL-based dedup in the database layer might miss.
    
    Args:
        news_items: List of news item dicts (with 'title' key)
        sent_titles: List of previously sent title strings
        threshold: Jaccard similarity threshold (0.0-1.0)
        
    Returns:
        Filtered list of news items
    """
    if not sent_titles:
        return news_items
    
    sent_token_sets = [_tokenize_title(t) for t in sent_titles]
    
    filtered = []
    for item in news_items:
        item_tokens = _tokenize_title(item.get("title", ""))
        is_dup = False
        for sent_tokens in sent_token_sets:
            if _jaccard_similarity(item_tokens, sent_tokens) >= threshold:
                print(f"   🔁 Skipping title-similar to sent: {item.get('title', '')[:60]}")
                is_dup = True
                break
        if not is_dup:
            filtered.append(item)
    
    skipped = len(news_items) - len(filtered)
    if skipped > 0:
        print(f"   ⏭️  Filtered {skipped} items by title similarity to previously sent news")
    
    return filtered
