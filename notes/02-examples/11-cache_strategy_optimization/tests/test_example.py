from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF

EXAMPLE_DIR = Path(__file__).resolve().parent.parent
CACHE = Namespace("http://example.org/infra/cache#")


def _load_analyze_module():
    spec = importlib.util.spec_from_file_location("analyze_07_cache", EXAMPLE_DIR / "scripts" / "analyze.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shacl_validation_passes():
    mod = _load_analyze_module()
    _, conforms, report_text = mod.load_and_validate()
    assert conforms, f"SHACL validation should pass, got:\n{report_text}"


def test_shacl_blocks_pii_workload_on_shared_semantic_cache():
    """Negative edge case: PersonalizedOrder (containsPII=true) using SemanticCache (sharedScope=true) MUST fail SHACL."""
    data_graph = Graph()
    data_graph.parse(EXAMPLE_DIR / "topology" / "tbox.ttl", format="turtle")
    data_graph.parse(EXAMPLE_DIR / "topology" / "abox.ttl", format="turtle")

    # Inject forbidden policy linking PersonalizedOrder -> SemanticCache
    bad_policy = CACHE.Policy_Illegal_Order_Semantic
    data_graph.add((bad_policy, RDF.type, CACHE.CachingPolicy))
    data_graph.add((bad_policy, CACHE.policyKey, Literal("illegal_order_semantic")))
    data_graph.add((bad_policy, CACHE.appliesToWorkload, CACHE.Workload_PersonalizedOrder))
    data_graph.add((bad_policy, CACHE.usesCacheLayer, CACHE.Layer_SemanticCache))

    shapes_graph = Graph()
    shapes_graph.parse(EXAMPLE_DIR / "topology" / "shapes.ttl", format="turtle")

    conforms, _, _ = validate(data_graph, shacl_graph=shapes_graph, inference="rdfs")
    assert conforms is False


def test_cache_optimization_invariants():
    mod = _load_analyze_module()
    report = mod.analyze()

    assert report["shacl_conforms"] is True
    assert len(report["grid_evaluation"]) == 15

    # PersonalizedOrder must NEVER have semantic_cache or response_cache
    pii_layers = report["pii_governance_summary"]["PersonalizedOrder"]["allowed_layers"]
    assert "semantic_cache" not in pii_layers
    assert "response_cache" not in pii_layers
    assert pii_layers == ["prompt_cache"]

    opt = report["optimal_config"]
    assert opt["net_monthly_savings_usd"] > 0
    assert opt["effective_p95_latency_ms"] < report["baseline_no_cache"]["blended_p95_latency_ms"]
    assert opt["monte_carlo"]["prob_positive_roi_pct"] == 100.0

    # Too-long TTL (24h) must have strictly higher staleness penalty than short TTL (5m)
    by_id = {row["config_id"]: row for row in report["grid_evaluation"]}
    assert by_id["ttl1440m_s090"]["staleness_penalty_usd"] > by_id["ttl5m_s090"]["staleness_penalty_usd"]

    # Loose similarity threshold (0.85) must have strictly higher FP penalty than strict (0.95)
    assert by_id["ttl60m_s085"]["false_positive_penalty_usd"] > by_id["ttl60m_s095"]["false_positive_penalty_usd"]

    # Persisted report check
    out_path = EXAMPLE_DIR / "outputs" / "report.json"
    assert out_path.exists()
    persisted = json.loads(out_path.read_text(encoding="utf-8"))
    assert persisted["optimal_config"]["config_id"] == opt["config_id"]
