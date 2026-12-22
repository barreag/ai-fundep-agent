"""
Batch Evaluation Runner for Multi-Agent Experiment.

Orchestrates the evaluation pipeline across all participant proposals:
1. Parses .docx files from eval/proposals/
2. Runs the analysis pipeline (scoring + rewriting) on each proposal
3. Saves individual reports (PDF) per proposal
4. Collects aggregated results into JSON for cross-comparison

Usage:
    python eval/run_eval_batch.py --dry-run              # Parse & display metadata only
    python eval/run_eval_batch.py --chamada-id 3         # Full eval run
    python eval/run_eval_batch.py --chamada-id 3 --skip-rewrite  # Score only, no rewrite

Requires:
    - Active .env with API keys (Azure OpenAI, Groq/Gemini)
    - Chamada 02/2025 synced in the knowledge base
    - python-docx, weasyprint installed
"""

import argparse
import asyncio
import json
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

# Add project root and src to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

import structlog
logger = structlog.get_logger(__name__)

from eval.docx_parser import (
    ProposalEntry,
    parse_proposals_directory,
    get_proposals_summary,
)

# ==============================================================================
# Constants
# ==============================================================================

PROPOSALS_DIR = PROJECT_ROOT / "eval" / "proposals"
RESULTS_DIR = PROJECT_ROOT / "eval" / "results"
RAW_SCORES_FILE = RESULTS_DIR / "raw_scores.json"

# Default: force all proposals through rewrite by setting threshold to 101
# (no proposal can score > 100, so all trigger the rewrite loop)
FORCE_REWRITE_THRESHOLD = 101.0
MAX_REWRITE_ITERATIONS = 3


# ==============================================================================
# Helpers
# ==============================================================================

def ensure_results_dirs() -> None:
    """Create results directory tree."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    # Per-participant subdirectories
    for participant_dir in PROPOSALS_DIR.iterdir():
        if participant_dir.is_dir() and participant_dir.name != "__pycache__":
            (RESULTS_DIR / participant_dir.name).mkdir(parents=True, exist_ok=True)


def format_duration(seconds: float) -> str:
    """Human-readable duration string."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    secs = seconds % 60
    return f"{minutes}m {secs:.0f}s"


def safe_filename(entry: ProposalEntry) -> str:
    """Generate a filesystem-safe filename for results."""
    return f"{entry.participant}_{entry.llm}_{entry.prompt_type}"


# ==============================================================================
# Dry Run: Parse & Display
# ==============================================================================

def run_dry_run() -> int:
    """Parse all proposals and display metadata without calling APIs."""
    print("\n" + "=" * 70)
    print("  BATCH EVALUATION DRY RUN")
    print("  (Parsing .docx files without scoring)")
    print("=" * 70)

    entries = parse_proposals_directory(PROPOSALS_DIR)
    summary = get_proposals_summary(entries)

    print(f"\n  Total proposals parsed: {summary['total_entries']}")
    print(f"  Participants:           {', '.join(summary['participants'])}")
    print(f"  LLMs detected:         {', '.join(summary['llms'])}")
    print(f"  Prompt types:          {', '.join(summary['prompt_types'])}")

    # Coverage matrix
    print(f"\n  {'COVERAGE MATRIX':^60}")
    print(f"  {'-'*60}")
    llms = ["chatgpt", "claude", "gemini"]
    prompts = ["prompt_a", "prompt_b"]

    header = f"  {'Participant':<15}"
    for p in prompts:
        for l in llms:
            label = f"{p[-1].upper()}/{l[:3].upper()}"
            header += f" {label:>7}"
    print(header)
    print(f"  {'-'*60}")

    for participant in summary["participants"]:
        row = f"  {participant:<15}"
        matrix = summary["coverage_matrix"].get(participant, {})
        for p in prompts:
            for l in llms:
                key = f"{p}_{l}"
                if key in matrix:
                    # Find word count
                    wc = next(
                        (e["word_count"] for e in summary["entries"]
                         if e["participant"] == participant and e["llm"] == l and e["prompt_type"] == p),
                        0
                    )
                    row += f" {wc:>6}w"
                else:
                    row += f"    ---"
        print(row)

    print(f"\n  {'-'*60}")
    print(f"  Values show word count. '---' = missing submission.")

    # Detail table
    print(f"\n  {'ENTRY DETAILS':^60}")
    print(f"  {'-'*60}")
    print(f"  {'ID':<40} {'Words':>6}  {'Source'}")
    print(f"  {'-'*40} {'-'*6}  {'-'*25}")

    for e in summary["entries"]:
        det = "Y" if e["section_detected"] else "?"
        print(f"  {e['id']:<40} {e['word_count']:>6}  {e['source_file']} [{det}]")

    print(f"\n{'=' * 70}")

    # Save summary JSON
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_file = RESULTS_DIR / "parsing_summary.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\n  Summary saved to: {summary_file}")

    return 0


