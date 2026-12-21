#!/usr/bin/env python3
"""
Example 02: AI Agent 활동기준원가계산(ABC) 기반 업무 유형별 건당 원가 및 수익성 분석
- TBox + ABox 로드 -> SHACL 검증 -> SPARQL 추출 -> ABC 건당 원가·공헌이익·매출총이익 산정 -> outputs/report.json
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pyshacl import validate
from rdflib import Graph

BASE_DIR = Path(__file__).resolve().parent.parent
ONTOLOGY_DIR = BASE_DIR / "ontology"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUTS_DIR = BASE_DIR / "outputs"


def load_and_validate() -> tuple[Graph, bool, str]:
    data_graph = Graph()
    data_graph.parse(ONTOLOGY_DIR / "tbox.ttl", format="turtle")
    data_graph.parse(ONTOLOGY_DIR / "abox.ttl", format="turtle")

    shapes_graph = Graph()
    shapes_graph.parse(ONTOLOGY_DIR / "shapes.ttl", format="turtle")

    conforms, _, report_text = validate(
        data_graph,
        shacl_graph=shapes_graph,
        inference="rdfs",
        abort_on_first=False,
    )
    return data_graph, bool(conforms), str(report_text)


def extract_task_rows(data_graph: Graph) -> list[dict[str, Any]]:
    query_text = (QUERIES_DIR / "01-extract_task_costs.rq").read_text(encoding="utf-8")
    rows: list[dict[str, Any]] = []
    for row in data_graph.query(query_text):
        rows.append(
            {
                "task_id": str(row.task).split("#")[-1],
                "task_label": str(row.taskLabel),
                "monthly_volume": int(row.monthlyVolume),
                "avg_input_tokens": int(row.avgInputTokens),
                "avg_output_tokens": int(row.avgOutputTokens),
                "infra_overhead_usd": float(row.infraOverhead),
                "escalation_rate": float(row.escalationRate),
                "escalation_cost_usd": float(row.escalationCost),
                "unit_revenue_usd": float(row.unitRevenue),
                "model_label": str(row.modelLabel),
                "model_tier": str(row.modelTier),
                "input_price_per_1m": float(row.inputPrice),
                "output_price_per_1m": float(row.outputPrice),
                "active_accounts": int(row.activeAccounts),
                "monthly_arpu_usd": float(row.monthlyARPU),
                "fixed_platform_cogs_usd": float(row.fixedPlatformCOGS),
                "tool_label": str(row.toolLabel) if row.toolLabel is not None else None,
                "tool_cost_per_call_usd": float(row.toolCost) if row.toolCost is not None else 0.0,
                "calls_per_request": float(row.callsPerReq) if row.callsPerReq is not None else 0.0,
            }
        )
    return rows


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    rows = extract_task_rows(data_graph)
    if not rows:
        raise RuntimeError("SPARQL query returned no task rows.")

    tasks_map: dict[str, dict[str, Any]] = {}
    service_meta: dict[str, Any] = {}

    for r in rows:
        service_meta = {
            "active_accounts": r["active_accounts"],
            "monthly_arpu_usd": r["monthly_arpu_usd"],
            "monthly_revenue_from_arpu_usd": round(r["active_accounts"] * r["monthly_arpu_usd"], 2),
            "fixed_platform_cogs_usd": r["fixed_platform_cogs_usd"],
        }
        tid = r["task_id"]
        if tid not in tasks_map:
            llm_cost = (
                (r["avg_input_tokens"] / 1_000_000.0) * r["input_price_per_1m"]
                + (r["avg_output_tokens"] / 1_000_000.0) * r["output_price_per_1m"]
            )
            esc_cost = r["escalation_rate"] * r["escalation_cost_usd"]
            tasks_map[tid] = {
                "task_id": tid,
                "task_label": r["task_label"],
                "model_tier": r["model_tier"],
                "model_label": r["model_label"],
                "monthly_volume": r["monthly_volume"],
                "avg_input_tokens": r["avg_input_tokens"],
                "avg_output_tokens": r["avg_output_tokens"],
                "unit_revenue_usd": r["unit_revenue_usd"],
                "llm_token_cost_usd": llm_cost,
                "tool_call_cost_usd": 0.0,
                "infra_overhead_cost_usd": r["infra_overhead_usd"],
                "escalation_expected_cost_usd": esc_cost,
                "escalation_rate": r["escalation_rate"],
                "tools": [],
            }

        if r["tool_label"] is not None:
            t_cost = r["tool_cost_per_call_usd"] * r["calls_per_request"]
            tasks_map[tid]["tool_call_cost_usd"] += t_cost
            tasks_map[tid]["tools"].append(
                {
                    "tool_label": r["tool_label"],
                    "calls_per_request": r["calls_per_request"],
                    "cost_per_call_usd": r["tool_cost_per_call_usd"],
                    "unit_cost_usd": round(t_cost, 6),
                }
            )

    total_volume = sum(t["monthly_volume"] for t in tasks_map.values())
    total_revenue = 0.0
    total_variable_cost = 0.0
    total_llm_cost = 0.0
    total_tool_cost = 0.0
    total_infra_cost = 0.0
    total_escalation_cost = 0.0

    task_results: list[dict[str, Any]] = []
    for t in tasks_map.values():
        unit_total = (
            t["llm_token_cost_usd"]
            + t["tool_call_cost_usd"]
            + t["infra_overhead_cost_usd"]
            + t["escalation_expected_cost_usd"]
        )
        unit_cm = t["unit_revenue_usd"] - unit_total
        unit_cm_pct = (unit_cm / t["unit_revenue_usd"]) * 100.0 if t["unit_revenue_usd"] > 0 else 0.0

        monthly_rev = t["monthly_volume"] * t["unit_revenue_usd"]
        monthly_var_cost = t["monthly_volume"] * unit_total
        monthly_cm = monthly_rev - monthly_var_cost

        total_revenue += monthly_rev
        total_variable_cost += monthly_var_cost
        total_llm_cost += t["monthly_volume"] * t["llm_token_cost_usd"]
        total_tool_cost += t["monthly_volume"] * t["tool_call_cost_usd"]
        total_infra_cost += t["monthly_volume"] * t["infra_overhead_cost_usd"]
        total_escalation_cost += t["monthly_volume"] * t["escalation_expected_cost_usd"]

        task_results.append(
            {
                "task_id": t["task_id"],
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

    # Order tasks by unit_total_cost_usd ascending for clear presentation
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
                "llm_tokens": round(total_llm_cost, 2),
                "tool_calls": round(total_tool_cost, 2),
                "infra_overhead": round(total_infra_cost, 2),
                "human_escalation": round(total_escalation_cost, 2),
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
