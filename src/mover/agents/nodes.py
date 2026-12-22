"""LangGraph node functions for the MOVER agent pipeline.

Each node is a function that:
1. Reads from the state
2. Performs its task
3. Returns updates to the state

NEW FLOW (Smart Pipeline):
1. NEWS SEARCH: Search multiple sources (DDG, Tavily, Serper, Firecrawl)
2. NEWS ANALYSIS: Agent analyzes news and detects public call announcements
3. DEEP SCRAPE: If public call detected, scrape Fundep for details + PDF
4. REPORT: Generate summary report
5. NOTIFY: Send email (+ PDF if available) and WhatsApp
"""

import asyncio
import json
from datetime import datetime
from typing import Any
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from .state import MoverState
from ..config import get_settings
from ..config.prompts import REPORT_SYSTEM_PROMPT, REPORT_USER_PROMPT
from ..tools.firecrawl_agent import run_firecrawl_agents, scrape_specific_urls
from ..tools.news_search import search_mover_news, NewsItem, filter_by_sent_titles
from ..tools.pdf_downloader import download_public_call_pdfs, PDFDownloader
from ..tools.date_utils import parse_deadline, is_expired, format_deadline_status
from ..storage import PublicCallRepository, get_database
from ..storage.models import PublicCall, create_tables
from ..notifications import Notifier
from src.shared.llm import get_chat_llm

import re

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def _create_whatsapp_condensed_report(news_items: list[dict], full_report: str = "") -> str:
    """Create a condensed, readable version of the report for WhatsApp (~1500 chars max).
    
    Dynamically builds the summary from actual news items.
    Skips items with expired deadlines.
    
    Args:
        news_items: List of news items found
        full_report: Unused, kept for backward compatibility
        
    Returns:
        Condensed report string
    """
    lines = [
        "🚗 *MOVER Monitor*",
        f"_{datetime.now().strftime('%d/%m/%Y')}_",
        "",
    ]
    
    # Count public call mentions
    call_keywords = ["chamada", "edital", "prazo", "deadline", "seleção", "nucleação"]
    call_count = sum(1 for n in news_items if any(
        k in n.get("title", "").lower() for k in call_keywords
    ))
    
    if call_count > 0:
        lines.append(f"🚨 *{call_count} oportunidade(s) MOVER/Fundep*")
        lines.append("")
    
    # Dynamically list top news items (up to 5)
    shown = 0
    for item in news_items[:8]:
        if shown >= 5:
            break
        
        title = item.get("title", "").strip()
        if not title:
            continue
        
        # Skip items with expired deadlines
        item_deadline = item.get("deadline", "")
        if item_deadline and is_expired(item_deadline):
            continue
        
        shown += 1
        source = item.get("source", "").strip()
        snippet = item.get("snippet", "").strip()
        
        lines.append(f"*{shown}. {title[:80]}*")
        if source:
            lines.append(f"   Fonte: {source}")
        if item_deadline:
            lines.append(f"   ⏰ Prazo: {item_deadline}")
        elif snippet:
            # Show first ~80 chars of snippet if no deadline
            lines.append(f"   {snippet[:80]}...")
        lines.append("")
    
    if shown == 0:
        lines.append("Nenhuma novidade relevante hoje.")
        lines.append("")
    
    # Action recommendation
    lines.append("📧 *Próximo passo:*")
    lines.append("Veja o email com links dos editais completos.")
    
    lines.extend([
        "",
        "_Fonte: fundep.ufmg.br_"
    ])
    
    result = "\n".join(lines)
    
    # Safety truncate if still too long
    if len(result) > 1550:
        result = result[:1540] + "\n..."
    
    return result


# =============================================================================
# NODE 1: NEWS SEARCH (Multi-source)
# =============================================================================

async def news_search_node(state: MoverState) -> dict[str, Any]:
    """Search for MOVER news across multiple sources.
    
    Sources: DuckDuckGo (free), Tavily, Serper, Firecrawl search
    
    Filters out previously sent news to avoid duplicates in reports.
    
    Args:
        state: Current pipeline state
        
    Returns:
        State updates with news_items and public_call_news
    """
    from ..storage import get_database, SentNewsRepository, create_tables
    
    print("\n" + "=" * 60)
    print("🔍 NEWS SEARCH NODE: Searching multiple sources...")
    print("=" * 60)
    
    errors = []
    days_back = state.get("days_back", 7)  # Default to 7 days if not specified
    
    try:
        # Search all sources with date filtering
        all_news, public_call_news = await search_mover_news(days_back=days_back)
        
        print(f"\n📰 Found {len(all_news)} total news items (last {days_back} days)")
        
        # Convert to serializable format
        news_data = [item.to_dict() for item in all_news]
        public_call_data = [item.to_dict() for item in public_call_news]
        
        # Filter out previously sent news (last 30 days) — URL-based
        db = get_database()
        await create_tables(db)
        sent_repo = SentNewsRepository(db)
        
        news_data = await sent_repo.filter_new_news(news_data, days_back=30)
        public_call_data = await sent_repo.filter_new_news(public_call_data, days_back=30)
        
        # Title-similarity dedup against previously sent titles
        sent_titles = await sent_repo.get_sent_titles(days_back=30)
        if sent_titles:
            news_data = filter_by_sent_titles(news_data, sent_titles)
            public_call_data = filter_by_sent_titles(public_call_data, sent_titles)
        
        print(f"📰 After dedup: {len(news_data)} NEW news items")
        print(f"🚨 Detected {len(public_call_data)} NEW news about PUBLIC CALLS")
        
        return {
            "news_items": news_data,
            "public_call_news": public_call_data,
            "has_public_call_news": len(public_call_data) > 0,
            "completed_steps": ["news_search"],
        }
        
    except Exception as e:
        error_msg = f"News search error: {str(e)}"
        print(f"❌ {error_msg}")
        errors.append(error_msg)
        
        return {
            "news_items": [],
            "public_call_news": [],
            "has_public_call_news": False,
            "agent_errors": errors,
            "completed_steps": ["news_search"],
        }


