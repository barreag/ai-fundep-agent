"""
Experiment Summary Report Generator.

Reads raw_scores.json from the batch evaluation run and generates:
1. Score matrix (participant x LLM x prompt)
2. LLM comparison (aggregate by LLM)
3. Participant variability (aggregate by participant)
4. Multi-agent value (delta original vs rewritten)
5. Innovation classification distribution
6. PDF summary report

Usage:
    python eval/generate_summary.py                    # From raw_scores.json
    python eval/generate_summary.py --input path.json  # Custom input
"""

import argparse
import json
import sys
import statistics
from datetime import datetime
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import structlog
logger = structlog.get_logger(__name__)

RESULTS_DIR = PROJECT_ROOT / "eval" / "results"
RAW_SCORES_FILE = RESULTS_DIR / "raw_scores.json"


# ==============================================================================
# Data Loading
# ==============================================================================

def load_results(filepath: Path) -> list[dict]:
    """Load raw scores from JSON."""
    if not filepath.exists():
        raise FileNotFoundError(f"Results file not found: {filepath}")
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def filter_successful(results: list[dict]) -> list[dict]:
    """Filter out failed runs."""
    return [r for r in results if not r.get("failed", False)]


# ==============================================================================
# Analysis Tables
# ==============================================================================

def _eligibility_label(result: dict) -> str:
    status = result.get("elegibilidade", {}).get("status")
    if status:
        return {
            "elegivel": "Eligible",
            "inelegivel": "Ineligible",
            "revisao_humana": "Human review",
        }.get(status, "Unknown")
    if "pontos_elegibilidade" in result:
        return f"{result['pontos_elegibilidade']:.1f}/25 (legacy)"
    return "Unknown"


def build_score_matrix(results: list[dict]) -> dict:
    """
    Table 1: Score matrix.
    Rows = (participant, llm), Columns = (prompt_a score, prompt_b score, etc.)
    """
    matrix = {}
    for r in results:
        key = (r["participant"], r["llm"])
        if key not in matrix:
            matrix[key] = {}
        matrix[key][r["prompt_type"]] = {
            "original": r.get("pontuacao_original", 0),
            "final": r.get("pontuacao_final", 0),
            "delta": r.get("pontuacao_final", 0) - r.get("pontuacao_original", 0),
            "iterations": r.get("iteracoes", 0),
            "innovation": r.get("classificacao_inovacao", "N/A"),
            "alinhamento": r.get("pontos_alinhamento", 0),
            "conformidade": r.get("pontos_conformidade", 0),
            "inovacao": r.get("pontos_inovacao", 0),
            "elegibilidade": _eligibility_label(r),
        }
    return matrix


def build_llm_comparison(results: list[dict]) -> dict:
    """
    Table 2: Aggregate scores by LLM.
    """
    by_llm = defaultdict(list)
    for r in results:
        by_llm[r["llm"]].append(r)

    comparison = {}
    for llm, entries in sorted(by_llm.items()):
        orig_scores = [e.get("pontuacao_original", 0) for e in entries]
        final_scores = [e.get("pontuacao_final", 0) for e in entries]
        deltas = [f - o for o, f in zip(orig_scores, final_scores)]

        # By prompt type
        prompt_a = [e for e in entries if e["prompt_type"] == "prompt_a"]
        prompt_b = [e for e in entries if e["prompt_type"] == "prompt_b"]

        comparison[llm] = {
            "count": len(entries),
            "original_mean": _safe_mean(orig_scores),
            "original_std": _safe_std(orig_scores),
            "final_mean": _safe_mean(final_scores),
            "final_std": _safe_std(final_scores),
            "delta_mean": _safe_mean(deltas),
            "prompt_a_original_mean": _safe_mean([e.get("pontuacao_original", 0) for e in prompt_a]),
            "prompt_a_final_mean": _safe_mean([e.get("pontuacao_final", 0) for e in prompt_a]),
            "prompt_b_original_mean": _safe_mean([e.get("pontuacao_original", 0) for e in prompt_b]),
            "prompt_b_final_mean": _safe_mean([e.get("pontuacao_final", 0) for e in prompt_b]),
        }

    return comparison


