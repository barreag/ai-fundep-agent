"""AI Fundep Agent - Unified CLI.

Combined CLI for both MOVER monitoring and Fundep Score Ideation.

Usage:
    python cli.py mover --days 1           # Run MOVER news monitoring
    python cli.py mover --bootstrap        # Full historical scrape
    python cli.py fundep --sync            # Sync public calls
    python cli.py fundep --analyze         # Analyze a proposal
    python cli.py fundep --calls           # List open calls
"""

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent / "src"))


def create_parser() -> argparse.ArgumentParser:
    """Create the main argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        prog="ai_fundep_agent",
        description="AI Fundep Agent - Unified MOVER Monitoring & Proposal Analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # MOVER Monitoring Agent
  python cli.py mover                    # Smart news search (default)
  python cli.py mover --bootstrap        # Full historical scrape
  python cli.py mover --days 7           # Search last 7 days
  python cli.py mover --no-notify        # Skip notifications
  
  # Fundep Score Ideation  
  python cli.py fundep --sync            # Sync public calls from MOVER
  python cli.py fundep --calls           # List open public calls
  python cli.py fundep --analyze         # Interactive proposal analysis
  python cli.py fundep --ingest          # Ingest knowledge base
  python cli.py fundep --build-index     # Build FAISS index
  
  # Streamlit UI
  streamlit run app.py                   # Launch web interface
        """
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # ==========================================================================
    # MOVER subcommand
    # ==========================================================================
    mover_parser = subparsers.add_parser(
        "mover",
        help="MOVER news monitoring agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Run the MOVER monitoring agent for Fundep news and public calls."
    )
    
    mover_parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="Bootstrap mode: full historical scrape (90d news, 180d public calls)"
    )
    mover_parser.add_argument(
        "--legacy",
        action="store_true",
        help="Use legacy full Firecrawl pipeline instead of smart multi-source"
    )
    mover_parser.add_argument(
        "--firecrawl-only",
        action="store_true",
        help="Use ONLY Firecrawl Agent (1 agent run/day, saves quota)"
    )
    mover_parser.add_argument(
        "--days",
        type=int,
        default=3,
        help="Days to look back for incremental runs (default: 3)"
    )
    mover_parser.add_argument(
        "--no-notify",
        action="store_true",
        help="Skip sending notifications"
    )
    mover_parser.add_argument(
        "--force",
        action="store_true",
        help="Force notifications even if no new items"
    )
    mover_parser.add_argument(
        "--checkpoint",
        action="store_true",
        help="Enable LangGraph checkpointing"
    )
    
    # ==========================================================================
    # FUNDEP subcommand
    # ==========================================================================
    fundep_parser = subparsers.add_parser(
        "fundep",
        help="Fundep Score Ideation - proposal analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Analyze and score project proposals against Fundep knowledge base."
    )
    
    # Knowledge Base operations
    kb_group = fundep_parser.add_argument_group("Knowledge Base")
    kb_group.add_argument(
        "--ingest",
        action="store_true",
        help="Run knowledge base ingestion pipeline"
    )
    kb_group.add_argument(
        "--build-index",
        action="store_true",
        help="Build the FAISS index (Parse → Chunk → Embed → Index)"
    )
    kb_group.add_argument(
        "--expand",
        action="store_true",
        help="Expand database by scraping newly discovered URLs"
    )
    kb_group.add_argument(
        "--stats",
        action="store_true",
        help="Show storage statistics"
    )
    
    # Proposal analysis
    analysis_group = fundep_parser.add_argument_group("Proposal Analysis")
    analysis_group.add_argument(
        "--eligibility-review",
        type=Path,
        metavar="FILE",
        help="Apply a human review JSON when scoring a proposal file",
    )
    analysis_group.add_argument(
        "--sync",
        action="store_true",
        help="Sync public calls from MOVER database"
    )
    analysis_group.add_argument(
        "--calls",
        action="store_true",
        help="List open public calls"
    )
    analysis_group.add_argument(
        "--analyze",
        action="store_true",
        help="Interactive proposal analysis mode"
    )
    analysis_group.add_argument(
        "--score",
        type=Path,
        metavar="FILE",
        help="Score a proposal from a text file"
    )
    analysis_group.add_argument(
        "--call-id",
        metavar="ID",
        help="Public call ID for scoring (use --calls to list)"
    )
    analysis_group.add_argument(
        "--threshold",
        type=float,
        default=80.0,
        help="Quality threshold out of 100 (default: 80)"
    )
    
    # Batch evaluation experiment
    eval_group = fundep_parser.add_argument_group("Evaluation Experiment")
    eval_group.add_argument(
        "--eval-batch",
        action="store_true",
        help="Run batch evaluation on all proposals in eval/proposals/"
    )
    eval_group.add_argument(
        "--eval-dry-run",
        action="store_true",
        help="Parse proposals and display metadata without scoring"
    )
    eval_group.add_argument(
        "--eval-summary",
        action="store_true",
        help="Generate summary report from batch evaluation results"
    )
    eval_group.add_argument(
        "--skip-rewrite",
        action="store_true",
        help="Score only, do not run the rewriting loop (for --eval-batch)"
    )
    eval_group.add_argument(
        "--retry-failed",
        action="store_true",
        help="Re-run entries with errors and merge with existing results"
    )
    eval_group.add_argument(
        "--eval-participant",
        type=str,
        help="Filter: only evaluate this participant"
    )
    eval_group.add_argument(
        "--eval-llm",
        type=str,
        choices=["chatgpt", "claude", "gemini"],
        help="Filter: only evaluate proposals from this LLM"
    )
    eval_group.add_argument(
        "--eval-prompt",
        type=str,
        choices=["a", "b"],
        help="Filter: only evaluate this prompt type"
    )
    
    return parser


