#!/usr/bin/env python3
"""
Example 09: AI Agent VPC Network Reachability & Bastion Bypass Detection (R - P, P - R, O - P)
1. Validate both misconfigured (abox.ttl) and remediated (abox_remediated.ttl) graphs via pySHACL.
2. Execute SPARQL queries to detect:
   - R - P: Unauthorized configured firewall edges
   - P - R: Intended policies missing from firewall rules
   - O - P: Observed flow log traffic violating security policy
3. Perform DFS multi-hop reachability analysis from Internet -> ProdDB to enumerate exact
   Bastion/LoadBalancer bypass paths.
4. Output structured report to outputs/report.json.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyshacl import validate
from rdflib import Graph, Namespace, RDF, RDFS

BASE_DIR = Path(__file__).resolve().parent.parent
ONTOLOGY_DIR = BASE_DIR / "ontology"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

NET = Namespace("http://example.org/infra/network#")
SH = Namespace("http://www.w3.org/ns/shacl#")


def load_graph(abox_filename: str) -> Graph:
    g = Graph()
    g.parse(ONTOLOGY_DIR / "tbox.ttl", format="turtle")
    g.parse(ONTOLOGY_DIR / abox_filename, format="turtle")
    return g


def validate_graph(data_graph: Graph) -> tuple[bool, list[dict[str, str]], str]:
    shapes_graph = Graph()
    shapes_graph.parse(ONTOLOGY_DIR / "shapes.ttl", format="turtle")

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


def enumerate_multihop_paths(
    data_graph: Graph,
    edge_class: Any,
    start_label: str = "Internet",
    target_label: str = "ProdDB",
) -> list[list[dict[str, Any]]]:
    """DFS enumeration of all simple directed paths from start_label to target_label."""
    adj: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    for edge in data_graph.subjects(RDF.type, edge_class):
        src = data_graph.value(edge, NET.sourceNode)
        dst = data_graph.value(edge, NET.targetNode)
        port = data_graph.value(edge, NET.port)
        proto = data_graph.value(edge, NET.protocol)
        if src and dst and port is not None:
            src_lbl = str(data_graph.value(src, RDFS.label))
            dst_lbl = str(data_graph.value(dst, RDFS.label))
            adj[src_lbl].append((dst_lbl, int(port), str(proto or "TCP")))

    for k in adj:
        adj[k].sort()

    paths: list[list[dict[str, Any]]] = []

    def dfs(curr: str, visited: set[str], current_path: list[dict[str, Any]]) -> None:
        if curr == target_label:
            paths.append(list(current_path))
            return
        for nxt, port, proto in adj.get(curr, []):
            if nxt not in visited:
                visited.add(nxt)
                current_path.append({"from": curr, "to": nxt, "port": port, "protocol": proto})
                dfs(nxt, visited, current_path)
                current_path.pop()
                visited.remove(nxt)

    dfs(start_label, {start_label}, [])
    return paths


def format_path_str(path: list[dict[str, Any]]) -> str:
    if not path:
        return ""
    parts = [path[0]["from"]]
    for hop in path:
        parts.append(f"--(:{hop['port']})--> {hop['to']}")
    return " ".join(parts)


def analyze_state(abox_filename: str, state_name: str) -> dict[str, Any]:
    g = load_graph(abox_filename)
    conforms, violations, _ = validate_graph(g)

    q_r_minus_p = (QUERIES_DIR / "01-find_bypass_paths.rq").read_text(encoding="utf-8")
    q_o_minus_p = (QUERIES_DIR / "02-find_observed_violations.rq").read_text(encoding="utf-8")
    q_p_minus_r = (QUERIES_DIR / "03-find_blocked_policies.rq").read_text(encoding="utf-8")

    r_minus_p = [
        {
            "rule_id": str(row.rule).split("#")[-1],
            "source": str(row.srcLabel),
            "target": str(row.dstLabel),
            "port": int(row.port),
            "protocol": str(row.protocol),
        }
        for row in g.query(q_r_minus_p)
    ]

    o_minus_p = [
        {
            "flow_id": str(row.obs).split("#")[-1],
            "source": str(row.srcLabel),
            "target": str(row.dstLabel),
            "port": int(row.port),
            "protocol": str(row.protocol),
            "daily_connections": int(row.dailyConnections),
        }
        for row in g.query(q_o_minus_p)
    ]

    p_minus_r = [
        {
            "policy_id": str(row.pol).split("#")[-1],
            "source": str(row.srcLabel),
            "target": str(row.dstLabel),
            "port": int(row.port),
            "protocol": str(row.protocol),
        }
        for row in g.query(q_p_minus_r)
    ]

    # Multi-hop reachability from Internet -> ProdDB
    reachable_paths = enumerate_multihop_paths(g, NET.FirewallRule, "Internet", "ProdDB")
    permitted_paths = enumerate_multihop_paths(g, NET.SecurityPolicy, "Internet", "ProdDB")

    permitted_strs = {format_path_str(p) for p in permitted_paths}
    bypass_paths = []
    for p in reachable_paths:
        p_str = format_path_str(p)
        if p_str not in permitted_strs:
            bypass_paths.append(
                {
                    "path_summary": p_str,
                    "hops": p,
                    "hop_count": len(p),
                    "bypasses_bastion": all(h["to"] != "Bastion" for h in p),
                    "bypasses_load_balancer": all(h["to"] != "LoadBalancer" for h in p),
                }
            )

    return {
        "state": state_name,
        "abox_file": abox_filename,
        "shacl_conforms": conforms,
        "shacl_violation_count": len(violations),
        "shacl_violations": violations,
        "sets": {
            "R_minus_P_unauthorized_rules": r_minus_p,
            "P_minus_R_blocked_policies": p_minus_r,
            "O_minus_P_observed_violations": o_minus_p,
        },
        "multihop_internet_to_proddb": {
            "total_reachable_paths": len(reachable_paths),
            "total_permitted_paths": len(permitted_paths),
            "unauthorized_bypass_paths": bypass_paths,
            "all_reachable_path_summaries": [format_path_str(p) for p in reachable_paths],
            "all_permitted_path_summaries": [format_path_str(p) for p in permitted_paths],
        },
    }


def run_analysis() -> dict[str, Any]:
    misconfigured = analyze_state("abox.ttl", "misconfigured_before_remediation")
    remediated = analyze_state("abox_remediated.ttl", "remediated_after_fix")

    report = {
        "example": "01-network_reachability",
        "before_remediation": misconfigured,
        "after_remediation": remediated,
        "summary": {
            "before_shacl_conforms": misconfigured["shacl_conforms"],
            "before_r_minus_p_count": len(misconfigured["sets"]["R_minus_P_unauthorized_rules"]),
            "before_p_minus_r_count": len(misconfigured["sets"]["P_minus_R_blocked_policies"]),
            "before_o_minus_p_count": len(misconfigured["sets"]["O_minus_P_observed_violations"]),
            "before_bypass_path_count": len(
                misconfigured["multihop_internet_to_proddb"]["unauthorized_bypass_paths"]
            ),
            "after_shacl_conforms": remediated["shacl_conforms"],
            "after_r_minus_p_count": len(remediated["sets"]["R_minus_P_unauthorized_rules"]),
            "after_p_minus_r_count": len(remediated["sets"]["P_minus_R_blocked_policies"]),
            "after_o_minus_p_count": len(remediated["sets"]["O_minus_P_observed_violations"]),
            "after_bypass_path_count": len(
                remediated["multihop_internet_to_proddb"]["unauthorized_bypass_paths"]
            ),
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_analysis()
    print(json.dumps(result, indent=2, ensure_ascii=False))
