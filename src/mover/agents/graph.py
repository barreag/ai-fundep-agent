"""LangGraph workflow definition for the MOVER agent.

This module creates the LangGraph StateGraph that orchestrates the
monitoring pipeline.

SMART PIPELINE (default):
    News Search → [conditional] → Deep Scrape → Report → Notify
    
LEGACY PIPELINE (bootstrap mode):
    Agent (full Firecrawl) → Report → Notify
"""

import asyncio
from typing import Optional

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from .state import MoverState, create_initial_state
from .nodes import (
    # New smart pipeline nodes
    news_search_node,
    deep_scrape_node,
    # Legacy node
    agent_node,
    # Shared nodes
    report_node,
    notify_node,
    # Conditional routing
    should_continue_to_report,
    should_deep_scrape,
)


def create_smart_pipeline_graph(checkpointer: Optional[MemorySaver] = None) -> StateGraph:
    """Create the SMART MOVER monitoring pipeline graph.
    
    This pipeline saves API credits by:
    1. Using free/cheap sources for daily news search
    2. Only triggering expensive Firecrawl Agent when public call is detected
    
    Pipeline:
        News Search → [if public call news] → Deep Scrape → Report → Notify
                    → [else] → Report → Notify
    
    Args:
        checkpointer: Optional memory saver for checkpointing
        
    Returns:
        Compiled StateGraph
    """
    builder = StateGraph(MoverState)
    
    # Add nodes
    builder.add_node("news_search", news_search_node)
    builder.add_node("deep_scrape", deep_scrape_node)
    builder.add_node("report", report_node)
    builder.add_node("notify", notify_node)
    
    # Start → News Search
    builder.add_edge(START, "news_search")
    
    # News Search → Deep Scrape (conditional)
    builder.add_conditional_edges(
        "news_search",
        should_deep_scrape,
        {
            "deep_scrape": "deep_scrape",
            "report": "report",
        }
    )
    
    # Deep Scrape → Report
    builder.add_edge("deep_scrape", "report")
    
    # Report → Notify
    builder.add_edge("report", "notify")
    
    # Notify → End
    builder.add_edge("notify", END)
    
    if checkpointer:
        return builder.compile(checkpointer=checkpointer)
    else:
        return builder.compile()


def create_mover_graph(checkpointer: Optional[MemorySaver] = None) -> StateGraph:
    """Create the LEGACY MOVER monitoring pipeline graph.
    
    Use this for bootstrap mode (full Firecrawl scraping).
    
    Pipeline:
        Agent → Report → Notify
        
    Args:
        checkpointer: Optional memory saver for checkpointing
        
    Returns:
        Compiled StateGraph
    """
    builder = StateGraph(MoverState)
    
    # Add nodes
    builder.add_node("agent", agent_node)
    builder.add_node("report", report_node)
    builder.add_node("notify", notify_node)
    
    # Start → Agent
    builder.add_edge(START, "agent")
    
    # Agent → Report (conditional)
    builder.add_conditional_edges(
        "agent",
        should_continue_to_report,
        {
            "report": "report",
            "notify": "notify",
        }
    )
    
    # Report → Notify
    builder.add_edge("report", "notify")
    
    # Notify → End
    builder.add_edge("notify", END)
    
    if checkpointer:
        return builder.compile(checkpointer=checkpointer)
    else:
        return builder.compile()
    
    # Compile with optional checkpointer
    if checkpointer:
        return builder.compile(checkpointer=checkpointer)
    else:
        return builder.compile()


