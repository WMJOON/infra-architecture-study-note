import importlib.util
from pathlib import Path

from rdflib import Literal, RDF, RDFS, XSD


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_11_privacy", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_misconfigured_abox_detects_unmasked_pii_and_missing_dpa():
    report = analyze.run_analysis()
    before = report["before_remediation"]

    assert before["shacl_conforms"] is False
    assert before["shacl_violation_count"] == 3
    assert before["sparql_violation_count"] == 3

    # (a) Unmasked CustomerPhone and ResidentID flowing to ExternalLLM_US
    unmasked_assets = {(x["activity"], x["asset"], x["recipient"]) for x in before["unmasked_pii_flows"]}
    assert ("Act_AgentPromptInference", "CustomerPhone", "ExternalLLM_US") in unmasked_assets
    assert ("Act_AgentPromptInference", "ResidentID", "ExternalLLM_US") in unmasked_assets
    assert len(unmasked_assets) == 2

    # (b) Sensitive MedicalInquiryNote transferred to ExternalAnalytics_US without DPA
    missing_dpa = {(x["activity"], x["asset"], x["recipient"]) for x in before["missing_dpa_flows"]}
    assert ("Act_ChurnAnalyticsExport", "MedicalInquiryNote", "ExternalAnalytics_US") in missing_dpa
    assert len(missing_dpa) == 1


def test_remediated_abox_passes_with_zero_violations():
    report = analyze.run_analysis()
    after = report["after_remediation"]

    assert after["shacl_conforms"] is True
    assert after["shacl_violation_count"] == 0
    assert after["sparql_violation_count"] == 0
    assert report["summary"]["remediation_verified"] is True


def test_public_data_to_external_llm_without_masking_is_allowed():
    """Verify Act_FAQInference (Public data to ExternalLLM without Masking) does not trigger false positives."""
    g = analyze.load_graph("abox_remediated.ttl")
    findings = analyze.find_pii_leak_paths(g)
    assert len(findings) == 0


def test_new_unmasked_sensitive_flow_is_blocked_by_shacl():
    """Verify adding a new unmasked Sensitive flow to an ExternalLLM fails SHACL."""
    g = analyze.load_graph("abox_remediated.ttl")
    bad_act = analyze.PRIV.Act_TestLeak
    g.add((bad_act, RDF.type, analyze.PRIV.ProcessingActivity))
    g.add((bad_act, RDFS.label, Literal("Act_TestLeak", datatype=XSD.string)))
    g.add((bad_act, analyze.PRIV.consumesAsset, analyze.PRIV.MedicalInquiryNote))
    g.add((bad_act, analyze.PRIV.sendsTo, analyze.PRIV.ExternalLLM_US))
    g.add((bad_act, analyze.PRIV.appliesSafeguard, analyze.PRIV.TLS13_Encryption))

    conforms, violations, _ = analyze.validate_graph(g)
    assert conforms is False
    assert any(v["focus_node"] == "Act_TestLeak" and "MaskingSafeguard" in v["message"] for v in violations)
