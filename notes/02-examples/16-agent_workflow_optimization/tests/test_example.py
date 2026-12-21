import importlib.util
from pathlib import Path


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_16_wf", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_shacl_passes_and_dag_detects_parallelizable_retrieve_steps():
    report = analyze.run_analysis()
    assert report["shacl_conforms"] is True
    assert report["step_count"] == 6
    assert report["trace_count"] == 500
    assert ["RetrieveOrder", "RetrievePolicy"] in report["parallelizable_groups"]


def test_trace_telemetry_identifies_bottleneck_and_retry_waste():
    report = analyze.run_analysis()
    assert report["top_latency_bottleneck"] == "DraftResponse"
    assert report["top_retry_waste_span"] in {"RetrieveOrder", "RetrievePolicy"}


def test_pareto_plans_improve_latency_and_cost_within_quality_sla():
    report = analyze.run_analysis()
    by_plan = {p["plan_key"]: p for p in report["plans"]}

    base = by_plan["Baseline"]
    plan_a = by_plan["Plan_A_Parallel_SmartRetry"]
    plan_b = by_plan["Plan_B_RightSized_Cached"]

    # All plans must satisfy quality SLA >= 0.94
    assert base["meets_quality_sla"] is True
    assert plan_a["meets_quality_sla"] is True
    assert plan_b["meets_quality_sla"] is True
    assert plan_b["e2e_quality_pass_rate"] >= 0.94

    # Strict monotonic improvements: Baseline -> Plan A -> Plan B
    assert plan_a["e2e_avg_latency_ms"] < base["e2e_avg_latency_ms"]
    assert plan_b["e2e_avg_latency_ms"] < plan_a["e2e_avg_latency_ms"]
    assert plan_a["monthly_cost_usd"] < base["monthly_cost_usd"]
    assert plan_b["monthly_cost_usd"] < plan_a["monthly_cost_usd"]

    # Plan B achieves substantial savings (>50% cost & >35% avg latency reduction)
    assert plan_b["cost_reduction_pct"] > 50.0
    assert plan_b["avg_latency_reduction_pct"] > 35.0


def test_shacl_rejects_cyclic_workflow_dependency():
    """Verify WorkflowStepShape SPARQL constraint rejects cyclic dependsOn edges."""
    g, conforms, _ = analyze.load_and_validate_topology()
    assert conforms is True

    # Introduce a cycle: IntentClassify -> dependsOn -> QualityReview
    g.add((analyze.WF.IntentClassify, analyze.WF.dependsOn, analyze.WF.QualityReview))

    shapes_graph = analyze.Graph()
    shapes_graph.parse(analyze.TOPOLOGY_DIR / "shapes.ttl", format="turtle")
    ok, _, text = analyze.validate(g, shacl_graph=shapes_graph, inference="rdfs", advanced=True)
    assert ok is False
    assert "cyclic" in str(text).lower()