async def run_mover_pipeline(
    days_back: int = 3,
    notify: bool = True,
    force_notify: bool = False,
    use_checkpointer: bool = False,
    thread_id: str = "mover-main",
    bootstrap_mode: bool = False,
    use_smart_pipeline: bool = True,
    firecrawl_only: bool = False,
) -> MoverState:
    """Run the complete MOVER monitoring pipeline.
    
    Args:
        days_back: Number of days to search back (for incremental runs)
        notify: Whether to send notifications
        force_notify: Send notifications even for existing calls
        use_checkpointer: Whether to use memory checkpointing
        thread_id: Thread ID for checkpointing
        bootstrap_mode: If True, run initial full scrape (90d news, 180d calls)
        use_smart_pipeline: If True (default), use multi-source search with conditional deep scrape
                           If False, use legacy full Firecrawl pipeline
        firecrawl_only: If True, use ONLY Firecrawl Agent (1 run, optimized for 5/day quota)
        
    Returns:
        Final pipeline state
    """
    from .state import BOOTSTRAP_NEWS_DAYS, BOOTSTRAP_CALLS_DAYS
    
    print("\n" + "=" * 70)
    print("🚀 MOVER MONITORING PIPELINE - FUNDEP")
    print("=" * 70)
    
    # Firecrawl-only mode uses a single optimized agent run
    if firecrawl_only:
        use_smart_pipeline = False  # Use legacy graph but with single agent
        print(f"🔥 Mode: FIRECRAWL AGENT ONLY")
        print(f"📅 Days back: {days_back}")
        print(f"💡 Using 1 of 5 daily agent runs")
    # Bootstrap mode always uses legacy pipeline
    elif bootstrap_mode:
        use_smart_pipeline = False
        print(f"🚀 Mode: BOOTSTRAP (Initial Full Scrape)")
        print(f"📰 News search period: {BOOTSTRAP_NEWS_DAYS} days")
        print(f"📋 Public calls search period: {BOOTSTRAP_CALLS_DAYS} days")
    elif use_smart_pipeline:
        print(f"🧠 Mode: SMART PIPELINE (Multi-source → Conditional Deep Scrape)")
        print(f"📅 Days back: {days_back}")
        print(f"💰 Cost-saving: Only deep scrape when public call news detected")
    else:
        print(f"🔄 Mode: LEGACY (Full Firecrawl Agent)")
        print(f"📅 Days back: {days_back}")
    
    print(f"📬 Notify: {notify}")
    print(f"🔄 Force: {force_notify}")
    print("=" * 70)
    
    # Create checkpointer if requested
    checkpointer = MemorySaver() if use_checkpointer else None
    
    # Choose the appropriate graph
    if use_smart_pipeline and not bootstrap_mode and not firecrawl_only:
        graph = create_smart_pipeline_graph(checkpointer=checkpointer)
    else:
        graph = create_mover_graph(checkpointer=checkpointer)
    
    # Create initial state
    initial_state = create_initial_state(
        days_back=days_back,
        notify=notify,
        force_notify=force_notify,
        bootstrap_mode=bootstrap_mode,
        use_smart_pipeline=use_smart_pipeline,
        firecrawl_only=firecrawl_only,
    )
    
    # Run config for checkpointing
    config = {"configurable": {"thread_id": thread_id}} if use_checkpointer else {}
    
    # Run the pipeline
    final_state = await graph.ainvoke(initial_state, config)
    
    # Print summary
    _print_summary(final_state)
    
    return final_state


def _print_summary(state: MoverState) -> None:
    """Print pipeline execution summary.
    
    Args:
        state: Final pipeline state
    """
    print("\n" + "=" * 70)
    print("📊 PIPELINE SUMMARY")
    print("=" * 70)
    
    completed = state.get("completed_steps", [])
    print(f"✅ Completed steps: {', '.join(completed)}")
    
    # News items (smart pipeline)
    news_items = state.get("news_items", [])
    if news_items:
        print(f"📰 News items found: {len(news_items)}")
    
    public_call_news = state.get("public_call_news", [])
    if public_call_news:
        print(f"🚨 Public call news detected: {len(public_call_news)}")
    
    extracted_calls = state.get("extracted_calls", [])
    print(f"📥 Extracted public calls: {len(extracted_calls)}")
    
    pdf_files = state.get("pdf_files", [])
    if pdf_files:
        print(f"📎 PDFs downloaded: {len(pdf_files)}")
    
    report = state.get("report_markdown", "")
    print(f"📝 Report generated: {'Yes' if report else 'No'} ({len(report)} chars)")
    
    email_sent = state.get("email_sent", False)
    whatsapp_sent = state.get("whatsapp_sent", False)
    pdfs_sent = state.get("pdfs_sent", 0)
    print(f"📤 Notifications: Email={email_sent}, WhatsApp={whatsapp_sent}, PDFs={pdfs_sent}")
    
    # Print errors if any
    all_errors = []
    all_errors.extend(state.get("agent_errors", []))
    all_errors.extend(state.get("report_errors", []))
    all_errors.extend(state.get("notify_errors", []))
    
    if all_errors:
        print(f"\n⚠️  Errors ({len(all_errors)}):")
        for err in all_errors:
            print(f"   - {err}")
    
    print("=" * 70)
    
    # Print the report if generated
    if report:
        print("\n" + "=" * 70)
        print("📋 GENERATED REPORT")
        print("=" * 70)
        print(report)
        print("=" * 70)


# Convenience function for CLI
def run_pipeline_sync(
    days_back: int = 3,
    notify: bool = True,
    force_notify: bool = False,
    use_smart_pipeline: bool = True,
) -> MoverState:
    """Synchronous wrapper for run_mover_pipeline.
    
    Args:
        days_back: Number of days to search back
        notify: Whether to send notifications
        force_notify: Send notifications even for existing calls
        use_smart_pipeline: Use smart multi-source pipeline (default True)
        
    Returns:
        Final pipeline state
    """
    return asyncio.run(run_mover_pipeline(
        days_back=days_back,
        notify=notify,
        force_notify=force_notify,
        use_smart_pipeline=use_smart_pipeline,
    ))


if __name__ == "__main__":
    # Quick test with smart pipeline
    print("Testing SMART pipeline (multi-source news search)...")
    state = run_pipeline_sync(days_back=1, notify=False, use_smart_pipeline=True)
    print(f"\nFinal state keys: {list(state.keys())}")
