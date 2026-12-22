"""Async SQLite database connection management."""

import aiosqlite
import structlog
from pathlib import Path
from typing import Optional

from src.config.settings import get_settings


logger = structlog.get_logger(__name__)


class Database:
    """Async SQLite database manager with singleton pattern."""
    
    _instance: Optional["Database"] = None
    _connection: Optional[aiosqlite.Connection] = None
    
    def __new__(cls) -> "Database":
        """Ensure singleton instance."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @property
    def db_path(self) -> Path:
        """Get database file path from settings."""
        return get_settings().database_path
    
    async def initialize(self) -> None:
        """Initialize database connection and create tables."""
        if self._connection is not None:
            return
        
        logger.info("Initializing database", path=str(self.db_path))
        
        self._connection = await aiosqlite.connect(self.db_path)
        self._connection.row_factory = aiosqlite.Row
        
        await self._create_tables()
        
        logger.info("Database initialized successfully")
    
    async def _create_tables(self) -> None:
        """Create database tables if they don't exist."""
        
        # Fundep projects table
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS fundep_projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                objectives TEXT,
                description TEXT,
                methodology TEXT,
                funding_amount TEXT,
                eligibility TEXT,
                outcomes TEXT,
                status TEXT,
                thematic_area TEXT,
                partner_institution TEXT,
                start_date TEXT,
                end_date TEXT,
                submission_deadline TEXT,
                source_url TEXT NOT NULL,
                discovered_at TEXT NOT NULL,
                embedding_id INTEGER
            )
        """)
        
        # User projects table
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS user_projects (
                id TEXT PRIMARY KEY,
                original_text TEXT NOT NULL,
                enhanced_text TEXT,
                similarity_scores TEXT,
                similar_project_ids TEXT,
                created_at TEXT NOT NULL,
                processed_at TEXT
            )
        """)
        
        # Search results cache table
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS search_results (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                snippet TEXT,
                published_date TEXT,
                source TEXT NOT NULL,
                discovered_at TEXT NOT NULL,
                processed INTEGER DEFAULT 0
            )
        """)
        
        # Scraped pages cache table
        await self._connection.execute("""
            CREATE TABLE IF NOT EXISTS scraped_pages (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL UNIQUE,
                title TEXT,
                content TEXT,
                scraped_at TEXT NOT NULL,
                source TEXT NOT NULL
            )
        """)
        
        # Create indexes
        await self._connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_projects_url ON fundep_projects(url)"
        )
        await self._connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_projects_status ON fundep_projects(status)"
        )
        await self._connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_search_processed ON search_results(processed)"
        )
        
        await self._connection.commit()
    
    async def get_connection(self) -> aiosqlite.Connection:
        """Get the database connection, initializing if needed."""
        if self._connection is None:
            await self.initialize()
        return self._connection
    
    async def execute(self, sql: str, parameters: tuple = ()) -> aiosqlite.Cursor:
        """Execute a SQL statement."""
        conn = await self.get_connection()
        return await conn.execute(sql, parameters)
    
    async def executemany(self, sql: str, parameters: list[tuple]) -> aiosqlite.Cursor:
        """Execute a SQL statement with multiple parameter sets."""
        conn = await self.get_connection()
        return await conn.executemany(sql, parameters)
    
    async def fetchone(self, sql: str, parameters: tuple = ()) -> Optional[aiosqlite.Row]:
        """Execute and fetch one result."""
        cursor = await self.execute(sql, parameters)
        return await cursor.fetchone()
    
    async def fetchall(self, sql: str, parameters: tuple = ()) -> list[aiosqlite.Row]:
        """Execute and fetch all results."""
        cursor = await self.execute(sql, parameters)
        return await cursor.fetchall()
    
    async def commit(self) -> None:
        """Commit the current transaction."""
        if self._connection:
            await self._connection.commit()
    
    async def close(self) -> None:
        """Close the database connection."""
        if self._connection:
            await self._connection.close()
            self._connection = None
            logger.info("Database connection closed")
    
    async def __aenter__(self) -> "Database":
        """Async context manager entry."""
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()
