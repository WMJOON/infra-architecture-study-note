#!/usr/bin/env python3
"""
Example 02: AI Agent Inference Unit Economics (Activity-Based Costing)
- Topology (RDF/OWL + SHACL): Pure TaskType -> ModelTier -> ActivityDriver -> ToolCall structure
- External Data (CSV): Task volumes/tokens/escalation (data/task_metrics.csv) & pricing (data/pricing.csv)
- Computation (NumPy): Unit ABC cost breakdown, Contribution Margin, Gross Margin -> outputs/report.json
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
from pyshacl import validate
from rdflib import Graph

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUTS_DIR = BASE_DIR / "outputs"


def load_and_validate() -> tuple[Graph, bool, str]:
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


def load_external_data() -> tuple[dict[str, dict[str, float]], dict[tuple[str, str], dict[str, float]]]:
    task_metrics: dict[str, dict[str, float]] = {}
    with (DATA_DIR / "task_metrics.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            task_metrics[row["task_key"]] = {
                "monthly_volume": int(row["monthly_volume"]),
                "avg_input_tokens": int(row["avg_input_tokens"]),
                "avg_output_tokens": int(row["avg_output_tokens"]),
                "infra_overhead_usd": float(row["infra_overhead_usd"]),
                "escalation_rate": float(row["escalation_rate"]),
                "escalation_cost_usd": float(row["escalation_cost_usd"]),
                "unit_revenue_usd": float(row["unit_revenue_usd"]),
            }

    pricing: dict[tuple[str, str], dict[str, float]] = {}
    with (DATA_DIR / "pricing.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["item_type"], row["item_key"])
            pricing.setdefault(key, {})[row["metric_key"]] = float(row["value"])

    return task_metrics, pricing


def extract_topology_rows(data_graph: Graph) -> list[dict[str, Any]]:
    query_text = (QUERIES_DIR / "01-extract_task_costs.rq").read_text(encoding="utf-8")
    rows: list[dict[str, Any]] = []
    for row in data_graph.query(query_text):
        rows.append(
            {
                "service_key": str(row.serviceKey),
                "task_id": str(row.task).split("#")[-1],
                "task_key": str(row.taskKey),
                "task_label": str(row.taskLabel),
                "model_key": str(row.modelKey),
                "model_label": str(row.modelLabel),
                "model_tier": str(row.modelTier),
                "driver_key": str(row.driverKey) if row.driverKey is not None else None,
                "tool_key": str(row.toolKey) if row.toolKey is not None else None,
                "tool_label": str(row.toolLabel) if row.toolLabel is not None else None,
            }
        )
    return rows


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    rows = extract_topology_rows(data_graph)
    if not rows:
        raise RuntimeError("SPARQL query returned no task topology rows.")

    task_metrics, pricing = load_external_data()

    tasks_map: dict[str, dict[str, Any]] = {}
    service_meta: dict[str, Any] = {}

    for r in rows:
        svc_p = pricing[("service", r["service_key"])]
        service_meta = {
            "service_key": r["service_key"],
            "active_accounts": int(svc_p["active_accounts"]),
            "monthly_arpu_usd": float(svc_p["monthly_arpu_usd"]),
            "monthly_revenue_from_arpu_usd": round(svc_p["active_accounts"] * svc_p["monthly_arpu_usd"], 2),
            "fixed_platform_cogs_usd": float(svc_p["fixed_platform_cogs_usd"]),
        }

        tid = r["task_id"]
        if tid not in tasks_map:
            tm = task_metrics[r["task_key"]]
            mp = pricing[("model", r["model_key"])]
            llm_cost = (
                (tm["avg_input_tokens"] / 1_000_000.0) * mp["input_price_per_1m_usd"]
                + (tm["avg_output_tokens"] / 1_000_000.0) * mp["output_price_per_1m_usd"]
            )
            esc_cost = tm["escalation_rate"] * tm["escalation_cost_usd"]
            tasks_map[tid] = {
                "task_id": tid,
                "task_key": r["task_key"],
                "task_label": r["task_label"],
                "model_tier": r["model_tier"],
                "model_label": r["model_label"],
                "monthly_volume": int(tm["monthly_volume"]),
                "avg_input_tokens": int(tm["avg_input_tokens"]),
                "avg_output_tokens": int(tm["avg_output_tokens"]),
                "unit_revenue_usd": tm["unit_revenue_usd"],
                "llm_token_cost_usd": llm_cost,
                "tool_call_cost_usd": 0.0,
                "infra_overhead_cost_usd": tm["infra_overhead_usd"],
                "escalation_expected_cost_usd": esc_cost,
                "escalation_rate": tm["escalation_rate"],
                "tools": [],
            }

        if r["tool_key"] is not None and r["driver_key"] is not None:
            calls_per_req = pricing[("driver", r["driver_key"])]["calls_per_request"]
            cost_per_call = pricing[("tool", r["tool_key"])]["cost_per_call_usd"]
            t_cost = cost_per_call * calls_per_req
            tasks_map[tid]["tool_call_cost_usd"] += t_cost
            tasks_map[tid]["tools"].append(
                {
                    "tool_key": r["tool_key"],
                    "tool_label": r["tool_label"],
                    "calls_per_request": calls_per_req,
                    "cost_per_call_usd": cost_per_call,
                    "unit_cost_usd": round(t_cost, 6),
                }
            )

    task_list = list(tasks_map.values())
    volumes = np.array([t["monthly_volume"] for t in task_list], dtype=float)
    unit_revs = np.array([t["unit_revenue_usd"] for t in task_list], dtype=float)
    # 4-driver unit cost matrix (n_tasks x 4): [LLM, Tool, Infra, Escalation]
    driver_matrix = np.array(
        [
            [
                t["llm_token_cost_usd"],
                t["tool_call_cost_usd"],
                t["infra_overhead_cost_usd"],
                t["escalation_expected_cost_usd"],
            ]
            for t in task_list
        ],
        dtype=float,
    )
    unit_totals = driver_matrix.sum(axis=1)
    driver_monthly_totals = volumes @ driver_matrix  # (4,)
    total_volume = int(volumes.sum())
    total_revenue = float(volumes @ unit_revs)
    total_variable_cost = float(volumes @ unit_totals)

    task_results: list[dict[str, Any]] = []
    for idx, t in enumerate(task_list):
        unit_total = float(unit_totals[idx])
        unit_cm = t["unit_revenue_usd"] - unit_total
        unit_cm_pct = (unit_cm / t["unit_revenue_usd"]) * 100.0 if t["unit_revenue_usd"] > 0 else 0.0
        monthly_rev = t["monthly_volume"] * t["unit_revenue_usd"]
        monthly_var_cost = t["monthly_volume"] * unit_total
        monthly_cm = monthly_rev - monthly_var_cost

        task_results.append(
            {
                "task_id": t["task_id"],
                "task_key": t["task_key"],
                "task_label": t["task_label"],
                "model_tier": t["model_tier"],
                "monthly_volume": t["monthly_volume"],
                "volume_share_pct": round((t["monthly_volume"] / total_volume) * 100.0, 2),
                "unit_revenue_usd": round(t["unit_revenue_usd"], 5),
                "llm_token_cost_usd": round(t["llm_token_cost_usd"], 5),
                "tool_call_cost_usd": round(t["tool_call_cost_usd"], 5),
                "infra_overhead_cost_usd": round(t["infra_overhead_cost_usd"], 5),
                "escalation_expected_cost_usd": round(t["escalation_expected_cost_usd"], 5),
                "unit_total_cost_usd": round(unit_total, 5),
                "unit_contribution_margin_usd": round(unit_cm, 5),
                "unit_contribution_margin_pct": round(unit_cm_pct, 2),
                "monthly_revenue_usd": round(monthly_rev, 2),
                "monthly_variable_cost_usd": round(monthly_var_cost, 2),
                "monthly_contribution_margin_usd": round(monthly_cm, 2),
                "tools": t["tools"],
            }
        )

    task_results.sort(key=lambda x: x["unit_total_cost_usd"])

    contribution_margin = total_revenue - total_variable_cost
    contribution_margin_pct = (contribution_margin / total_revenue) * 100.0
    total_cogs = total_variable_cost + service_meta["fixed_platform_cogs_usd"]
    gross_margin = total_revenue - total_cogs
    gross_margin_pct = (gross_margin / total_revenue) * 100.0

    report = {
        "example": "02-ai_inference_unit_economics",
        "shacl_conforms": conforms,
        "service_summary": {
            "active_accounts": service_meta["active_accounts"],
            "monthly_arpu_usd": service_meta["monthly_arpu_usd"],
            "total_monthly_requests": total_volume,
            "total_monthly_revenue_usd": round(total_revenue, 2),
            "total_variable_cost_usd": round(total_variable_cost, 2),
            "fixed_platform_cogs_usd": round(service_meta["fixed_platform_cogs_usd"], 2),
            "total_cogs_usd": round(total_cogs, 2),
            "contribution_margin_usd": round(contribution_margin, 2),
            "contribution_margin_pct": round(contribution_margin_pct, 2),
            "gross_margin_usd": round(gross_margin, 2),
            "gross_margin_pct": round(gross_margin_pct, 2),
            "blended_unit_cost_usd": round(total_variable_cost / total_volume, 5),
            "cost_driver_breakdown_usd": {
                "llm_tokens": round(float(driver_monthly_totals[0]), 2),
                "tool_calls": round(float(driver_monthly_totals[1]), 2),
                "infra_overhead": round(float(driver_monthly_totals[2]), 2),
                "human_escalation": round(float(driver_monthly_totals[3]), 2),
            },
        },
        "tasks": task_results,
    }

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUTS_DIR / "report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    s = report["service_summary"]
    print("=== Example 02: AI Agent Inference Unit Economics (ABC) ===")
    print(f"SHACL Conforms: {report['shacl_conforms']} | Monthly Requests: {s['total_monthly_requests']:,}")
    print(
        f"Revenue: ${s['total_monthly_revenue_usd']:,.2f} | "
        f"Contribution Margin: ${s['contribution_margin_usd']:,.2f} ({s['contribution_margin_pct']:.2f}%) | "
        f"Gross Margin: ${s['gross_margin_usd']:,.2f} ({s['gross_margin_pct']:.2f}%)"
    )
    print(
        f"{'Task Type':<42} {'LLM ($)':>9} {'Tool ($)':>9} {'Infra ($)':>10} {'Esc ($)':>9} {'Total ($)':>10} {'CM ($)':>10}"
    )
    print("-" * 105)
    for t in report["tasks"]:
        print(
            f"{t['task_label']:<42} "
            f"{t['llm_token_cost_usd']:>9.5f} "
            f"{t['tool_call_cost_usd']:>9.5f} "
            f"{t['infra_overhead_cost_usd']:>10.5f} "
            f"{t['escalation_expected_cost_usd']:>9.5f} "
            f"{t['unit_total_cost_usd']:>10.5f} "
            f"{t['unit_contribution_margin_usd']:>+10.5f}"
        )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
