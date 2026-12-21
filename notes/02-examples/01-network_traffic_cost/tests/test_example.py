from __future__ import annotations

import importlib.util
import json
from pathlib import Path

EXAMPLE_DIR = Path(__file__).resolve().parent.parent


def _load_analyze_module():
    spec = importlib.util.spec_from_file_location("analyze_01", EXAMPLE_DIR / "scripts" / "analyze.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shacl_validation_passes():
    mod = _load_analyze_module()
    _, conforms, report_text = mod.load_and_validate()
    assert conforms, f"SHACL validation should pass, got:\n{report_text}"


def test_sparql_extracts_flows():
    mod = _load_analyze_module()
    graph, conforms, _ = mod.load_and_validate()
    assert conforms
    flows = mod.extract_flows(graph)
    assert len(flows) == 14


def test_option_b_and_c_cheaper_than_baseline_and_exact_math():
    mod = _load_analyze_module()
    report = mod.analyze()
    by_id = {opt["option_id"]: opt for opt in report["options"]}

    baseline = by_id["Opt_Baseline"]
    opt_b = by_id["Opt_OptionB"]
    opt_c = by_id["Opt_OptionC"]

    # Exact math verification
    # Baseline: (30000+20000)*0.045 + 50000*0.01 + 15000*0.09 + 32.4 = 2250 + 500 + 1350 + 32.4 = 4132.40
    assert baseline["variable_cost_usd"] == 4100.00
    assert baseline["fixed_cost_usd"] == 32.40
    assert baseline["total_monthly_cost_usd"] == 4132.40

    # Option B: (30000+20000)*0.01 + 5000*0.01 + 15000*0.09 + 7.2*2 = 500 + 50 + 1350 + 14.4 = 1914.40
    assert opt_b["variable_cost_usd"] == 1900.00
    assert opt_b["fixed_cost_usd"] == 14.40
    assert opt_b["total_monthly_cost_usd"] == 1914.40

    # Option C: 20000*0.01 + 5000*0.01 + 15000*0.09 + 7.2 = 200 + 50 + 1350 + 7.2 = 1607.20
    assert opt_c["variable_cost_usd"] == 1600.00
    assert opt_c["fixed_cost_usd"] == 7.20
    assert opt_c["total_monthly_cost_usd"] == 1607.20

    # Ordering invariants
    assert opt_c["total_monthly_cost_usd"] < opt_b["total_monthly_cost_usd"] < baseline["total_monthly_cost_usd"]

    # Report file persistence check
    report_path = EXAMPLE_DIR / "outputs" / "report.json"
    assert report_path.exists()
    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert persisted["shacl_conforms"] is True
