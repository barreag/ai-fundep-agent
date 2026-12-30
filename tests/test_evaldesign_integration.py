"""Integration tests running the packaged design-ai-evals toolkit on Fundep."""

import sys
from pathlib import Path

from evaldesign.spec import load_spec, validate_spec

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.run_evaldesign_harness import SPEC_PATH, run_harness  # noqa: E402


def test_fundep_eval_spec_is_strictly_valid():
    spec = load_spec(SPEC_PATH, strict=False)
    result = validate_spec(spec)
    assert result["valid"] is True
    assert result["errors"] == []


def test_evaldesign_catches_regression_and_promotes_gated_policy(tmp_path):
    summary = run_harness(tmp_path)

    assert summary["spec_valid"] is True
    assert summary["diagnosis"]["cause"] == "structure"
    assert summary["diagnosis"]["recommended_layer"] == "structure"
    assert summary["diagnosis"]["end_to_end_ceiling_gain"] == 1.0

    by_id = {row["candidate_id"]: row for row in summary["search"]}
    assert by_id["c1"]["status"] in {"early_stopped", "screen_rejected", "rejected"}

    assert by_id["c2"]["status"] == "rejected"
    assert any(
        v["guardrail_id"] == "escaped_ineligible_approval"
        for v in by_id["c2"]["guardrail_violations"]
    )

    assert by_id["c3"]["status"] == "accepted"
    assert summary["best_candidate"] == {"structure": {"mode": "gated_with_hitl", "quality_threshold": 80}}

    blind = summary["blind_test"]
    assert blind["comparison"]["accepted"] is True
    assert blind["comparison"]["delta"] > 0
    assert blind["comparison"]["ci"][0] > 0
    assert blind["final"]["guardrails"]["escaped_ineligible_approval"] == 0.0

    hitl_summary = summary["hitl"]
    assert hitl_summary["status"] == "ok"
    assert hitl_summary["meets_constraints"] is True
    assert hitl_summary["report_metrics"]["escaped_error_rate"] == 0.0
    assert hitl_summary["sample_unresolved_decision"] == {
        "action": "escalate",
        "reason": "hard_rule",
    }
