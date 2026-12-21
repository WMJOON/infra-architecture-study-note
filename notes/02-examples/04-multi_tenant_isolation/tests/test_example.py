import importlib.util
from pathlib import Path

from rdflib import Literal, RDF, XSD


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_12_mt", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_misconfigured_abox_detects_all_isolation_violations():
    report = analyze.run_analysis()
    before = report["before_remediation"]

    assert before["shacl_conforms"] is False
    assert before["shacl_violation_count"] == 4
    focus_nodes = {v["focus_node"] for v in before["shacl_violations"]}
    assert {
        "TenantA_Agent",
        "SharedSemanticCache",
        "TenantB_Agent",
        "TenantB_VectorIndex",
    }.issubset(focus_nodes)

    assert before["sparql_violation_count"] == 4
    categories = set(before["sparql_violations_by_category"].keys())
    assert categories == {
        "cross_tenant_direct_access",
        "unpartitioned_shared_cache",
        "dedicated_compute_violation",
        "dedicated_kms_violation",
    }


def test_remediated_abox_passes_with_zero_violations():
    report = analyze.run_analysis()
    after = report["after_remediation"]

    assert after["shacl_conforms"] is True
    assert after["shacl_violation_count"] == 0
    assert after["sparql_violation_count"] == 0
    assert report["summary"]["remediation_verified"] is True


def test_dynamic_cross_tenant_grant_injection_is_caught():
    """Injecting a new cross-tenant AccessGrant into the remediated graph must be caught."""
    g = analyze.load_graph("abox_remediated.ttl")
    bad_grant = analyze.MT.Grant_C_LeakToA
    g.add((bad_grant, RDF.type, analyze.MT.AccessGrant))
    g.add((bad_grant, analyze.MT.grantedTo, analyze.MT.TenantC_Agent))
    g.add((bad_grant, analyze.MT.grantsResource, analyze.MT.TenantA_ObjectBucket))
    g.add((bad_grant, analyze.MT.permissionScope, Literal("read", datatype=XSD.string)))

    conforms, shacl_violations, _ = analyze.validate_graph(g)
    sparql_violations = analyze.find_isolation_violations(g)

    assert conforms is False
    assert any(
        v["focus_node"] == "TenantC_Agent" and "Cross-tenant" in v["message"]
        for v in shacl_violations
    )
    assert any(
        v["category"] == "cross_tenant_direct_access"
        and v["identity"] == "TenantC_Agent"
        and v["resource"] == "TenantA_ObjectBucket"
        for v in sparql_violations
    )


def test_dynamic_disabling_cache_partition_key_is_caught():
    """Disabling hasTenantKeyPartition on Pooled SharedSemanticCache must be caught."""
    g = analyze.load_graph("abox_remediated.ttl")
    g.remove((analyze.MT.SharedSemanticCache, analyze.MT.hasTenantKeyPartition, None))
    g.add(
        (
            analyze.MT.SharedSemanticCache,
            analyze.MT.hasTenantKeyPartition,
            Literal(False, datatype=XSD.boolean),
        )
    )

    conforms, shacl_violations, _ = analyze.validate_graph(g)
    sparql_violations = analyze.find_isolation_violations(g)

    assert conforms is False
    assert any(
        v["focus_node"] == "SharedSemanticCache" and "hasTenantKeyPartition" in v["message"]
        for v in shacl_violations
    )
    assert any(
        v["category"] == "unpartitioned_shared_cache"
        and v["resource"] == "SharedSemanticCache"
        for v in sparql_violations
    )
