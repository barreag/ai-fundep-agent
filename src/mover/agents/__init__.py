"""LangGraph-based MOVER monitoring agent.

This module provides the orchestrated pipeline for monitoring
Brazilian MOVER public funding calls.

Pipeline:
    Agent → Report → Notify

Nodes:
    - Agent: FireCrawl Agent to discover and extract MOVER calls
    - Report: LLM-generated report from extracted data
    - Notify: Email and WhatsApp distribution

Usage:
    from src.agents import run_mover_pipeline, run_pipeline_sync
    
    # Async
    state = await run_mover_pipeline(days_back=3, top_k=5)
    
    # Sync
    state = run_pipeline_sync(days_back=3, top_k=5)
"""

from .state import MoverState, create_initial_state
from .graph import (
    create_mover_graph,
    run_mover_pipeline,
    run_pipeline_sync,
)
from .nodes import (
    agent_node,
    report_node,
    notify_node,
    should_continue_to_report,
    should_continue_to_notify,
)

__all__ = [
    # State
    "MoverState",
    "create_initial_state",
    # Graph
    "create_mover_graph",
    "run_mover_pipeline",
    "run_pipeline_sync",
    # Nodes
    "agent_node",
    "report_node",
    "notify_node",
    "should_continue_to_report",
    "should_continue_to_notify",
]
