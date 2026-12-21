import importlib.util
from pathlib import Path
from rdflib import Literal, RDF, XSD


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_09_network", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_misconfigured_graph_detects_bypass_and_shacl_violations():
    report = analyze.run_analysis()
    before = report["before_remediation"]

    # SHACL must detect intentional security violations
    assert before["shacl_conforms"] is False
    assert before["shacl_violation_count"] >= 2

    # R - P must detect the two unauthorized firewall rules
    r_minus_p = {(x["source"], x["target"], x["port"]) for x in before["sets"]["R_minus_P_unauthorized_rules"]}
    assert ("Internet", "LegacyAdminServer", 22) in r_minus_p
    assert ("LegacyAdminServer", "ProdDB", 5432) in r_minus_p
    assert len(r_minus_p) == 2

    # P - R must detect the intended but missing Bastion -> LLMServer rule
    p_minus_r = {(x["source"], x["target"], x["port"]) for x in before["sets"]["P_minus_R_blocked_policies"]}
    assert ("Bastion", "LLMServer", 22) in p_minus_r

    # O - P must detect observed policy violations
    o_minus_p = {(x["source"], x["target"], x["port"]) for x in before["sets"]["O_minus_P_observed_violations"]}
    assert ("Internet", "LegacyAdminServer", 22) in o_minus_p
    assert ("LegacyAdminServer", "ProdDB", 5432) in o_minus_p

    # Multi-hop Bastion bypass path Internet -> LegacyAdminServer -> ProdDB must be enumerated
    bypass_paths = before["multihop_internet_to_proddb"]["unauthorized_bypass_paths"]
    assert len(bypass_paths) >= 1
    assert any(
        "Internet --(:22)--> LegacyAdminServer --(:5432)--> ProdDB" == bp["path_summary"]
        and bp["bypasses_bastion"]
        for bp in bypass_paths
    )


def test_remediated_graph_passes_shacl_with_zero_bypass():
    report = analyze.run_analysis()
    after = report["after_remediation"]

    assert after["shacl_conforms"] is True
    assert after["shacl_violation_count"] == 0
    assert len(after["sets"]["R_minus_P_unauthorized_rules"]) == 0
    assert len(after["sets"]["P_minus_R_blocked_policies"]) == 0
    assert len(after["sets"]["O_minus_P_observed_violations"]) == 0
    assert len(after["multihop_internet_to_proddb"]["unauthorized_bypass_paths"]) == 0


def test_data_subnet_direct_public_ingress_shacl_rule():
    """Verify DataSubnetNoDirectPublicIngressShape catches direct Internet -> ProdDB ingress."""
    g = analyze.load_graph("abox_remediated.ttl")
    bad_rule = analyze.NET.FW_Test_Direct_Public_DB
    g.add((bad_rule, RDF.type, analyze.NET.FirewallRule))
    g.add((bad_rule, analyze.NET.sourceNode, analyze.NET.Internet))
    g.add((bad_rule, analyze.NET.targetNode, analyze.NET.ProdDB))
    g.add((bad_rule, analyze.NET.port, Literal(5432, datatype=XSD.integer)))
    g.add((bad_rule, analyze.NET.protocol, Literal("TCP", datatype=XSD.string)))

    conforms, violations, _ = analyze.validate_graph(g)
    assert conforms is False
    assert any("DataSubnet node must not have direct public ingress" in v["message"] for v in violations)