# ==============================================================================
# Full Batch Run
# ==============================================================================

async def run_single_proposal(
    entry: ProposalEntry,
    chamada_id: int,
    limiar: float,
    max_iteracoes: int,
    output_dir: Path,
) -> dict:
    """Run the analysis pipeline on a single proposal.

    Args:
        entry: Parsed proposal entry.
        chamada_id: ID of the public call to score against.
        limiar: Approval threshold (101.0 to force rewriting).
        max_iteracoes: Max rewrite iterations.
        output_dir: Where to save reports.

    Returns:
        Result dict with scores, metadata, and file paths.
    """
    from src.fundep.agents.graph import run_analysis_pipeline

    entry_id = entry.entry_id
    logger.info(
        "Running analysis",
        entry_id=entry_id,
        word_count=entry.word_count,
        chamada_id=chamada_id,
    )

    start_time = time.time()

    try:
        result = await run_analysis_pipeline(
            proposta=entry.text,
            chamada_id=chamada_id,
            limiar=limiar,
            max_iteracoes=max_iteracoes,
            formatos=["pdf"],
        )

        elapsed = time.time() - start_time

        # Extract key scores from result
        scores = {
            "entry_id": entry_id,
            "participant": entry.participant,
            "llm": entry.llm,
            "prompt_type": entry.prompt_type,
            "word_count": entry.word_count,
            "source_file": entry.source_file,
            # Scoring results
            "pontuacao_original": result.get("historico_pontuacoes", [{}])[0].get("pontuacao", 0) if result.get("historico_pontuacoes") else result.get("pontuacao_atual", 0),
            "pontuacao_final": result.get("pontuacao_atual", 0),
            "aprovado": result.get("aprovado", False),
            "iteracoes": result.get("iteracao_atual", 0),
            # Component scores
            "pontos_alinhamento": result.get("pontos_alinhamento", 0),
            "pontos_conformidade": result.get("pontos_conformidade", 0),
            "pontos_inovacao": result.get("pontos_inovacao", 0),
            "pontos_elegibilidade": result.get("pontos_elegibilidade", 0),
            # Innovation details
            "classificacao_inovacao": result.get("classificacao_inovacao", "N/A"),
            # Legacy score (for reference)
            "pontos_similaridade_legado": result.get("pontos_similaridade", 0),
            # Rewriting
            "reescrito": result.get("proposta_reescrita") is not None,
            "proposta_reescrita_preview": (result.get("proposta_reescrita") or "")[:500],
            # Score history
            "historico_pontuacoes": result.get("historico_pontuacoes", []),
            # Reports
            "arquivo_pdf": result.get("arquivo_pdf"),
            "arquivo_docx": result.get("arquivo_docx"),
            # Errors
            "erros": result.get("erros", []),
            # Timing
            "duracao_segundos": round(elapsed, 1),
            "timestamp": datetime.now().isoformat(),
        }

        # Move report files to per-participant result directory
        for key in ["arquivo_pdf", "arquivo_docx"]:
            src_path = result.get(key)
            if src_path and Path(src_path).exists():
                dest = output_dir / f"{safe_filename(entry)}.{key.split('_')[1]}"
                Path(src_path).replace(dest)  # replace() overwrites if exists
                scores[key] = str(dest)
                logger.info("Report saved", file=str(dest))

        status = "PASS" if not scores["erros"] else "WARN"
        logger.info(
            f"Completed [{status}]",
            entry_id=entry_id,
            score_original=scores["pontuacao_original"],
            score_final=scores["pontuacao_final"],
            iterations=scores["iteracoes"],
            duration=format_duration(elapsed),
        )

        return scores

    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(
            "Pipeline failed",
            entry_id=entry_id,
            error=str(e),
            duration=format_duration(elapsed),
        )
        traceback.print_exc()

        return {
            "entry_id": entry_id,
            "participant": entry.participant,
            "llm": entry.llm,
            "prompt_type": entry.prompt_type,
            "word_count": entry.word_count,
            "source_file": entry.source_file,
            "pontuacao_original": 0,
            "pontuacao_final": 0,
            "aprovado": False,
            "iteracoes": 0,
            "erros": [str(e), traceback.format_exc()],
            "duracao_segundos": round(elapsed, 1),
            "timestamp": datetime.now().isoformat(),
            "failed": True,
        }


