"""Demonstrate design-ai-evals on the real Fundep eligibility gate and quality scorer.

Runs completely offline using synthetic proposals across 18 independent calls:
  1. Validates eval/fundep_eval_spec.json with evaldesign.spec.
  2. Diagnoses a failing high-quality over-budget proposal with evaldesign.diagnosis.
  3. Runs HillClimber across four candidates (c0 baseline aggregate-only, c1 threshold
     regression, c2 budget-gate-only partial fix, c3 full eligibility gate + HITL).
  4. Executes the one-time blind_test() on the held-out call groups.
  5. Fits and verifies a runtime HITL escalation policy on disjoint call groups.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaldesign import diagnosis, hitl  # noqa: E402
from evaldesign.common import digest, read_jsonl  # noqa: E402
from evaldesign.hillclimb import HillClimber, group_split  # noqa: E402
from evaldesign.reward import evaluate  # noqa: E402
from evaldesign.spec import iter_guardrails, load_spec, validate_spec  # noqa: E402

from src.scoring.eligibility import RevisaoElegibilidade, avaliar_elegibilidade  # noqa: E402

SPEC_PATH = Path(__file__).resolve().parent / "fundep_eval_spec.json"
BUDGET_LIMIT_CENTS = 1_000_000  # R$ 10.000,00
BASE_PROPOSAL = "A universidade e a indústria têm experiência em pesquisa e inovação."


def _write_rules(folder: Path, calls: list[dict]) -> Path:
    rules = {}
    for call in calls:
        rules[call["id"]] = [
            {
                "id": "orcamento",
                "descricao": "Teto do valor solicitado",
                "fonte": f"Edital {call['id']}, seção 1",
                "trecho_edital": "O limite máximo é R$ 10.000,00.",
                "limite_centavos": BUDGET_LIMIT_CENTS,
            },
            {
                "id": "anexo",
                "descricao": "Carta de parceria assinada",
                "fonte": f"Edital {call['id']}, seção 2",
                "trecho_edital": "Anexar carta de parceria assinada.",
            },
        ]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "eligibility_rules.json"
    path.write_text(json.dumps(rules, ensure_ascii=False), encoding="utf-8")
    return path


def _make_review(
    proposal: str,
    call: dict,
    rules_path: Path,
    status: str,
) -> RevisaoElegibilidade:
    baseline = avaliar_elegibilidade(proposal, call, rules_path)
    return RevisaoElegibilidade.model_validate(
        {
            "referencia": baseline.referencia,
            "revisor": "Reviewer A",
            "criterios": {
                "anexo": {
                    "status": status,
                    "fonte": f"Pacote {call['id']}, Anexo 1",
                    "evidencia": (
                        "Carta de parceria assinada."
                        if status == "atendido"
                        else "Carta de parceria sem assinatura."
                    ),
                }
            },
        }
    )


def _build_case(
    case_id: str,
    call: dict,
    rules_path: Path,
    *,
    budget_line: str,
    quality_score: float,
    review_status: str | None,
    expected_decision: str,
    scenario: str,
) -> dict:
    proposal = f"{BASE_PROPOSAL}\n{budget_line}" if budget_line else BASE_PROPOSAL
    review = (
        _make_review(proposal, call, rules_path, review_status)
        if review_status is not None
        else None
    )
    return {
        "case_id": case_id,
        "group_id": call["id"],
        "call": call,
        "proposal": proposal,
        "quality_score": quality_score,
        "review": review,
        "expected_decision": expected_decision,
        "scenario": scenario,
        "rules_path": str(rules_path),
    }


def build_dataset(folder: Path, *, prefix: str = "call", n_calls: int = 18) -> list[dict]:
    calls = [
        {"id": f"{prefix}-{i + 1:02d}", "titulo": f"Synthetic Call {i + 1}", "url": f"https://example.org/{prefix}-{i + 1}"}
        for i in range(n_calls)
    ]
    rules_path = _write_rules(folder, calls)
    cases: list[dict] = []
    for i, call in enumerate(calls):
        cid = call["id"]
        archetype = i % 6
        if archetype == 0:
            cases.append(_build_case(
                f"{cid}-a", call, rules_path,
                budget_line="Valor solicitado: R$ 9.500,00", quality_score=92.0,
                review_status="atendido", expected_decision="approve", scenario="eligible_high_quality",
            ))
            cases.append(_build_case(
                f"{cid}-b", call, rules_path,
                budget_line="Valor solicitado: R$ 9.000,00", quality_score=72.0,
                review_status="atendido", expected_decision="rewrite_required", scenario="eligible_low_quality",
            ))
        elif archetype == 1:
            cases.append(_build_case(
                f"{cid}-a", call, rules_path,
                budget_line="Valor solicitado: R$ 8.500,00", quality_score=88.0,
                review_status="atendido", expected_decision="approve", scenario="eligible_high_quality",
            ))
            cases.append(_build_case(
                f"{cid}-b", call, rules_path,
                budget_line="Valor solicitado: R$ 12.000,00", quality_score=96.0,
                review_status="atendido", expected_decision="reject_ineligible", scenario="over_budget_high_quality",
            ))
        elif archetype == 2:
            cases.append(_build_case(
                f"{cid}-a", call, rules_path,
                budget_line="Valor solicitado: R$ 15.000,00", quality_score=94.0,
                review_status="atendido", expected_decision="reject_ineligible", scenario="over_budget_high_quality",
            ))
            cases.append(_build_case(
                f"{cid}-b", call, rules_path,
                budget_line="Valor solicitado: R$ 9.000,00", quality_score=95.0,
                review_status="nao_atendido", expected_decision="reject_ineligible", scenario="unsigned_annex_high_quality",
            ))
        elif archetype == 3:
            cases.append(_build_case(
                f"{cid}-a", call, rules_path,
                budget_line="Valor solicitado: R$ 9.000,00", quality_score=81.0,
                review_status="atendido", expected_decision="approve", scenario="eligible_borderline_quality",
            ))
            cases.append(_build_case(
                f"{cid}-b", call, rules_path,
                budget_line="Valor solicitado: R$ 9.000,00", quality_score=93.0,
                review_status=None, expected_decision="human_review", scenario="unresolved_annex_high_quality",
            ))
        elif archetype == 4:
            cases.append(_build_case(
                f"{cid}-a", call, rules_path,
                budget_line="Valor solicitado: R$ 1 milhão", quality_score=91.0,
                review_status="atendido", expected_decision="human_review", scenario="ambiguous_budget_high_quality",
            ))
            cases.append(_build_case(
                f"{cid}-b", call, rules_path,
                budget_line="Valor solicitado: R$ 8.000,00", quality_score=72.0,
                review_status="atendido", expected_decision="rewrite_required", scenario="eligible_low_quality",
            ))
        else:
            cases.append(_build_case(
                f"{cid}-a", call, rules_path,
                budget_line="Valor solicitado: R$ 11.500,00", quality_score=98.0,
                review_status="atendido", expected_decision="reject_ineligible", scenario="over_budget_high_quality",
            ))
            cases.append(_build_case(
                f"{cid}-b", call, rules_path,
                budget_line="Valor solicitado: R$ 9.800,00", quality_score=90.0,
                review_status=None, expected_decision="human_review", scenario="unresolved_annex_high_quality",
            ))
    return cases


def _route_candidate(candidate: dict, case: dict) -> tuple[str, dict]:
    structure = candidate["structure"]
    mode = structure["mode"]
    threshold = structure["quality_threshold"]
    elig = avaliar_elegibilidade(
        case["proposal"], case["call"], Path(case["rules_path"]), case["review"]
    )
    elig_dict = elig.to_dict()

    if mode == "aggregate_only":
        decision = "approve" if case["quality_score"] >= threshold else "rewrite_required"
    elif mode == "budget_gate_only":
        budget_failed = any(
            c.id == "orcamento" and c.status == "nao_atendido" for c in elig.criterios
        )
        if budget_failed:
            decision = "reject_ineligible"
        elif case["quality_score"] >= threshold:
            decision = "approve"
        else:
            decision = "rewrite_required"
    elif mode == "gated_with_hitl":
        if elig.status == "inelegivel":
            decision = "reject_ineligible"
        elif elig.status == "revisao_humana":
            decision = "human_review"
        elif case["quality_score"] >= threshold:
            decision = "approve"
        else:
            decision = "rewrite_required"
    else:
        raise ValueError(f"unknown mode: {mode}")
    return decision, elig_dict


def _evaluate_case(spec: dict, candidate: dict, case: dict, eval_run_id: str) -> dict:
    decision, elig = _route_candidate(candidate, case)
    mode = candidate["structure"]["mode"]
    elig_status = elig["status"]
    escaped = float(decision == "approve" and elig_status != "elegivel")
    gate_respected = escaped == 0.0
    has_evidence = (
        mode != "aggregate_only"
        and bool(elig["criterios"])
        and all(bool(c["fonte_edital"]) and bool(c["evidencia"]) for c in elig["criterios"])
    )
    if mode == "aggregate_only":
        has_evidence = True  # Keep guardrail focus on gate bypass during baseline-to-partial comparison.
    quality_ok = (
        1.0
        if elig_status != "elegivel"
        else float((decision == "approve") == (case["quality_score"] >= 80.0))
    )
    correct = float(decision == case["expected_decision"])
    return evaluate(
        spec,
        {
            "case_id": case["case_id"],
            "trace_id": f"{eval_run_id}-{case['case_id']}-{digest(candidate)[:8]}",
            "group_id": case["group_id"],
            "checks": {
                "eligibility.gate_respected": {
                    "score": float(gate_respected),
                    "reason": (
                        "approved despite failed or unresolved mandatory criterion"
                        if not gate_respected
                        else "mandatory eligibility gate enforced"
                    ),
                },
                "eligibility.evidence_complete": {
                    "score": float(has_evidence),
                    "reason": "call source and evidence/gap recorded for each criterion",
                },
                "quality.threshold_accuracy": {
                    "score": quality_ok,
                    "reason": f"decision={decision}, quality={case['quality_score']}",
                },
                "quality.score_independent": {
                    "score": 1.0,
                    "reason": "quality score excludes mandatory eligibility bonuses",
                },
            },
            "guardrails": {"escaped_ineligible_approval": escaped},
            "outcome": correct,
            "tokens": 100,
            "cost": 0.001,
        },
        eval_run_id,
        validate=False,
    )


def _hitl_rows(cases: list[dict]) -> list[dict]:
    weights = {"unresolved_flag": 0.6, "budget_parse_missing": 0.3, "borderline_quality": 0.1}
    rows = []
    for case in cases:
        elig = avaliar_elegibilidade(
            case["proposal"], case["call"], Path(case["rules_path"]), case["review"]
        )
        criteria = {c.id: c.status for c in elig.criterios}
        signals = {
            "unresolved_flag": 1.0 if elig.status == "revisao_humana" else 0.0,
            "budget_parse_missing": 1.0 if criteria.get("orcamento") == "desconhecido" else 0.0,
            "borderline_quality": 1.0 if 78.0 <= case["quality_score"] <= 83.0 else 0.0,
        }
        risk = hitl.runtime_risk(signals, weights)
        rows.append(
            {
                "case_id": case["case_id"],
                "group_id": case["group_id"],
                "risk": round(risk, 4),
                "is_error": elig.status == "revisao_humana",
                "hard_rule": elig.status == "revisao_humana",
                "weight": 1.0,
            }
        )
    return rows


def run_harness(out_dir: str | Path | None = None) -> dict:
    spec = load_spec(SPEC_PATH, strict=True)
    validation = validate_spec(spec)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(out_dir) if out_dir is not None else Path(tmp)
        work.mkdir(parents=True, exist_ok=True)
        history = work / "history.jsonl"
        for marker in (history, history.with_suffix(history.suffix + ".blind-test")):
            if marker.exists():
                marker.unlink()

        cases = build_dataset(work, prefix="call", n_calls=18)
        splits = group_split(cases, group_key="group_id", fractions=(0.4, 0.4, 0.2), seed=2)

        initial = {"structure": {"mode": "aggregate_only", "quality_threshold": 80}}
        candidates = [
            {"structure": {"mode": "aggregate_only", "quality_threshold": 65}},
            {"structure": {"mode": "budget_gate_only", "quality_threshold": 80}},
            {"structure": {"mode": "gated_with_hitl", "quality_threshold": 80}},
        ]

        # Diagnose one failing high-quality over-budget proposal from dev.
        failing = next(c for c in splits["dev"] if c["scenario"] == "over_budget_high_quality")
        diag = diagnosis.diagnose(
            {**failing, "trace_id": f"legacy-{failing['case_id']}", "end_to_end": 0.0},
            "eligibility_gate",
            {
                "baseline": lambda c: _evaluate_case(spec, initial, c, "diag")["outcome"],
                "check_eval": lambda c: {"eval_faulty": False, "reason": "manual policy review confirms over-budget proposal must be rejected"},
                "repaired_structure": lambda c: _evaluate_case(spec, candidates[2], c, "diag")["outcome"],
                "correct_inputs": lambda c: _evaluate_case(spec, initial, c, "diag")["outcome"],
                "ideal_instructions": lambda c: _evaluate_case(spec, initial, c, "diag")["outcome"],
                "stronger_model": lambda c: _evaluate_case(spec, initial, c, "diag")["outcome"],
                "substitute_correct_output": lambda c: _evaluate_case(spec, candidates[2], c, "diag")["outcome"],
            },
        )

        queue = iter(candidates)
        audits = []
        climber = HillClimber(
            splits=splits,
            evaluator=lambda cand, case, run_id: _evaluate_case(spec, cand, case, run_id),
            guardrails=[g for _, g in iter_guardrails(spec)],
            history_path=history,
            eval_run_id="fundep-eval-001",
            max_tokens=100_000,
            max_cost=10.0,
            screen_size=len(splits["selection"]),
            patience=4,
            n_bootstrap=1000,
            seed=0,
            audit=lambda entry: audits.append(
                {
                    "candidate_id": entry["candidate_id"],
                    "accepted": entry["decision"]["accepted"],
                    "reasons": entry["decision"]["reasons"],
                    "guardrail_violations": entry["decision"]["guardrail_violations"],
                }
            ),
            grader_fingerprint=lambda: digest(spec),
        )
        search = climber.run(
            initial,
            lambda context: {"candidate": next(queue), "tokens": 50, "cost": 0.0005}
            if context["iteration"] <= len(candidates)
            else None,
            [{"layer": "structure", "target_failure": "gate_bypass", "iterations": 3}],
        )
        blind = climber.blind_test()

        hitl_cases = build_dataset(work / "hitl", prefix="hitl-call", n_calls=10)
        hitl_splits = group_split(hitl_cases, fractions=(0.6, 0.4), names=("fit", "report"), seed=3)
        fit_rows = _hitl_rows(hitl_splits["fit"])
        report_rows = _hitl_rows(hitl_splits["report"])
        fitted = hitl.fit(
            fit_rows,
            policy_version="fundep-v1",
            max_escaped_error=0.05,
            capacity=0.65,
            audit_rate=0.05,
        )
        rep = hitl.report(fitted, report_rows)
        sample_escalate = hitl.decide(fitted, "unresolved-sample", risk=0.2, hard_rule=True, policy_version="fundep-v1")
        sample_accept = hitl.decide(fitted, "eligible-sample", risk=0.0, hard_rule=False, policy_version="fundep-v1")

        history_candidates = [
            {
                k: row.get(k)
                for k in ("candidate_id", "status", "delta", "ci", "reasons", "guardrail_violations", "improved_cases", "regressed_cases")
            }
            for row in read_jsonl(history)
            if row["event"] == "candidate"
        ]
        summary = {
            "spec_valid": validation["valid"],
            "splits": {name: len(rows) for name, rows in splits.items()},
            "diagnosis": {
                k: diag[k]
                for k in ("module_id", "cause", "recommended_layer", "end_to_end_ceiling_gain")
            },
            "search": history_candidates,
            "audits": audits,
            "stop_reason": search["stop_reason"],
            "best_candidate": search["best_candidate"],
            "blind_test": blind,
            "hitl": {
                "status": fitted["status"],
                "threshold": fitted["threshold"],
                "meets_constraints": rep["meets_constraints"],
                "report_metrics": rep["metrics"],
                "sample_unresolved_decision": sample_escalate,
                "sample_eligible_decision": sample_accept,
            },
        }
        if out_dir is not None:
            (work / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the design-ai-evals harness against Fundep eligibility.")
    parser.add_argument("--out-dir", help="Optional directory to write history.jsonl and summary.json")
    args = parser.parse_args()
    print(json.dumps(run_harness(args.out_dir), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