def build_participant_variability(results: list[dict]) -> dict:
    """
    Table 3: Aggregate scores by participant.
    Shows whether same prompt + same LLM yields different scores across users.
    """
    by_participant = defaultdict(list)
    for r in results:
        by_participant[r["participant"]].append(r)

    variability = {}
    for participant, entries in sorted(by_participant.items()):
        orig_scores = [e.get("pontuacao_original", 0) for e in entries]
        final_scores = [e.get("pontuacao_final", 0) for e in entries]
        deltas = [f - o for o, f in zip(orig_scores, final_scores)]

        variability[participant] = {
            "count": len(entries),
            "llms_used": sorted({e["llm"] for e in entries}),
            "original_mean": _safe_mean(orig_scores),
            "original_std": _safe_std(orig_scores),
            "final_mean": _safe_mean(final_scores),
            "final_std": _safe_std(final_scores),
            "delta_mean": _safe_mean(deltas),
            "max_improvement": max(deltas) if deltas else 0,
        }

    return variability


def build_multiagent_value(results: list[dict]) -> dict:
    """
    Table 4: Multi-agent rewriting value analysis.
    Delta between original and rewritten scores.
    """
    rewritten = [r for r in results if r.get("reescrito", False)]
    all_deltas = [
        r.get("pontuacao_final", 0) - r.get("pontuacao_original", 0)
        for r in results if r.get("pontuacao_original", 0) > 0
    ]

    improved = [d for d in all_deltas if d > 0]
    unchanged = [d for d in all_deltas if d == 0]
    degraded = [d for d in all_deltas if d < 0]

    return {
        "total_proposals": len(results),
        "rewritten_count": len(rewritten),
        "improved_count": len(improved),
        "unchanged_count": len(unchanged),
        "degraded_count": len(degraded),
        "mean_delta": _safe_mean(all_deltas),
        "max_improvement": max(all_deltas) if all_deltas else 0,
        "max_degradation": min(all_deltas) if all_deltas else 0,
        "pct_improved": (len(improved) / len(all_deltas) * 100) if all_deltas else 0,
        "mean_improvement": _safe_mean(improved) if improved else 0,
    }


def build_innovation_distribution(results: list[dict]) -> dict:
    """
    Table 5: Innovation classification distribution.
    Expected: Prompt A = Original, Prompt B = Variacao/Duplicata.
    """
    distribution = defaultdict(lambda: defaultdict(int))
    detail = []

    for r in results:
        cls = r.get("classificacao_inovacao", "N/A")
        pt = r["prompt_type"]
        distribution[pt][cls] += 1
        detail.append({
            "entry_id": r.get("entry_id", f"{r['participant']}_{r['llm']}_{r['prompt_type']}"),
            "prompt_type": pt,
            "classification": cls,
            "innovation_score": r.get("pontos_inovacao", 0),
        })

    return {
        "distribution": dict(distribution),
        "detail": detail,
    }


def _safe_mean(values: list[float]) -> float:
    """Mean that handles empty lists."""
    return round(statistics.mean(values), 2) if values else 0.0


def _safe_std(values: list[float]) -> float:
    """Std deviation that handles small lists."""
    if len(values) < 2:
        return 0.0
    return round(statistics.stdev(values), 2)


# ==============================================================================
# Report Generation
# ==============================================================================

def _text_score_matrix_rows(matrix: dict) -> list[str]:
    """Build text rows for the score matrix table."""
    rows: list[str] = []
    for (participant, llm), prompts in sorted(matrix.items()):
        a = prompts.get("prompt_a", {})
        b = prompts.get("prompt_b", {})
        row = f"  {participant:<12} {llm:<10}"
        row += (
            f" {a['original']:>7.1f} {a['final']:>8.1f} {a['delta']:>+8.1f}"
            if a
            else f" {'---':>7} {'---':>8} {'---':>8}"
        )
        row += (
            f" {b['original']:>7.1f} {b['final']:>8.1f} {b['delta']:>+8.1f}"
            if b
            else f" {'---':>7} {'---':>8} {'---':>8}"
        )
        rows.append(row)
    return rows


def _text_innovation_section(innovation: dict) -> list[str]:
    """Build text lines for the innovation classification section."""
    lines: list[str] = []
    for pt, classes in innovation["distribution"].items():
        label = "Prompt A (Novel)" if pt == "prompt_a" else "Prompt B (Copycat)"
        lines.append(f"\n  {label}:")
        for cls, count in sorted(classes.items()):
            lines.append(f"    {cls:<15} {count}")

    lines.append("\n  Detail:")
    lines.append(f"  {'Entry ID':<40} {'Prompt':>9} {'Class':<15} {'B2 pts':>7}")
    lines.append(f"  {'-'*40} {'-'*9} {'-'*15} {'-'*7}")
    for d in innovation["detail"]:
        pt_short = "A" if d["prompt_type"] == "prompt_a" else "B"
        lines.append(f"  {d['entry_id']:<40} {pt_short:>9} {d['classification']:<15} {d['innovation_score']:>7.1f}")
    return lines