async def run_batch(
    chamada_id: int,
    skip_rewrite: bool = False,
    filter_participant: str | None = None,
    filter_llm: str | None = None,
    filter_prompt: str | None = None,
    delay_between: float = 2.0,
    retry_failed: bool = False,
) -> int:
    """Run the full batch evaluation pipeline.

    Args:
        chamada_id: Public call ID to score against.
        skip_rewrite: If True, set threshold to 0 (everything passes, no rewrite).
        filter_participant: Only process this participant (optional).
        filter_llm: Only process this LLM (optional).
        filter_prompt: Only process this prompt type (optional).
        delay_between: Seconds to wait between proposals (API rate limiting).
        retry_failed: If True, only re-run entries that had errors or score=0.

    Returns:
        Exit code (0 = success, 1 = errors).
    """
    print("\n" + "=" * 70)
    print("  BATCH EVALUATION PIPELINE")
    print(f"  Chamada ID: {chamada_id}")
    print(f"  Rewriting: {'DISABLED' if skip_rewrite else 'ENABLED (all proposals)'}")
    if retry_failed:
        print("  Mode: RETRY FAILED ONLY")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Set threshold
    if skip_rewrite:
        limiar = 0.0  # Everything "passes", no rewriting triggered
        max_iter = 0
    else:
        limiar = FORCE_REWRITE_THRESHOLD  # Force all proposals through rewriting
        max_iter = MAX_REWRITE_ITERATIONS

    # Parse proposals
    entries = parse_proposals_directory(PROPOSALS_DIR)

    if not entries:
        print("\n  ERROR: No proposals found!")
        return 1

    # Apply filters
    if filter_participant:
        entries = [e for e in entries if e.participant == filter_participant.lower()]
    if filter_llm:
        entries = [e for e in entries if e.llm == filter_llm.lower()]
    if filter_prompt:
        pt = filter_prompt.lower()
        if not pt.startswith("prompt_"):
            pt = f"prompt_{pt}"
        entries = [e for e in entries if e.prompt_type == pt]

    if not entries:
        print("\n  ERROR: No proposals match the provided filters!")
        return 1

    # ------------------------------------------------------------------
    # Retry-failed mode: load existing results, skip successful entries
    # ------------------------------------------------------------------
    existing_results: dict[str, dict] = {}
    if retry_failed and RAW_SCORES_FILE.exists():
        prev = json.loads(RAW_SCORES_FILE.read_text(encoding="utf-8"))
        existing_results = {r["entry_id"]: r for r in prev}
        failed_ids = {
            eid
            for eid, r in existing_results.items()
            if r.get("pontuacao_final", 0) == 0 or r.get("erros")
        }
        entries = [e for e in entries if e.entry_id in failed_ids]
        if not entries:
            print("\n  All entries already succeeded — nothing to retry.")
            return 0
        print(f"\n  Retrying {len(entries)} failed entries:")
        for e in entries:
            print(f"    - {e.entry_id}")

    print(f"\n  Proposals to evaluate: {len(entries)}")
    for e in entries:
        print(f"    - {e.entry_id} ({e.word_count} words)")

    ensure_results_dirs()

    # Run each proposal
    all_results: list[dict] = []
    total = len(entries)
    failed = 0
    batch_start = time.time()

    for i, entry in enumerate(entries, 1):
        print(f"\n{'='*70}")
        print(f"  [{i}/{total}] {entry.entry_id}")
        print(f"  Participant: {entry.participant} | LLM: {entry.llm} | Prompt: {entry.prompt_type}")
        print(f"  Words: {entry.word_count} | Source: {entry.source_file}")
        print(f"{'='*70}")

        output_dir = RESULTS_DIR / entry.participant
        result = await run_single_proposal(
            entry=entry,
            chamada_id=chamada_id,
            limiar=limiar,
            max_iteracoes=max_iter,
            output_dir=output_dir,
        )

        all_results.append(result)

        if result.get("failed"):
            failed += 1
            print(f"  FAILED: {result.get('erros', ['Unknown error'])[0]}")
        else:
            score_orig = result.get("pontuacao_original", 0)
            score_final = result.get("pontuacao_final", 0)
            iters = result.get("iteracoes", 0)
            delta = score_final - score_orig if score_orig > 0 else 0
            delta_str = f" (delta: +{delta:.1f})" if delta > 0 else ""
            print(f"  Score: {score_orig:.1f} -> {score_final:.1f}{delta_str} | Iterations: {iters}")
            print(f"  Innovation: {result.get('classificacao_inovacao', 'N/A')}")
            if result.get("arquivo_pdf"):
                print(f"  Report: {result['arquivo_pdf']}")

        # Save intermediate results (crash safety)
        # In retry mode, merge with existing successful results
        if existing_results:
            merged = dict(existing_results)  # start with all existing
            for r in all_results:
                merged[r["entry_id"]] = r  # overwrite retried entries
            _save_results(list(merged.values()))
        else:
            _save_results(all_results)

        # Rate limiting delay
        if i < total:
            print(f"\n  Waiting {delay_between}s before next proposal...")
            await asyncio.sleep(delay_between)

    batch_elapsed = time.time() - batch_start

    # Final summary
    _print_batch_summary(all_results, batch_elapsed, failed)

    return 0 if failed == 0 else 1


