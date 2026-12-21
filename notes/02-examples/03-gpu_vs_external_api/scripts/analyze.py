#!/usr/bin/env python3
"""
Example 03: Self-Hosted GPU vs External LLM API BEP Analysis (+ 01<->03 Integrated Network+Compute BEP)
- Topology (RDF/OWL + SHACL): Pure InfrastructureOption -> ComputeResource / PricingPlan / Workload structure
- External Data (CSV / YAML): Pricing, capacity, utilization scenarios, and Example 01 network costs
- Computation (NumPy): Compute-only BEP, utilization sensitivity, and Integrated Network+Compute BEP
"""
from __future__ import annotations

import csv
import json
import math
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


def load_external_data() -> tuple[dict[tuple[str, str], dict[str, float]], dict[str, Any]]:
    pricing: dict[tuple[str, str], dict[str, float]] = {}
    with (DATA_DIR / "pricing.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["item_type"], row["item_key"])
            pricing.setdefault(key, {})[row["metric_key"]] = float(row["value"])

    scenarios = yaml.safe_load((DATA_DIR / "scenarios.yaml").read_text(encoding="utf-8"))
    return pricing, scenarios


def extract_options(
    data_graph: Graph,
    pricing: dict[tuple[str, str], dict[str, float]],
    scenarios: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    query_text = (QUERIES_DIR / "01-extract_options.rq").read_text(encoding="utf-8")
    options: dict[str, dict[str, Any]] = {}
    for row in data_graph.query(query_text):
        opt_type = str(row.optionType)
        res_p = pricing[("resource", str(row.resKey))]
        plan_p = pricing[("plan", str(row.planKey))]
        wl = scenarios["workloads"][str(row.workloadKey)]

        avg_in = int(wl["avg_input_tokens_per_req"])
        avg_out = int(wl["avg_output_tokens_per_req"])
        in_price = float(plan_p["input_price_per_1m_usd"])
        out_price = float(plan_p["output_price_per_1m_usd"])
        var_ops = float(plan_p["variable_ops_per_req_usd"])
        var_per_req = (avg_in / 1_000_000.0) * in_price + (avg_out / 1_000_000.0) * out_price + var_ops

        options[opt_type] = {
            "option_id": str(row.option).split("#")[-1],
            "option_label": str(row.optionLabel),
            "option_type": opt_type,
            "resource_key": str(row.resKey),
            "resource_label": str(row.resLabel),
            "gpu_count_per_cluster": int(res_p["gpu_count_per_cluster"]),
            "max_monthly_req_at_100pct": int(res_p["max_monthly_req_at_100pct"]),
            "baseline_utilization": float(res_p["baseline_utilization"]),
            "plan_key": str(row.planKey),
            "plan_label": str(row.planLabel),
            "gpu_cluster_lease_usd": float(plan_p["gpu_cluster_lease_usd"]),
            "mlops_fixed_usd": float(plan_p["mlops_fixed_usd"]),
            "base_fixed_monthly_usd": float(plan_p["gpu_cluster_lease_usd"]) + float(plan_p["mlops_fixed_usd"]),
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
    gpu_opt: dict[str, Any],
    requests_per_month: int,
    utilization: float,
    net_fixed_usd: float = 0.0,
    net_var_per_req_usd: float = 0.0,
) -> tuple[float, int, float]:
    eff_cap_per_cluster = gpu_opt["max_monthly_req_at_100pct"] * utilization
    clusters_needed = max(1, math.ceil(requests_per_month / eff_cap_per_cluster))
    fixed_cost = clusters_needed * gpu_opt["gpu_cluster_lease_usd"] + gpu_opt["mlops_fixed_usd"] + net_fixed_usd
    var_cost = requests_per_month * (gpu_opt["variable_cost_per_req_usd"] + net_var_per_req_usd)
    return fixed_cost + var_cost, clusters_needed, eff_cap_per_cluster


def compute_bep_for_utilization(
    api_opt: dict[str, Any],
    gpu_opt: dict[str, Any],
    utilization: float,
    api_net_fixed_usd: float = 0.0,
    api_net_var_per_req_usd: float = 0.0,
    gpu_net_fixed_usd: float = 0.0,
    gpu_net_var_per_req_usd: float = 0.0,
) -> dict[str, Any]:
    """
    클러스터 단위 계단형 고정비(step-fixed cost)와 네트워크 비용(선택)을 고려한 최소 손익분기점(BEP) 계산:
    k개 클러스터 고정비 F_gpu(k) = k * lease + mlops + F_net_gpu,
    API 고정비 F_api = F_net_api 일 때,
    Q_k = (F_gpu(k) - F_api) / ((v_api + v_net_api) - (v_gpu + v_net_gpu))
    """
    v_api = api_opt["variable_cost_per_req_usd"] + api_net_var_per_req_usd
    v_gpu = gpu_opt["variable_cost_per_req_usd"] + gpu_net_var_per_req_usd
    margin_per_req = v_api - v_gpu
    if margin_per_req <= 0:
        raise ValueError("GPU variable cost must be lower than API variable cost for BEP to exist.")

    eff_cap_per_cluster = gpu_opt["max_monthly_req_at_100pct"] * utilization
    tokens_per_req = api_opt["avg_total_tokens_per_req"]

    bep_requests = None
    bep_clusters = None
    bep_fixed_usd = None

    for k in range(1, 20):
        f_gpu_k = k * gpu_opt["gpu_cluster_lease_usd"] + gpu_opt["mlops_fixed_usd"] + gpu_net_fixed_usd
        delta_fixed = f_gpu_k - api_net_fixed_usd
        q_k = delta_fixed / margin_per_req
        if q_k <= k * eff_cap_per_cluster:
            bep_requests = math.ceil(q_k)
            bep_clusters = k
            bep_fixed_usd = f_gpu_k
            break

    if bep_requests is None or bep_clusters is None or bep_fixed_usd is None:
        raise RuntimeError(f"No feasible BEP found within 20 clusters at utilization={utilization:.0%}.")

    cost_at_10m_api = api_net_fixed_usd + 10_000_000 * v_api
    cost_at_10m_gpu, clusters_10m, _ = compute_gpu_monthly_cost(
        gpu_opt, 10_000_000, utilization, gpu_net_fixed_usd, gpu_net_var_per_req_usd
    )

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

    pricing, scenarios = load_external_data()
    options = extract_options(data_graph, pricing, scenarios)
    if "external_api" not in options or "self_hosted_gpu" not in options:
        raise RuntimeError("Both external_api and self_hosted_gpu options must exist in topology.")

    api_opt = options["external_api"]
    gpu_opt = options["self_hosted_gpu"]
    base_util = gpu_opt["baseline_utilization"]
    tokens_per_req = api_opt["avg_total_tokens_per_req"]
    demand_levels = [int(d) for d in scenarios["demand_levels_req"]]
    utilization_levels = [float(u) for u in scenarios["utilization_levels"]]

    # (a) Compute-Only 1-cluster theoretical continuous BEP
    single_cluster_bep_exact = gpu_opt["base_fixed_monthly_usd"] / (
        api_opt["variable_cost_per_req_usd"] - gpu_opt["variable_cost_per_req_usd"]
    )
    single_cluster_bep_req = math.ceil(single_cluster_bep_exact)

    # Demand sweep at baseline utilization (60%) using NumPy vectorization
    req_arr = np.array(demand_levels, dtype=float)
    api_costs_arr = req_arr * api_opt["variable_cost_per_req_usd"]
    eff_cap_60 = gpu_opt["max_monthly_req_at_100pct"] * base_util
    clusters_arr = np.maximum(1, np.ceil(req_arr / eff_cap_60)).astype(int)
    gpu_costs_arr = (
        clusters_arr * gpu_opt["gpu_cluster_lease_usd"]
        + gpu_opt["mlops_fixed_usd"]
        + req_arr * gpu_opt["variable_cost_per_req_usd"]
    )

    cost_curve: list[dict[str, Any]] = []
    for idx, req in enumerate(demand_levels):
        api_cost = float(api_costs_arr[idx])
        gpu_cost = float(gpu_costs_arr[idx])
        clusters = int(clusters_arr[idx])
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

    # Utilization sensitivity (40% / 60% / 80%) - Compute-only
    sensitivity = [
        compute_bep_for_utilization(api_opt, gpu_opt, u) for u in utilization_levels
    ]

    # (b) Integrated Network (Example 01) + Compute (Example 03) BEP
    integrated_bep: dict[str, Any] = {}
    for sc in scenarios["network_integration_scenarios"]:
        api_nk = sc["api_network_key"]
        gpu_nk = sc["gpu_network_key"]
        api_nf = pricing[("network_ex01", api_nk)]["monthly_fixed_usd"] if api_nk else 0.0
        api_nv = pricing[("network_ex01", api_nk)]["variable_per_req_usd"] if api_nk else 0.0
        gpu_nf = pricing[("network_ex01", gpu_nk)]["monthly_fixed_usd"] if gpu_nk else 0.0
        gpu_nv = pricing[("network_ex01", gpu_nk)]["variable_per_req_usd"] if gpu_nk else 0.0

        v_api_tot = api_opt["variable_cost_per_req_usd"] + api_nv
        v_gpu_tot = gpu_opt["variable_cost_per_req_usd"] + gpu_nv
        delta_fixed_1c = (gpu_opt["base_fixed_monthly_usd"] + gpu_nf) - api_nf
        bep_1c_exact = delta_fixed_1c / (v_api_tot - v_gpu_tot)
        bep_1c_req = math.ceil(bep_1c_exact)

        bep_shift_req = bep_1c_req - single_cluster_bep_req
        bep_shift_pct = round((bep_shift_req / single_cluster_bep_req) * 100.0, 2)

        util_sens = [
            compute_bep_for_utilization(
                api_opt, gpu_opt, u, api_nf, api_nv, gpu_nf, gpu_nv
            )
            for u in utilization_levels
        ]

        integrated_bep[sc["id"]] = {
            "label": sc["label"],
            "api_network_monthly_at_10m_usd": round(api_nf + 10_000_000 * api_nv, 2),
            "gpu_network_monthly_at_10m_usd": round(gpu_nf + 10_000_000 * gpu_nv, 2),
            "api_total_variable_per_req_usd": round(v_api_tot, 6),
            "gpu_total_variable_per_req_usd": round(v_gpu_tot, 6),
            "single_cluster_bep_requests_per_month": bep_1c_req,
            "single_cluster_bep_billions_tokens": round((bep_1c_req * tokens_per_req) / 1e9, 3),
            "bep_shift_vs_compute_only_req": bep_shift_req,
            "bep_shift_vs_compute_only_pct": bep_shift_pct,
            "utilization_sensitivity": util_sens,
        }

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
        "integrated_network_compute_bep": integrated_bep,
    }

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUTS_DIR / "report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    bep_1 = report["single_cluster_bep"]
    print("=== Example 03: Self-Hosted GPU vs External LLM API (Compute + 01<->03 Integrated BEP) ===")
    print(
        f"SHACL Conforms: {report['shacl_conforms']} | "
        f"Compute-Only 1-Cluster BEP: {bep_1['requests_per_month']:,} req/mo ({bep_1['billions_tokens_per_month']:.3f}B tokens/mo)"
    )
    print("\n[01<->03 Integrated Network + Compute BEP Comparison]")
    for sc_id, sc in report["integrated_network_compute_bep"].items():
        s60 = next(s for s in sc["utilization_sensitivity"] if s["utilization_pct"] == 60)
        s40 = next(s for s in sc["utilization_sensitivity"] if s["utilization_pct"] == 40)
        print(
            f"- {sc['label']}: 1C BEP={sc['single_cluster_bep_requests_per_month']:,} req/mo "
            f"({sc['bep_shift_vs_compute_only_pct']:+.2f}%) | "
            f"40% util BEP={s40['bep_requests_per_month']:,} ({s40['bep_clusters_required']}C) | "
            f"@10M(60%) saving=${s60['monthly_saving_at_10m_usd']:+,.2f}/mo"
        )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
