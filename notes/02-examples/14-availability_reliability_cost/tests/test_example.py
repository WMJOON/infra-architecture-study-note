import importlib.util
from pathlib import Path

from rdflib import Literal, RDF, XSD


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_14_rel", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_topology_shacl_passes_and_three_architectures_extracted():
    report = analyze.run_analysis()
    assert report["shacl_conforms"] is True
    arch_keys = [a["arch_key"] for a in report["architectures"]]
    assert arch_keys == [
        "SingleAZ_Baseline",
        "MultiAZ_ActiveActive",
        "MultiRegion_ActivePassive",
    ]
    for arch in report["architectures"]:
        assert len(arch["components"]) == 5


def test_availability_monotonicity_and_u_shaped_cost_curve():
    report = analyze.run_analysis()
    by_arch = {a["arch_key"]: a for a in report["architectures"]}

    saz = by_arch["SingleAZ_Baseline"]
    maz = by_arch["MultiAZ_ActiveActive"]
    mr = by_arch["MultiRegion_ActivePassive"]

    # Availability strictly increases with redundancy
    assert saz["analytical_availability_pct"] < maz["analytical_availability_pct"] < mr["analytical_availability_pct"]
    # Expected downtime strictly decreases
    assert saz["expected_annual_downtime_minutes"] > maz["expected_annual_downtime_minutes"] > mr["expected_annual_downtime_minutes"]
    # Infra cost strictly increases
    assert saz["annual_infra_cost_usd"] < maz["annual_infra_cost_usd"] < mr["annual_infra_cost_usd"]
    # Classic U-shaped Total Cost of Reliability: MultiAZ_ActiveActive is optimal
    assert report["optimal_architecture"] == "MultiAZ_ActiveActive"
    assert maz["total_cost_of_reliability_usd"] < saz["total_cost_of_reliability_usd"]
    assert maz["total_cost_of_reliability_usd"] < mr["total_cost_of_reliability_usd"]
    # Target SLA (99.95%) compliance
    assert saz["meets_target_sla"] is False
    assert maz["meets_target_sla"] is True
    assert mr["meets_target_sla"] is True
    assert mr["meets_stretch_sla"] is True


def test_monte_carlo_invariants_and_reproducibility():
    report_1 = analyze.run_analysis()
    report_2 = analyze.run_analysis()
    assert report_1["architectures"] == report_2["architectures"]

    for arch in report_1["architectures"]:
        # P95 downtime must be >= mean downtime
        assert arch["mc_p95_downtime_minutes"] >= arch["mc_mean_downtime_minutes"]
        # Monte Carlo mean should be reasonably close to analytical expectation
        analytical = arch["expected_annual_downtime_minutes"]
        mc_mean = arch["mc_mean_downtime_minutes"]
        assert abs(mc_mean - analytical) / max(analytical, 1.0) < 0.10


def test_shacl_rejects_parallel_group_without_valid_redundancy_mode():
    """Verify ParallelGroupModeShape enforces valid redundancyMode."""
    g, conforms, _ = analyze.load_and_validate_topology()
    assert conforms is True

    bad_group = analyze.REL.BadParallelGroup
    g.add((bad_group, RDF.type, analyze.REL.ParallelGroup))
    g.add((bad_group, analyze.REL.groupKey, Literal("BadParallelGroup", datatype=XSD.string)))
    g.add((bad_group, analyze.REL.componentRef, analyze.REL.ALB))
    g.add((bad_group, analyze.REL.redundancyMode, Literal("None", datatype=XSD.string)))

    shapes_graph = analyze.Graph()
    shapes_graph.parse(analyze.TOPOLOGY_DIR / "shapes.ttl", format="turtle")
    ok, _, text = analyze.validate(g, shacl_graph=shapes_graph, inference="rdfs")
    assert ok is False
    assert "redundancyMode" in str(text)
