import importlib.util
from pathlib import Path


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_05_capacity", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_shacl_validation_passes():
    _, conforms, results_text = analyze.load_and_validate()
    assert conforms, f"SHACL validation failed: {results_text}"


def test_utilization_monotonicity_and_sla_recommendation():
    report = analyze.run_analysis(seed=42)
    candidates = report["candidates"]
    assert len(candidates) == 4

    # Utilization strictly decreases as replica count c increases
    utils = [c["analytic"]["utilization"] for c in candidates]
    assert utils == sorted(utils, reverse=True)
    assert len(set(utils)) == len(utils)

    # Simulated P95 latency strictly decreases as replica count c increases
    p95s = [c["monte_carlo"]["sim_p95_latency_sec"] for c in candidates]
    assert p95s == sorted(p95s, reverse=True)

    # Recommendation must exist and satisfy both SLA constraints
    rec = report["recommendation"]
    assert rec is not None
    assert rec["replicas"] == 12
    assert rec["utilization"] <= report["sla"]["max_headroom_utilization"]
    assert rec["sim_p95_latency_sec"] <= report["sla"]["max_p95_latency_sec"]

    # Smaller candidates (c=8, c=10) must fail at least one SLA constraint
    by_c = {c["replicas"]: c for c in candidates}
    assert not by_c[8]["sla_checks"]["overall_pass"]
    assert not by_c[10]["sla_checks"]["overall_pass"]
    assert by_c[12]["sla_checks"]["overall_pass"]
    assert by_c[14]["sla_checks"]["overall_pass"]
