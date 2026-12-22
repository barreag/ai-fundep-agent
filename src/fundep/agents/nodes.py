"""LangGraph node functions for pipeline processing."""

import structlog
from datetime import datetime
from typing import Any

from src.config.settings import get_settings
from src.config.prompts import (
    REWRITE_SYSTEM_PROMPT,
    REWRITE_USER_PROMPT,
)
from src.agents.state import IngestionState, ScoringState
from src.storage.database import Database
from src.storage.repository import FundepProjectRepository
from src.storage.vector_store import VectorStore
from src.storage.data_manager import get_data_manager
from src.embeddings.encoder import get_encoder
from src.embeddings.similarity import SimilarityEngine
from src.tools.search import FundepSearcher
from src.tools.fundep_scraper import FundepScraper
from src.shared.llm import get_chat_llm


logger = structlog.get_logger(__name__)


# =============================================================================
# Ingestion Pipeline Nodes
# =============================================================================

async def search_historical_node(state: IngestionState) -> dict[str, Any]:
    """Node: Search for historical Fundep data.
    
    Uses Tavily and DuckDuckGo to find Fundep-related URLs.
    """
    logger.info("Node: search_historical")
    
    try:
        db = Database()
        await db.initialize()
        
        searcher = FundepSearcher(db=db)
        results = await searcher.run_historical_search()
        
        # Convert to dicts for state
        search_results = [
            {
                "title": r.title,
                "url": r.url,
                "snippet": r.snippet,
                "source": r.source,
            }
            for r in results
        ]
        
        search_urls = [r.url for r in results]
        
        logger.info("Search complete", results=len(results))
        
        return {
            "phase": "scrape",
            "search_results": search_results,
            "search_urls": search_urls,
        }
        
    except Exception as e:
        logger.error("Search failed", error=str(e))
        return {
            "phase": "scrape",
            "errors": [f"Search failed: {str(e)}"],
        }


async def scrape_pages_node(state: IngestionState) -> dict[str, Any]:
    """Node: Scrape discovered URLs and extract projects.
    
    Uses Firecrawl with fallback to scrape pages and extract project data.
    Falls back to requests+BeautifulSoup when Firecrawl credits exhausted.
    """
    logger.info("Node: scrape_pages")
    
    urls = state.get("search_urls", [])
    
    if not urls:
        logger.warning("No URLs to scrape")
        return {
            "phase": "embed",
            "scraped_count": 0,
        }
    
    try:
        db = Database()
        await db.initialize()
        
        scraper = FundepScraper(db=db)
        project_repo = FundepProjectRepository(db)
        data_manager = get_data_manager()
        
        # Use the new batch scraping with fallback support
        logger.info("Starting batch scrape with fallback support", 
                   total_urls=len(urls))
        
        scrape_stats = await scraper.scrape_discovered_urls(urls)
        
        # Get all projects from database (includes newly scraped)
        all_projects = await project_repo.get_all()
        
        # Convert projects to dicts
        extracted = [p.model_dump() for p in all_projects]
        
        logger.info("Scraping complete", 
                   **scrape_stats,
                   total_projects_in_db=len(extracted))
        
        return {
            "phase": "embed",
            "scraped_count": scrape_stats["scraped"],
            "scrape_stats": scrape_stats,
            "extracted_projects": extracted,
        }
        
    except Exception as e:
        logger.error("Scraping failed", error=str(e))
        return {
            "phase": "embed",
            "errors": [f"Scraping failed: {str(e)}"],
        }


async def embed_and_store_node(state: IngestionState) -> dict[str, Any]:
    """Node: Generate embeddings and store in FAISS.
    
    Creates embeddings for all extracted projects and indexes them.
    """
    logger.info("Node: embed_and_store")
    
    projects_data = state.get("extracted_projects", [])
    
    if not projects_data:
        logger.warning("No projects to embed")
        return {
            "phase": "complete",
            "embedded_count": 0,
            "completed_at": datetime.utcnow().isoformat(),
        }
    
    try:
        from src.storage.models import FundepProject
        
        # Convert dicts back to models
        projects = [FundepProject.model_validate(p) for p in projects_data]
        
        # Initialize similarity engine
        engine = SimilarityEngine()
        await engine.initialize()
        
        # Index all projects
        embedding_ids = await engine.index_projects(projects)
        
        logger.info("Embedding complete", embedded=len(embedding_ids))
        
        return {
            "phase": "complete",
            "embedded_count": len(embedding_ids),
            "completed_at": datetime.utcnow().isoformat(),
        }
        
    except Exception as e:
        logger.error("Embedding failed", error=str(e))
        return {
            "phase": "complete",
            "errors": [f"Embedding failed: {str(e)}"],
            "completed_at": datetime.utcnow().isoformat(),
        }


# =============================================================================
# Scoring Pipeline Nodes
# =============================================================================

async def ingest_project_node(state: ScoringState) -> dict[str, Any]:
    """Node: Ingest and validate user project text."""
    logger.info("Node: ingest_project")
    
    user_text = state.get("user_project_text", "")
    
    if not user_text or not user_text.strip():
        return {
            "phase": "error",
            "errors": ["No project text provided"],
        }
    
    return {
        "phase": "embed",
        "started_at": datetime.utcnow().isoformat(),
    }


