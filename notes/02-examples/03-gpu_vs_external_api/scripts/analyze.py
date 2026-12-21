#!/usr/bin/env python3
"""
Example 03: 자체 GPU 추론 클러스터 vs 외부 LLM API 손익분기점(BEP) 및 가동률 민감도 분석
- TBox + ABox 로드 -> SHACL 검증 -> SPARQL 추출 -> 수요별 비용 곡선·정확한 BEP·가동률 민감도 산출 -> outputs/report.json
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from pyshacl import validate
from rdflib import Graph

BASE_DIR = Path(__file__).resolve().parent.parent
ONTOLOGY_DIR = BASE_DIR / "ontology"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUTS_DIR = BASE_DIR / "outputs"

DEMAND_LEVELS_REQ = [
    500_000,
    1_000_000,
    2_000_000,
    3_000_000,
    5_000_000,
    6_000_000,
    7_000_000,
    8_000_000,
    10_000_000,
    15_000_000,
    20_000_000,
]

UTILIZATION_LEVELS = [0.40, 0.60, 0.80]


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


def extract_options(data_graph: Graph) -> dict[str, dict[str, Any]]:
    query_text = (QUERIES_DIR / "01-extract_options.rq").read_text(encoding="utf-8")
    options: dict[str, dict[str, Any]] = {}
    for row in data_graph.query(query_text):
        opt_type = str(row.optionType)
        avg_in = int(row.avgInTokens)
        avg_out = int(row.avgOutTokens)
        in_price = float(row.inPrice)
        out_price = float(row.outPrice)
        var_ops = float(row.varOps)
        var_per_req = (avg_in / 1_000_000.0) * in_price + (avg_out / 1_000_000.0) * out_price + var_ops

        options[opt_type] = {
            "option_id": str(row.option).split("#")[-1],
            "option_label": str(row.optionLabel),
            "option_type": opt_type,
            "resource_label": str(row.resLabel),
            "gpu_count_per_cluster": int(row.gpuCount),
            "max_monthly_req_at_100pct": int(row.maxMonthlyReq),
            "baseline_utilization": float(row.baselineUtil),
            "plan_label": str(row.planLabel),
            "gpu_cluster_lease_usd": float(row.gpuLease),
            "mlops_fixed_usd": float(row.mlopsFixed),
            "base_fixed_monthly_usd": float(row.gpuLease) + float(row.mlopsFixed),
            "input_price_per_1m_usd": in_price,
            "output_price_per_1m_usd": out_price,
            "variable_ops_per_req_usd": var_ops,
            "variable_cost_per_req_usd": var_per_req,
            "avg_input_tokens": avg_in,
            "avg_output_tokens": avg_out,
            "avg_total_tokens_per_req": avg_in + avg_out,
        }
    return options


def compute_gpu_monthly_cost(
    gpu_opt: dict[str, Any], requests_per_month: int, utilization: float
) -> tuple[float, int, float]:
    eff_cap_per_cluster = gpu_opt["max_monthly_req_at_100pct"] * utilization
    clusters_needed = max(1, math.ceil(requests_per_month / eff_cap_per_cluster))
    fixed_cost = clusters_needed * gpu_opt["gpu_cluster_lease_usd"] + gpu_opt["mlops_fixed_usd"]
    var_cost = requests_per_month * gpu_opt["variable_cost_per_req_usd"]
    return fixed_cost + var_cost, clusters_needed, eff_cap_per_cluster


def compute_bep_for_utilization(
    api_opt: dict[str, Any], gpu_opt: dict[str, Any], utilization: float
) -> dict[str, Any]:
    """
    클러스터 단위 계단형 고정비(step-fixed cost)를 고려한 최소 손익분기점(BEP) 계산:
    k개 클러스터의 고정비 F_k = k * lease + mlops 일 때,
    연속 해 Q_k = (F_k - F_api) / (v_api - v_gpu) 가 k개 클러스터 유효 처리량 (k * C_eff) 이하이면
    해당 k에서 최초 BEP 달성.
    """
    v_api = api_opt["variable_cost_per_req_usd"]
    v_gpu = gpu_opt["variable_cost_per_req_usd"]
    margin_per_req = v_api - v_gpu
    if margin_per_req <= 0:
        raise ValueError("GPU variable cost must be lower than API variable cost for BEP to exist.")

    eff_cap_per_cluster = gpu_opt["max_monthly_req_at_100pct"] * utilization
    tokens_per_req = api_opt["avg_total_tokens_per_req"]

    bep_requests = None
    bep_clusters = None
    bep_fixed_usd = None

    for k in range(1, 20):
        f_k = k * gpu_opt["gpu_cluster_lease_usd"] + gpu_opt["mlops_fixed_usd"]
        q_k = f_k / margin_per_req
        if q_k <= k * eff_cap_per_cluster:
            bep_requests = math.ceil(q_k)
            bep_clusters = k
            bep_fixed_usd = f_k
            break

    if bep_requests is None or bep_clusters is None or bep_fixed_usd is None:
        raise RuntimeError(f"No feasible BEP found within 20 clusters at utilization={utilization:.0%}.")

    cost_at_10m_api = 10_000_000 * v_api
    cost_at_10m_gpu, clusters_10m, _ = compute_gpu_monthly_cost(gpu_opt, 10_000_000, utilization)

    return {
        "utilization_pct": int(round(utilization * 100)),
        "effective_capacity_per_cluster_req": int(round(eff_cap_per_cluster)),
        "bep_clusters_required": bep_clusters,
        "bep_fixed_cost_usd": round(bep_fixed_usd, 2),
        "bep_requests_per_month": bep_requests,
        "bep_tokens_per_month": bep_requests * tokens_per_req,
        "bep_billions_tokens_per_month": round((bep_requests * tokens_per_req) / 1e9, 3),
        "monthly_cost_at_10m_api_usd": round(cost_at_10m_api, 2),
        "monthly_cost_at_10m_gpu_usd": round(cost_at_10m_gpu, 2),
        "clusters_at_10m": clusters_10m,
        "monthly_saving_at_10m_usd": round(cost_at_10m_api - cost_at_10m_gpu, 2),
    }


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    options = extract_options(data_graph)
    if "external_api" not in options or "self_hosted_gpu" not in options:
        raise RuntimeError("Both external_api and self_hosted_gpu options must exist in ontology.")

    api_opt = options["external_api"]
    gpu_opt = options["self_hosted_gpu"]
    base_util = gpu_opt["baseline_utilization"]
    tokens_per_req = api_opt["avg_total_tokens_per_req"]

    # 1-cluster theoretical continuous BEP
    single_cluster_bep_exact = gpu_opt["base_fixed_monthly_usd"] / (
        api_opt["variable_cost_per_req_usd"] - gpu_opt["variable_cost_per_req_usd"]
    )
    single_cluster_bep_req = math.ceil(single_cluster_bep_exact)

    # Demand sweep at baseline utilization (60%)
    cost_curve: list[dict[str, Any]] = []
    for req in DEMAND_LEVELS_REQ:
        api_cost = req * api_opt["variable_cost_per_req_usd"]
        gpu_cost, clusters, _ = compute_gpu_monthly_cost(gpu_opt, req, base_util)
        diff = api_cost - gpu_cost
        winner = "Self-Hosted GPU" if gpu_cost < api_cost else "External API"
        cost_curve.append(
            {
                "monthly_requests": req,
                "monthly_requests_m": round(req / 1e6, 2),
                "monthly_tokens_b": round((req * tokens_per_req) / 1e9, 2),
                "external_api_cost_usd": round(api_cost, 2),
                "self_hosted_gpu_cost_usd": round(gpu_cost, 2),
                "gpu_clusters_needed": clusters,
                "monthly_saving_with_gpu_usd": round(diff, 2),
                "recommended_option": winner,
            }
        )

    # Utilization sensitivity (40% / 60% / 80%)
    sensitivity = [
        compute_bep_for_utilization(api_opt, gpu_opt, u) for u in UTILIZATION_LEVELS
    ]

    report = {
        "example": "03-gpu_vs_external_api",
        "shacl_conforms": conforms,
        "parameters": {
            "avg_input_tokens_per_req": api_opt["avg_input_tokens"],
            "avg_output_tokens_per_req": api_opt["avg_output_tokens"],
            "avg_total_tokens_per_req": tokens_per_req,
            "api_variable_cost_per_req_usd": round(api_opt["variable_cost_per_req_usd"], 6),
            "gpu_variable_cost_per_req_usd": round(gpu_opt["variable_cost_per_req_usd"], 6),
            "gpu_base_fixed_monthly_usd": round(gpu_opt["base_fixed_monthly_usd"], 2),
            "gpu_cluster_lease_usd": round(gpu_opt["gpu_cluster_lease_usd"], 2),
            "mlops_fixed_monthly_usd": round(gpu_opt["mlops_fixed_usd"], 2),
            "gpu_max_monthly_req_at_100pct": gpu_opt["max_monthly_req_at_100pct"],
            "baseline_utilization_pct": int(round(base_util * 100)),
        },
        "single_cluster_bep": {
            "exact_requests_per_month": round(single_cluster_bep_exact, 2),
            "requests_per_month": single_cluster_bep_req,
            "tokens_per_month": single_cluster_bep_req * tokens_per_req,
            "billions_tokens_per_month": round((single_cluster_bep_req * tokens_per_req) / 1e9, 3),
        },
        "cost_curve_baseline_60pct": cost_curve,
        "utilization_sensitivity": sensitivity,
    }

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUTS_DIR / "report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    bep_1 = report["single_cluster_bep"]
    print("=== Example 03: Self-Hosted GPU vs External LLM API (BEP) ===")
    print(
        f"SHACL Conforms: {report['shacl_conforms']} | "
        f"1-Cluster BEP: {bep_1['requests_per_month']:,} req/mo ({bep_1['billions_tokens_per_month']:.3f}B tokens/mo)"
    )
    print("\n[Demand Sweep @ 60% GPU Utilization]")
    print(f"{'Requests (M)':>12} {'API ($/mo)':>13} {'GPU ($/mo)':>13} {'Clusters':>9} {'Winner':>18}")
    print("-" * 70)
    for row in report["cost_curve_baseline_60pct"]:
        print(
            f"{row['monthly_requests_m']:>12.1f} "
            f"{row['external_api_cost_usd']:>13,.2f} "
            f"{row['self_hosted_gpu_cost_usd']:>13,.2f} "
            f"{row['gpu_clusters_needed']:>9d} "
            f"{row['recommended_option']:>18}"
        )
    print("\n[GPU Utilization Sensitivity]")
    for s in report["utilization_sensitivity"]:
        print(
            f"Util {s['utilization_pct']:>2}% -> BEP: {s['bep_requests_per_month']:,} req/mo "
            f"({s['bep_billions_tokens_per_month']:.3f}B tok/mo, {s['bep_clusters_required']} cluster(s)) | "
            f"@10M saving: ${s['monthly_saving_at_10m_usd']:+,.2f}/mo"
        )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
