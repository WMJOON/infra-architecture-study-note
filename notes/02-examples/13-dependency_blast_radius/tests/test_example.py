import importlib.util
from pathlib import Path

from rdflib import Literal, RDF, XSD


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_13_blast", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_topology_shacl_passes_and_counts_match():
    report = analyze.run_analysis()
    assert report["shacl_conforms"] is True
    assert report["service_count"] == 9
    assert report["hard_dependency_count"] == 6
    assert report["soft_dependency_count"] == 9
    assert report["total_platform_hourly_revenue_usd"] == 32000.0


def test_auth_service_is_top_spof_with_full_platform_outage():
    report = analyze.run_analysis()
    by_svc = {r["service_key"]: r for r in report["spof_analysis"]}

    assert report["top_spof"] == "AuthService"
    auth = by_svc["AuthService"]
    assert set(auth["hard_dependents"]) == {"APIGateway", "AgentOrchestrator", "OrderAPI"}
    assert auth["hard_hourly_impact_usd"] == 32000.0
    assert auth["hard_hourly_impact_requests"] == 85000
    assert auth["degraded_radius_count"] == 0


def test_external_llm_transitive_hard_blast_radius_isolates_order_api():
    report = analyze.run_analysis()
    by_svc = {r["service_key"]: r for r in report["spof_analysis"]}

    ext = by_svc["ExternalLLM"]
    assert set(ext["hard_dependents"]) == {"LLMGateway", "AgentOrchestrator"}
    assert ext["hard_hourly_impact_usd"] == 12000.0
    assert ext["degraded_dependents"] == ["APIGateway"]
    assert "OrderAPI" not in ext["hard_dependents"]
    assert "OrderAPI" not in ext["degraded_dependents"]


def test_soft_only_services_have_zero_hard_outage_impact():
    report = analyze.run_analysis()
    by_svc = {r["service_key"]: r for r in report["spof_analysis"]}

    for svc in ("RedisCache", "AuditLogger"):
        info = by_svc[svc]
        assert info["hard_blast_radius_count"] == 0
        assert info["hard_hourly_impact_usd"] == 0.0
        assert info["degraded_radius_count"] == 4
        assert info["degraded_hourly_exposure_usd"] == 32000.0


def test_shacl_rejects_soft_dependency_without_fallback():
    """Verify SoftDependencyFallbackShape enforces fallback documentation."""
    g, conforms, _ = analyze.load_and_validate_topology()
    assert conforms is True

    bad_dep = analyze.DEP.Dep_BadSoft
    g.add((bad_dep, RDF.type, analyze.DEP.SoftDependency))
    g.add((bad_dep, analyze.DEP.callerService, analyze.DEP.OrderAPI))
    g.add((bad_dep, analyze.DEP.calleeService, analyze.DEP.VectorDB))

    shapes_graph = analyze.Graph()
    shapes_graph.parse(analyze.TOPOLOGY_DIR / "shapes.ttl", format="turtle")
    ok, _, text = analyze.validate(g, shacl_graph=shapes_graph, inference="rdfs")
    assert ok is False
    assert "fallbackMechanism" in str(text)