async def embed_query_node(state: ScoringState) -> dict[str, Any]:
    """Node: Generate embedding for user project query."""
    logger.info("Node: embed_query")
    
    user_text = state.get("user_project_text", "")
    
    try:
        encoder = get_encoder()
        embedding = await encoder.embed_query(user_text)
        
        logger.info("Query embedded", dimensions=len(embedding))
        
        return {
            "phase": "search",
            "query_embedding": embedding,
        }
        
    except Exception as e:
        logger.error("Query embedding failed", error=str(e))
        return {
            "phase": "error",
            "errors": [f"Embedding failed: {str(e)}"],
        }


async def faiss_search_node(state: ScoringState) -> dict[str, Any]:
    """Node: Search FAISS for similar projects."""
    logger.info("Node: faiss_search")
    
    query_embedding = state.get("query_embedding")
    top_k = state.get("top_k", 5)
    
    if not query_embedding:
        return {
            "phase": "error",
            "errors": ["No query embedding available"],
        }
    
    try:
        vector_store = VectorStore()
        await vector_store.initialize()
        
        project_ids, scores = await vector_store.search(query_embedding, top_k=top_k)
        
        logger.info("FAISS search complete",
                   results=len(project_ids),
                   top_score=scores[0] if scores else 0)
        
        return {
            "phase": "retrieve",
            "similar_project_ids": project_ids,
            "similarity_scores": scores,
        }
        
    except Exception as e:
        logger.error("FAISS search failed", error=str(e))
        return {
            "phase": "error",
            "errors": [f"Search failed: {str(e)}"],
        }


async def retrieve_context_node(state: ScoringState) -> dict[str, Any]:
    """Node: Retrieve full project data for similar projects."""
    logger.info("Node: retrieve_context")
    
    project_ids = state.get("similar_project_ids", [])
    
    if not project_ids:
        logger.warning("No similar projects to retrieve")
        return {
            "phase": "rewrite",
            "similar_projects": [],
        }
    
    try:
        db = Database()
        await db.initialize()
        
        repo = FundepProjectRepository(db)
        projects = []
        
        for project_id in project_ids:
            project = await repo.get_by_id(project_id)
            if project:
                projects.append(project.model_dump())
        
        logger.info("Context retrieved", projects=len(projects))
        
        return {
            "phase": "rewrite",
            "similar_projects": projects,
        }
        
    except Exception as e:
        logger.error("Context retrieval failed", error=str(e))
        return {
            "phase": "rewrite",
            "errors": [f"Retrieval failed: {str(e)}"],
            "similar_projects": [],
        }


async def rewrite_proposal_node(state: ScoringState) -> dict[str, Any]:
    """Node: Rewrite user proposal using Gemini with similar project context."""
    logger.info("Node: rewrite_proposal")
    
    user_text = state.get("user_project_text", "")
    similar_projects = state.get("similar_projects", [])
    similarity_scores = state.get("similarity_scores", [])
    
    if not user_text:
        return {
            "phase": "complete",
            "errors": ["No user project text"],
            "completed_at": datetime.utcnow().isoformat(),
        }
    
    try:
        settings = get_settings()
        
        # Initialize LLM (auto-selects Groq or Gemini)
        llm = get_chat_llm(
            provider=settings.llm_provider,
            temperature=settings.gemini_temperature or 0.3,
        )
        
        # Format similar projects for context
        similar_context = ""
        for i, (proj, score) in enumerate(zip(similar_projects, similarity_scores), 1):
            similar_context += f"\n### Projeto {i} (Similaridade: {score:.2%})\n"
            similar_context += f"**Título:** {proj.get('title', 'N/A')}\n"
            similar_context += f"**Objetivos:** {proj.get('objectives', 'N/A')}\n"
            similar_context += f"**Área:** {proj.get('thematic_area', 'N/A')}\n"
            similar_context += f"**Resultados:** {proj.get('outcomes', 'N/A')}\n"
            similar_context += f"**Status:** {proj.get('status', 'N/A')}\n"
        
        # Format scores
        scores_text = "\n".join([
            f"- Projeto {i+1}: {score:.2%}"
            for i, score in enumerate(similarity_scores)
        ])
        
        # Build prompt
        user_prompt = REWRITE_USER_PROMPT.format(
            user_project=user_text,
            similar_projects=similar_context if similar_context else "Nenhum projeto similar encontrado.",
            similarity_scores=scores_text if scores_text else "N/A",
        )
        
        # Call LLM
        messages = [
            ("system", REWRITE_SYSTEM_PROMPT),
            ("human", user_prompt),
        ]
        
        response = await llm.ainvoke(messages)
        rewritten = response.content
        
        logger.info("Proposal rewritten", 
                   original_length=len(user_text),
                   rewritten_length=len(rewritten))
        
        return {
            "phase": "complete",
            "rewritten_proposal": rewritten,
            "completed_at": datetime.utcnow().isoformat(),
        }
        
    except Exception as e:
        logger.error("Rewriting failed", error=str(e))
        return {
            "phase": "complete",
            "errors": [f"Rewriting failed: {str(e)}"],
            "rewritten_proposal": user_text,  # Return original on failure
            "completed_at": datetime.utcnow().isoformat(),
        }
