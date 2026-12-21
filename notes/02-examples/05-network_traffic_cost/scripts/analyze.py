#!/usr/bin/env python3
"""
Example 01: Network Traffic Cost
- Topology (RDF/OWL + SHACL): Pure network structure & billing resource instances
- External Data (CSV / YAML): Traffic volumes, versioned pricing, demand scenarios
- Computation (NumPy): Path-Link Matrix H, v = H^T d, C = p^T H^T d + F
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pyshacl import validate
from rdflib import Graph

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

SEGMENT_ORDER = ["NAT_DATA", "INTERNET_EGRESS", "CROSS_AZ", "VPC_ENDPOINT"]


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


def load_external_data() -> tuple[list[str], np.ndarray, dict[str, float], dict[str, float], list[dict[str, Any]]]:
    path_keys: list[str] = []
    volumes: list[float] = []
    with (DATA_DIR / "traffic.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            path_keys.append(row["path_key"])
            volumes.append(float(row["monthly_gb"]))

    seg_prices: dict[str, float] = {}
    res_prices: dict[str, float] = {}
    with (DATA_DIR / "pricing.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["item_type"] == "segment":
                seg_prices[row["item_key"]] = float(row["unit_price_usd"])
            elif row["item_type"] == "resource":
                res_prices[row["item_key"]] = float(row["unit_price_usd"])

    scenarios = yaml.safe_load((DATA_DIR / "scenarios.yaml").read_text(encoding="utf-8"))["scenarios"]
    return path_keys, np.array(volumes, dtype=float), seg_prices, res_prices, scenarios


def run_analysis() -> dict[str, Any]:
    graph, conforms, report_text = load_and_validate_topology()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    path_keys, base_usage, seg_prices, res_prices, scenarios = load_external_data()
    price_vec = np.array([seg_prices[k] for k in SEGMENT_ORDER], dtype=float)

    # 1. Extract path-segment traversal per architecture via SPARQL
    q_paths = (QUERIES_DIR / "01-extract_path_segments.rq").read_text(encoding="utf-8")
    arch_labels: dict[str, str] = {}
    arch_path_segs: dict[str, dict[str, set[str]]] = {}
    for row in graph.query(q_paths):
        arch_id = str(row.arch).rsplit("/", 1)[-1]
        arch_labels[arch_id] = str(row.archLabel)
        arch_path_segs.setdefault(arch_id, {pk: set() for pk in path_keys})
        if row.segKey is not None:
            arch_path_segs[arch_id][str(row.pathKey)].add(str(row.segKey))

    # 2. Extract BillingResource instances per architecture via SPARQL
    q_res = (QUERIES_DIR / "02-extract_billing_resources.rq").read_text(encoding="utf-8")
    arch_resources: dict[str, list[dict[str, Any]]] = {aid: [] for aid in arch_labels}
    for row in graph.query(q_res):
        arch_id = str(row.arch).rsplit("/", 1)[-1]
        res_type = str(row.resTypeKey)
        hours = float(row.hours)
        monthly_fixed = round(hours * res_prices[res_type], 2)
        arch_resources[arch_id].append({
            "resource_id": str(row.res).rsplit("/", 1)[-1],
            "label": str(row.resLabel),
            "resource_type": res_type,
            "hours": hours,
            "hourly_rate_usd": res_prices[res_type],
            "monthly_fixed_usd": monthly_fixed,
        })

    # 3. Build Path-Link Matrix H and compute C = p^T H^T d + F across scenarios
    architectures_out: dict[str, Any] = {}
    for arch_id in sorted(arch_labels):
        H = np.zeros((len(path_keys), len(SEGMENT_ORDER)), dtype=float)
        for i, pk in enumerate(path_keys):
            for j, sk in enumerate(SEGMENT_ORDER):
                if sk in arch_path_segs[arch_id].get(pk, set()):
                    H[i, j] = 1.0

        fixed_cost = round(sum(r["monthly_fixed_usd"] for r in arch_resources[arch_id]), 2)
        scenario_results: dict[str, Any] = {}
        for sc in scenarios:
            d = base_usage * float(sc["traffic_multiplier"])
            v = H.T @ d  # Segment volume vector
            var_cost = float(price_vec @ v)
            total_cost = round(var_cost + fixed_cost, 2)
            scenario_results[sc["id"]] = {
                "label": sc["label"],
                "multiplier": sc["traffic_multiplier"],
                "segment_volumes_gb": {sk: round(float(v[j]), 2) for j, sk in enumerate(SEGMENT_ORDER)},
                "variable_cost_usd": round(var_cost, 2),
                "fixed_cost_usd": fixed_cost,
                "total_monthly_usd": total_cost,
                "total_annual_usd": round(total_cost * 12.0, 2),
            }

        architectures_out[arch_id] = {
            "label": arch_labels[arch_id],
            "path_link_matrix_H": H.astype(int).tolist(),
            "billing_resource_count": len(arch_resources[arch_id]),
            "billing_resources": arch_resources[arch_id],
            "fixed_cost_usd": fixed_cost,
            "scenarios": scenario_results,
        }

    # Savings vs Baseline at base_1.0x
    base_total = architectures_out["arch_baseline"]["scenarios"]["base_1.0x"]["total_monthly_usd"]
    for arch_id, info in architectures_out.items():
        t = info["scenarios"]["base_1.0x"]["total_monthly_usd"]
        savings = round(base_total - t, 2)
        info["base_savings_vs_baseline_usd"] = savings
        info["base_savings_pct"] = round((savings / base_total) * 100.0, 2) if base_total else 0.0

    report = {
        "shacl_conforms": conforms,
        "path_order": path_keys,
        "segment_order": SEGMENT_ORDER,
        "base_usage_gb": base_usage.tolist(),
        "segment_unit_prices_usd": price_vec.tolist(),
        "architectures": architectures_out,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_analysis()
    print(f"SHACL Conforms: {res['shacl_conforms']}")
    for aid, info in res["architectures"].items():
        b = info["scenarios"]["base_1.0x"]
        print(
            f"- {info['label']} | Res={info['billing_resource_count']} "
            f"| Var=${b['variable_cost_usd']:,.2f} + Fix=${b['fixed_cost_usd']:,.2f} "
            f"= ${b['total_monthly_usd']:,.2f}/mo (Savings: {info['base_savings_pct']:.2f}%)"
        )
