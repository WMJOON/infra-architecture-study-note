#!/usr/bin/env python3
"""
Example 13: AI Agent Platform Service Dependency & Failure Blast Radius Analysis
1. Validate pure service dependency topology (topology/{tbox,abox,shapes}.ttl) via pySHACL.
2. Extract service dependency graph (HardDependency vs SoftDependency) via SPARQL.
3. Load hourly business impact data from data/service_revenue.csv.
4. Run reverse BFS traversal for every service (SPOF) to compute:
   - Hard Blast Radius (direct + transitive hard dependents) & hard hourly revenue/request loss
   - Degraded Radius (soft/circuit-broken dependents not in hard blast radius) & degraded exposure
5. Save structured report to outputs/report.json.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from pyshacl import validate
from rdflib import Graph, Namespace, RDF

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

DEP = Namespace("http://example.org/infra/dependency#")


def load_and_validate_topology() -> tuple[Graph, bool, str]:
    data_graph = Graph()
    data_graph.parse(TOPOLOGY_DIR / "tbox.ttl", format="turtle")
    data_graph.parse(TOPOLOGY_DIR / "abox.ttl", format="turtle")

    shapes_graph = Graph()
    shapes_graph.parse(TOPOLOGY_DIR / "shapes.ttl", format="turtle")

    conforms, _, report_text = validate(
        data_graph,
        shacl_graph=shapes_graph,
        inference="rdfs",
        abort_on_first=False,
    )
    return data_graph, bool(conforms), str(report_text)


def load_service_revenue() -> dict[str, dict[str, Any]]:
    revenue: dict[str, dict[str, Any]] = {}
    with (DATA_DIR / "service_revenue.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            revenue[row["service_key"]] = {
                "hourly_revenue_usd": float(row["hourly_revenue_usd"]),
                "hourly_requests": int(row["hourly_requests"]),
                "business_role": row["business_role"],
            }
    return revenue


def extract_services(data_graph: Graph) -> dict[str, dict[str, Any]]:
    services: dict[str, dict[str, Any]] = {}
    for svc in data_graph.subjects(RDF.type, DEP.Service):
        key = str(data_graph.value(svc, DEP.serviceKey))
        tier = str(data_graph.value(svc, DEP.criticalityTier))
        facing = bool(data_graph.value(svc, DEP.isCustomerFacing))
        services[key] = {
            "service_key": key,
            "criticality_tier": tier,
            "is_customer_facing": facing,
        }
    return services


def extract_dependencies(data_graph: Graph) -> list[dict[str, str]]:
    query = (QUERIES_DIR / "01-extract_dependencies.rq").read_text(encoding="utf-8")
    edges: list[dict[str, str]] = []
    for row in data_graph.query(query):
        edges.append(
            {
                "caller": str(row.callerKey),
                "callee": str(row.calleeKey),
                "dependency_type": str(row.depType),
                "fallback": str(row.fallback),
            }
        )
    return edges


def reverse_bfs(start: str, rev_adj: dict[str, list[str]]) -> set[str]:
    visited: set[str] = {start}
    queue: deque[str] = deque([start])
    while queue:
        curr = queue.popleft()
        for caller in rev_adj.get(curr, []):
            if caller not in visited:
                visited.add(caller)
                queue.append(caller)
    visited.remove(start)
    return visited


def compute_blast_radius(
    services: dict[str, dict[str, Any]],
    edges: list[dict[str, str]],
    revenue: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rev_hard: dict[str, list[str]] = defaultdict(list)
    rev_all: dict[str, list[str]] = defaultdict(list)

    for e in edges:
        caller, callee, dtype = e["caller"], e["callee"], e["dependency_type"]
        rev_all[callee].append(caller)
        if dtype == "hard":
            rev_hard[callee].append(caller)

    results: list[dict[str, Any]] = []
    for svc_key in sorted(services):
        hard_dependents = sorted(reverse_bfs(svc_key, rev_hard))
        all_dependents = reverse_bfs(svc_key, rev_all)
        degraded_dependents = sorted(all_dependents - set(hard_dependents))

        hard_affected_services = [svc_key] + hard_dependents
        hard_hourly_usd = round(
            sum(revenue.get(s, {}).get("hourly_revenue_usd", 0.0) for s in hard_affected_services), 2
        )
        hard_hourly_req = sum(revenue.get(s, {}).get("hourly_requests", 0) for s in hard_affected_services)

        degraded_hourly_usd = round(
            sum(revenue.get(s, {}).get("hourly_revenue_usd", 0.0) for s in degraded_dependents), 2
        )
        degraded_hourly_req = sum(revenue.get(s, {}).get("hourly_requests", 0) for s in degraded_dependents)

        results.append(
            {
                "service_key": svc_key,
                "criticality_tier": services[svc_key]["criticality_tier"],
                "is_customer_facing": services[svc_key]["is_customer_facing"],
                "direct_hourly_revenue_usd": revenue.get(svc_key, {}).get("hourly_revenue_usd", 0.0),
                "hard_blast_radius_count": len(hard_dependents),
                "hard_dependents": hard_dependents,
                "hard_hourly_impact_usd": hard_hourly_usd,
                "hard_hourly_impact_requests": hard_hourly_req,
                "degraded_radius_count": len(degraded_dependents),
                "degraded_dependents": degraded_dependents,
                "degraded_hourly_exposure_usd": degraded_hourly_usd,
                "degraded_hourly_exposure_requests": degraded_hourly_req,
            }
        )

    results.sort(
        key=lambda x: (
            -x["hard_hourly_impact_usd"],
            -x["hard_blast_radius_count"],
            -x["degraded_hourly_exposure_usd"],
            x["service_key"],
        )
    )
    return results


def run_analysis() -> dict[str, Any]:
    graph, conforms, report_text = load_and_validate_topology()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    services = extract_services(graph)
    edges = extract_dependencies(graph)
    revenue = load_service_revenue()
    spof_ranking = compute_blast_radius(services, edges, revenue)

    total_platform_hourly_usd = round(sum(v["hourly_revenue_usd"] for v in revenue.values()), 2)
    report = {
        "example": "13-dependency_blast_radius",
        "shacl_conforms": conforms,
        "service_count": len(services),
        "dependency_count": len(edges),
        "hard_dependency_count": sum(1 for e in edges if e["dependency_type"] == "hard"),
        "soft_dependency_count": sum(1 for e in edges if e["dependency_type"] == "soft"),
        "total_platform_hourly_revenue_usd": total_platform_hourly_usd,
        "top_spof": spof_ranking[0]["service_key"],
        "spof_analysis": spof_ranking,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    report = run_analysis()
    print(f"SHACL conforms={report['shacl_conforms']} | Services={report['service_count']} "
          f"| Edges={report['dependency_count']} (Hard={report['hard_dependency_count']}, "
          f"Soft={report['soft_dependency_count']})")
    print(f"Top SPOF: {report['top_spof']} (Platform Total=${report['total_platform_hourly_revenue_usd']:,.0f}/hr)")
    for row in report["spof_analysis"]:
        print(
            f"  - {row['service_key']:18s} | HardImpact=${row['hard_hourly_impact_usd']:8,.0f}/hr "
            f"(deps={row['hard_blast_radius_count']}) | DegradedExposure=${row['degraded_hourly_exposure_usd']:8,.0f}/hr "
            f"(deps={row['degraded_radius_count']})"
        )
    print(f"Report saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
