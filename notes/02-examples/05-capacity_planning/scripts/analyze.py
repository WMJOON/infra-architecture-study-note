#!/usr/bin/env python3
"""
Example 05: AI Agent Inference Capacity Planning (M/M/c Queueing + Monte Carlo)
- Topology (RDF/OWL + SHACL): Pure SizingCandidate -> ComputeResource / WorkloadProfile / SLAConstraint structure
- External Data (YAML / CSV): Arrival rates, PAR, service rate, SLA thresholds (data/workload.yaml), replicas (data/candidates.csv)
- Computation (NumPy): Analytic Erlang-C (M/M/c) + fixed-seed (seed=42) Monte Carlo spike simulation -> outputs/report.json
"""

from __future__ import annotations

import csv
import heapq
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
QUERY_PATH = BASE_DIR / "queries" / "01-extract_workload.rq"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"


def load_and_validate() -> tuple[Graph, bool, str]:
    data_graph = Graph()
    data_graph.parse(TOPOLOGY_DIR / "tbox.ttl", format="turtle")
    data_graph.parse(TOPOLOGY_DIR / "abox.ttl", format="turtle")

    shapes_graph = Graph()
    shapes_graph.parse(TOPOLOGY_DIR / "shapes.ttl", format="turtle")

    conforms, _, results_text = validate(
        data_graph,
        shacl_graph=shapes_graph,
        inference="rdfs",
        abort_on_first=False,
    )
    return data_graph, bool(conforms), str(results_text)


