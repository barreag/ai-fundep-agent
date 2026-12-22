"""Repository for public call CRUD operations."""

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

from .database import Database
from .models import PublicCall


class PublicCallRepository:
    """Repository for managing public calls in the database."""

    def __init__(self, db: Database):
        """Initialize repository.
        
        Args:
            db: Database instance
        """
        self.db = db

    @staticmethod
    def generate_id(agency: str, url: str) -> str:
        """Generate unique ID for a public call.
        
        Args:
            agency: Agency name
            url: Call URL
            
        Returns:
            Unique hash ID
        """
        content = f"{agency}:{url}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    async def is_new_call(self, agency: str, url: str) -> bool:
        """Check if a public call is new (not in database).
        
        Args:
            agency: Agency name
            url: Call URL
            
        Returns:
            True if call is new, False if already exists
        """
        call_id = self.generate_id(agency, url)
        row = await self.db.fetchone(
            "SELECT id FROM public_calls WHERE id = ?",
            (call_id,)
        )
        return row is None

    async def get_existing_ids(self, call_ids: list[str]) -> set[str]:
        """Return the subset of call IDs that already exist in the database.

        This is substantially faster than calling `is_new_call` in a loop,
        especially when many calls are discovered in one run.

        Args:
            call_ids: List of `public_calls.id` values.

        Returns:
            Set of IDs found in the database.
        """
        if not call_ids:
            return set()

        # SQLite has a default max variable limit (commonly 999). Use a safe chunk.
        chunk_size = 900
        existing: set[str] = set()

        for i in range(0, len(call_ids), chunk_size):
            chunk = call_ids[i : i + chunk_size]
            placeholders = ",".join("?" * len(chunk))
            rows = await self.db.fetchall(
                f"SELECT id FROM public_calls WHERE id IN ({placeholders})",
                tuple(chunk),
            )
            existing.update({row["id"] for row in rows})

        return existing

    def _row_to_public_call(self, row) -> PublicCall:
        """Convert a database row to a PublicCall object.
        
        Args:
            row: Database row (sqlite3.Row or dict)
            
        Returns:
            PublicCall instance
        """
        # Helper to safely get column value (sqlite3.Row doesn't have .get())
        def get_col(name, default=None):
            try:
                return row[name]
            except (KeyError, IndexError):
                return default
        
        return PublicCall(
            id=row["id"],
            agency=row["agency"],
            title=row["title"],
            url=row["url"],
            description=get_col("description"),
            published_date=datetime.fromisoformat(row["published_date"]) if get_col("published_date") else None,
            discovered_at=datetime.fromisoformat(row["discovered_at"]),
            notified_at=datetime.fromisoformat(row["notified_at"]) if get_col("notified_at") else None,
            relevance_score=get_col("relevance_score"),
            deadline=get_col("deadline"),
            funding_amount=get_col("funding_amount"),
            status=get_col("status"),
            eligibility=get_col("eligibility"),
            focus_areas=get_col("focus_areas"),
            source_url=get_col("source_url")
        )

    async def get_by_id(self, call_id: str) -> Optional[PublicCall]:
        """Get a public call by ID.
        
        Args:
            call_id: Unique call identifier
            
        Returns:
            PublicCall instance or None
        """
        row = await self.db.fetchone(
            "SELECT * FROM public_calls WHERE id = ?",
            (call_id,)
        )
        
        if row is None:
            return None
            
        return self._row_to_public_call(row)

    async def get_unnotified_calls(self) -> list[PublicCall]:
        """Get all public calls that haven't been notified yet.
        
        Returns:
            List of unnotified public calls
        """
        rows = await self.db.fetchall(
            "SELECT * FROM public_calls WHERE notified_at IS NULL ORDER BY discovered_at DESC"
        )
        
        return [self._row_to_public_call(row) for row in rows]

    async def create(self, call: PublicCall) -> PublicCall:
        """Create a new public call record.
        
        Args:
            call: PublicCall instance
            
        Returns:
            Created PublicCall
        """
        await self.db.execute(
            """
            INSERT INTO public_calls 
            (id, agency, title, url, description, published_date, discovered_at, notified_at, 
             relevance_score, deadline, funding_amount, status, eligibility, focus_areas, source_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call.id,
                call.agency,
                call.title,
                call.url,
                call.description,
                call.published_date.isoformat() if call.published_date else None,
                call.discovered_at.isoformat(),
                call.notified_at.isoformat() if call.notified_at else None,
                call.relevance_score,
                call.deadline,
                call.funding_amount,
                call.status,
                call.eligibility,
                call.focus_areas,
                call.source_url
            )
        )
        await self.db.commit()
        return call

    async def mark_as_notified(self, call_id: str):
        """Mark a public call as notified.
        
        Args:
            call_id: Unique call identifier
        """
        await self.db.execute(
            "UPDATE public_calls SET notified_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), call_id)
        )
        await self.db.commit()

    async def bulk_mark_as_notified(self, call_ids: list[str]):
        """Mark multiple public calls as notified.
        
        Args:
            call_ids: List of call identifiers
        """
        if not call_ids:
            return
            
        now = datetime.now(timezone.utc).isoformat()
        placeholders = ",".join("?" * len(call_ids))
        await self.db.execute(
            f"UPDATE public_calls SET notified_at = ? WHERE id IN ({placeholders})",
            (now, *call_ids)
        )
        await self.db.commit()

    async def get_recent_calls(self, days: int = 7) -> list[PublicCall]:
        """Get public calls discovered in the last N days.
        
        Args:
            days: Number of days to look back
            
        Returns:
            List of recent public calls
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        
        rows = await self.db.fetchall(
            "SELECT * FROM public_calls WHERE discovered_at >= ? ORDER BY discovered_at DESC",
            (cutoff.isoformat(),)
        )
        
        return [self._row_to_public_call(row) for row in rows]
    
    async def get_all_urls(self) -> set[str]:
        """Get all known URLs from the database.
        
        Returns:
            Set of all URLs already in the database
        """
        rows = await self.db.fetchall("SELECT url FROM public_calls")
        return {row["url"] for row in rows}
    
    async def get_by_urls(self, urls: list[str]) -> list[PublicCall]:
        """Get public calls by their URLs.
        
        Args:
            urls: List of URLs to fetch
            
        Returns:
            List of PublicCall instances matching the URLs
        """
        if not urls:
            return []
        
        # SQLite has a default max variable limit (commonly 999). Use a safe chunk.
        chunk_size = 900
        results: list[PublicCall] = []
        
        for i in range(0, len(urls), chunk_size):
            chunk = urls[i : i + chunk_size]
            placeholders = ",".join("?" * len(chunk))
            rows = await self.db.fetchall(
                f"SELECT * FROM public_calls WHERE url IN ({placeholders})",
                tuple(chunk),
            )
            results.extend([self._row_to_public_call(row) for row in rows])
        
        return results
    
    async def bulk_create(self, calls: list[PublicCall]) -> tuple[int, int]:
        """Create multiple public call records, skipping duplicates.
        
        Args:
            calls: List of PublicCall instances
            
        Returns:
            Tuple of (created_count, skipped_count)
        """
        if not calls:
            return 0, 0
        
        created = 0
        skipped = 0
        
        # Get existing URLs to avoid duplicates
        existing_urls = await self.get_all_urls()
        
        for call in calls:
            if call.url in existing_urls:
                skipped += 1
                continue
            
            try:
                await self.create(call)
                existing_urls.add(call.url)
                created += 1
            except Exception as e:
                print(f"   ⚠️  Error saving {call.url}: {e}")
                skipped += 1
        
        return created, skipped


# =============================================================================
# NEWS TRACKING REPOSITORY - Avoid duplicate news in reports
# =============================================================================

class SentNewsRepository:
    """Repository for tracking news items that have been sent in reports."""
    
    def __init__(self, db):
        self.db = db
    
    @staticmethod
    def generate_id(url: str) -> str:
        """Generate unique ID from URL."""
        return hashlib.sha256(url.encode()).hexdigest()[:16]
    
    async def is_news_sent(self, url: str) -> bool:
        """Check if a news item has already been sent.
        
        Args:
            url: News URL
            
        Returns:
            True if already sent, False if new
        """
        row = await self.db.fetchone(
            "SELECT id FROM sent_news WHERE url = ?",
            (url.rstrip("/").lower(),)
        )
        return row is not None
    
    async def get_sent_urls(self, days_back: int = 30) -> set[str]:
        """Get URLs of news sent in the last N days.
        
        Args:
            days_back: Number of days to look back
            
        Returns:
            Set of sent URLs
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat()
        rows = await self.db.fetchall(
            "SELECT url FROM sent_news WHERE sent_at >= ?",
            (cutoff,)
        )
        return {row["url"] for row in rows}
    
    async def mark_news_sent(self, news_items: list[dict], report_date: str) -> int:
        """Mark news items as sent.
        
        Args:
            news_items: List of news item dicts (with url, title, snippet, source)
            report_date: Date of the report (YYYY-MM-DD)
            
        Returns:
            Number of items marked as sent
        """
        count = 0
        now = datetime.now(timezone.utc).isoformat()
        
        for item in news_items:
            url = item.get("url", "").rstrip("/").lower()
            if not url:
                continue
            
            try:
                await self.db.execute(
                    """INSERT OR IGNORE INTO sent_news 
                       (id, url, title, snippet, source, sent_at, report_date)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        self.generate_id(url),
                        url,
                        item.get("title", "")[:500],
                        item.get("snippet", "")[:1000],
                        item.get("source", ""),
                        now,
                        report_date,
                    )
                )
                count += 1
            except Exception as e:
                print(f"   ⚠️  Error marking news sent: {e}")
        
        await self.db.commit()
        return count
    
    async def filter_new_news(self, news_items: list[dict], days_back: int = 30) -> list[dict]:
        """Filter out news that has already been sent.
        
        Args:
            news_items: List of news item dicts
            days_back: Days to check for duplicates
            
        Returns:
            List of news items that haven't been sent yet
        """
        sent_urls = await self.get_sent_urls(days_back)
        
        new_items = []
        for item in news_items:
            url = item.get("url", "").rstrip("/").lower()
            if url and url not in sent_urls:
                new_items.append(item)
        
        skipped = len(news_items) - len(new_items)
        if skipped > 0:
            print(f"   ⏭️  Filtered {skipped} previously sent news items")
        
        return new_items

    async def get_sent_titles(self, days_back: int = 30, limit: int = 50) -> list[str]:
        """Get titles of previously sent news items for title-similarity dedup.
        
        Args:
            days_back: Number of days to look back
            limit: Maximum number of titles to return
            
        Returns:
            List of previously sent news titles
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat()
        rows = await self.db.fetchall(
            "SELECT title FROM sent_news WHERE sent_at >= ? ORDER BY sent_at DESC LIMIT ?",
            (cutoff, limit)
        )
        return [row["title"] for row in rows if row["title"]]

    async def get_sent_topics_summary(self, days_back: int = 30, limit: int = 50) -> str:
        """Get a formatted summary of previously sent topics for LLM context.
        
        Returns titles + URLs of recently sent items so the LLM can avoid
        repeating the same topics.
        
        Args:
            days_back: Number of days to look back
            limit: Maximum number of items to include
            
        Returns:
            Formatted string for LLM prompt injection
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat()
        rows = await self.db.fetchall(
            "SELECT title, url, report_date FROM sent_news WHERE sent_at >= ? ORDER BY sent_at DESC LIMIT ?",
            (cutoff, limit)
        )
        
        if not rows:
            return ""
        
        lines = [
            "=== TÓPICOS JÁ REPORTADOS (últimos 30 dias) ===",
            "NÃO repita estes tópicos a menos que haja uma atualização material (novo prazo, novo valor, mudança de status).",
            "",
        ]
        for row in rows:
            title = row["title"]
            url = row["url"]
            report_date = row["report_date"]
            lines.append(f"- [{report_date}] {title} ({url})")
        
        return "\n".join(lines)


