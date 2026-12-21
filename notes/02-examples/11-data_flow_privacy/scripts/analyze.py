#!/usr/bin/env python3
"""
Example 11: Personal Data / PII Lineage & External LLM Privacy Governance
1. Validate both misconfigured (abox.ttl) and remediated (abox_remediated.ttl) graphs via pySHACL:
   - ExternalPiiMaskingRequiredShape: detects PII/Sensitive data flowing to ExternalRecipient without MaskingSafeguard
   - ExternalVendorDPARequiredShape: detects PII/Sensitive data transferred to ExternalRecipient without DPASafeguard
2. Execute SPARQL query (01-find_pii_leak_paths.rq) to enumerate exact unmasked PII leak paths and missing-DPA transfers.
3. Save structured report to outputs/report.json.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pyshacl import validate
from rdflib import Graph, Namespace, RDF

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

PRIV = Namespace("http://example.org/infra/privacy#")
SH = Namespace("http://www.w3.org/ns/shacl#")


def load_graph(abox_filename: str) -> Graph:
    g = Graph()
    g.parse(TOPOLOGY_DIR / "tbox.ttl", format="turtle")
    g.parse(TOPOLOGY_DIR / abox_filename, format="turtle")
    return g


def validate_graph(data_graph: Graph) -> tuple[bool, list[dict[str, str]], str]:
    shapes_graph = Graph()
    shapes_graph.parse(TOPOLOGY_DIR / "shapes.ttl", format="turtle")

    conforms, results_graph, results_text = validate(
        data_graph,
        shacl_graph=shapes_graph,
        inference="rdfs",
        abort_on_first=False,
    )

    violations: list[dict[str, str]] = []
    for res in results_graph.subjects(RDF.type, SH.ValidationResult):
        focus = results_graph.value(res, SH.focusNode)
        msg = results_graph.value(res, SH.resultMessage)
        shape = results_graph.value(res, SH.sourceShape)
        violations.append(
            {
                "focus_node": str(focus).split("#")[-1] if focus else "",
                "shape": str(shape).split("#")[-1] if shape else "",
                "message": str(msg) if msg else "",
            }
        )
    violations.sort(key=lambda x: (x["focus_node"], x["message"]))
    return bool(conforms), violations, str(results_text)


def find_pii_leak_paths(data_graph: Graph) -> list[dict[str, str]]:
    query = (QUERIES_DIR / "01-find_pii_leak_paths.rq").read_text(encoding="utf-8")
    findings: list[dict[str, str]] = []
    for row in data_graph.query(query):
        findings.append(
            {
                "activity": str(row.activityLabel),
                "asset": str(row.assetLabel),
                "category": str(row.categoryLabel),
                "recipient": str(row.recipientLabel),
                "jurisdiction": str(row.jurisdiction),
                "violation_type": str(row.violationType),
            }
        )
    return findings


def analyze_state(abox_filename: str, state_name: str) -> dict[str, Any]:
    g = load_graph(abox_filename)
    conforms, shacl_violations, _ = validate_graph(g)
    leak_paths = find_pii_leak_paths(g)

    unmasked_flows = [x for x in leak_paths if x["violation_type"] == "UNMASKED_PII_EXTERNAL_FLOW"]
    missing_dpa_flows = [x for x in leak_paths if x["violation_type"] == "MISSING_DPA_EXTERNAL_VENDOR"]

    return {
        "state": state_name,
        "abox_file": f"topology/{abox_filename}",
        "shacl_conforms": conforms,
        "shacl_violation_count": len(shacl_violations),
        "shacl_violations": shacl_violations,
        "sparql_violation_count": len(leak_paths),
        "unmasked_pii_flows": unmasked_flows,
        "missing_dpa_flows": missing_dpa_flows,
    }


def run_analysis() -> dict[str, Any]:
    before = analyze_state("abox.ttl", "before_remediation")
    after = analyze_state("abox_remediated.ttl", "after_remediation")

    report = {
        "example": "11-data_flow_privacy",
        "before_remediation": before,
        "after_remediation": after,
        "summary": {
            "before_shacl_violations": before["shacl_violation_count"],
            "before_sparql_violations": before["sparql_violation_count"],
            "after_shacl_violations": after["shacl_violation_count"],
            "after_sparql_violations": after["sparql_violation_count"],
            "remediation_verified": (
                not before["shacl_conforms"]
                and before["sparql_violation_count"] > 0
                and after["shacl_conforms"]
                and after["sparql_violation_count"] == 0
            ),
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    report = run_analysis()
    b = report["before_remediation"]
    a = report["after_remediation"]
    print(f"[Before] SHACL conforms={b['shacl_conforms']} (violations={b['shacl_violation_count']}), "
          f"SPARQL leak/DPA findings={b['sparql_violation_count']}")
    print(f"[After ] SHACL conforms={a['shacl_conforms']} (violations={a['shacl_violation_count']}), "
          f"SPARQL leak/DPA findings={a['sparql_violation_count']}")
    print(f"Report saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