# =============================================================================
# NODE 2: DEEP SCRAPE (Firecrawl - only when public call detected)
# =============================================================================

async def deep_scrape_node(state: MoverState) -> dict[str, Any]:
    """Deep scrape SPECIFIC URLs for public call details.
    
    Only triggered when news search detects a potential new public call.
    Uses Firecrawl Agent to scrape ONLY the specific URLs found in search.
    
    This is quota-efficient: uses 1 agent run for all discovered URLs
    instead of scraping the entire Fundep website.
    
    Args:
        state: Current pipeline state
        
    Returns:
        State updates with extracted_calls and pdf_files
    """
    print("\n" + "=" * 60)
    print("🔥 DEEP SCRAPE NODE: Extracting from specific URLs...")
    print("=" * 60)
    
    errors = []
    public_call_news = state.get("public_call_news", [])
    
    if not public_call_news:
        print("ℹ️  No public call news to process")
        return {
            "extracted_calls": [],
            "pdf_files": [],
            "completed_steps": ["deep_scrape"],
        }
    
    # Extract unique URLs from the public call news found in search
    urls_to_scrape = []
    seen_urls = set()
    
    for news in public_call_news:
        url = news.get("url", "")
        if url and url not in seen_urls:
            # Only scrape Fundep URLs or gov.br URLs
            if "fundep" in url.lower() or "gov.br" in url.lower() or "mover" in url.lower():
                urls_to_scrape.append(url)
                seen_urls.add(url)
    
    print(f"📋 Found {len(urls_to_scrape)} unique URLs to scrape from search results")
    
    if not urls_to_scrape:
        print("ℹ️  No relevant URLs found to deep scrape")
        return {
            "extracted_calls": [],
            "pdf_files": [],
            "completed_steps": ["deep_scrape"],
        }
    
    try:
        # Use Firecrawl Agent for SPECIFIC URLs only (1 agent run)
        print(f"🔥 Running Firecrawl Agent for {len(urls_to_scrape)} specific URLs...")
        print("   💡 This uses 1 of your 5 daily agent runs")
        
        public_calls = await scrape_specific_urls(urls_to_scrape)
        
        print(f"✅ Extracted {len(public_calls)} public calls from specific URLs")
        
        # Filter expired calls and update status
        active_calls = []
        expired_calls = []
        for call in public_calls:
            if call.deadline and is_expired(call.deadline):
                call.status = "encerrada"
                expired_calls.append(call)
                print(f"   ⚠️  Expired: {call.title[:50]}... (deadline: {call.deadline})")
            else:
                active_calls.append(call)
        
        print(f"   🟢 Active calls: {len(active_calls)}")
        print(f"   ❌ Expired calls: {len(expired_calls)}")
        
        # Combine for saving (keep expired for tracking)
        all_calls_to_save = active_calls + expired_calls
        
        # Initialize database connection
        db = get_database()
        await create_tables(db)
        
        # Save to database
        if all_calls_to_save:
            repo = PublicCallRepository(db)
            
            created, skipped = await repo.bulk_create(all_calls_to_save)
            print(f"💾 Saved {created} new calls to database (skipped {skipped} duplicates)")
        
        # Apply deduplication filter (only active calls)
        from ..storage.repository import SentCallsRepository
        sent_calls_repo = SentCallsRepository(db)
        active_calls = await sent_calls_repo.filter_new_calls(active_calls, days_back=30)
        expired_calls = await sent_calls_repo.filter_new_calls(expired_calls, days_back=30)
        
        # Re-combine after dedup
        public_calls = active_calls + expired_calls
        
        # Download PDFs for open calls
        pdf_files = []
        downloader = PDFDownloader()
        
        for call in public_calls:
            if call.status and "aberta" in call.status.lower():
                print(f"\n📥 Downloading PDF for: {call.title[:50]}...")
                try:
                    pdf_result = await downloader.process_public_call(call.url)
                    if pdf_result.pdf_path:
                        pdf_files.append({
                            "title": call.title,
                            "url": call.url,
                            "pdf_path": str(pdf_result.pdf_path),
                            "deadline": call.deadline,
                            "funding": call.funding_amount,
                        })
                except Exception as e:
                    print(f"   ⚠️ PDF download failed: {e}")
        
        return {
            "extracted_calls": public_calls,
            "pdf_files": pdf_files,
            "completed_steps": ["deep_scrape"],
        }
        
    except Exception as e:
        error_msg = f"Deep scrape error: {str(e)}"
        print(f"❌ {error_msg}")
        errors.append(error_msg)
        
        return {
            "extracted_calls": [],
            "pdf_files": [],
            "agent_errors": errors,
            "completed_steps": ["deep_scrape"],
        }


# =============================================================================
# LEGACY NODE: AGENT (kept for bootstrap mode and firecrawl-only mode)
# =============================================================================

