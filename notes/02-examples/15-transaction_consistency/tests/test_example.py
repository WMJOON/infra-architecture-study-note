import importlib.util
from pathlib import Path


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_15_tx", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_shacl_detects_all_three_structural_flaws_before_remediation():
    report = analyze.run_analysis()
    before = report["before_remediation"]

    assert before["shacl_conforms"] is False
    assert before["violation_count"] == 3
    violated_steps = {v["focus_node"] for v in before["violations"]}
    assert violated_steps == {
        "Step2_CancelOrder",
        "Step3_RefundPayment",
        "Step5_SendNotification",
    }


def test_shacl_passes_with_zero_violations_after_remediation():
    report = analyze.run_analysis()
    after = report["after_remediation"]

    assert after["shacl_conforms"] is True
    assert after["violation_count"] == 0
    assert after["step_count"] == 5


def test_deterministic_and_monte_carlo_agree_closely_before_remediation():
    report = analyze.run_analysis()
    det = report["before_remediation"]["deterministic"]["expected_incidents"]
    mc = report["before_remediation"]["monte_carlo"]["simulated_incidents"]

    # At N=100,000, Monte Carlo counts should be within 5% of analytical expected values
    for key in ("duplicate_refund", "orphan_cancelled_order", "missed_notification_cs"):
        assert det[key] > 0
        rel_err = abs(mc[key] - det[key]) / det[key]
        assert rel_err < 0.05, f"{key}: det={det[key]}, mc={mc[key]}, rel_err={rel_err:.4f}"


def test_remediation_eliminates_consistency_incidents_and_financial_loss():
    report = analyze.run_analysis()
    after = report["after_remediation"]
    summary = report["impact_summary"]

    assert after["deterministic"]["expected_incidents"]["total"] == 0.0
    assert after["deterministic"]["expected_monthly_loss_usd"]["total"] == 0.0
    assert after["monte_carlo"]["simulated_incidents"]["total"] == 0
    assert after["monte_carlo"]["simulated_monthly_loss_usd"]["total"] == 0.0
    assert summary["consistency_loss_reduction_pct"] == 100.0
    assert summary["deterministic_monthly_savings_usd"] > 200000.0
