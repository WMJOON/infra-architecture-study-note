#!/usr/bin/env python3
"""
Example 10: AI Agent Delegation & Least-Privilege IAM Verification
1. Validate both misconfigured (abox.ttl) and remediated (abox_remediated.ttl) graphs via pySHACL:
   - ShortLivedWorkloadIdentityShape: detects ttlHours > 24 and StaticAPIKey usage
   - HighImpactFinancialApprovalGateShape: detects amountLimitUsd > 1000 missing human ApprovalGate
2. Execute SPARQL query (01-find_delegation_violations.rq) to detect Actions granted to an AI Agent
   outside its delegated Mandate scope.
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

IAM = Namespace("http://example.org/infra/iam#")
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


def find_mandate_violations(data_graph: Graph) -> list[dict[str, str]]:
    query = (QUERIES_DIR / "01-find_delegation_violations.rq").read_text(encoding="utf-8")
    findings: list[dict[str, str]] = []
    for row in data_graph.query(query):
        findings.append(
            {
                "principal": str(row.principalLabel),
                "mandate": str(row.mandateLabel),
                "agent": str(row.agentLabel),
                "credential": str(row.credLabel),
                "unauthorized_action": str(row.actionLabel),
                "target_resource": str(row.resourceLabel),
                "risk_level": str(row.riskLevel),
            }
        )
    return findings


def analyze_state(abox_filename: str, state_name: str) -> dict[str, Any]:
    g = load_graph(abox_filename)
    conforms, shacl_violations, _ = validate_graph(g)
    mandate_violations = find_mandate_violations(g)
    total_issues = len(shacl_violations) + len(mandate_violations)

    return {
        "state": state_name,
        "abox_file": f"topology/{abox_filename}",
        "shacl_conforms": conforms,
        "shacl_violation_count": len(shacl_violations),
        "shacl_violations": shacl_violations,
        "mandate_scope_violation_count": len(mandate_violations),
        "mandate_scope_violations": mandate_violations,
        "total_violation_count": total_issues,
    }


def run_analysis() -> dict[str, Any]:
    before = analyze_state("abox.ttl", "before_remediation")
    after = analyze_state("abox_remediated.ttl", "after_remediation")

    report = {
        "example": "10-agent_delegation_iam",
        "before_remediation": before,
        "after_remediation": after,
        "summary": {
            "before_total_violations": before["total_violation_count"],
            "after_total_violations": after["total_violation_count"],
            "remediation_verified": (
                not before["shacl_conforms"]
                and before["mandate_scope_violation_count"] > 0
                and after["shacl_conforms"]
                and after["total_violation_count"] == 0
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
          f"Mandate scope violations={b['mandate_scope_violation_count']}")
    print(f"[After ] SHACL conforms={a['shacl_conforms']} (violations={a['shacl_violation_count']}), "
          f"Mandate scope violations={a['mandate_scope_violation_count']}")
    print(f"Report saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