async def agent_node(state: MoverState) -> dict[str, Any]:
    """Agent node: Use Firecrawl Agent to discover news and public calls from Fundep.
    
    Uses Firecrawl's Agent mode to autonomously search, navigate,
    and extract structured data from Fundep website related to MOVER.
    
    Modes:
    - BOOTSTRAP: Full historical scrape (3 agent runs: news, public_calls, mover_search)
    - FIRECRAWL-ONLY: Single optimized agent run (fundep_mover_search only)
    - INCREMENTAL (legacy): All 3 agents
    
    Args:
        state: Current pipeline state
        
    Returns:
        State updates with extracted_calls (news and public calls)
    """
    bootstrap_mode = state.get("bootstrap_mode", False)
    firecrawl_only = state.get("firecrawl_only", False)
    news_days = state.get("news_days_back", 3)
    calls_days = state.get("calls_days_back", 3)
    
    if firecrawl_only:
        mode_str = "FIRECRAWL-ONLY (single agent)"
    elif bootstrap_mode:
        mode_str = "BOOTSTRAP"
    else:
        mode_str = "INCREMENTAL"
    
    print("\n" + "="*60)
    print(f"🤖 AGENT NODE: Running Firecrawl Agent for Fundep...")
    print(f"   Source: https://www.fundep.ufmg.br/")
    print(f"   Mode: {mode_str}")
    if firecrawl_only:
        print(f"   💡 Using 1 agent run (fundep_mover_search) - optimized for 5/day quota")
        print(f"   Looking back: {state.get('days_back', 3)} days")
    elif bootstrap_mode:
        print(f"   News period: {news_days} days | Public calls period: {calls_days} days")
    else:
        print(f"   Looking back: {state.get('days_back', 3)} days")
    print("="*60)
    
    errors = []
    
    try:
        settings = get_settings()
        
        # Choose sources based on mode
        if firecrawl_only:
            # Single optimized agent: fundep_mover_search covers both news and public calls
            sources = ["fundep_mover_search"]
        else:
            # Full scrape: all 3 Fundep sources
            sources = None  # Search all Fundep sources (news, public_calls, mover_search)
        
        # Run Firecrawl Agent for Fundep sources with appropriate periods
        public_calls = await run_firecrawl_agents(
            sources=sources,
            news_days=news_days,
            calls_days=calls_days,
            bootstrap=bootstrap_mode,
        )
        
        print(f"\n✅ Agent found {len(public_calls)} items from Fundep")
        
        # Filter expired calls
        active_calls = []
        expired_calls = []
        for call in public_calls:
            if call.deadline and is_expired(call.deadline):
                call.status = "encerrada"
                expired_calls.append(call)
            else:
                active_calls.append(call)
        
        all_calls_to_save = active_calls + expired_calls
        
        # Initialize database connection
        db = get_database()
        await create_tables(db)
        
        # Save to database
        if all_calls_to_save:
            repo = PublicCallRepository(db)
            
            created, skipped = await repo.bulk_create(all_calls_to_save)
            print(f"💾 Saved {created} new items to database (skipped {skipped} duplicates)")
        
        # Apply deduplication filter
        from ..storage.repository import SentCallsRepository
        sent_calls_repo = SentCallsRepository(db)
        active_calls = await sent_calls_repo.filter_new_calls(active_calls, days_back=30)
        expired_calls = await sent_calls_repo.filter_new_calls(expired_calls, days_back=30)
        
        public_calls = active_calls + expired_calls
        
        return {
            "extracted_calls": public_calls,
            "completed_steps": ["agent"],
        }
        
    except Exception as e:
        error_msg = f"Agent error: {str(e)}"
        print(f"❌ {error_msg}")
        errors.append(error_msg)
        
        return {
            "extracted_calls": [],
            "agent_errors": errors,
            "completed_steps": ["agent"],
        }


# =============================================================================
# NEWS REPORT SYSTEM PROMPT
# =============================================================================

NEWS_REPORT_SYSTEM_PROMPT = """Você é um assistente especializado em monitoramento do programa MOVER (Mobilidade Verde e Inovação).
Sua tarefa é analisar notícias coletadas e gerar um resumo executivo em português.

O resumo deve:
1. Destacar as notícias mais relevantes sobre MOVER, Fundep, BNDES e mobilidade elétrica
2. Identificar oportunidades de financiamento mencionadas
3. Alertar sobre prazos ou eventos importantes
4. Ser conciso mas informativo
5. Indicar a fonte de cada notícia usando APENAS a URL ou nome do documento

PRAZOS E DATAS:
- Para cada chamada pública ou edital, SEMPRE inclua o **prazo de submissão** se estiver disponível no campo "deadline" do JSON
- Formato: "📅 **Prazo**: DD/MM/YYYY"
- Inclua também a **data de publicação** de cada notícia quando disponível no campo "published_date"
- Se o campo "deadline" indica uma data ANTERIOR à data de hoje, a chamada está EXPIRADA
- NÃO apresente chamadas expiradas como oportunidades ativas
- Se uma chamada expirou, pode mencioná-la brevemente como "encerrada" caso seja relevante para contexto

IMPORTANTE SOBRE FONTES:
- NÃO mencione ferramentas de busca como "tavily", "serper", "ddg", "firecrawl" ou "duckduckgo"
- Use apenas a URL real do documento (ex: mover.fundep.ufmg.br/chamada-agentes-ia/)
- Ou o nome do documento (ex: Edital de Chamada de Agentes de IA)
- Formato correto: "Fonte: mover.fundep.ufmg.br/chamada-agentes-ia/"
- Formato INCORRETO: "Fonte: tavily (mover.fundep.ufmg.br/...)"

EVITE REPETIÇÕES:
- Você receberá contexto de relatórios anteriores (últimos 3 dias) se disponível
- Você TAMBÉM receberá uma lista de "TÓPICOS JÁ REPORTADOS" com títulos e URLs dos últimos 30 dias
- NÃO repita informações ou análises que já foram cobertas
- Se um tópico da lista aparece novamente nas notícias, mencione APENAS se houver uma atualização material:
  - Novo prazo de submissão
  - Novo valor de financiamento  
  - Mudança de status (aberta → encerrada, etc.)
  - Resultado publicado
- Caso contrário, OMITA completamente o item repetido
- Foque apenas em novos desenvolvimentos genuínos
- Se um tópico já foi discutido antes, mencione apenas atualizações relevantes
- Evite usar as mesmas frases ou estruturas narrativas de relatórios passados

Formato em Markdown com seções claras."""

