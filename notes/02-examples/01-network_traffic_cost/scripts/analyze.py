#!/usr/bin/env python3
"""
Example 01: AI Agent 네트워크 아키텍처별 월간 트래픽 비용 분석
- TBox + ABox 로드 (rdflib) -> SHACL 검증 (pyshacl) -> SPARQL 추출 -> 월간 비용 산정 -> outputs/report.json 저장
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


def extract_flows(data_graph: Graph) -> list[dict[str, Any]]:
    query_text = (QUERIES_DIR / "01-extract_flows.rq").read_text(encoding="utf-8")
    rows: list[dict[str, Any]] = []
    for row in data_graph.query(query_text):
        rows.append(
            {
                "option_id": str(row.option).split("#")[-1],
                "option_label": str(row.optionLabel),
                "monthly_requests": int(row.monthlyRequests),
                "flow_id": str(row.flow).split("#")[-1],
                "flow_label": str(row.flowLabel),
                "source_label": str(row.sourceLabel),
                "target_label": str(row.targetLabel),
                "volume_gb": float(row.volumeGB),
                "rule_id": str(row.rule).split("#")[-1],
                "rule_label": str(row.ruleLabel),
                "category": str(row.category),
                "unit_price_usd_per_gb": float(row.unitPrice),
                "fixed_monthly_fee_usd": float(row.fixedMonthlyFee),
            }
        )
    return rows


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    flows = extract_flows(data_graph)
    if not flows:
        raise RuntimeError("SPARQL query returned no data flows.")

    options_map: dict[str, dict[str, Any]] = {}
    seen_rules_per_option: dict[str, set[str]] = {}

    for f in flows:
        opt_id = f["option_id"]
        if opt_id not in options_map:
            options_map[opt_id] = {
                "option_id": opt_id,
                "option_label": f["option_label"],
                "monthly_requests": f["monthly_requests"],
                "total_volume_gb": 0.0,
                "variable_cost_usd": 0.0,
                "fixed_cost_usd": 0.0,
                "total_monthly_cost_usd": 0.0,
                "cost_by_category_usd": {},
                "flows": [],
            }
            seen_rules_per_option[opt_id] = set()

        opt = options_map[opt_id]
        var_cost = round(f["volume_gb"] * f["unit_price_usd_per_gb"], 4)

        # 고정비(NAT GW, VPC Endpoint 등)는 동일 대안 내 동일 PricingRule당 1회만 계상
        applied_fixed = 0.0
        if f["rule_id"] not in seen_rules_per_option[opt_id]:
            seen_rules_per_option[opt_id].add(f["rule_id"])
            applied_fixed = f["fixed_monthly_fee_usd"]

        opt["total_volume_gb"] += f["volume_gb"]
        opt["variable_cost_usd"] += var_cost
        opt["fixed_cost_usd"] += applied_fixed

        cat = f["category"]
        opt["cost_by_category_usd"][cat] = round(
            opt["cost_by_category_usd"].get(cat, 0.0) + var_cost + applied_fixed, 2
        )

        opt["flows"].append(
            {
                "flow_id": f["flow_id"],
                "flow_label": f["flow_label"],
                "source": f["source_label"],
                "target": f["target_label"],
                "category": cat,
                "volume_gb": f["volume_gb"],
                "unit_price_usd_per_gb": f["unit_price_usd_per_gb"],
                "variable_cost_usd": round(var_cost, 2),
                "applied_fixed_fee_usd": round(applied_fixed, 2),
            }
        )

    baseline_total = None
    for opt in options_map.values():
        opt["total_volume_gb"] = round(opt["total_volume_gb"], 2)
        opt["variable_cost_usd"] = round(opt["variable_cost_usd"], 2)
        opt["fixed_cost_usd"] = round(opt["fixed_cost_usd"], 2)
        opt["total_monthly_cost_usd"] = round(opt["variable_cost_usd"] + opt["fixed_cost_usd"], 2)
        opt["annual_cost_usd"] = round(opt["total_monthly_cost_usd"] * 12, 2)
        opt["cost_per_1k_requests_usd"] = round(
            opt["total_monthly_cost_usd"] / (opt["monthly_requests"] / 1000.0), 6
        )
        if opt["option_id"] == "Opt_Baseline":
            baseline_total = opt["total_monthly_cost_usd"]

    for opt in options_map.values():
        if baseline_total and baseline_total > 0:
            saving = round(baseline_total - opt["total_monthly_cost_usd"], 2)
            saving_pct = round((saving / baseline_total) * 100.0, 2)
            opt["monthly_saving_vs_baseline_usd"] = saving
            opt["annual_saving_vs_baseline_usd"] = round(saving * 12, 2)
            opt["saving_pct_vs_baseline"] = saving_pct

    report = {
        "example": "01-network_traffic_cost",
        "shacl_conforms": conforms,
        "flow_count": len(flows),
        "options": list(options_map.values()),
    }

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUTS_DIR / "report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    print("=== Example 01: AI Agent Network Traffic Cost Summary ===")
    print(f"SHACL Conforms: {report['shacl_conforms']} | Flows Extracted: {report['flow_count']}")
    print(f"{'Option':<52} {'Var ($)':>10} {'Fix ($)':>9} {'Total ($)':>11} {'Saving (%)':>11}")
    print("-" * 97)
    for opt in report["options"]:
        print(
            f"{opt['option_label']:<52} "
            f"{opt['variable_cost_usd']:>10,.2f} "
            f"{opt['fixed_cost_usd']:>9,.2f} "
            f"{opt['total_monthly_cost_usd']:>11,.2f} "
            f"{opt['saving_pct_vs_baseline']:>10.2f}%"
        )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
