import importlib.util
from pathlib import Path

from rdflib import Literal, RDF, XSD


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_10_iam", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_misconfigured_abox_detects_all_three_violations():
    report = analyze.run_analysis()
    before = report["before_remediation"]

    # (b) StaticAPIKey + TTL > 24h & (c) Missing ApprovalGate caught by SHACL
    assert before["shacl_conforms"] is False
    assert before["shacl_violation_count"] == 3
    focus_nodes = {v["focus_node"] for v in before["shacl_violations"]}
    assert "Cred_SupportStaticKey" in focus_nodes
    assert "HighValueRefund" in focus_nodes

    # (a) RefundDelete exceeding SupportMandate scope caught by SPARQL
    assert before["mandate_scope_violation_count"] == 1
    mv = before["mandate_scope_violations"][0]
    assert mv["agent"] == "SupportAgent"
    assert mv["mandate"] == "SupportMandate"
    assert mv["unauthorized_action"] == "RefundDelete"
    assert mv["target_resource"] == "BillingLedgerDB"


def test_remediated_abox_passes_with_zero_violations():
    report = analyze.run_analysis()
    after = report["after_remediation"]

    assert after["shacl_conforms"] is True
    assert after["shacl_violation_count"] == 0
    assert after["mandate_scope_violation_count"] == 0
    assert after["total_violation_count"] == 0
    assert report["summary"]["remediation_verified"] is True


def test_shacl_catches_long_ttl_even_on_workload_identity():
    """Verify TTL > 24h fails even when credential class is WorkloadIdentity."""
    g = analyze.load_graph("abox_remediated.ttl")
    g.remove((analyze.IAM.Cred_FinanceWorkloadID, analyze.IAM.ttlHours, None))
    g.add((analyze.IAM.Cred_FinanceWorkloadID, analyze.IAM.ttlHours, Literal(48, datatype=XSD.integer)))

    conforms, violations, _ = analyze.validate_graph(g)
    assert conforms is False
    assert any(v["focus_node"] == "Cred_FinanceWorkloadID" and "24 hours" in v["message"] for v in violations)


def test_shacl_catches_new_unprotected_high_impact_action():
    """Verify any new action with amountLimitUsd > 1000 without ApprovalGate is rejected."""
    g = analyze.load_graph("abox_remediated.ttl")
    wire = analyze.IAM.WireTransfer
    g.add((wire, RDF.type, analyze.IAM.Action))
    g.add((wire, analyze.IAM.targetsResource, analyze.IAM.BillingLedgerDB))
    g.add((wire, analyze.IAM.amountLimitUsd, Literal("2500", datatype=XSD.decimal)))
    g.add((wire, analyze.IAM.riskLevel, Literal("critical", datatype=XSD.string)))

    conforms, violations, _ = analyze.validate_graph(g)
    assert conforms is False
    assert any(v["focus_node"] == "WireTransfer" and "ApprovalGate" in v["message"] for v in violations)