NEWS_REPORT_USER_PROMPT = """Analise as seguintes notícias e gere um resumo executivo:

**Data de HOJE**: {date}
**Total de notícias**: {num_news}

⚠️ IMPORTANTE: Qualquer chamada/edital cujo campo "deadline" contenha uma data ANTERIOR a {date} está EXPIRADA e NÃO deve ser apresentada como oportunidade ativa.

**Notícias coletadas**:
```json
{news_json}
```

Gere um relatório estruturado identificando:
1. Destaques principais (inclua a data de publicação quando disponível)
2. Oportunidades de financiamento (inclua o prazo de submissão de cada uma)
3. Alerta de prazos ou eventos importantes
4. Recomendações de ação

LEMBRE-SE: Nas fontes, use APENAS URLs ou nomes de documentos. NÃO mencione ferramentas como "tavily", "serper", "ddg" ou "firecrawl"."""


async def report_node(state: MoverState) -> dict[str, Any]:
    """Report node: Generate report using LLM.
    
    Generates TWO types of reports:
    1. NEWS SUMMARY: Daily news digest from multiple sources
    2. PUBLIC CALLS REPORT: Detailed report on extracted public calls (if any)
    
    Args:
        state: Current pipeline state
        
    Returns:
        State updates with news_report, calls_report, and combined report_markdown
    """
    print("\n" + "=" * 60)
    print("📝 REPORT NODE: Generating reports with LLM...")
    print("=" * 60)
    
    errors = []
    news_items = state.get("news_items", [])
    extracted_calls = state.get("extracted_calls", [])
    pdf_files = state.get("pdf_files", [])
    
    # Partition calls into active and expired
    active_calls = []
    expired_calls = []
    for call in extracted_calls:
        deadline = call.deadline if hasattr(call, "deadline") else call.get("deadline")
        if deadline and is_expired(deadline):
            expired_calls.append(call)
        else:
            active_calls.append(call)
    
    print(f"\n📋 Calls breakdown: {len(active_calls)} active, {len(expired_calls)} expired")
    
    settings = get_settings()
    
    # Initialize LLM (auto-selects Groq or Gemini based on available keys)
    llm = get_chat_llm(
        provider=settings.llm_provider,
        temperature=0.3,
    )
    
    news_report = ""
    calls_report = ""
    expired_report = ""
    
    # ===================
    # 0. Fetch recent report history to avoid repetition
    # ===================
    from ..storage.repository import ReportsRepository
    db = get_database()
    await create_tables(db)
    reports_repo = ReportsRepository(db)
    recent_reports = await reports_repo.get_recent_reports(days_back=3)
    
    history_context = ""
    if recent_reports:
        print(f"\n📚 Found {len(recent_reports)} reports from last 3 days for context")
        history_lines = ["=== RELATÓRIOS ANTERIORES (últimos 3 dias) ===", ""]
        for rep in recent_reports:
            rep_date = rep.get("report_date", "")
            rep_markdown = rep.get("report_markdown", "")
            if rep_markdown:
                # Truncate to avoid token overflow (max ~1500 chars per report)
                truncated = rep_markdown[:1500] + "..." if len(rep_markdown) > 1500 else rep_markdown
                history_lines.extend([
                    f"--- Relatório de {rep_date} ---",
                    truncated,
                    "",
                ])
        history_context = "\n".join(history_lines)
        # Ensure total history context is under 4000 chars
        if len(history_context) > 4000:
            history_context = history_context[:4000] + "\n... (histórico truncado)"
    
    # ===================
    # 0b. Fetch sent topics list (last 30 days) for anti-repetition
    # ===================
    from ..storage import SentNewsRepository
    sent_repo = SentNewsRepository(db)
    sent_topics_context = await sent_repo.get_sent_topics_summary(days_back=30, limit=50)
    if sent_topics_context:
        print(f"📋 Injecting {len(sent_topics_context.splitlines())} past-topic lines into LLM context")
        # Prepend to history_context
        if history_context:
            history_context = sent_topics_context + "\n\n" + history_context
        else:
            history_context = sent_topics_context
    
    # ===================
    # 1. Generate NEWS SUMMARY
    # ===================
    if news_items:
        print(f"\n📰 Generating news summary ({len(news_items)} items)...")
        try:
            news_json = json.dumps(news_items, ensure_ascii=False, indent=2)
            
            # Build user prompt with history context if available
            user_prompt_content = NEWS_REPORT_USER_PROMPT.format(
                news_json=news_json,
                date=datetime.now().strftime("%d/%m/%Y"),
                num_news=len(news_items),
            )
            
            if history_context:
                user_prompt_content = history_context + "\n\n" + user_prompt_content
            
            messages = [
                SystemMessage(content=NEWS_REPORT_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt_content)
            ]
            
            response = await llm.ainvoke(messages)
            news_report = response.content
            print(f"✅ News report generated ({len(news_report)} chars)")
            
        except Exception as e:
            error_msg = f"News report error: {str(e)}"
            print(f"❌ {error_msg}")
            errors.append(error_msg)
            news_report = _create_fallback_news_report(news_items)
    else:
        print("\n📰 No new news items — generating status report with past references...")
    
    # ===================
    # 2. Generate PUBLIC CALLS REPORT (active calls only)
    # ===================
    if active_calls:
        print(f"\n📋 Generating public calls report ({len(active_calls)} active calls)...")
        try:
            calls_data = []
            for call in active_calls:
                if isinstance(call, PublicCall):
                    calls_data.append(call.model_dump(mode="json"))
                elif hasattr(call, '__dict__'):
                    calls_data.append(vars(call))
                else:
                    calls_data.append(str(call))
            
            calls_json = json.dumps(calls_data, ensure_ascii=False, indent=2)
            
            # Build user prompt with history context if available
            user_prompt_content = REPORT_USER_PROMPT.format(
                calls_json=calls_json,
                date=datetime.now().strftime("%d/%m/%Y"),
                num_calls=len(calls_data),
            )
            
            if history_context:
                user_prompt_content = history_context + "\n\n" + user_prompt_content
            
            messages = [
                SystemMessage(content=REPORT_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt_content)
            ]
            
            response = await llm.ainvoke(messages)
            calls_report = response.content
            print(f"✅ Public calls report generated ({len(calls_report)} chars)")
            
        except Exception as e:
            error_msg = f"Calls report error: {str(e)}"
            print(f"❌ {error_msg}")
            errors.append(error_msg)
            calls_report = _create_fallback_report(active_calls)
    
    # ===================
    # 3. Generate EXPIRED CALLS REPORT
    # ===================
    if expired_calls:
        print(f"\n⚠️  Generating expired calls report ({len(expired_calls)} expired)...")
        expired_lines = [
            "## ⚠️ Chamadas com Prazo Expirado",
            "",
            "As seguintes chamadas foram detectadas, mas seus prazos de submissão já expiraram:",
            "",
        ]
        for i, call in enumerate(expired_calls, 1):
            title = call.title if hasattr(call, "title") else call.get("title", "")
            deadline = call.deadline if hasattr(call, "deadline") else call.get("deadline", "")
            url = call.url if hasattr(call, "url") else call.get("url", "")
            expired_lines.extend([
                f"### {i}. {title}",
                f"- **Prazo expirado**: {deadline}",
                f"- **URL**: {url}",
                "",
            ])
        expired_report = "\n".join(expired_lines)
    
    # ===================
    # 4. Combine reports
    # ===================
    # Check if we have ANY new content
    has_content = bool(news_report or calls_report or expired_report)
    
    # If no new content, fetch the last report with content for context
    last_content_date = None
    if not has_content and recent_reports:
        for rep in recent_reports:
            rep_markdown = rep.get("report_markdown", "")
            # Skip empty reports (check for substantial content)
            if rep_markdown and len(rep_markdown) > 500:  # More than header
                last_content_date = rep.get("report_date")
                break
    
    # Pass sent_topics_context so the "no new info" section can show past references
    combined_report = _combine_reports(
        news_report, calls_report, pdf_files, expired_report,
        last_content_date, past_topics=sent_topics_context,
    )
    
    return {
        "news_report": news_report,
        "calls_report": calls_report,
        "expired_calls_report": expired_report,
        "calls_json": json.dumps([c.model_dump(mode="json") if isinstance(c, PublicCall) else c for c in active_calls], ensure_ascii=False) if active_calls else "[]",
        "report_markdown": combined_report,
        "active_calls": active_calls,
        "expired_calls": expired_calls,
        "completed_steps": ["report"],
    }


