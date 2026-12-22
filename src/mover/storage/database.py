"""Database connection and management."""

import aiosqlite
from pathlib import Path
from typing import Optional
from functools import lru_cache

from ..config import get_settings


class Database:
    """SQLite database connection manager."""

    def __init__(self, db_path: Path):
        """Initialize database manager.
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None

    async def connect(self) -> aiosqlite.Connection:
        """Get or create database connection.
        
        Returns:
            Active database connection
        """
        if self._connection is None:
            self._connection = await aiosqlite.connect(str(self.db_path))
            self._connection.row_factory = aiosqlite.Row
        return self._connection

    async def close(self):
        """Close database connection."""
        if self._connection:
            await self._connection.close()
            self._connection = None

    async def execute(self, query: str, params: tuple = ()) -> aiosqlite.Cursor:
        """Execute a query.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            Database cursor
        """
        conn = await self.connect()
        return await conn.execute(query, params)

    async def executemany(self, query: str, params: list[tuple]) -> aiosqlite.Cursor:
        """Execute a query with multiple parameter sets.
        
        Args:
            query: SQL query string
            params: List of parameter tuples
            
        Returns:
            Database cursor
        """
        conn = await self.connect()
        return await conn.executemany(query, params)

    async def commit(self):
        """Commit current transaction."""
        conn = await self.connect()
        await conn.commit()

    async def fetchone(self, query: str, params: tuple = ()) -> Optional[aiosqlite.Row]:
        """Fetch one row.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            Single row or None
        """
        cursor = await self.execute(query, params)
        return await cursor.fetchone()

    async def fetchall(self, query: str, params: tuple = ()) -> list[aiosqlite.Row]:
        """Fetch all rows.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            List of rows
        """
        cursor = await self.execute(query, params)
        return await cursor.fetchall()


@lru_cache
def get_database() -> Database:
    """Get cached database instance.
    
    Returns:
        Database instance
    """
    settings = get_settings()
    return Database(settings.db_path)
