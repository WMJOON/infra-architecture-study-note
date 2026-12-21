from __future__ import annotations

import importlib.util
import json
from pathlib import Path

EXAMPLE_DIR = Path(__file__).resolve().parent.parent


def _load_analyze_module():
    spec = importlib.util.spec_from_file_location("analyze_02", EXAMPLE_DIR / "scripts" / "analyze.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shacl_validation_passes():
    mod = _load_analyze_module()
    _, conforms, report_text = mod.load_and_validate()
    assert conforms, f"SHACL validation should pass, got:\n{report_text}"


def test_unit_cost_ordering_and_margin_calculation():
    mod = _load_analyze_module()
    report = mod.analyze()

    by_id = {t["task_id"]: t for t in report["tasks"]}
    simple = by_id["Task_SimpleFAQ"]
    order = by_id["Task_OrderInquiry"]
    claim = by_id["Task_ComplexClaim"]

    # Unit cost ordering: Simple < Order < Complex
    assert simple["unit_total_cost_usd"] < order["unit_total_cost_usd"] < claim["unit_total_cost_usd"]

    # Exact ABC unit cost checks
    assert simple["unit_total_cost_usd"] == 0.05077
    assert order["unit_total_cost_usd"] == 0.25175
    assert claim["unit_total_cost_usd"] == 1.10950

    # Complex Claim is unprofitable under $0.35 flat unit revenue
    assert simple["unit_contribution_margin_usd"] > 0
    assert order["unit_contribution_margin_usd"] > 0
    assert claim["unit_contribution_margin_usd"] < 0

    # Service-level margin math checks
    s = report["service_summary"]
    assert s["total_monthly_revenue_usd"] == 350000.00
    assert s["total_variable_cost_usd"] == 216937.00
    assert s["contribution_margin_usd"] == 133063.00
    assert s["gross_margin_usd"] == 108063.00
    assert round(s["contribution_margin_pct"], 2) == 38.02
    assert round(s["gross_margin_pct"], 2) == 30.88

    # Persisted output check
    out_path = EXAMPLE_DIR / "outputs" / "report.json"
    assert out_path.exists()
    persisted = json.loads(out_path.read_text(encoding="utf-8"))
    assert persisted["shacl_conforms"] is True