def _create_fallback_news_report(news_items: list[dict]) -> str:
    """Create a simple fallback news report without LLM."""
    date_str = datetime.now().strftime("%d/%m/%Y")
    
    lines = [
        f"# 📰 Resumo de Notícias MOVER - {date_str}",
        "",
        f"**Total de notícias**: {len(news_items)}",
        "",
        "## Notícias do Dia",
        "",
    ]
    
    for i, item in enumerate(news_items[:10], 1):  # Limit to 10
        title = item.get("title", "Sem título")
        url = item.get("url", "#")
        source = item.get("source", "Desconhecida")
        snippet = item.get("snippet", "")[:150]
        
        lines.extend([
            f"### {i}. {title}",
            f"- **Fonte**: {source}",
            f"- **Link**: {url}",
            f"- {snippet}..." if snippet else "",
            "",
        ])
    
    return "\n".join(lines)


def _is_topic_relevant(topic_line: str) -> bool:
    """Check if a past topic line is relevant to MOVER/Fundep.

    Filters out noise that was sent before relevance filtering was added.
    Only items matching at least one core keyword are included in the
    "recently reported" section.
    """
    _TOPIC_KEYWORDS = {
        "mover", "fundep", "mobilidade verde", "mobilidade elétrica",
        "descarbonização", "veículo elétrico", "veículos elétricos",
        "bndes", "fndit", "embrapii", "finep",
        "automotiv", "eletrificação", "biocombustível",
        "mobilidade sustentável", "inovação automotiva",
        "hidrogênio verde", "célula de combustível",
        "rota 2030", "rota2030", "chamada pública",
        "linha iv", "linha v", "linha vi",
        "pd&i", "p&d", "pesquisa e desenvolvimento",
        "nucleação", "impulsionamento",
    }
    text = topic_line.lower()
    return any(kw in text for kw in _TOPIC_KEYWORDS)


