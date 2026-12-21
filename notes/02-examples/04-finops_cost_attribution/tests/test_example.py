from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF

EXAMPLE_DIR = Path(__file__).resolve().parent.parent
FINOPS = Namespace("http://example.org/infra/finops#")


def _load_analyze_module():
    spec = importlib.util.spec_from_file_location("analyze_04_finops", EXAMPLE_DIR / "scripts" / "analyze.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shacl_validation_passes():
    mod = _load_analyze_module()
    _, conforms, report_text = mod.load_and_validate()
    assert conforms, f"SHACL validation should pass, got:\n{report_text}"


def test_shacl_rejects_shared_pool_without_allocation_driver():
    """Negative edge case: Shared CostPool missing allocatedBy must fail SHACL."""
    data_graph = Graph()
    data_graph.parse(EXAMPLE_DIR / "topology" / "tbox.ttl", format="turtle")
    data_graph.parse(EXAMPLE_DIR / "topology" / "abox.ttl", format="turtle")

    # Add an invalid Shared CostPool with no allocatedBy driver
    bad_pool = FINOPS.Pool_InvalidShared
    data_graph.add((bad_pool, RDF.type, FINOPS.CostPool))
    data_graph.add((bad_pool, FINOPS.costPoolKey, Literal("pool_invalid_shared")))
    data_graph.add((bad_pool, FINOPS.costType, Literal("Shared")))

    shapes_graph = Graph()
    shapes_graph.parse(EXAMPLE_DIR / "topology" / "shapes.ttl", format="turtle")

    conforms, _, _ = validate(data_graph, shacl_graph=shapes_graph, inference="rdfs")
    assert conforms is False


def test_abc_vs_naive_cost_conservation_and_hidden_deficit():
    mod = _load_analyze_module()
    report = mod.analyze()

    assert report["shacl_conforms"] is True
    s = report["platform_summary"]
    by_key = {t["tenant_key"]: t for t in report["tenants"]}

    # Exact cost conservation between ABC and Naive Equal Split
    abc_total_sum = sum(t["abc_total_cost_usd"] for t in report["tenants"])
    naive_total_sum = sum(t["naive_total_cost_usd"] for t in report["tenants"])
    assert abs(abc_total_sum - s["total_cost_usd"]) < 1e-6
    assert abs(naive_total_sum - s["total_cost_usd"]) < 1e-6

    # GrowthB is hidden as profitable under Naive Equal Split, but unprofitable under ABC
    growth_b = by_key["growth_b"]
    assert growth_b["naive_gross_margin_usd"] > 0
    assert growth_b["abc_gross_margin_usd"] < 0
    assert "GrowthB" in s["hidden_unprofitable_tenants"]

    # StarterC is undervalued by Naive Equal Split and actually high-margin under ABC
    starter_c = by_key["starter_c"]
    assert starter_c["abc_gross_margin_pct"] > starter_c["naive_gross_margin_pct"] + 40.0

    # Persisted output check
    out_path = EXAMPLE_DIR / "outputs" / "report.json"
    assert out_path.exists()
    persisted = json.loads(out_path.read_text(encoding="utf-8"))
    assert persisted["platform_summary"]["total_cost_usd"] == 18400.00