def _save_results(results: list[dict]) -> None:
    """Save results to JSON (atomic write via temp file)."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RAW_SCORES_FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)
    tmp.replace(RAW_SCORES_FILE)


def _print_batch_summary(results: list[dict], elapsed: float, failed: int) -> None:
    """Print final batch summary statistics."""
    total = len(results)
    successful = [r for r in results if not r.get("failed")]

    print(f"\n\n{'='*70}")
    print(f"  BATCH EVALUATION COMPLETE")
    print(f"{'='*70}")
    print(f"  Total proposals:   {total}")
    print(f"  Successful:        {len(successful)}")
    print(f"  Failed:            {failed}")
    print(f"  Duration:          {format_duration(elapsed)}")
    print(f"  Results saved to:  {RAW_SCORES_FILE}")

    if successful:
        # Score statistics
        orig_scores = [r["pontuacao_original"] for r in successful if r.get("pontuacao_original", 0) > 0]
        final_scores = [r["pontuacao_final"] for r in successful if r.get("pontuacao_final", 0) > 0]

        if orig_scores:
            avg_orig = sum(orig_scores) / len(orig_scores)
            avg_final = sum(final_scores) / len(final_scores) if final_scores else 0
            print(f"\n  Average original score:  {avg_orig:.1f}")
            print(f"  Average final score:     {avg_final:.1f}")
            print(f"  Average delta:           {avg_final - avg_orig:+.1f}")

        # By prompt type
        for pt in ["prompt_a", "prompt_b"]:
            pt_results = [r for r in successful if r["prompt_type"] == pt]
            if pt_results:
                pt_scores = [r["pontuacao_final"] for r in pt_results if r.get("pontuacao_final", 0) > 0]
                if pt_scores:
                    label = "Prompt A (Novel)" if pt == "prompt_a" else "Prompt B (Copycat)"
                    print(f"\n  {label}:")
                    print(f"    Mean score: {sum(pt_scores)/len(pt_scores):.1f}")
                    innovations = [r.get("classificacao_inovacao", "N/A") for r in pt_results]
                    for cls in ["Original", "Evolucao", "Variacao", "Duplicata"]:
                        count = sum(1 for i in innovations if i == cls)
                        if count:
                            print(f"    {cls}: {count}/{len(pt_results)}")

        # By LLM
        for llm in ["chatgpt", "claude", "gemini"]:
            llm_results = [r for r in successful if r["llm"] == llm]
            if llm_results:
                llm_scores = [r["pontuacao_final"] for r in llm_results if r.get("pontuacao_final", 0) > 0]
                if llm_scores:
                    print(f"\n  {llm.upper()}:")
                    print(f"    Mean score: {sum(llm_scores)/len(llm_scores):.1f}")
                    print(f"    Proposals: {len(llm_results)}")

    print(f"\n{'='*70}")


# ==============================================================================
# CLI
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Batch Evaluation Runner for Multi-Agent Experiment",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python eval/run_eval_batch.py --dry-run                    # Parse only
  python eval/run_eval_batch.py --chamada-id 3               # Full run
  python eval/run_eval_batch.py --chamada-id 3 --skip-rewrite  # Score only
  python eval/run_eval_batch.py --chamada-id 3 --participant participant_1  # One person
  python eval/run_eval_batch.py --chamada-id 3 --llm chatgpt       # One LLM
  python eval/run_eval_batch.py --chamada-id 3 --prompt a          # One prompt
        """
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse proposals and display metadata without scoring",
    )
    parser.add_argument(
        "--chamada-id",
        type=int,
        help="Public call ID to score against (required for full run)",
    )
    parser.add_argument(
        "--skip-rewrite",
        action="store_true",
        help="Score only, do not run the rewriting loop",
    )
    parser.add_argument(
        "--participant",
        type=str,
        help="Filter: only evaluate this participant",
    )
    parser.add_argument(
        "--llm",
        type=str,
        choices=["chatgpt", "claude", "gemini"],
        help="Filter: only evaluate proposals from this LLM",
    )
    parser.add_argument(
        "--prompt",
        type=str,
        choices=["a", "b", "prompt_a", "prompt_b"],
        help="Filter: only evaluate this prompt type",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Seconds between API calls (rate limiting). Default: 2.0",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="Only re-run entries that had score=0 or errors, merge with existing results",
    )

    args = parser.parse_args()

    if args.dry_run:
        return run_dry_run()

    if not args.chamada_id:
        parser.error("--chamada-id is required for full evaluation runs")
        return 1

    return asyncio.run(
        run_batch(
            chamada_id=args.chamada_id,
            skip_rewrite=args.skip_rewrite,
            filter_participant=args.participant,
            filter_llm=args.llm,
            filter_prompt=args.prompt,
            delay_between=args.delay,
            retry_failed=args.retry_failed,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