def _combine_reports(news_report: str, calls_report: str, pdf_files: list[dict], expired_report: str = "", last_content_date: str = None, past_topics: str = "") -> str:
    """Combine news, calls, and expired calls reports into a single document.
    
    Args:
        news_report: News summary from LLM
        calls_report: Public calls report from LLM
        pdf_files: List of PDF attachments
        expired_report: Report on expired calls
        last_content_date: Date string when we last had new content (for "no new info" message)
        past_topics: Formatted string of previously sent topics (last 30 days)
    """
    date_str = datetime.now().strftime("%d/%m/%Y às %H:%M")
    
    sections = [
        "# 🚗 MOVER Monitor - Relatório Diário",
        f"*{date_str}*",
        "",
        "---",
        "",
    ]
    
    # Check if we have ANY content
    has_content = bool(news_report or calls_report or expired_report)
    
    if not has_content:
        # Friendly "no new information" message
        sections.extend([
            "## ☀️ Bom dia!",
            "",
            "Hoje não foram identificadas novas notícias ou chamadas públicas sobre o **Programa MOVER**.",
            "Fique tranquilo — assim que algo relevante for publicado, você será o primeiro a saber! 😊",
            "",
        ])
        
        if last_content_date:
            sections.extend([
                f"📅 *Última atualização com novidades: {last_content_date}*",
                "",
            ])
        
        # Include past topics — only relevant ones
        if past_topics:
            relevant_lines = [
                line.strip()
                for line in past_topics.splitlines()
                if line.strip().startswith("- [") and _is_topic_relevant(line)
            ]
            if relevant_lines:
                sections.extend([
                    "### 📋 O que já foi reportado recentemente",
                    "",
                    "Caso queira relembrar, estes foram os tópicos MOVER/Fundep abordados nos últimos relatórios:",
                    "",
                ])
                sections.extend(relevant_lines)
                sections.append("")
        
        sections.extend([
            "### 🔗 Links úteis",
            "",
            "Enquanto isso, você pode acompanhar diretamente:",
            "",
            "- 🌐 [Portal MOVER](https://mover.fundep.ufmg.br/) — Página oficial do programa",
            "- 📋 [Editais e Chamadas](https://www.fundep.ufmg.br/editais/) — Oportunidades abertas",
            "- 📰 [Notícias Fundep](https://www.fundep.ufmg.br/noticias/) — Últimas publicações",
            "- 🚗 [Projetos MOVER](https://mover.fundep.ufmg.br/projetos/) — Projetos em andamento",
            "",
            "💡 *Dica: Novas chamadas costumam ser publicadas no início de cada mês — fique atento!*",
            "",
        ])
        
    else:
        # Normal reporting flow when we have content
        if news_report:
            sections.extend([
                "## 📰 Resumo das Notícias",
                "",
                news_report,
                "",
                "---",
                "",
            ])
        
        if calls_report:
            sections.extend([
                "## 📋 Chamadas Públicas Identificadas",
                "",
                calls_report,
                "",
            ])
        
        if expired_report:
            sections.extend([
                "---",
                "",
                expired_report,
                "",
            ])
    
    if pdf_files:
        sections.extend([
            "---",
            "",
            "## 📎 Documentos Anexos (PDFs)",
            "",
        ])
        for i, pdf in enumerate(pdf_files, 1):
            sections.extend([
                f"### {i}. {pdf.get('title', 'Documento')}",
                f"- **Arquivo**: {pdf.get('pdf_path', 'N/A')}",
                f"- **Prazo**: {pdf.get('deadline', 'N/A')}",
                f"- **Valor**: {pdf.get('funding', 'N/A')}",
                f"- **Link original**: {pdf.get('url', 'N/A')}",
                "",
            ])
    
    sections.extend([
        "---",
        "*Relatório gerado automaticamente pelo MOVER Agent — [Fundep](https://fundep.ufmg.br)*",
    ])
    
    return "\n".join(sections)


def _create_fallback_report(calls: list[PublicCall]) -> str:
    """Create a simple fallback report without LLM.
    
    Args:
        calls: List of extracted items (news and public calls)
        
    Returns:
        Simple markdown report
    """
    date_str = datetime.now().strftime("%d/%m/%Y")
    
    lines = [
        f"# Relatório Fundep MOVER - {date_str}",
        "",
        "## Resumo",
        f"Foram identificados **{len(calls)} itens** (notícias e editais) relacionados ao programa MOVER na Fundep.",
        "",
        "**Fonte**: [Fundep - Fundação de Desenvolvimento da Pesquisa](https://www.fundep.ufmg.br/)",
        "",
        "## Itens Identificados",
        "",
    ]
    
    for i, call in enumerate(calls, 1):
        lines.extend([
            f"### {i}. {call.title}",
            f"- **Fonte**: {call.agency}",
            f"- **URL**: {call.url}",
        ])
        if call.deadline:
            lines.append(f"- **Prazo**: {call.deadline}")
        if call.funding_amount:
            lines.append(f"- **Valor**: {call.funding_amount}")
        if call.status:
            lines.append(f"- **Status**: {call.status}")
        if call.description:
            lines.append(f"- **Descrição**: {call.description[:200]}...")
        lines.append("")
    
    lines.extend([
        "---",
        "*Relatório gerado automaticamente pelo MOVER Agent - Fundep Edition.*",
        "*Fonte: [Fundep](https://www.fundep.ufmg.br/)*",
    ])
    
    return "\n".join(lines)


