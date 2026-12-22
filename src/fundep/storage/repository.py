"""Repository pattern for database operations."""

import json
import structlog
from datetime import datetime
from typing import Optional

from src.storage.database import Database
from src.storage.models import FundepProject, UserProject, SearchResult, ScrapedPage


logger = structlog.get_logger(__name__)


class FundepProjectRepository:
    """Repository for FundepProject CRUD operations."""
    
    def __init__(self, db: Database):
        self.db = db
    
    async def save(self, project: FundepProject) -> None:
        """Save a single project to the database."""
        await self.db.execute(
            """
            INSERT OR REPLACE INTO fundep_projects (
                id, title, url, objectives, description, methodology,
                funding_amount, eligibility, outcomes, status,
                thematic_area, partner_institution, start_date, end_date,
                submission_deadline, source_url, discovered_at, embedding_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project.id,
                project.title,
                project.url,
                project.objectives,
                project.description,
                project.methodology,
                project.funding_amount,
                project.eligibility,
                project.outcomes,
                project.status,
                project.thematic_area,
                project.partner_institution,
                project.start_date.isoformat() if project.start_date else None,
                project.end_date.isoformat() if project.end_date else None,
                project.submission_deadline.isoformat() if project.submission_deadline else None,
                project.source_url,
                project.discovered_at.isoformat(),
                project.embedding_id,
            )
        )
        await self.db.commit()
        logger.debug("Saved project", id=project.id, title=project.title[:50])
    
    async def save_many(self, projects: list[FundepProject]) -> int:
        """Save multiple projects in batches (SQLite 999 variable limit)."""
        saved = 0
        batch_size = 50  # 18 columns * 50 = 900 < 999
        
        for i in range(0, len(projects), batch_size):
            batch = projects[i:i + batch_size]
            for project in batch:
                await self.save(project)
                saved += 1
        
        logger.info("Saved projects batch", count=saved)
        return saved
    
    async def get_by_id(self, project_id: str) -> Optional[FundepProject]:
        """Get a project by ID."""
        row = await self.db.fetchone(
            "SELECT * FROM fundep_projects WHERE id = ?",
            (project_id,)
        )
        return self._row_to_project(row) if row else None
    
    async def get_by_url(self, url: str) -> Optional[FundepProject]:
        """Get a project by URL."""
        row = await self.db.fetchone(
            "SELECT * FROM fundep_projects WHERE url = ?",
            (url,)
        )
        return self._row_to_project(row) if row else None
    
    async def get_all(self, limit: int = 1000) -> list[FundepProject]:
        """Get all projects with optional limit."""
        rows = await self.db.fetchall(
            "SELECT * FROM fundep_projects ORDER BY discovered_at DESC LIMIT ?",
            (limit,)
        )
        return [self._row_to_project(row) for row in rows]
    
    async def get_by_embedding_ids(self, embedding_ids: list[int]) -> list[FundepProject]:
        """Get projects by their FAISS embedding IDs."""
        if not embedding_ids:
            return []
        
        placeholders = ",".join("?" * len(embedding_ids))
        rows = await self.db.fetchall(
            f"SELECT * FROM fundep_projects WHERE embedding_id IN ({placeholders})",
            tuple(embedding_ids)
        )
        return [self._row_to_project(row) for row in rows]
    
    async def get_without_embeddings(self, limit: int = 100) -> list[FundepProject]:
        """Get projects that don't have embeddings yet."""
        rows = await self.db.fetchall(
            "SELECT * FROM fundep_projects WHERE embedding_id IS NULL LIMIT ?",
            (limit,)
        )
        return [self._row_to_project(row) for row in rows]
    
    async def update_embedding_id(self, project_id: str, embedding_id: int) -> None:
        """Update the embedding ID for a project."""
        await self.db.execute(
            "UPDATE fundep_projects SET embedding_id = ? WHERE id = ?",
            (embedding_id, project_id)
        )
        await self.db.commit()
    
    async def count(self) -> int:
        """Get total count of projects."""
        row = await self.db.fetchone("SELECT COUNT(*) as count FROM fundep_projects")
        return row["count"] if row else 0
    
    async def exists(self, url: str) -> bool:
        """Check if a project with the given URL exists."""
        row = await self.db.fetchone(
            "SELECT 1 FROM fundep_projects WHERE url = ?",
            (url,)
        )
        return row is not None
    
    def _row_to_project(self, row) -> FundepProject:
        """Convert a database row to FundepProject."""
        from dateutil import parser as date_parser
        
        def parse_date(date_str: Optional[str]) -> Optional[datetime]:
            if not date_str:
                return None
            try:
                return date_parser.parse(date_str)
            except (ValueError, TypeError):
                return None
        
        return FundepProject(
            id=row["id"],
            title=row["title"],
            url=row["url"],
            objectives=row["objectives"],
            description=row["description"],
            methodology=row["methodology"],
            funding_amount=row["funding_amount"],
            eligibility=row["eligibility"],
            outcomes=row["outcomes"],
            status=row["status"],
            thematic_area=row["thematic_area"],
            partner_institution=row["partner_institution"],
            start_date=parse_date(row["start_date"]),
            end_date=parse_date(row["end_date"]),
            submission_deadline=parse_date(row["submission_deadline"]),
            source_url=row["source_url"],
            discovered_at=parse_date(row["discovered_at"]) or datetime.utcnow(),
            embedding_id=row["embedding_id"],
        )


class UserProjectRepository:
    """Repository for UserProject CRUD operations."""
    
    def __init__(self, db: Database):
        self.db = db
    
    async def save(self, project: UserProject) -> None:
        """Save a user project."""
        await self.db.execute(
            """
            INSERT OR REPLACE INTO user_projects (
                id, original_text, enhanced_text, similarity_scores,
                similar_project_ids, created_at, processed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project.id,
                project.original_text,
                project.enhanced_text,
                json.dumps(project.similarity_scores),
                json.dumps(project.similar_project_ids),
                project.created_at.isoformat(),
                project.processed_at.isoformat() if project.processed_at else None,
            )
        )
        await self.db.commit()
    
    async def get_by_id(self, project_id: str) -> Optional[UserProject]:
        """Get a user project by ID."""
        row = await self.db.fetchone(
            "SELECT * FROM user_projects WHERE id = ?",
            (project_id,)
        )
        return self._row_to_project(row) if row else None
    
    async def get_recent(self, limit: int = 10) -> list[UserProject]:
        """Get recent user projects."""
        rows = await self.db.fetchall(
            "SELECT * FROM user_projects ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )
        return [self._row_to_project(row) for row in rows]
    
    def _row_to_project(self, row) -> UserProject:
        """Convert a database row to UserProject."""
        from dateutil import parser as date_parser
        
        return UserProject(
            id=row["id"],
            original_text=row["original_text"],
            enhanced_text=row["enhanced_text"],
            similarity_scores=json.loads(row["similarity_scores"]) if row["similarity_scores"] else [],
            similar_project_ids=json.loads(row["similar_project_ids"]) if row["similar_project_ids"] else [],
            created_at=date_parser.parse(row["created_at"]),
            processed_at=date_parser.parse(row["processed_at"]) if row["processed_at"] else None,
        )


class SearchResultRepository:
    """Repository for SearchResult caching."""
    
    def __init__(self, db: Database):
        self.db = db
    
    async def save(self, result: SearchResult) -> None:
        """Save a search result."""
        await self.db.execute(
            """
            INSERT OR IGNORE INTO search_results (
                id, title, url, snippet, published_date, source, discovered_at, processed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                result.id,
                result.title,
                result.url,
                result.snippet,
                result.published_date,
                result.source,
                datetime.utcnow().isoformat(),
            )
        )
        await self.db.commit()
    
    async def save_many(self, results: list[SearchResult]) -> int:
        """Save multiple search results."""
        saved = 0
        for result in results:
            await self.save(result)
            saved += 1
        return saved
    
    async def get_unprocessed(self, limit: int = 50) -> list[SearchResult]:
        """Get unprocessed search results for scraping."""
        rows = await self.db.fetchall(
            "SELECT * FROM search_results WHERE processed = 0 LIMIT ?",
            (limit,)
        )
        return [self._row_to_result(row) for row in rows]
    
    async def mark_processed(self, result_id: str) -> None:
        """Mark a search result as processed."""
        await self.db.execute(
            "UPDATE search_results SET processed = 1 WHERE id = ?",
            (result_id,)
        )
        await self.db.commit()
    
    async def exists(self, url: str) -> bool:
        """Check if a URL has already been searched."""
        row = await self.db.fetchone(
            "SELECT 1 FROM search_results WHERE url = ?",
            (url,)
        )
        return row is not None
    
    async def get_all(self, limit: int = 1000) -> list[SearchResult]:
        """Get all search results with optional limit."""
        rows = await self.db.fetchall(
            "SELECT * FROM search_results ORDER BY discovered_at DESC LIMIT ?",
            (limit,)
        )
        return [self._row_to_result(row) for row in rows]
    
    async def get_all_urls(self, limit: int = 1000) -> list[str]:
        """Get all unique URLs from search results."""
        rows = await self.db.fetchall(
            "SELECT DISTINCT url FROM search_results LIMIT ?",
            (limit,)
        )
        return [row["url"] for row in rows]
    
    async def count(self) -> int:
        """Get total count of search results."""
        row = await self.db.fetchone("SELECT COUNT(*) as count FROM search_results")
        return row["count"] if row else 0
    
    def _row_to_result(self, row) -> SearchResult:
        """Convert a database row to SearchResult."""
        return SearchResult(
            title=row["title"],
            url=row["url"],
            snippet=row["snippet"],
            published_date=row["published_date"],
            source=row["source"],
        )


class ScrapedPageRepository:
    """Repository for ScrapedPage caching."""
    
    def __init__(self, db: Database):
        self.db = db
    
    async def save(self, page: ScrapedPage) -> None:
        """Save a scraped page."""
        await self.db.execute(
            """
            INSERT OR REPLACE INTO scraped_pages (
                id, url, title, content, scraped_at, source
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                page.id,
                page.url,
                page.title,
                page.content,
                page.scraped_at.isoformat(),
                page.source,
            )
        )
        await self.db.commit()
    
    async def get_by_url(self, url: str) -> Optional[ScrapedPage]:
        """Get a scraped page by URL."""
        row = await self.db.fetchone(
            "SELECT * FROM scraped_pages WHERE url = ?",
            (url,)
        )
        return self._row_to_page(row) if row else None
    
    async def exists(self, url: str) -> bool:
        """Check if a URL has been scraped."""
        row = await self.db.fetchone(
            "SELECT 1 FROM scraped_pages WHERE url = ?",
            (url,)
        )
        return row is not None
    
    def _row_to_page(self, row) -> ScrapedPage:
        """Convert a database row to ScrapedPage."""
        from dateutil import parser as date_parser
        
        return ScrapedPage(
            url=row["url"],
            title=row["title"],
            content=row["content"],
            scraped_at=date_parser.parse(row["scraped_at"]),
            source=row["source"],
        )