# =============================================================================
# REPORTS REPOSITORY - Save report history
# =============================================================================

class ReportsRepository:
    """Repository for saving and retrieving report history."""
    
    def __init__(self, db):
        self.db = db
    
    async def save_report(
        self,
        report_date: str,
        report_type: str,
        news_count: int,
        calls_count: int,
        report_markdown: str,
        email_sent: bool = False,
        telegram_sent: bool = False,
        whatsapp_sent: bool = False,
    ) -> int:
        """Save a report to history.
        
        Args:
            report_date: Date of the report (YYYY-MM-DD)
            report_type: Type of report (daily, weekly, etc.)
            news_count: Number of news items in report
            calls_count: Number of public calls in report
            report_markdown: Full report content
            email_sent: Whether email was sent
            telegram_sent: Whether Telegram was sent
            whatsapp_sent: Whether WhatsApp was sent
            
        Returns:
            Report ID
        """
        now = datetime.now(timezone.utc).isoformat()
        
        await self.db.execute(
            """INSERT INTO reports 
               (report_date, report_type, news_count, calls_count, 
                report_markdown, email_sent, telegram_sent, whatsapp_sent, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                report_date,
                report_type,
                news_count,
                calls_count,
                report_markdown,
                1 if email_sent else 0,
                1 if telegram_sent else 0,
                1 if whatsapp_sent else 0,
                now,
            )
        )
        await self.db.commit()
        
        # Get the ID of the inserted report
        row = await self.db.fetchone(
            "SELECT id FROM reports WHERE created_at = ? ORDER BY id DESC LIMIT 1",
            (now,)
        )
        return row["id"] if row else 0
    
    async def get_recent_reports(self, days_back: int = 7) -> list[dict]:
        """Get recent reports.
        
        Args:
            days_back: Number of days to look back
            
        Returns:
            List of report dicts
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%d")
        rows = await self.db.fetchall(
            """SELECT * FROM reports 
               WHERE report_date >= ? 
               ORDER BY created_at DESC""",
            (cutoff,)
        )
        return [dict(row) for row in rows]
    
    async def get_report_by_date(self, report_date: str) -> Optional[dict]:
        """Get report for a specific date.
        
        Args:
            report_date: Date (YYYY-MM-DD)
            
        Returns:
            Report dict or None
        """
        row = await self.db.fetchone(
            "SELECT * FROM reports WHERE report_date = ? ORDER BY created_at DESC LIMIT 1",
            (report_date,)
        )
        return dict(row) if row else None


# =============================================================================
# SENT CALLS REPOSITORY - Track public calls to prevent duplicates
# =============================================================================

class SentCallsRepository:
    """Repository for tracking sent public calls to avoid duplicate reporting.
    
    Uses content-based deduplication: calls are considered duplicates if they
    have the same normalized title AND agency, even if the URL differs.
    """
    
    def __init__(self, db):
        self.db = db
    
    @staticmethod
    def normalize_title(title: str) -> str:
        """Normalize title for comparison.
        
        Args:
            title: Call title
            
        Returns:
            Normalized title (lowercase, stripped, collapsed whitespace)
        """
        import re
        title = title.lower().strip()
        # Remove punctuation
        title = re.sub(r'[^\w\s]', ' ', title)
        # Collapse whitespace
        title = re.sub(r'\s+', ' ', title).strip()
        return title
    
    @staticmethod
    def hash_title(title: str) -> str:
        """Create hash of normalized title for indexing.
        
        Args:
            title: Call title
            
        Returns:
            SHA256 hash (first 16 chars)
        """
        import hashlib
        normalized = SentCallsRepository.normalize_title(title)
        return hashlib.sha256(normalized.encode()).hexdigest()[:16]
    
    async def get_sent_calls(self, days_back: int = 30) -> set[tuple[str, str]]:
        """Get set of (title_hash, agency) tuples for sent calls.
        
        Args:
            days_back: Days to check for duplicates
            
        Returns:
            Set of (title_hash, agency) tuples
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%d")
        rows = await self.db.fetchall(
            "SELECT title_hash, agency FROM sent_calls WHERE report_date >= ?",
            (cutoff,)
        )
        return {(row["title_hash"], row["agency"].lower()) for row in rows}
    
    async def get_sent_urls(self, days_back: int = 30) -> set[str]:
        """Get set of sent URLs for quick URL-based lookup.
        
        Args:
            days_back: Days to check for duplicates
            
        Returns:
            Set of normalized URLs
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%d")
        rows = await self.db.fetchall(
            "SELECT url FROM sent_calls WHERE report_date >= ?",
            (cutoff,)
        )
        return {row["url"].rstrip("/").lower() for row in rows}
    
    async def mark_calls_sent(self, calls: list, report_date: str) -> int:
        """Mark public calls as sent.
        
        Args:
            calls: List of PublicCall objects or dicts
            report_date: Date of report (YYYY-MM-DD)
            
        Returns:
            Number of calls marked as sent
        """
        import uuid
        now = datetime.now(timezone.utc).isoformat()
        count = 0
        
        for call in calls:
            # Handle both PublicCall objects and dicts
            if hasattr(call, "title"):
                title = call.title
                agency = call.agency
                url = call.url
                deadline = getattr(call, "deadline", None)
            else:
                title = call.get("title", "")
                agency = call.get("agency", "")
                url = call.get("url", "")
                deadline = call.get("deadline")
            
            if not title or not agency or not url:
                continue
            
            title_hash = self.hash_title(title)
            
            try:
                await self.db.execute(
                    """INSERT OR IGNORE INTO sent_calls 
                       (id, title, title_hash, agency, url, deadline, sent_at, report_date)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        str(uuid.uuid4()),
                        title,
                        title_hash,
                        agency,
                        url,
                        deadline,
                        now,
                        report_date,
                    )
                )
                count += 1
            except Exception as e:
                print(f"   ⚠️  Error marking call sent: {e}")
        
        await self.db.commit()
        return count
    
    async def filter_new_calls(self, calls: list, days_back: int = 30) -> list:
        """Filter out calls that have already been sent.
        
        Uses two-level deduplication:
        1. URL match (exact)
        2. Content match (normalized title + agency)
        
        Args:
            calls: List of PublicCall objects or dicts
            days_back: Days to check for duplicates
            
        Returns:
            List of calls that haven't been sent yet
        """
        sent_urls = await self.get_sent_urls(days_back)
        sent_calls = await self.get_sent_calls(days_back)
        
        new_calls = []
        for call in calls:
            # Handle both PublicCall objects and dicts
            if hasattr(call, "title"):
                title = call.title
                agency = call.agency
                url = call.url
            else:
                title = call.get("title", "")
                agency = call.get("agency", "")
                url = call.get("url", "")
            
            # Check URL match
            normalized_url = url.rstrip("/").lower()
            if normalized_url in sent_urls:
                continue
            
            # Check content match (title + agency)
            title_hash = self.hash_title(title)
            agency_normalized = agency.lower()
            if (title_hash, agency_normalized) in sent_calls:
                print(f"   🔁 Skipping duplicate call (content match): {title[:50]}...")
                continue
            
            new_calls.append(call)
        
        skipped = len(calls) - len(new_calls)
        if skipped > 0:
            print(f"   ⏭️  Filtered {skipped} previously sent public calls")
        
        return new_calls


# =============================================================================
# API USAGE REPOSITORY - Track daily API credit consumption
# =============================================================================

class ApiUsageRepository:
    """Repository for tracking API credit usage across services."""

    def __init__(self, db: "Database"):
        self.db = db

    async def log_usage(
        self, service: str, credits_used: float = 1.0, operation: str = ""
    ) -> int:
        """Log an API usage event.

        Args:
            service: Service name (e.g. 'firecrawl', 'tavily', 'groq')
            credits_used: Number of credits consumed
            operation: Description of the operation (e.g. 'search', 'agent')

        Returns:
            Row ID of the inserted record
        """
        now = datetime.now(timezone.utc)
        usage_date = now.strftime("%Y-%m-%d")
        cursor = await self.db.execute(
            """INSERT INTO api_usage (service, usage_date, credits_used, operation, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (service, usage_date, credits_used, operation, now.isoformat()),
        )
        await self.db.commit()
        return cursor.lastrowid

    async def get_daily_usage(self, service: str, date: str | None = None) -> float:
        """Get total credits used by a service on a given date.

        Args:
            service: Service name
            date: Date string (YYYY-MM-DD). Defaults to today.

        Returns:
            Total credits used
        """
        if date is None:
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        row = await self.db.fetchone(
            "SELECT COALESCE(SUM(credits_used), 0) as total FROM api_usage WHERE service = ? AND usage_date = ?",
            (service, date),
        )
        return row["total"] if row else 0.0