async def notify_node(state: MoverState) -> dict[str, Any]:
    """Notify node: Send report via email and WhatsApp.
    
    Sends the generated report to the configured distribution list.
    If PDFs were downloaded, attach them to the email.
    
    Args:
        state: Current pipeline state
        
    Returns:
        State updates with notification status
    """
    print("\n" + "=" * 60)
    print("📤 NOTIFY NODE: Sending notifications...")
    print("=" * 60)
    
    errors = []
    notify = state.get("notify", True)
    force = state.get("force_notify", False)
    news_items = state.get("news_items", [])
    extracted_calls = state.get("extracted_calls", [])
    report_markdown = state.get("report_markdown", "")
    news_report = state.get("news_report", "")
    pdf_files = state.get("pdf_files", [])
    
    # =====================================================================
    # SAVE REPORT & MARK NEWS AND CALLS AS SENT (always, even with --no-notify)
    # =====================================================================
    from ..storage import get_database, SentNewsRepository, ReportsRepository, create_tables
    from ..storage.repository import SentCallsRepository
    
    report_date = datetime.now().strftime("%Y-%m-%d")
    db = get_database()
    await create_tables(db)
    
    # =====================================================================
    # GUARD: Check if a report with notifications was already sent today
    # =====================================================================
    reports_repo = ReportsRepository(db)
    existing_report = await reports_repo.get_report_by_date(report_date)
    if existing_report and existing_report.get("email_sent"):
        print("⚠️  Report already sent today — skipping to avoid duplicate notifications")
        return {
            "notified": False,
            "completed_steps": ["notify"],
        }
    
    # Mark news items as sent (to avoid duplicates in future reports)
    if news_items:
        sent_repo = SentNewsRepository(db)
        marked = await sent_repo.mark_news_sent(news_items, report_date)
        print(f"💾 Marked {marked} news items as sent")
    
    # Mark public calls as sent (including expired ones shown in report)
    if extracted_calls:
        sent_calls_repo = SentCallsRepository(db)
        marked = await sent_calls_repo.mark_calls_sent(extracted_calls, report_date)
        print(f"💾 Marked {marked} public calls as sent")
    
    # Save the report to history (reports_repo already initialized above)
    report_id = await reports_repo.save_report(
        report_date=report_date,
        report_type="daily",
        news_count=len(news_items),
        calls_count=len(extracted_calls),
        report_markdown=report_markdown,
        email_sent=False,  # Will be updated if notifications are sent
        telegram_sent=False,
        whatsapp_sent=False,
    )
    print(f"💾 Report saved to history (ID: {report_id})")
    
    # =====================================================================
    # SEND NOTIFICATIONS (only if notify=True)
    # =====================================================================
    
    if not notify:
        print("ℹ️  Notifications disabled (--no-notify)")
        return {
            "notified": False,
            "completed_steps": ["notify"],
        }
    
    # Always send the daily report — even if no new news, the user
    # receives a status update with past references for awareness.
    has_content = news_items or extracted_calls
    if not has_content:
        print("ℹ️  No new news — sending status report with past references")
    
    try:
        notifier = Notifier()
        
        # Prepare PDF attachments
        attachments = []
        if pdf_files:
            for pdf in pdf_files:
                pdf_path = Path(pdf.get("pdf_path", ""))
                if pdf_path.exists():
                    attachments.append(str(pdf_path))
                    print(f"📎 Attaching PDF: {pdf_path.name}")
        
        # Send email with report (always — includes status report when no new news)
        email_sent = False
        if report_markdown:
            print("📧 Sending report via email...")
            
            # Determine email subject
            if extracted_calls:
                subject = f"🚨 MOVER: Novas Chamadas Públicas - {datetime.now().strftime('%d/%m/%Y')}"
            elif news_items:
                subject = f"📰 MOVER: Resumo de Notícias - {datetime.now().strftime('%d/%m/%Y')}"
            else:
                subject = f"📰 MOVER: Relatório Diário - {datetime.now().strftime('%d/%m/%Y')}"
            
            email_sent = notifier.email_notifier.send_report(
                notifier.recipients.get("emails", []),
                report_markdown,
                subject=subject,
                attachments=attachments if attachments else None,
            )
        elif extracted_calls:
            # Fall back to standard call-based notification
            email_sent, _ = notifier.send_notifications(extracted_calls)
        
        # WhatsApp gets a summary notification (disabled for Brazil)
        whatsapp_sent = False
        whatsapp_recipients = notifier.recipients.get("whatsapp", [])
        
        if whatsapp_recipients:
            if extracted_calls:
                # Urgent: new public calls detected
                whatsapp_sent = notifier.whatsapp_notifier.send(
                    whatsapp_recipients,
                    extracted_calls
                )
            elif news_items and len(news_items) > 0:
                # Send condensed version of report via WhatsApp
                print("📱 Sending WhatsApp condensed report...")
                
                # Build condensed report (~1500 chars max)
                condensed = _create_whatsapp_condensed_report(news_items, news_report)
                whatsapp_sent = notifier.whatsapp_notifier.send_text(
                    whatsapp_recipients,
                    condensed
                )
            elif report_markdown:
                # No new news — send brief status via WhatsApp
                print("📱 Sending WhatsApp status report...")
                status_msg = f"📰 MOVER Monitor ({datetime.now().strftime('%d/%m/%Y')})\n\nNenhuma nova notícia hoje. Relatório completo enviado por e-mail."
                whatsapp_sent = notifier.whatsapp_notifier.send_text(
                    whatsapp_recipients,
                    status_msg
                )
        
        # Telegram notifications (preferred - no restrictions)
        telegram_sent = False
        telegram_recipients = notifier.recipients.get("telegram", [])
        
        if telegram_recipients:
            if news_items and len(news_items) > 0:
                print("📱 Sending Telegram report...")
                condensed = _create_whatsapp_condensed_report(news_items, news_report)
                telegram_sent = notifier.telegram_notifier.send(
                    telegram_recipients,
                    condensed
                )
            elif report_markdown:
                print("📱 Sending Telegram status report...")
                status_msg = f"📰 MOVER Monitor ({datetime.now().strftime('%d/%m/%Y')})\n\nNenhuma nova notícia hoje. Relatório completo enviado por e-mail."
                telegram_sent = notifier.telegram_notifier.send(
                    telegram_recipients,
                    status_msg
                )
        
        # CallMeBot WhatsApp notifications (free, works in Brazil!)
        callmebot_sent = False
        callmebot_recipients = notifier.recipients.get("callmebot", [])
        
        print(f"   📊 CallMeBot recipients: {len(callmebot_recipients)}")
        print(f"   📊 News items to notify: {len(news_items)}")
        
        if callmebot_recipients:
            if news_items and len(news_items) > 0:
                print("📱 Sending WhatsApp (CallMeBot) report...")
                condensed = _create_whatsapp_condensed_report(news_items, news_report)
                print(f"   📝 Condensed message length: {len(condensed)} chars")
                callmebot_sent = notifier.callmebot_notifier.send_to_recipients(
                    callmebot_recipients,
                    condensed
                )
                print(f"   {'✅' if callmebot_sent else '❌'} CallMeBot result: {callmebot_sent}")
            elif report_markdown:
                print("📱 Sending WhatsApp (CallMeBot) status notification...")
                status_msg = f"📰 MOVER Monitor ({datetime.now().strftime('%d/%m/%Y')})\n\nNenhuma nova notícia hoje. Relatório completo enviado por e-mail."
                callmebot_sent = notifier.callmebot_notifier.send_to_recipients(
                    callmebot_recipients,
                    status_msg
                )
                print(f"   {'✅' if callmebot_sent else '❌'} CallMeBot status result: {callmebot_sent}")
        elif not callmebot_recipients:
            print("⚠️  No CallMeBot recipients configured in data/recipients.json")
        
        # =====================================================================
        # UPDATE REPORT WITH NOTIFICATION STATUS
        # =====================================================================
        await reports_repo.save_report(
            report_date=report_date,
            report_type="daily",
            news_count=len(news_items),
            calls_count=len(extracted_calls),
            report_markdown=report_markdown,
            email_sent=email_sent,
            telegram_sent=telegram_sent,
            whatsapp_sent=whatsapp_sent or callmebot_sent,
        )
        print(f"💾 Report status updated with notification results")
    
        print(f"\n✅ Email sent: {email_sent}")
        print(f"✅ WhatsApp (Twilio): {whatsapp_sent}")
        print(f"✅ WhatsApp (CallMeBot): {callmebot_sent}")
        print(f"✅ Telegram sent: {telegram_sent}")
        if attachments:
            print(f"✅ PDFs attached: {len(attachments)}")
        
        return {
            "notified": email_sent or whatsapp_sent or telegram_sent or callmebot_sent,
            "email_sent": email_sent,
            "whatsapp_sent": whatsapp_sent,
            "telegram_sent": telegram_sent,
            "callmebot_sent": callmebot_sent,
            "pdfs_sent": len(attachments),
            "completed_steps": ["notify"],
            "end_time": datetime.now().isoformat(),
        }
        
    except Exception as e:
        error_msg = f"Notify error: {str(e)}"
        print(f"❌ {error_msg}")
        errors.append(error_msg)
        
        return {
            "notified": False,
            "notify_errors": errors,
            "completed_steps": ["notify"],
            "end_time": datetime.now().isoformat(),
        }