def load_external_data() -> tuple[dict[str, Any], dict[str, int]]:
    workload_cfg = yaml.safe_load((DATA_DIR / "workload.yaml").read_text(encoding="utf-8"))
    candidates_map: dict[str, int] = {}
    with (DATA_DIR / "candidates.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            candidates_map[row["candidate_key"]] = int(row["replica_count"])
    return workload_cfg, candidates_map


def erlang_c_metrics(lam: float, mu: float, c: int) -> dict[str, Any]:
    """Analytic M/M/c Erlang-C metrics for arrival rate lam, service rate mu, c servers."""
    a = lam / mu
    rho = a / c
    if rho >= 1.0:
        return {
            "stable": False,
            "traffic_intensity_erlangs": round(a, 4),
            "utilization": round(rho, 4),
            "wait_probability": 1.0,
            "mean_wait_sec": None,
            "mean_total_latency_sec": None,
            "analytic_p95_wait_sec": None,
        }

    sum_terms = sum((a**k) / math.factorial(k) for k in range(c))
    last_term = ((a**c) / math.factorial(c)) * (1.0 / (1.0 - rho))
    p0 = 1.0 / (sum_terms + last_term)
    p_wait = last_term * p0

    mean_wait = p_wait / (c * mu - lam)
    mean_service = 1.0 / mu
    mean_total = mean_wait + mean_service

    if p_wait <= 0.05:
        p95_wait = 0.0
    else:
        p95_wait = -math.log(0.05 / p_wait) / (c * mu - lam)

    return {
        "stable": True,
        "traffic_intensity_erlangs": round(a, 4),
        "utilization": round(rho, 4),
        "wait_probability": round(p_wait, 4),
        "mean_wait_sec": round(mean_wait, 4),
        "mean_total_latency_sec": round(mean_total, 4),
        "analytic_p95_wait_sec": round(p95_wait, 4),
    }


def simulate_mmc_with_spikes(
    lam_peak: float,
    mu: float,
    c: int,
    spike_multiplier: float,
    spike_prob: float,
    seed: int = 42,
    n_requests: int = 24000,
    warmup: int = 4000,
    burst_block_size: int = 200,
) -> dict[str, float]:
    """
    Fixed-seed discrete-event M/M/c simulation under peak traffic with transient
    demand spikes (regime-switching bursts of burst_block_size requests).
    """
    rng = np.random.default_rng(seed)

    n_blocks = math.ceil(n_requests / burst_block_size)
    is_spike_block = rng.random(n_blocks) < spike_prob
    rates = np.repeat(
        np.where(is_spike_block, lam_peak * spike_multiplier, lam_peak),
        burst_block_size,
    )[:n_requests]

    inter_arrivals = rng.exponential(scale=1.0 / rates)
    arrival_times = np.cumsum(inter_arrivals)
    service_times = rng.exponential(scale=1.0 / mu, size=n_requests)

    server_free_times = [0.0] * c
    heapq.heapify(server_free_times)

    total_latencies = np.empty(n_requests, dtype=np.float64)
    wait_times = np.empty(n_requests, dtype=np.float64)

    for i in range(n_requests):
        arr = float(arrival_times[i])
        srv = float(service_times[i])
        earliest_free = heapq.heappop(server_free_times)
        start = arr if arr >= earliest_free else earliest_free
        finish = start + srv
        heapq.heappush(server_free_times, finish)
        wait_times[i] = start - arr
        total_latencies[i] = finish - arr

    steady_latencies = total_latencies[warmup:]
    steady_waits = wait_times[warmup:]

    return {
        "sim_mean_wait_sec": round(float(np.mean(steady_waits)), 4),
        "sim_mean_latency_sec": round(float(np.mean(steady_latencies)), 4),
        "sim_p95_latency_sec": round(float(np.percentile(steady_latencies, 95)), 4),
        "sim_p99_latency_sec": round(float(np.percentile(steady_latencies, 99)), 4),
    }


def run_analysis(seed: int = 42) -> dict[str, Any]:
    data_graph, conforms, validation_text = load_and_validate()
    if not conforms:
        raise ValueError(f"SHACL validation failed:\n{validation_text}")

    workload_cfg, candidates_map = load_external_data()
    query_str = QUERY_PATH.read_text(encoding="utf-8")
    rows = list(data_graph.query(query_str))
    if not rows:
        raise ValueError("SPARQL query returned no sizing candidates.")

    candidates_report: list[dict[str, Any]] = []
    workload_summary: dict[str, float] = {}
    sla_summary: dict[str, float] = {}

    for row in rows:
        cand_key = str(row.candidateKey)
        label = str(row.candidateLabel)
        c = candidates_map[cand_key]
        res = workload_cfg["resources"][str(row.resourceKey)]
        wl = workload_cfg["workloads"][str(row.workloadKey)]
        sla = workload_cfg["slas"][str(row.slaKey)]

        unit_cost = float(res["unit_monthly_cost_usd"])
        mu = float(res["service_rate_rps"])
        lam_avg = float(wl["mean_arrival_rate_rps"])
        par = float(wl["peak_to_average_ratio"])
        spike_mult = float(wl["spike_multiplier"])
        spike_prob = float(wl["spike_probability"])
        max_p95 = float(sla["max_p95_latency_sec"])
        max_util = float(sla["max_headroom_utilization"])

        lam_peak = lam_avg * par
        workload_summary = {
            "mean_arrival_rate_rps": lam_avg,
            "peak_to_average_ratio": par,
            "peak_arrival_rate_rps": lam_peak,
            "single_replica_service_rate_rps": mu,
            "mean_service_time_sec": round(1.0 / mu, 4),
            "spike_multiplier": spike_mult,
            "spike_arrival_rate_rps": round(lam_peak * spike_mult, 2),
            "spike_probability": spike_prob,
            "unit_monthly_cost_usd": unit_cost,
        }
        sla_summary = {
            "max_p95_latency_sec": max_p95,
            "max_headroom_utilization": max_util,
        }

        analytic = erlang_c_metrics(lam_peak, mu, c)
        sim = simulate_mmc_with_spikes(
            lam_peak=lam_peak,
            mu=mu,
            c=c,
            spike_multiplier=spike_mult,
            spike_prob=spike_prob,
            seed=seed,
        )

        monthly_cost = round(c * unit_cost, 2)
        p95_ok = sim["sim_p95_latency_sec"] <= max_p95
        util_ok = analytic["utilization"] <= max_util
        sla_pass = bool(analytic["stable"] and p95_ok and util_ok)

        candidates_report.append(
            {
                "candidate_key": cand_key,
                "label": label,
                "replicas": c,
                "monthly_cost_usd": monthly_cost,
                "analytic": analytic,
                "monte_carlo": sim,
                "sla_checks": {
                    "p95_pass": p95_ok,
                    "headroom_pass": util_ok,
                    "overall_pass": sla_pass,
                },
            }
        )

    candidates_report.sort(key=lambda x: x["replicas"])

    feasible = [item for item in candidates_report if item["sla_checks"]["overall_pass"]]
    recommended = min(feasible, key=lambda x: x["monthly_cost_usd"]) if feasible else None

    report = {
        "example": "05-capacity_planning",
        "shacl_conforms": conforms,
        "simulation_seed": seed,
        "workload": workload_summary,
        "sla": sla_summary,
        "candidates": candidates_report,
        "recommendation": {
            "replicas": recommended["replicas"],
            "monthly_cost_usd": recommended["monthly_cost_usd"],
            "utilization": recommended["analytic"]["utilization"],
            "sim_p95_latency_sec": recommended["monte_carlo"]["sim_p95_latency_sec"],
            "sim_p99_latency_sec": recommended["monte_carlo"]["sim_p99_latency_sec"],
        }
        if recommended
        else None,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_analysis(seed=42)
    print(json.dumps(result, indent=2, ensure_ascii=False))
