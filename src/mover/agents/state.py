"""LangGraph state definitions for the MOVER agent pipeline.

This module defines the state schema that flows through the LangGraph workflow.
Each node can read from and write to this state.

NEW SMART PIPELINE FLOW:
1. NEWS SEARCH: Multi-source search (DDG, Tavily, Serper, Firecrawl)
2. DEEP SCRAPE: Only if public call news detected (saves API credits)
3. REPORT: Generate news summary + public calls report
4. NOTIFY: Send email (with PDFs) and WhatsApp
"""

from datetime import datetime
from typing import TypedDict, Optional, Annotated
from dataclasses import dataclass, field
import operator

from ..storage.models import PublicCall


class MoverState(TypedDict, total=False):
    """State schema for the MOVER monitoring pipeline.
    
    Attributes:
        # Configuration
        days_back: Number of days to search back (for incremental runs)
        news_days_back: Days to search for news (90 for bootstrap, same as days_back otherwise)
        calls_days_back: Days to search for public calls (180 for bootstrap)
        bootstrap_mode: Whether this is an initial bootstrap run
        notify: Whether to send notifications
        force_notify: Send notifications even for existing calls
        use_smart_pipeline: Use new multi-source search pipeline (default True)
        
        # News Search phase (NEW)
        news_items: List of news items from multi-source search
        public_call_news: News items that mention public calls
        has_public_call_news: Flag for conditional deep scrape
        
        # Agent/Deep Scrape phase
        extracted_calls: List of extracted public calls from Fundep
        active_calls: Public calls with future or unparseable deadlines
        expired_calls: Public calls with past deadlines
        agent_errors: Errors encountered during agent execution
        
        # PDF Download phase (NEW)
        pdf_files: List of downloaded PDFs with metadata
        
        # Report phase
        calls_json: JSON string of calls for LLM processing
        news_report: News summary report (NEW)
        calls_report: Public calls report (NEW)
        expired_calls_report: Report section for expired calls (NEW)
        report_markdown: Combined report in Markdown format
        report_errors: Errors encountered during report generation
        
        # Notify phase
        notified: Whether notifications were sent
        email_sent: Whether email was sent
        whatsapp_sent: Whether WhatsApp was sent
        pdfs_sent: Number of PDFs attached to email
        notify_errors: Errors encountered during notification
        
        # Metadata
        completed_steps: List of completed pipeline steps
        start_time: Pipeline start timestamp
        end_time: Pipeline end timestamp
    """
    
    # Configuration
    days_back: int
    news_days_back: int
    calls_days_back: int
    bootstrap_mode: bool
    notify: bool
    force_notify: bool
    use_smart_pipeline: bool
    firecrawl_only: bool
    
    # News Search phase (NEW)
    news_items: list[dict]
    public_call_news: list[dict]
    has_public_call_news: bool
    
    # Agent/Deep Scrape phase
    extracted_calls: Annotated[list[PublicCall], operator.add]
    active_calls: list[PublicCall]
    expired_calls: list[PublicCall]
    agent_errors: Annotated[list[str], operator.add]
    
    # PDF Download phase (NEW)
    pdf_files: list[dict]
    
    # Report phase
    calls_json: str
    news_report: str
    calls_report: str
    expired_calls_report: str
    report_markdown: str
    report_errors: Annotated[list[str], operator.add]
    
    # Notify phase
    notified: bool
    email_sent: bool
    whatsapp_sent: bool
    pdfs_sent: int
    notify_errors: Annotated[list[str], operator.add]
    
    # Metadata
    completed_steps: Annotated[list[str], operator.add]
    start_time: str
    end_time: str


# Default periods for different run modes
BOOTSTRAP_NEWS_DAYS = 90      # 3 months of news for initial run
BOOTSTRAP_CALLS_DAYS = 180    # 6 months of public calls for initial run
INCREMENTAL_DAYS = 3          # Default for daily incremental runs


def create_initial_state(
    days_back: int = 3,
    notify: bool = True,
    force_notify: bool = False,
    bootstrap_mode: bool = False,
    use_smart_pipeline: bool = True,
    firecrawl_only: bool = False,
) -> MoverState:
    """Create initial state for the pipeline.
    
    Args:
        days_back: Number of days to search back (for incremental runs)
        notify: Whether to send notifications
        force_notify: Send notifications even for existing calls
        bootstrap_mode: If True, use extended periods (90 days news, 180 days calls)
        use_smart_pipeline: If True, use multi-source search then conditional deep scrape
        firecrawl_only: If True, use ONLY Firecrawl Agent (single optimized run)
        
    Returns:
        Initialized MoverState
    """
    # Set search periods based on mode
    if bootstrap_mode:
        news_days = BOOTSTRAP_NEWS_DAYS
        calls_days = BOOTSTRAP_CALLS_DAYS
    else:
        news_days = days_back
        calls_days = days_back
    
    return MoverState(
        # Configuration
        days_back=days_back,
        news_days_back=news_days,
        calls_days_back=calls_days,
        bootstrap_mode=bootstrap_mode,
        notify=notify,
        force_notify=force_notify,
        use_smart_pipeline=use_smart_pipeline,
        firecrawl_only=firecrawl_only,
        
        # News Search phase (NEW)
        news_items=[],
        public_call_news=[],
        has_public_call_news=False,
        
        # Agent/Deep Scrape phase
        extracted_calls=[],
        agent_errors=[],
        
        # PDF Download phase (NEW)
        pdf_files=[],
        
        # Report phase
        calls_json="",
        news_report="",
        calls_report="",
        report_markdown="",
        report_errors=[],
        
        # Notify phase
        notified=False,
        email_sent=False,
        whatsapp_sent=False,
        pdfs_sent=0,
        notify_errors=[],
        
        # Metadata
        completed_steps=[],
        start_time=datetime.now().isoformat(),
        end_time="",
    )