def should_continue_to_report(state: MoverState) -> str:
    """Conditional edge: decide if we should generate report.
    
    Args:
        state: Current pipeline state
        
    Returns:
        Next node name: "report" or "notify"
    """
    extracted_calls = state.get("extracted_calls", [])
    news_items = state.get("news_items", [])
    
    # Generate report if we have news OR calls
    if extracted_calls or news_items:
        return "report"
    
    print("⚠️  No content to report, skipping to notify")
    return "notify"


def should_deep_scrape(state: MoverState) -> str:
    """Conditional edge: decide if we should deep scrape Fundep.
    
    Only trigger expensive Firecrawl Agent if news mentions a potential
    new public call.
    
    Args:
        state: Current pipeline state
        
    Returns:
        Next node name: "deep_scrape" or "report"
    """
    has_public_call_news = state.get("has_public_call_news", False)
    public_call_news = state.get("public_call_news", [])
    
    if has_public_call_news and public_call_news:
        print(f"🚨 Detected {len(public_call_news)} news about public calls → triggering deep scrape")
        return "deep_scrape"
    
    print("ℹ️  No public call news detected → skipping deep scrape (saving API credits)")
    return "report"


def should_continue_to_notify(state: MoverState) -> str:
    """Conditional edge: decide if we should notify.
    
    Args:
        state: Current pipeline state
        
    Returns:
        Next node name: "notify" or "end"
    """
    notify = state.get("notify", True)
    
    if not notify:
        return "end"
    
    return "notify"