def generate_text_report(results: list[dict]) -> str:
    """Generate a plain-text summary report."""
    successful = filter_successful(results)

    if not successful:
        return "No successful results to analyze."

    matrix = build_score_matrix(successful)
    llm_comp = build_llm_comparison(successful)
    participant_var = build_participant_variability(successful)
    multiagent = build_multiagent_value(successful)
    innovation = build_innovation_distribution(successful)

    lines = []
    w = lines.append  # shorthand

    w("=" * 80)
    w("  EXPERIMENT SUMMARY REPORT")
    w("  Multi-Agent Evaluation - Chamada 02/2025")
    w(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    w("=" * 80)

    # --- Table 1: Score Matrix ---
    w("\n" + "=" * 80)
    w("  TABLE 1: SCORE MATRIX")
    w("  Initial -> Final score per (participant, LLM, prompt)")
    w("-" * 80)

    header = f"  {'Participant':<12} {'LLM':<10}"
    header += f" {'A:Orig':>7} {'A:Final':>8} {'A:Delta':>8}"
    header += f" {'B:Orig':>7} {'B:Final':>8} {'B:Delta':>8}"
    w(header)
    w("-" * 80)

    for row in _text_score_matrix_rows(matrix):
        w(row)

    # --- Table 2: LLM Comparison ---
    w("\n" + "=" * 80)
    w("  TABLE 2: LLM COMPARISON (aggregate)")
    w("-" * 80)
    w(f"  {'LLM':<10} {'N':>3} {'Orig-M':>7} {'Orig-SD':>8} {'Final-M':>8} {'Final-SD':>9} {'Delta':>7}")
    w("-" * 80)

    for llm, stats in llm_comp.items():
        w(f"  {llm:<10} {stats['count']:>3} {stats['original_mean']:>7.1f} {stats['original_std']:>8.1f} {stats['final_mean']:>8.1f} {stats['final_std']:>9.1f} {stats['delta_mean']:>+7.1f}")

    # --- Table 3: Participant Variability ---
    w("\n" + "=" * 80)
    w("  TABLE 3: PARTICIPANT VARIABILITY")
    w("  Same prompt + LLM -> different scores across users?")
    w("-" * 80)
    w(f"  {'Participant':<12} {'N':>3} {'LLMs':>12} {'Orig-M':>7} {'Orig-SD':>8} {'Final-M':>8} {'Delta':>7} {'MaxImp':>7}")
    w("-" * 80)

    for participant, stats in participant_var.items():
        llms_str = ",".join(stats["llms_used"])
        w(f"  {participant:<12} {stats['count']:>3} {llms_str:>12} {stats['original_mean']:>7.1f} {stats['original_std']:>8.1f} {stats['final_mean']:>8.1f} {stats['delta_mean']:>+7.1f} {stats['max_improvement']:>+7.1f}")

    # --- Table 4: Multi-Agent Value ---
    w("\n" + "=" * 80)
    w("  TABLE 4: MULTI-AGENT SYSTEM VALUE")
    w("-" * 80)
    w(f"  Total proposals evaluated:    {multiagent['total_proposals']}")
    w(f"  Proposals rewritten:          {multiagent['rewritten_count']}")
    w(f"  Improved after rewrite:       {multiagent['improved_count']} ({multiagent['pct_improved']:.0f}%)")
    w(f"  Unchanged:                    {multiagent['unchanged_count']}")
    w(f"  Degraded:                     {multiagent['degraded_count']}")
    w(f"  Mean score improvement:       {multiagent['mean_delta']:+.1f} pts")
    w(f"  Max improvement:              {multiagent['max_improvement']:+.1f} pts")
    w(f"  Mean improvement (improved):  {multiagent['mean_improvement']:+.1f} pts")

    # --- Table 5: Innovation Classification ---
    w("\n" + "=" * 80)
    w("  TABLE 5: INNOVATION CLASSIFICATION (B2)")
    w("  Expected: Prompt A = Original, Prompt B = Variacao/Duplicata")
    w("-" * 80)

    for line in _text_innovation_section(innovation):
        w(line)

    # --- Component Breakdown ---
    w("\n" + "=" * 80)
    w("  TABLE 6: SCORE COMPONENT BREAKDOWN")
    w("-" * 80)
    w(f"  {'Entry ID':<35} {'A(35)':>6} {'B1(15)':>7} {'B2(25)':>7} {'Eligibility':>17} {'Score':>6}")
    w(f"  {'-'*35} {'-'*6} {'-'*7} {'-'*7} {'-'*17} {'-'*6}")

    for r in sorted(successful, key=lambda x: (x["prompt_type"], x["participant"], x["llm"])):
        entry_id = f"{r['participant']}_{r['llm']}_{r['prompt_type']}"
        w(f"  {entry_id:<35} {r.get('pontos_alinhamento',0):>6.1f} {r.get('pontos_conformidade',0):>7.1f} {r.get('pontos_inovacao',0):>7.1f} {_eligibility_label(r):>17} {r.get('pontuacao_final',0):>6.1f}")

    w("\n" + "=" * 80)

    return "\n".join(lines)


def _delta_css_class(value: float) -> str:
    """Return CSS class name based on delta sign."""
    if value > 0:
        return "positive"
    if value < 0:
        return "negative"
    return "neutral"


def _html_prompt_cells(prompt_data: dict | None) -> str:
    """Render HTML cells for a single prompt column (original/final/delta)."""
    if not prompt_data:
        return "<td>-</td><td>-</td><td>-</td>"
    delta_cls = _delta_css_class(prompt_data["delta"])
    return (
        f'<td>{prompt_data["original"]:.1f}</td>'
        f'<td>{prompt_data["final"]:.1f}</td>'
        f'<td class="{delta_cls}">{prompt_data["delta"]:+.1f}</td>'
    )


def _html_innovation_rows(innovation: dict) -> str:
    """Render HTML table rows for innovation detail."""
    _POSITIVE_CLASSES = {"Original", "Evolucao"}
    _NEGATIVE_CLASSES = {"Variacao", "Duplicata"}
    rows = ""
    for d in innovation["detail"]:
        pt_label = "A (Novel)" if d["prompt_type"] == "prompt_a" else "B (Copycat)"
        cls_class = ""
        if d["classification"] in _POSITIVE_CLASSES:
            cls_class = "positive"
        elif d["classification"] in _NEGATIVE_CLASSES:
            cls_class = "negative"
        rows += f"""
        <tr>
            <td>{d["entry_id"]}</td>
            <td>{pt_label}</td>
            <td class="{cls_class}">{d["classification"]}</td>
            <td>{d["innovation_score"]:.1f}</td>
        </tr>"""
    return rows


def generate_html_report(results: list[dict]) -> str:
    """Generate an HTML summary report for PDF conversion."""
    successful = filter_successful(results)
    matrix = build_score_matrix(successful)
    llm_comp = build_llm_comparison(successful)
    participant_var = build_participant_variability(successful)
    multiagent = build_multiagent_value(successful)
    innovation = build_innovation_distribution(successful)

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <title>Experiment Summary Report</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, sans-serif; max-width: 1100px; margin: 0 auto; padding: 20px; color: #333; font-size: 11px; }}
        h1 {{ color: #1a5f7a; border-bottom: 3px solid #1a5f7a; padding-bottom: 10px; font-size: 20px; }}
        h2 {{ color: #2c7da0; margin-top: 30px; font-size: 15px; }}
        table {{ width: 100%; border-collapse: collapse; margin: 15px 0; font-size: 10px; }}
        th, td {{ border: 1px solid #ddd; padding: 6px 8px; text-align: center; }}
        th {{ background: #2c7da0; color: white; }}
        tr:nth-child(even) {{ background: #f5f5f5; }}
        .stat-box {{ display: inline-block; background: #f0f8ff; border: 1px solid #2c7da0; border-radius: 8px; padding: 12px 20px; margin: 5px; text-align: center; min-width: 120px; }}
        .stat-value {{ font-size: 24px; font-weight: bold; color: #1a5f7a; }}
        .stat-label {{ font-size: 10px; color: #666; }}
        .positive {{ color: #27ae60; font-weight: bold; }}
        .negative {{ color: #e74c3c; font-weight: bold; }}
        .neutral {{ color: #95a5a6; }}
        .footer {{ margin-top: 40px; padding-top: 10px; border-top: 1px solid #ddd; font-size: 10px; color: #888; }}
    </style>
</head>
<body>
    <h1>Experiment Summary Report</h1>
    <p><strong>Multi-Agent Evaluation - Chamada 02/2025</strong></p>
    <p>Generated: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}</p>

    <div style="text-align: center; margin: 20px 0;">
        <div class="stat-box">
            <div class="stat-value">{len(successful)}</div>
            <div class="stat-label">Proposals Evaluated</div>
        </div>
        <div class="stat-box">
            <div class="stat-value">{multiagent['pct_improved']:.0f}%</div>
            <div class="stat-label">Improved by Rewriting</div>
        </div>
        <div class="stat-box">
            <div class="stat-value">{multiagent['mean_delta']:+.1f}</div>
            <div class="stat-label">Mean Score Delta</div>
        </div>
        <div class="stat-box">
            <div class="stat-value">{multiagent['max_improvement']:+.1f}</div>
            <div class="stat-label">Max Improvement</div>
        </div>
    </div>

    <h2>1. Score Matrix (Initial / Final per Entry)</h2>
    <table>
        <tr>
            <th>Participant</th><th>LLM</th>
            <th>A: Original</th><th>A: Final</th><th>A: Delta</th>
            <th>B: Original</th><th>B: Final</th><th>B: Delta</th>
        </tr>"""

    for (participant, llm), prompts in sorted(matrix.items()):
        a = prompts.get("prompt_a", {})
        b = prompts.get("prompt_b", {})
        html += f"""
        <tr>
            <td>{participant}</td><td>{llm}</td>"""
        html += _html_prompt_cells(a)
        html += _html_prompt_cells(b)
        html += "</tr>"

    html += """
    </table>

    <h2>2. LLM Comparison (Aggregate)</h2>
    <table>
        <tr>
            <th>LLM</th><th>N</th>
            <th>Original Mean</th><th>Original SD</th>
            <th>Final Mean</th><th>Final SD</th>
            <th>Mean Delta</th>
        </tr>"""

    for llm, stats in llm_comp.items():
        delta_cls = _delta_css_class(stats["delta_mean"])
        html += f"""
        <tr>
            <td><strong>{llm.upper()}</strong></td>
            <td>{stats["count"]}</td>
            <td>{stats["original_mean"]:.1f}</td><td>{stats["original_std"]:.1f}</td>
            <td>{stats["final_mean"]:.1f}</td><td>{stats["final_std"]:.1f}</td>
            <td class="{delta_cls}">{stats["delta_mean"]:+.1f}</td>
        </tr>"""

    html += """
    </table>

    <h2>3. Participant Variability</h2>
    <table>
        <tr>
            <th>Participant</th><th>N</th><th>LLMs Used</th>
            <th>Original Mean</th><th>Original SD</th>
            <th>Final Mean</th><th>Mean Delta</th><th>Max Improvement</th>
        </tr>"""

    for participant, stats in participant_var.items():
        html += f"""
        <tr>
            <td><strong>{participant}</strong></td>
            <td>{stats["count"]}</td>
            <td>{", ".join(stats["llms_used"])}</td>
            <td>{stats["original_mean"]:.1f}</td><td>{stats["original_std"]:.1f}</td>
            <td>{stats["final_mean"]:.1f}</td>
            <td class="{_delta_css_class(stats["delta_mean"])}">{stats["delta_mean"]:+.1f}</td>
            <td class="positive">{stats["max_improvement"]:+.1f}</td>
        </tr>"""

    html += """
    </table>

    <h2>4. Multi-Agent Rewriting Value</h2>
    <table>
        <tr><th>Metric</th><th>Value</th></tr>"""

    html += f"""
        <tr><td>Proposals rewritten</td><td>{multiagent['rewritten_count']}</td></tr>
        <tr><td>Improved after rewrite</td><td class="positive">{multiagent['improved_count']} ({multiagent['pct_improved']:.0f}%)</td></tr>
        <tr><td>Unchanged</td><td>{multiagent['unchanged_count']}</td></tr>
        <tr><td>Degraded</td><td class="negative">{multiagent['degraded_count']}</td></tr>
        <tr><td>Mean score improvement</td><td class="positive">{multiagent['mean_delta']:+.1f} pts</td></tr>
        <tr><td>Max improvement</td><td class="positive">{multiagent['max_improvement']:+.1f} pts</td></tr>
    </table>

    <h2>5. Innovation Classification (B2 Component)</h2>
    <p>Expected: Prompt A (Novel) = Original | Prompt B (Copycat) = Variacao/Duplicata</p>
    <table>
        <tr><th>Entry ID</th><th>Prompt</th><th>Classification</th><th>B2 Points (/25)</th></tr>"""

    html += _html_innovation_rows(innovation)

    html += """
    </table>

    <h2>6. Score Component Breakdown</h2>
    <table>
        <tr>
            <th>Entry ID</th>
            <th>A: Alignment (/35)</th>
            <th>B1: Structure (/15)</th>
            <th>B2: Innovation (/25)</th>
            <th>Eligibility</th>
            <th>Total (/100)</th>
        </tr>"""

    for r in sorted(successful, key=lambda x: (x["prompt_type"], x["participant"], x["llm"])):
        entry_id = f"{r['participant']}_{r['llm']}_{r['prompt_type']}"
        html += f"""
        <tr>
            <td>{entry_id}</td>
            <td>{r.get('pontos_alinhamento', 0):.1f}</td>
            <td>{r.get('pontos_conformidade', 0):.1f}</td>
            <td>{r.get('pontos_inovacao', 0):.1f}</td>
            <td>{_eligibility_label(r)}</td>
            <td><strong>{r.get('pontuacao_final', 0):.1f}</strong></td>
        </tr>"""

    html += f"""
    </table>

    <div class="footer">
        <p>Report generated by Fundep Score Ideation - Evaluation Module</p>
        <p>{datetime.now().strftime('%d/%m/%Y %H:%M:%S')}</p>
    </div>
</body>
</html>"""

    return html


def generate_pdf_report(results: list[dict], output_path: Path) -> Path:
    """Generate a PDF summary from the HTML report using xhtml2pdf."""
    try:
        from xhtml2pdf import pisa
    except ImportError:
        logger.warning("xhtml2pdf not installed. Saving HTML instead.")
        html_path = output_path.with_suffix(".html")
        html_content = generate_html_report(results)
        html_path.write_text(html_content, encoding="utf-8")
        logger.info(f"HTML report saved: {html_path}")
        return html_path

    html_content = generate_html_report(results)
    with open(output_path, "wb") as f:
        status = pisa.CreatePDF(html_content, dest=f, encoding="utf-8")
    if status.err:
        logger.warning(f"PDF generation had errors: {status.err}")
    else:
        logger.info(f"PDF report saved: {output_path}")
    return output_path


def generate_full_report(input_file: Path = None) -> dict[str, Path]:
    """Generate all report formats and save.

    Returns:
        Dict of format -> filepath.
    """
    input_file = input_file or RAW_SCORES_FILE
    results = load_results(input_file)
    successful = filter_successful(results)

    if not successful:
        print("No successful results to analyze.")
        return {}

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {}

    # 1. Text report
    text_report = generate_text_report(results)
    text_path = RESULTS_DIR / "experiment_summary.txt"
    text_path.write_text(text_report, encoding="utf-8")
    outputs["txt"] = text_path
    print(text_report)

    # 2. HTML report
    html_content = generate_html_report(results)
    html_path = RESULTS_DIR / "experiment_summary.html"
    html_path.write_text(html_content, encoding="utf-8")
    outputs["html"] = html_path

    # 3. PDF report
    pdf_path = RESULTS_DIR / "experiment_summary.pdf"
    try:
        generate_pdf_report(results, pdf_path)
        outputs["pdf"] = pdf_path
    except Exception as e:
        logger.warning(f"PDF generation failed: {e}")

    # 4. Structured JSON analysis
    analysis = {
        "generated_at": datetime.now().isoformat(),
        "total_proposals": len(results),
        "successful": len(successful),
        "failed": len(results) - len(successful),
        "score_matrix": {
            f"{k[0]}_{k[1]}": v
            for k, v in build_score_matrix(successful).items()
        },
        "llm_comparison": build_llm_comparison(successful),
        "participant_variability": build_participant_variability(successful),
        "multiagent_value": build_multiagent_value(successful),
        "innovation_distribution": build_innovation_distribution(successful),
    }
    analysis_path = RESULTS_DIR / "experiment_analysis.json"
    with open(analysis_path, "w", encoding="utf-8") as f:
        json.dump(analysis, f, indent=2, ensure_ascii=False, default=str)
    outputs["json"] = analysis_path

    print("\nReports saved:")
    for fmt, path in outputs.items():
        print(f"  [{fmt.upper()}] {path}")

    return outputs


# ==============================================================================
# CLI
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Generate experiment summary report from batch evaluation results",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=RAW_SCORES_FILE,
        help=f"Path to raw_scores.json (default: {RAW_SCORES_FILE})",
    )

    args = parser.parse_args()
    generate_full_report(args.input)


if __name__ == "__main__":
    main()
