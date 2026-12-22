"""Data models for the storage layer."""

import hashlib
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from .database import Database


class PublicCall(BaseModel):
    """Model for a MOVER public call announcement."""

    id: Optional[str] = Field(None, description="Unique identifier (hash of agency + URL)")
    agency: str = Field(..., description="Agency name (BNDES, FINEP, EMBRAPII, MDIC)")
    title: str = Field(..., description="Title of the public call")
    url: str = Field(..., description="URL to the announcement")
    description: Optional[str] = Field(None, description="Description or summary")
    published_date: Optional[datetime] = Field(None, description="Publication date")
    discovered_at: datetime = Field(default_factory=datetime.utcnow, description="When discovered")
    notified_at: Optional[datetime] = Field(None, description="When notification was sent")
    relevance_score: Optional[float] = Field(None, description="Relevance score (0.0-1.0)")
    
    # Extended fields for structured extraction
    deadline: Optional[str] = Field(None, description="Submission deadline")
    funding_amount: Optional[str] = Field(None, description="Total funding available")
    status: Optional[str] = Field(None, description="Status: aberta, encerrada, etc.")
    eligibility: Optional[str] = Field(None, description="Who can apply")
    focus_areas: Optional[str] = Field(None, description="Thematic areas covered")
    source_url: Optional[str] = Field(None, description="URL where this call was discovered")

    class Config:
        """Pydantic configuration."""
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }
    
    def generate_id(self) -> str:
        """Generate unique ID from agency and URL."""
        content = f"{self.agency}:{self.url}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def __init__(self, **data):
        super().__init__(**data)
        if self.id is None:
            self.id = self.generate_id()


async def create_tables(db: Database):
    """Create database tables if they don't exist.
    
    Args:
        db: Database instance
    """
    await db.execute("""
        CREATE TABLE IF NOT EXISTS public_calls (
            id TEXT PRIMARY KEY,
            agency TEXT NOT NULL,
            title TEXT NOT NULL,
            url TEXT NOT NULL,
            description TEXT,
            published_date TEXT,
            discovered_at TEXT NOT NULL,
            notified_at TEXT,
            relevance_score REAL,
            deadline TEXT,
            funding_amount TEXT,
            status TEXT,
            eligibility TEXT,
            focus_areas TEXT,
            source_url TEXT,
            UNIQUE(agency, url)
        )
    """)
    
    # Migration: Add new columns if they don't exist (for existing databases)
    new_columns = [
        ("deadline", "TEXT"),
        ("funding_amount", "TEXT"),
        ("status", "TEXT"),
        ("eligibility", "TEXT"),
        ("focus_areas", "TEXT"),
        ("source_url", "TEXT"),
    ]
    
    for col_name, col_type in new_columns:
        try:
            await db.execute(f"ALTER TABLE public_calls ADD COLUMN {col_name} {col_type}")
        except Exception:
            # Column already exists, ignore
            pass
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_agency ON public_calls(agency)
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_notified ON public_calls(notified_at)
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_discovered ON public_calls(discovered_at)
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_status ON public_calls(status)
    """)
    
    # ==========================================================================
    # NEWS ITEMS TABLE - Track sent news to avoid duplicates in reports
    # ==========================================================================
    await db.execute("""
        CREATE TABLE IF NOT EXISTS sent_news (
            id TEXT PRIMARY KEY,
            url TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            snippet TEXT,
            source TEXT,
            sent_at TEXT NOT NULL,
            report_date TEXT NOT NULL
        )
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_sent_news_url ON sent_news(url)
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_sent_news_date ON sent_news(report_date)
    """)
    
    # ==========================================================================
    # SENT CALLS TABLE - Track sent public calls to avoid duplicates
    # ==========================================================================
    await db.execute("""
        CREATE TABLE IF NOT EXISTS sent_calls (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            title_hash TEXT NOT NULL,
            agency TEXT NOT NULL,
            url TEXT NOT NULL,
            deadline TEXT,
            sent_at TEXT NOT NULL,
            report_date TEXT NOT NULL
        )
    """)
    
    await db.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_sent_calls_composite 
        ON sent_calls(title_hash, agency)
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_sent_calls_url ON sent_calls(url)
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_sent_calls_date ON sent_calls(report_date)
    """)
    
    # ==========================================================================
    # REPORTS TABLE - Save all generated reports
    # ==========================================================================
    await db.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_date TEXT NOT NULL,
            report_type TEXT NOT NULL,
            news_count INTEGER DEFAULT 0,
            calls_count INTEGER DEFAULT 0,
            report_markdown TEXT,
            email_sent INTEGER DEFAULT 0,
            telegram_sent INTEGER DEFAULT 0,
            whatsapp_sent INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_reports_date ON reports(report_date)
    """)
    
    # ==========================================================================
    # API USAGE TABLE - Track daily API credit consumption
    # ==========================================================================
    await db.execute("""
        CREATE TABLE IF NOT EXISTS api_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service TEXT NOT NULL,
            usage_date TEXT NOT NULL,
            credits_used REAL DEFAULT 1.0,
            operation TEXT,
            created_at TEXT NOT NULL
        )
    """)
    
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_api_usage_service_date ON api_usage(service, usage_date)
    """)
    
    await db.commit()