async def run_mover(args) -> int:
    """Run the MOVER monitoring agent."""
    from src.mover.agents import run_mover_pipeline
    from src.mover.agents.state import BOOTSTRAP_NEWS_DAYS, BOOTSTRAP_CALLS_DAYS
    from src.mover.storage import get_database
    
    print("🚗 AI Fundep Agent - MOVER Monitoring v4.0")
    print("=" * 60)
    print(f"📅 Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("🔗 Source: Fundep (https://www.fundep.ufmg.br/)")
    
    use_smart = not args.legacy and not args.bootstrap and not getattr(args, 'firecrawl_only', False)
    use_firecrawl_only = getattr(args, 'firecrawl_only', False)
    
    if args.bootstrap:
        print("🚀 Mode: BOOTSTRAP (initial full scrape)")
        print(f"   News period: {BOOTSTRAP_NEWS_DAYS} days (3 months)")
        print(f"   Public calls period: {BOOTSTRAP_CALLS_DAYS} days (6 months)")
    elif args.legacy:
        print("🔄 Mode: LEGACY (full Firecrawl agent)")
        print(f"   Looking back: {args.days} day(s)")
    elif use_firecrawl_only:
        print("🔥 Mode: FIRECRAWL AGENT ONLY (1 agent run)")
        print(f"   Looking back: {args.days} day(s)")
        print("   💡 Saves quota: uses 1 of 5 daily agent runs")
    else:
        print("🧠 Mode: SMART PIPELINE (multi-source search)")
        print(f"   Looking back: {args.days} day(s)")
    
    print(f"   Notifications: {'Disabled' if args.no_notify else 'Enabled'}")
    print("=" * 60)
    
    try:
        final_state = await run_mover_pipeline(
            days_back=args.days,
            notify=not args.no_notify,
            force_notify=args.force,
            use_checkpointer=args.checkpoint,
            bootstrap_mode=args.bootstrap,
            use_smart_pipeline=use_smart,
            firecrawl_only=use_firecrawl_only,
        )
        
        errors = []
        errors.extend(final_state.get("agent_errors", []))
        errors.extend(final_state.get("report_errors", []))
        errors.extend(final_state.get("notify_errors", []))
        
        return 1 if errors else 0
    finally:
        try:
            db = get_database()
            await db.close()
        except Exception:
            pass


def _fundep_stats() -> int:
    """Display storage statistics."""
    from src.fundep.storage.data_manager import get_data_manager

    print("\n" + "="*60)
    print("  STORAGE STATISTICS")
    print("="*60)

    data_manager = get_data_manager()
    stats = data_manager.get_storage_stats()

    print(f"\n📁 Knowledge Base Location: {data_manager.knowledge_base_dir}")
    print("\n📊 File Counts:")
    print(f"   Projects (extracted):     {stats['projects']['count']:>5}")
    print(f"   Editais (calls):          {stats['editais']['count']:>5}")
    print(f"   Search Results:           {stats['search_results']['count']:>5}")
    print(f"   Raw Pages (scraped):      {stats['raw_pages']['count']:>5}")
    print(f"   PDFs Downloaded:          {stats['pdfs']['count']:>5}")

    total_size_mb = sum([
        stats['projects']['size_mb'],
        stats['editais']['size_mb'],
        stats['search_results']['size_mb'],
        stats['raw_pages']['size_mb'],
        stats['pdfs']['size_mb'],
    ])
    print(f"\n💾 Knowledge Base Size:      {total_size_mb:.2f} MB")
    print("="*60)
    return 0


async def _fundep_build_index() -> int:
    """Build FAISS index."""
    print("\n🔨 Building FAISS index...")
    from src.fundep.storage.kb_indexer import KBIndexer
    indexer = KBIndexer()
    await indexer.build_index()
    print("✅ FAISS index built successfully")
    return 0


async def _fundep_sync() -> int:
    """Sync public calls."""
    from src.fundep.integration.mover_sync import SincronizadorMover

    print("\n" + "="*60)
    print("  SYNC PUBLIC CALLS")
    print("="*60)

    sync = SincronizadorMover()
    await sync.inicializar()

    if sync.precisa_sincronizar():
        print("\n🔄 Syncing with MOVER database...")
        stats = await sync.sincronizar()
        print("\n📊 Result:")
        if not stats["sucesso"]:
            print(stats["erro"])
            return 1
        print(f"   New:     {stats['chamadas_novas']}")
        print(f"   Updated: {stats.get('chamadas_atualizadas', 0)}")
    else:
        print("\n✅ Already up to date (synced within last 30 min)")

    print("="*60)
    return 0


async def _fundep_calls() -> int:
    """List synced public calls and bundled proposal checklists."""
    from src.fundep.integration.mover_sync import SincronizadorMover
    from src.scoring.mvi_01_2026 import chamada_mvi

    print("\n" + "="*60)
    print("  OPEN PUBLIC CALLS")
    print("="*60)

    sync = SincronizadorMover()
    await sync.inicializar()

    if sync.precisa_sincronizar():
        print("\n🔄 Syncing...")
        await sync.sincronizar()

    chamadas = await sync.listar_chamadas_abertas()

    if not chamadas:
        print("\n⚠️ No open calls found.")
        print("   Run 'python cli.py fundep --sync' to update.")
    else:
        print(f"\n📋 {len(chamadas)} open call(s):\n")
        for chamada in chamadas:
            print(f"  [{chamada['id']}] {chamada['titulo']}")
            print(f"      URL: {chamada['url']}")
            print()

    checklist = chamada_mvi()
    print("Bundled proposal checklist")
    print(f"  [{checklist['id']}] {checklist['titulo']}")
    print(f"      URL: {checklist['url']}")
    print("="*60)
    return 0


async def _select_chamada(chamadas, console) -> object:
    """Interactively select a chamada from the list."""
    console.print("\n📋 CALLS AVAILABLE FOR ANALYSIS\n", style="bold")
    for i, c in enumerate(chamadas, 1):
        console.print(f"  [{i}] {c['titulo']}", markup=False)

    console.print("\n")
    while True:
        try:
            escolha = int(await asyncio.to_thread(input, "Select a call (number): "))
            if 1 <= escolha <= len(chamadas):
                return chamadas[escolha - 1]
            console.print("Invalid number. Try again.", style="red")
        except ValueError:
            console.print("Enter a valid number.", style="red")


async def _read_proposal(console) -> str:
    """Read multi-line proposal text from stdin."""
    console.print("📝 Enter your proposal (press Enter twice to finish):\n")
    lines: list[str] = []
    while True:
        line = await asyncio.to_thread(input)
        if line == "":
            if lines:
                break
        else:
            lines.append(line)
    return "\n".join(lines)


def _display_analysis_result(result, threshold, console) -> None:
    """Display the eligibility decision, evidence, and quality score."""
    from rich.table import Table
    from rich.text import Text

    eligibility_labels = {
        "elegivel": "Eligible",
        "inelegivel": "Ineligible",
        "revisao_humana": "Human review required",
    }
    criterion_labels = {
        "atendido": "Met",
        "nao_atendido": "Failed",
        "desconhecido": "Unknown",
    }
    eligibility = result.get("elegibilidade", {})
    console.print(eligibility_labels[eligibility.get("status", "revisao_humana")], style="bold")
    for criterion in eligibility.get("criterios", []):
        console.print(
            f"{criterion['id']} · {criterion_labels[criterion['status']]} · {criterion['descricao']}",
            markup=False,
        )
        for field in ("fonte_edital", "trecho_edital", "evidencia", "fonte_evidencia"):
            if criterion[field]:
                console.print(f"  {criterion[field]}", markup=False)
    if eligibility.get("referencia"):
        console.print(f"Review reference: {eligibility['referencia']}", markup=False)

    score = result.get("pontuacao_atual")
    if score is None:
        console.print("Quality score unavailable.", style="yellow")
    else:
        outcome = "threshold met" if result["atingiu_limiar_qualidade"] else "below threshold"
        console.print(f"Quality: {score:.2f}/100 ({outcome}, target {threshold:g})", style="bold")
        table = Table(title="Quality Components")
        table.add_column("Component", style="cyan")
        table.add_column("Points", justify="right")
        table.add_column("Max", justify="right")
        table.add_row("Call Alignment", f"{result['pontos_alinhamento']:.2f}", "35")
        table.add_row("Structural Conformity", f"{result['pontos_conformidade']:.2f}", "15")
        table.add_row("Innovation", f"{result['pontos_inovacao']:.2f}", "25")
        console.print(table)

    for error in result.get("erros", []):
        console.print(Text(error, style="red"))

    if result.get("arquivo_pdf"):
        console.print(f"\n📄 PDF Report: {result['arquivo_pdf']}")
    if result.get("arquivo_docx"):
        console.print(f"📄 DOCX Report: {result['arquivo_docx']}")


async def _fundep_analyze(args) -> int:
    """Interactive proposal analysis with scoring."""
    from src.fundep.agents.graph import run_analysis_pipeline
    from src.fundep.integration.mover_sync import SincronizadorMover
    from rich.console import Console
    from src.scoring.mvi_01_2026 import chamada_mvi

    console = Console()

    _STYLE_HEADER = "bold blue"
    console.print("\n" + "="*60, style=_STYLE_HEADER)
    console.print("  PROPOSAL ANALYSIS - SCORING SYSTEM", style=_STYLE_HEADER)
    console.print("="*60, style=_STYLE_HEADER)

    sync = SincronizadorMover()
    await sync.inicializar()
    if sync.precisa_sincronizar():
        console.print("\n🔄 Syncing calls...", style="yellow")
        await sync.sincronizar()

    chamadas = await sync.listar_chamadas_abertas()

    chamadas.append(chamada_mvi())

    chamada_selecionada = await _select_chamada(chamadas, console)
    console.print(f"\n✅ Selected: {chamada_selecionada['titulo']}\n", style="green")

    proposta = await _read_proposal(console)
    if not proposta.strip():
        console.print("Empty proposal. Cancelled.", style="red")
        return 1

    console.print("\n⏳ Analyzing proposal...\n", style="yellow")

    result = await run_analysis_pipeline(
        proposta=proposta,
        chamada_id=chamada_selecionada["id"],
        limiar=args.threshold,
        max_iteracoes=3,
        formatos=["pdf", "docx"]
    )

    _display_analysis_result(result, args.threshold, console)
    return int(bool(result.get("erros")))


async def _fundep_score(args) -> int:
    """Score a file and optionally apply a recorded human review."""
    from rich.console import Console
    from src.fundep.agents.graph import run_analysis_pipeline
    from src.scoring.eligibility import RevisaoElegibilidade

    console = Console()
    if args.call_id is None:
        console.print("--score requires --call-id. Use --calls to find call IDs.", style="red")
        return 1

    try:
        proposta = args.score.read_text(encoding="utf-8")
        if not proposta.strip():
            raise ValueError("The proposal file is empty.")
        revisao = None
        if args.eligibility_review:
            revisao = RevisaoElegibilidade.model_validate_json(
                args.eligibility_review.read_text(encoding="utf-8")
            )
    except (OSError, ValueError) as exc:
        console.print(str(exc), markup=False, style="red")
        return 1

    result = await run_analysis_pipeline(
        proposta=proposta,
        chamada_id=args.call_id,
        limiar=args.threshold,
        max_iteracoes=0,
        revisao_elegibilidade=revisao,
    )
    _display_analysis_result(result, args.threshold, console)
    return int(bool(result.get("erros")))


async def _fundep_eval_batch(args) -> int:
    """Run evaluation batch."""
    from eval.run_eval_batch import run_batch

    if not args.call_id:
        print("ERROR: --call-id is required for --eval-batch")
        print("Use 'python cli.py fundep --calls' to list available calls.")
        return 1

    return await run_batch(
        chamada_id=args.call_id,
        skip_rewrite=args.skip_rewrite,
        filter_participant=getattr(args, 'eval_participant', None),
        filter_llm=getattr(args, 'eval_llm', None),
        filter_prompt=getattr(args, 'eval_prompt', None),
        retry_failed=getattr(args, 'retry_failed', False),
    )


async def _fundep_ingest() -> int:
    """Run knowledge base ingestion."""
    from src.fundep.storage.database import Database
    from src.fundep.storage.vector_store import VectorStore
    from src.fundep.agents.graph import build_ingestion_graph

    print("\n🔄 Starting knowledge base ingestion...")

    db = Database()
    await db.initialize()

    vector_store = VectorStore()
    await vector_store.initialize()

    graph = build_ingestion_graph()

    initial_state = {
        "phase": "search",
        "search_results": [],
        "scraped_projects": [],
        "embedded_count": 0,
        "errors": [],
    }

    result = await graph.ainvoke(initial_state)

    print("\n✅ Ingestion complete!")
    print(f"   Projects indexed: {result.get('embedded_count', 0)}")
    print(f"   Errors: {len(result.get('errors', []))}")

    await db.close()
    return 0


async def run_fundep(args) -> int:
    """Run Fundep Score Ideation commands."""
    
    if args.stats:
        return _fundep_stats()
    if args.build_index:
        return await _fundep_build_index()
    if args.sync:
        return await _fundep_sync()
    if args.calls:
        return await _fundep_calls()
    if args.score:
        return await _fundep_score(args)
    if args.eligibility_review:
        print("--eligibility-review requires --score FILE.")
        return 1
    if args.analyze:
        return await _fundep_analyze(args)
    if args.eval_dry_run:
        from eval.run_eval_batch import run_dry_run
        return run_dry_run()
    if args.eval_batch:
        return await _fundep_eval_batch(args)
    if args.eval_summary:
        from eval.generate_summary import generate_full_report
        generate_full_report()
        return 0
    if args.ingest:
        return await _fundep_ingest()

    print("No action specified. Use --help for options.")
    return 1


def main():
    """Main entry point."""
    parser = create_parser()
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    if args.command == "mover":
        exit_code = asyncio.run(run_mover(args))
    elif args.command == "fundep":
        exit_code = asyncio.run(run_fundep(args))
    else:
        parser.print_help()
        exit_code = 1
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
