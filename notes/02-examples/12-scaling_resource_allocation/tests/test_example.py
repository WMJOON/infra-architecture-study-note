from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF, XSD

EXAMPLE_DIR = Path(__file__).resolve().parent.parent
SCALE = Namespace("http://example.org/infra/scaling#")


def _load_analyze_module():
    spec = importlib.util.spec_from_file_location("analyze_08_scaling", EXAMPLE_DIR / "scripts" / "analyze.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shacl_validation_passes():
    mod = _load_analyze_module()
    _, conforms, report_text = mod.load_and_validate()
    assert conforms, f"SHACL validation should pass, got:\n{report_text}"


def test_shacl_rejects_realtime_agent_relying_solely_on_spot():
    """Negative edge case: SLA-critical tier allowing ONLY SpotFallback MUST fail SHACL."""
    data_graph = Graph()
    data_graph.parse(EXAMPLE_DIR / "topology" / "tbox.ttl", format="turtle")
    data_graph.parse(EXAMPLE_DIR / "topology" / "abox.ttl", format="turtle")

    # Add an invalid SLA-critical tier that only allows Pool_SpotFallback
    bad_tier = SCALE.Tier_SpotOnlyRealtime
    data_graph.add((bad_tier, RDF.type, SCALE.ServiceTier))
    data_graph.add((bad_tier, SCALE.tierKey, Literal("spot_only_rt")))
    data_graph.add((bad_tier, SCALE.slaCritical, Literal(True, datatype=XSD.boolean)))
    data_graph.add((bad_tier, SCALE.allowedComputePool, SCALE.Pool_SpotFallback))
    data_graph.add((bad_tier, SCALE.governedByPolicy, SCALE.Policy_ReactiveAutoScale))

    shapes_graph = Graph()
    shapes_graph.parse(EXAMPLE_DIR / "topology" / "shapes.ttl", format="turtle")

    conforms, _, _ = validate(data_graph, shacl_graph=shapes_graph, inference="rdfs")
    assert conforms is False


def test_hybrid_milp_beats_baselines_and_satisfies_hourly_demand():
    mod = _load_analyze_module()
    report = mod.analyze()

    assert report["shacl_conforms"] is True
    st = report["strategies"]
    static_c = st["static_peak_provisioning"]["monthly_cost_usd"]
    od_c = st["full_on_demand_autoscaling"]["monthly_cost_usd"]
    hyb_c = st["hybrid_optimal_milp"]["monthly_cost_usd"]

    # Hybrid MILP must be strictly cheaper than both baselines
    assert hyb_c < od_c < static_c
    assert report["savings_summary"]["vs_static_peak_pct"] > 40.0
    assert report["savings_summary"]["vs_on_demand_pct"] > 20.0

    # Utilization must improve significantly over Static Peak
    assert st["hybrid_optimal_milp"]["avg_utilization_pct"] > st["static_peak_provisioning"]["avg_utilization_pct"] + 25.0

    # RealtimeAgent must NEVER be allocated Spot instances in any hour
    assert len(report["hourly_schedule"]) == 24
    for row in report["hourly_schedule"]:
        assert row["spot_rt"] == 0
        # Verify capacity coverage for both tiers
        assert row["reserved_used_rt"] * 60.0 + row["on_demand_rt"] * 60.0 >= row["realtime_rps"]
        assert (
            row["reserved_used_batch"] * 60.0
            + row["on_demand_batch"] * 60.0
            + row["spot_batch"] * 51.0
            >= row["async_batch_rps"]
        )

    # Persisted output check
    out_path = EXAMPLE_DIR / "outputs" / "report.json"
    assert out_path.exists()
    persisted = json.loads(out_path.read_text(encoding="utf-8"))
    assert persisted["strategies"]["hybrid_optimal_milp"]["monthly_cost_usd"] == hyb_c
