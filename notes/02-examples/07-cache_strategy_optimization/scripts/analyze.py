#!/usr/bin/env python3
"""
Example 07: Cache Strategy Optimization (Prompt / Semantic / Response Cache)
- Topology (RDF/OWL + SHACL): CacheLayer, WorkloadType, CachingPolicy + PII shared-cache prohibition
- External Data (CSV / YAML): workload_patterns.csv, cache_configs.csv, params.yaml
- Computation (NumPy): Analytical + Monte Carlo (2,000 trials) optimization over TTL x Similarity Threshold -> outputs/report.json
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
QUERY_PATH = BASE_DIR / "queries" / "01-extract_cache_policies.rq"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"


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


def load_external_data() -> tuple[dict[str, dict[str, float]], list[dict[str, Any]], dict[str, Any]]:
    workloads: dict[str, dict[str, float]] = {}
    with (DATA_DIR / "workload_patterns.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            workloads[row["workload_key"]] = {
                "monthly_requests": float(row["monthly_requests"]),
                "repeat_concentration": float(row["repeat_concentration"]),
                "avg_input_tokens": float(row["avg_input_tokens"]),
                "avg_output_tokens": float(row["avg_output_tokens"]),
                "base_latency_ms": float(row["base_latency_ms"]),
                "p95_latency_ms": float(row["p95_latency_ms"]),
                "knowledge_change_rate_per_day": float(row["knowledge_change_rate_per_day"]),
                "avg_entry_kb": float(row["avg_entry_kb"]),
            }

    configs: list[dict[str, Any]] = []
    with (DATA_DIR / "cache_configs.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            configs.append(
                {
                    "config_id": row["config_id"],
                    "ttl_minutes": int(row["ttl_minutes"]),
                    "similarity_threshold": float(row["similarity_threshold"]),
                    "cache_infra_cost_per_gb_usd": float(row["cache_infra_cost_per_gb_usd"]),
                    "staleness_penalty_usd_per_hit": float(row["staleness_penalty_usd_per_hit"]),
                    "false_positive_penalty_usd_per_hit": float(row["false_positive_penalty_usd_per_hit"]),
                }
            )

    params = yaml.safe_load((DATA_DIR / "params.yaml").read_text(encoding="utf-8"))
    return workloads, configs, params


def extract_allowed_policies(data_graph: Graph) -> dict[str, dict[str, Any]]:
    query_text = QUERY_PATH.read_text(encoding="utf-8")
    policies_by_workload: dict[str, dict[str, Any]] = {}
    for row in data_graph.query(query_text):
        wk = str(row.workloadKey)
        entry = policies_by_workload.setdefault(
            wk,
            {
                "workload_key": wk,
                "workload_label": str(row.workloadLabel),
                "contains_pii": str(row.containsPII).lower() == "true",
                "allowed_layers": [],
            },
        )
        entry["allowed_layers"].append(
            {
                "layer_key": str(row.layerKey),
                "layer_label": str(row.layerLabel),
                "shared_scope": str(row.sharedScope).lower() == "true",
            }
        )
    return policies_by_workload


def _evaluate_workload_config(
    w_data: dict[str, float],
    allowed_layer_keys: set[str],
    cfg: dict[str, Any],
    params: dict[str, Any],
    vol_mult: np.ndarray | float = 1.0,
    change_mult: np.ndarray | float = 1.0,
    fp_mult: np.ndarray | float = 1.0,
) -> dict[str, Any]:
    """Compute analytical (scalar) or Monte Carlo (vectorized) cache economics for one workload."""
    llm_p = params["llm_pricing"]
    cp = params["cache_performance"]

    in_rate = llm_p["input_price_per_1m_usd"] / 1_000_000.0
    out_rate = llm_p["output_price_per_1m_usd"] / 1_000_000.0
    prompt_disc = llm_p["prompt_cache_input_discount"]

    req = w_data["monthly_requests"] * vol_mult
    unit_in_cost = w_data["avg_input_tokens"] * in_rate
    unit_out_cost = w_data["avg_output_tokens"] * out_rate
    unit_total_cost = unit_in_cost + unit_out_cost
    baseline_cost = req * unit_total_cost

    ttl_min = float(cfg["ttl_minutes"])
    sim_key = f"{cfg['similarity_threshold']:.2f}"
    tau = float(cp["ttl_saturation_tau_minutes"])
    ttl_factor = 1.0 - np.exp(-ttl_min / tau)
    repeat_r = w_data["repeat_concentration"]

    # Layer 1: Exact Response Cache (full response hit, skips LLM completely)
    if "response_cache" in allowed_layer_keys:
        resp_hit_rate = repeat_r * float(cp["response_exact_hit_ratio_of_repeat"]) * ttl_factor
    else:
        resp_hit_rate = 0.0

    # Layer 2: Semantic Vector Cache (on remaining misses, skips LLM completely, but has FP risk)
    if "semantic_cache" in allowed_layer_keys:
        sim_mult = float(cp["similarity_hit_multiplier"][sim_key])
        raw_sem = repeat_r * (1.0 - float(cp["response_exact_hit_ratio_of_repeat"])) * ttl_factor * sim_mult
        sem_hit_rate = min(max(raw_sem, 0.0), 0.95 - resp_hit_rate)
        fp_rate = float(cp["similarity_false_positive_rate"][sim_key]) * fp_mult
    else:
        sem_hit_rate = 0.0
        fp_rate = 0.0

    full_hit_rate = resp_hit_rate + sem_hit_rate
    miss_rate = 1.0 - full_hit_rate

    # Layer 3: Prompt Prefix Cache (on misses, discounts input tokens only; no staleness/FP)
    if "prompt_cache" in allowed_layer_keys:
        prompt_hit_rate_on_miss = repeat_r * float(cp["prompt_cache_hit_ratio_of_repeat"]) * min(1.0, ttl_factor * 1.15)
    else:
        prompt_hit_rate_on_miss = 0.0

    # Token cost savings
    full_hit_savings = req * full_hit_rate * unit_total_cost
    prompt_hit_savings = req * miss_rate * prompt_hit_rate_on_miss * (unit_in_cost * prompt_disc)
    token_savings = full_hit_savings + prompt_hit_savings

    # Staleness penalty on full-response hits (Response + Semantic)
    # Expected age of a cached entry ~ 0.5 * TTL
    lambda_per_min = (w_data["knowledge_change_rate_per_day"] * change_mult) / 1440.0
    stale_prob = 1.0 - np.exp(-lambda_per_min * (0.5 * ttl_min))
    stale_hits = req * full_hit_rate * stale_prob
    staleness_cost = stale_hits * cfg["staleness_penalty_usd_per_hit"]

    # False-positive penalty on SemanticCache hits
    fp_hits = req * sem_hit_rate * fp_rate
    fp_cost = fp_hits * cfg["false_positive_penalty_usd_per_hit"]

    # Cache memory footprint (GB): unique entries stored during TTL window
    # Approx requests per minute * TTL * (1 - repeat_r * 0.5) * avg_entry_kb
    req_per_min = req / (30.0 * 1440.0)
    active_layers = (1.0 if "response_cache" in allowed_layer_keys else 0.0) + (
        1.5 if "semantic_cache" in allowed_layer_keys else 0.0
    ) + (0.4 if "prompt_cache" in allowed_layer_keys else 0.0)
    unique_entries = req_per_min * ttl_min * (1.0 - 0.5 * repeat_r) * active_layers
    memory_gb = (unique_entries * w_data["avg_entry_kb"]) / (1024.0 * 1024.0)
    infra_cost = memory_gb * cfg["cache_infra_cost_per_gb_usd"]

    net_savings = token_savings - infra_cost - staleness_cost - fp_cost

    # Effective P95 latency: if full_hit_rate < 0.95, P95 shifts down proportionally to cache offload
    hit_lat = float(cp["cache_hit_latency_ms"])
    effective_p95_ms = w_data["p95_latency_ms"] * (1.0 - 0.65 * full_hit_rate) + hit_lat * (0.65 * full_hit_rate)

    return {
        "baseline_cost": baseline_cost,
        "full_hit_rate": full_hit_rate,
        "prompt_hit_rate": miss_rate * prompt_hit_rate_on_miss,
        "token_savings": token_savings,
        "infra_cost": infra_cost,
        "memory_gb": memory_gb,
        "staleness_cost": staleness_cost,
        "fp_cost": fp_cost,
        "net_savings": net_savings,
        "effective_p95_ms": effective_p95_ms,
    }


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    policies_by_workload = extract_allowed_policies(data_graph)
    if not policies_by_workload:
        raise RuntimeError("SPARQL query returned no caching policies.")

    workloads, configs, params = load_external_data()
    sim_cfg = params["simulation"]
    n_trials = int(sim_cfg["monte_carlo_trials"])
    rng = np.random.default_rng(int(sim_cfg["random_seed"]))

    # Pre-generate common random numbers for fair variance-reduced comparison across configs
    vol_mult = np.clip(rng.normal(1.0, float(sim_cfg["volume_std_rel"]), size=n_trials), 0.6, 1.5)
    change_mult = np.clip(rng.normal(1.0, float(sim_cfg["change_rate_std_rel"]), size=n_trials), 0.4, 2.0)
    fp_mult = np.clip(rng.normal(1.0, float(sim_cfg["fp_rate_std_rel"]), size=n_trials), 0.5, 1.8)

    # No-cache baseline
    llm_p = params["llm_pricing"]
    in_rate = llm_p["input_price_per_1m_usd"] / 1_000_000.0
    out_rate = llm_p["output_price_per_1m_usd"] / 1_000_000.0
    total_requests = sum(workloads[wk]["monthly_requests"] for wk in policies_by_workload)
    baseline_monthly_cost = sum(
        workloads[wk]["monthly_requests"]
        * (workloads[wk]["avg_input_tokens"] * in_rate + workloads[wk]["avg_output_tokens"] * out_rate)
        for wk in policies_by_workload
    )
    baseline_p95_ms = sum(
        workloads[wk]["monthly_requests"] * workloads[wk]["p95_latency_ms"]
        for wk in policies_by_workload
    ) / total_requests

    grid_results: list[dict[str, Any]] = []
    for cfg in configs:
        tot_token_savings = 0.0
        tot_infra_cost = 0.0
        tot_memory_gb = 0.0
        tot_staleness_cost = 0.0
        tot_fp_cost = 0.0
        tot_net_savings = 0.0
        weighted_full_hit = 0.0
        weighted_prompt_hit = 0.0
        weighted_p95 = 0.0

        mc_net_savings = np.zeros(n_trials, dtype=np.float64)
        workload_breakdown: dict[str, Any] = {}

        for wk, pol in policies_by_workload.items():
            w_data = workloads[wk]
            allowed_keys = {layer["layer_key"] for layer in pol["allowed_layers"]}

            res = _evaluate_workload_config(w_data, allowed_keys, cfg, params)
            mc_res = _evaluate_workload_config(
                w_data, allowed_keys, cfg, params,
                vol_mult=vol_mult, change_mult=change_mult, fp_mult=fp_mult,
            )

            w_share = w_data["monthly_requests"] / total_requests
            tot_token_savings += float(res["token_savings"])
            tot_infra_cost += float(res["infra_cost"])
            tot_memory_gb += float(res["memory_gb"])
            tot_staleness_cost += float(res["staleness_cost"])
            tot_fp_cost += float(res["fp_cost"])
            tot_net_savings += float(res["net_savings"])
            weighted_full_hit += float(res["full_hit_rate"]) * w_share
            weighted_prompt_hit += float(res["prompt_hit_rate"]) * w_share
            weighted_p95 += float(res["effective_p95_ms"]) * w_share
            mc_net_savings += mc_res["net_savings"]

            workload_breakdown[pol["workload_label"]] = {
                "contains_pii": pol["contains_pii"],
                "allowed_layers": sorted(allowed_keys),
                "full_hit_rate_pct": round(float(res["full_hit_rate"]) * 100.0, 2),
                "prompt_hit_rate_pct": round(float(res["prompt_hit_rate"]) * 100.0, 2),
                "token_savings_usd": round(float(res["token_savings"]), 2),
                "staleness_cost_usd": round(float(res["staleness_cost"]), 2),
                "fp_cost_usd": round(float(res["fp_cost"]), 2),
                "net_savings_usd": round(float(res["net_savings"]), 2),
            }

        p95_reduction_pct = ((baseline_p95_ms - weighted_p95) / baseline_p95_ms) * 100.0
        grid_results.append(
            {
                "config_id": cfg["config_id"],
                "ttl_minutes": cfg["ttl_minutes"],
                "similarity_threshold": cfg["similarity_threshold"],
                "full_hit_rate_pct": round(weighted_full_hit * 100.0, 2),
                "prompt_hit_rate_pct": round(weighted_prompt_hit * 100.0, 2),
                "token_savings_usd": round(tot_token_savings, 2),
                "cache_memory_gb": round(tot_memory_gb, 3),
                "cache_infra_cost_usd": round(tot_infra_cost, 2),
                "staleness_penalty_usd": round(tot_staleness_cost, 2),
                "false_positive_penalty_usd": round(tot_fp_cost, 2),
                "net_monthly_savings_usd": round(tot_net_savings, 2),
                "net_savings_pct_of_baseline": round((tot_net_savings / baseline_monthly_cost) * 100.0, 2),
                "effective_p95_latency_ms": round(weighted_p95, 1),
                "p95_latency_reduction_pct": round(p95_reduction_pct, 2),
                "monte_carlo": {
                    "trials": n_trials,
                    "mean_net_savings_usd": round(float(np.mean(mc_net_savings)), 2),
                    "p05_net_savings_usd": round(float(np.percentile(mc_net_savings, 5)), 2),
                    "p95_net_savings_usd": round(float(np.percentile(mc_net_savings, 95)), 2),
                    "prob_positive_roi_pct": round(float(np.mean(mc_net_savings > 0) * 100.0), 2),
                },
                "workload_breakdown": workload_breakdown,
            }
        )

    optimal = max(grid_results, key=lambda x: x["net_monthly_savings_usd"])
    worst = min(grid_results, key=lambda x: x["net_monthly_savings_usd"])

    report = {
        "example": "07-cache_strategy_optimization",
        "shacl_conforms": conforms,
        "baseline_no_cache": {
            "total_monthly_requests": int(total_requests),
            "monthly_llm_cost_usd": round(baseline_monthly_cost, 2),
            "blended_p95_latency_ms": round(baseline_p95_ms, 1),
        },
        "pii_governance_summary": {
            wk_pol["workload_label"]: {
                "contains_pii": wk_pol["contains_pii"],
                "allowed_layers": sorted(l["layer_key"] for l in wk_pol["allowed_layers"]),
            }
            for wk_pol in policies_by_workload.values()
        },
        "optimal_config": optimal,
        "worst_config": {
            "config_id": worst["config_id"],
            "ttl_minutes": worst["ttl_minutes"],
            "similarity_threshold": worst["similarity_threshold"],
            "net_monthly_savings_usd": worst["net_monthly_savings_usd"],
            "staleness_penalty_usd": worst["staleness_penalty_usd"],
            "false_positive_penalty_usd": worst["false_positive_penalty_usd"],
        },
        "grid_evaluation": grid_results,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    b = report["baseline_no_cache"]
    opt = report["optimal_config"]
    print("=== Example 07: Cache Strategy Optimization (TTL x Similarity Threshold) ===")
    print(
        f"SHACL Conforms: {report['shacl_conforms']} | "
        f"No-Cache LLM Cost: ${b['monthly_llm_cost_usd']:,.2f}/mo | "
        f"Baseline P95: {b['blended_p95_latency_ms']:.1f} ms"
    )
    print(
        f"Optimal Config: {opt['config_id']} (TTL={opt['ttl_minutes']}m, Sim={opt['similarity_threshold']:.2f}) -> "
        f"Net Savings: ${opt['net_monthly_savings_usd']:,.2f}/mo ({opt['net_savings_pct_of_baseline']:.2f}%) | "
        f"P95: {opt['effective_p95_latency_ms']:.1f} ms (-{opt['p95_latency_reduction_pct']:.1f}%)"
    )
    print(
        f"{'Config':<14} {'TTL':>5} {'Sim':>5} {'Hit%':>6} {'Save($)':>9} "
        f"{'Infra($)':>9} {'Stale($)':>9} {'FP($)':>9} {'Net($)':>10} {'MC P05($)':>10}"
    )
    print("-" * 96)
    for row in report["grid_evaluation"]:
        marker = " *" if row["config_id"] == opt["config_id"] else ""
        print(
            f"{row['config_id']:<14} {row['ttl_minutes']:>5} {row['similarity_threshold']:>5.2f} "
            f"{row['full_hit_rate_pct']:>5.1f}% {row['token_savings_usd']:>9,.2f} "
            f"{row['cache_infra_cost_usd']:>9,.2f} {row['staleness_penalty_usd']:>9,.2f} "
            f"{row['false_positive_penalty_usd']:>9,.2f} {row['net_monthly_savings_usd']:>+10,.2f} "
            f"{row['monte_carlo']['p05_net_savings_usd']:>+10,.2f}{marker}"
        )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
