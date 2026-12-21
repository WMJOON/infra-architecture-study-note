#!/usr/bin/env python3
"""
Example 08: Scaling & Resource Allocation (Diurnal Demand MILP Optimization)
- Topology (RDF/OWL + SHACL): ComputePool, ScalingPolicy, ServiceTier + RealtimeAgent reliability rule
- External Data (CSV): hourly_demand.csv (24h diurnal profile), instance_pricing.csv
- Computation (SciPy HiGHS MILP): Optimal Reserved + On-Demand + Spot schedule vs Static Peak & 100% On-Demand -> outputs/report.json
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from pyshacl import validate
from rdflib import Graph
from scipy.optimize import Bounds, LinearConstraint, milp

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERY_PATH = BASE_DIR / "queries" / "01-extract_scaling_topology.rq"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

DAYS_PER_MONTH = 30
HOURS_PER_DAY = 24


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


def load_external_data() -> tuple[list[dict[str, float]], dict[str, dict[str, float]]]:
    hourly: list[dict[str, float]] = []
    with (DATA_DIR / "hourly_demand.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            hourly.append(
                {
                    "hour": int(row["hour"]),
                    "realtime_agent": float(row["realtime_agent_rps"]),
                    "async_batch": float(row["async_batch_rps"]),
                }
            )
    hourly.sort(key=lambda x: x["hour"])

    pricing: dict[str, dict[str, float]] = {}
    with (DATA_DIR / "instance_pricing.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cap = float(row["capacity_rps"]) * float(row["effective_capacity_factor"])
            pricing[row["pool_key"]] = {
                "hourly_cost_usd": float(row["hourly_cost_usd"]),
                "nominal_capacity_rps": float(row["capacity_rps"]),
                "effective_capacity_rps": cap,
                "max_instances": int(row["max_instances"]),
                "cold_start_penalty_usd": float(row["reactive_cold_start_penalty_usd_per_scaleup"]),
            }

    return hourly, pricing


def extract_topology(data_graph: Graph) -> dict[str, dict[str, Any]]:
    query_text = QUERY_PATH.read_text(encoding="utf-8")
    tiers: dict[str, dict[str, Any]] = {}
    for row in data_graph.query(query_text):
        tk = str(row.tierKey)
        entry = tiers.setdefault(
            tk,
            {
                "tier_key": tk,
                "tier_label": str(row.tierLabel),
                "sla_critical": str(row.slaCritical).lower() == "true",
                "allowed_pools": [],
            },
        )
        entry["allowed_pools"].append(
            {
                "pool_key": str(row.poolKey),
                "pool_label": str(row.poolLabel),
                "is_preemptible": str(row.isPreemptible).lower() == "true",
            }
        )
    return tiers


def _compute_scaleup_events(hourly_instances: np.ndarray) -> float:
    """Count positive hour-over-hour scale-up increments (wrapping 23->0)."""
    prev = np.roll(hourly_instances, 1)
    return float(np.sum(np.maximum(0.0, hourly_instances - prev)))


def solve_hybrid_milp(
    hourly: list[dict[str, float]],
    pricing: dict[str, dict[str, float]],
    tiers: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """
    MILP decision variables (all integers >= 0):
      - R_total (1 var): constant 24h Reserved instance commitment
      - For each hour t in 0..23:
          r_rt[t], r_batch[t] : Reserved instances assigned to RealtimeAgent / AsyncBatch (r_rt[t] + r_batch[t] <= R_total)
          o_rt[t], o_batch[t] : On-Demand instances for RealtimeAgent / AsyncBatch
          s_rt[t], s_batch[t] : Spot instances (bounded to 0 if tier does not allow 'spot' in RDF topology)
          u_od[t]             : Hourly On-Demand scale-up ramp >= (o_rt[t]+o_batch[t]) - (o_rt[t-1]+o_batch[t-1])
    Total vars: 1 + 24 * 7 = 169 integer variables.
    """
    H = HOURS_PER_DAY
    rt_allowed = {p["pool_key"] for p in tiers["realtime_agent"]["allowed_pools"]}
    batch_allowed = {p["pool_key"] for p in tiers["async_batch"]["allowed_pools"]}

    # Variable index offsets
    idx_R = 0
    off_r_rt = 1
    off_r_batch = off_r_rt + H
    off_o_rt = off_r_batch + H
    off_o_batch = off_o_rt + H
    off_s_rt = off_o_batch + H
    off_s_batch = off_s_rt + H
    off_u_od = off_s_batch + H
    n_vars = off_u_od + H

    c = np.zeros(n_vars, dtype=np.float64)
    c[idx_R] = H * pricing["reserved"]["hourly_cost_usd"]
    for t in range(H):
        c[off_o_rt + t] = pricing["on_demand"]["hourly_cost_usd"]
        c[off_o_batch + t] = pricing["on_demand"]["hourly_cost_usd"]
        c[off_s_rt + t] = pricing["spot"]["hourly_cost_usd"]
        c[off_s_batch + t] = pricing["spot"]["hourly_cost_usd"]
        c[off_u_od + t] = pricing["on_demand"]["cold_start_penalty_usd"]

    lb = np.zeros(n_vars, dtype=np.float64)
    ub = np.full(n_vars, np.inf, dtype=np.float64)
    ub[idx_R] = pricing["reserved"]["max_instances"]

    for t in range(H):
        ub[off_r_rt + t] = pricing["reserved"]["max_instances"] if "reserved" in rt_allowed else 0.0
        ub[off_r_batch + t] = pricing["reserved"]["max_instances"] if "reserved" in batch_allowed else 0.0
        ub[off_o_rt + t] = pricing["on_demand"]["max_instances"] if "on_demand" in rt_allowed else 0.0
        ub[off_o_batch + t] = pricing["on_demand"]["max_instances"] if "on_demand" in batch_allowed else 0.0
        ub[off_s_rt + t] = pricing["spot"]["max_instances"] if "spot" in rt_allowed else 0.0
        ub[off_s_batch + t] = pricing["spot"]["max_instances"] if "spot" in batch_allowed else 0.0
        ub[off_u_od + t] = pricing["on_demand"]["max_instances"]

    cap_r = pricing["reserved"]["effective_capacity_rps"]
    cap_o = pricing["on_demand"]["effective_capacity_rps"]
    cap_s = pricing["spot"]["effective_capacity_rps"]

    A_rows: list[np.ndarray] = []
    lb_c: list[float] = []
    ub_c: list[float] = []

    for t in range(H):
        # 1. RealtimeAgent demand coverage
        row = np.zeros(n_vars, dtype=np.float64)
        row[off_r_rt + t] = cap_r
        row[off_o_rt + t] = cap_o
        row[off_s_rt + t] = cap_s
        A_rows.append(row)
        lb_c.append(hourly[t]["realtime_agent"])
        ub_c.append(np.inf)

        # 2. AsyncBatch demand coverage
        row = np.zeros(n_vars, dtype=np.float64)
        row[off_r_batch + t] = cap_r
        row[off_o_batch + t] = cap_o
        row[off_s_batch + t] = cap_s
        A_rows.append(row)
        lb_c.append(hourly[t]["async_batch"])
        ub_c.append(np.inf)

        # 3. Reserved pool sharing: r_rt[t] + r_batch[t] - R_total <= 0
        row = np.zeros(n_vars, dtype=np.float64)
        row[off_r_rt + t] = 1.0
        row[off_r_batch + t] = 1.0
        row[idx_R] = -1.0
        A_rows.append(row)
        lb_c.append(-np.inf)
        ub_c.append(0.0)

        # 4. Pool capacity caps across both tiers
        row = np.zeros(n_vars, dtype=np.float64)
        row[off_o_rt + t] = 1.0
        row[off_o_batch + t] = 1.0
        A_rows.append(row)
        lb_c.append(-np.inf)
        ub_c.append(float(pricing["on_demand"]["max_instances"]))

        row = np.zeros(n_vars, dtype=np.float64)
        row[off_s_rt + t] = 1.0
        row[off_s_batch + t] = 1.0
        A_rows.append(row)
        lb_c.append(-np.inf)
        ub_c.append(float(pricing["spot"]["max_instances"]))

        # 5. On-Demand cold-start ramp linearization: u_od[t] - (od[t] - od[t-1]) >= 0
        prev_t = (t - 1) % H
        row = np.zeros(n_vars, dtype=np.float64)
        row[off_u_od + t] = 1.0
        row[off_o_rt + t] = -1.0
        row[off_o_batch + t] = -1.0
        row[off_o_rt + prev_t] = 1.0
        row[off_o_batch + prev_t] = 1.0
        A_rows.append(row)
        lb_c.append(0.0)
        ub_c.append(np.inf)

    constraints = LinearConstraint(np.vstack(A_rows), np.array(lb_c), np.array(ub_c))
    integrality = np.ones(n_vars, dtype=int)
    res = milp(c=c, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints)
    if not res.success:
        raise RuntimeError(f"MILP solver failed: {res.message}")

    x = np.rint(res.x).astype(int)
    R_opt = int(x[idx_R])
    r_rt = x[off_r_rt : off_r_rt + H]
    r_batch = x[off_r_batch : off_r_batch + H]
    o_rt = x[off_o_rt : off_o_rt + H]
    o_batch = x[off_o_batch : off_o_batch + H]
    s_rt = x[off_s_rt : off_s_rt + H]
    s_batch = x[off_s_batch : off_s_batch + H]
    u_od = x[off_u_od : off_u_od + H]

    daily_reserved_cost = R_opt * H * pricing["reserved"]["hourly_cost_usd"]
    daily_od_cost = float(np.sum(o_rt + o_batch)) * pricing["on_demand"]["hourly_cost_usd"]
    daily_spot_cost = float(np.sum(s_rt + s_batch)) * pricing["spot"]["hourly_cost_usd"]
    daily_cold_start = float(np.sum(u_od)) * pricing["on_demand"]["cold_start_penalty_usd"]
    daily_total = daily_reserved_cost + daily_od_cost + daily_spot_cost + daily_cold_start

    total_demand_rps_h = sum(h["realtime_agent"] + h["async_batch"] for h in hourly)
    total_prov_rps_h = sum(
        R_opt * cap_r + (o_rt[t] + o_batch[t]) * cap_o + (s_rt[t] + s_batch[t]) * cap_s
        for t in range(H)
    )
    avg_util_pct = (total_demand_rps_h / total_prov_rps_h) * 100.0

    schedule = []
    for t in range(H):
        tot_inst = R_opt + int(o_rt[t] + o_batch[t]) + int(s_rt[t] + s_batch[t])
        prov_rps = R_opt * cap_r + (o_rt[t] + o_batch[t]) * cap_o + (s_rt[t] + s_batch[t]) * cap_s
        dem_rps = hourly[t]["realtime_agent"] + hourly[t]["async_batch"]
        schedule.append(
            {
                "hour": t,
                "realtime_rps": hourly[t]["realtime_agent"],
                "async_batch_rps": hourly[t]["async_batch"],
                "total_rps": dem_rps,
                "reserved_base": R_opt,
                "reserved_used_rt": int(r_rt[t]),
                "reserved_used_batch": int(r_batch[t]),
                "on_demand_rt": int(o_rt[t]),
                "on_demand_batch": int(o_batch[t]),
                "spot_rt": int(s_rt[t]),
                "spot_batch": int(s_batch[t]),
                "total_instances": tot_inst,
                "utilization_pct": round((dem_rps / prov_rps) * 100.0, 2),
            }
        )

    return {
        "strategy": "Hybrid Optimal (MILP: Reserved + On-Demand + Spot)",
        "solver_status": str(res.message),
        "reserved_baseline_instances": R_opt,
        "peak_total_instances": max(row["total_instances"] for row in schedule),
        "trough_total_instances": min(row["total_instances"] for row in schedule),
        "daily_cost_usd": round(daily_total, 2),
        "monthly_cost_usd": round(daily_total * DAYS_PER_MONTH, 2),
        "monthly_breakdown_usd": {
            "reserved": round(daily_reserved_cost * DAYS_PER_MONTH, 2),
            "on_demand": round(daily_od_cost * DAYS_PER_MONTH, 2),
            "spot": round(daily_spot_cost * DAYS_PER_MONTH, 2),
            "cold_start_penalty": round(daily_cold_start * DAYS_PER_MONTH, 2),
        },
        "avg_utilization_pct": round(avg_util_pct, 2),
        "hourly_schedule": schedule,
    }


def evaluate_baselines(
    hourly: list[dict[str, float]],
    pricing: dict[str, dict[str, float]],
) -> dict[str, dict[str, Any]]:
    cap_o = pricing["on_demand"]["effective_capacity_rps"]
    cost_o = pricing["on_demand"]["hourly_cost_usd"]
    cold_o = pricing["on_demand"]["cold_start_penalty_usd"]

    total_demand_rps_h = sum(h["realtime_agent"] + h["async_batch"] for h in hourly)

    # Strategy A: Static Peak Provisioning (fixed On-Demand sized for peak hour total demand)
    peak_inst_per_hour = max(
        math.ceil(h["realtime_agent"] / cap_o) + math.ceil(h["async_batch"] / cap_o)
        for h in hourly
    )
    static_daily_cost = peak_inst_per_hour * HOURS_PER_DAY * cost_o
    static_prov_rps_h = peak_inst_per_hour * HOURS_PER_DAY * cap_o
    static_util_pct = (total_demand_rps_h / static_prov_rps_h) * 100.0

    # Strategy B: 100% On-Demand Auto-Scaling (exact hourly scaling + reactive cold-start penalty)
    od_hourly = np.array(
        [
            math.ceil(h["realtime_agent"] / cap_o) + math.ceil(h["async_batch"] / cap_o)
            for h in hourly
        ],
        dtype=np.float64,
    )
    scaleups = _compute_scaleup_events(od_hourly)
    od_daily_compute = float(np.sum(od_hourly)) * cost_o
    od_daily_cold = scaleups * cold_o
    od_daily_total = od_daily_compute + od_daily_cold
    od_prov_rps_h = float(np.sum(od_hourly)) * cap_o
    od_util_pct = (total_demand_rps_h / od_prov_rps_h) * 100.0

    return {
        "static_peak_provisioning": {
            "strategy": "Static Peak Provisioning (Fixed On-Demand)",
            "fixed_instances": peak_inst_per_hour,
            "daily_cost_usd": round(static_daily_cost, 2),
            "monthly_cost_usd": round(static_daily_cost * DAYS_PER_MONTH, 2),
            "avg_utilization_pct": round(static_util_pct, 2),
        },
        "full_on_demand_autoscaling": {
            "strategy": "100% On-Demand Reactive Auto-Scaling",
            "peak_instances": int(np.max(od_hourly)),
            "trough_instances": int(np.min(od_hourly)),
            "daily_scaleup_instances": int(scaleups),
            "daily_cost_usd": round(od_daily_total, 2),
            "monthly_cost_usd": round(od_daily_total * DAYS_PER_MONTH, 2),
            "monthly_cold_start_penalty_usd": round(od_daily_cold * DAYS_PER_MONTH, 2),
            "avg_utilization_pct": round(od_util_pct, 2),
        },
    }


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    tiers = extract_topology(data_graph)
    if not tiers:
        raise RuntimeError("SPARQL query returned no scaling topology.")

    hourly, pricing = load_external_data()
    baselines = evaluate_baselines(hourly, pricing)
    hybrid = solve_hybrid_milp(hourly, pricing, tiers)

    static_mo = baselines["static_peak_provisioning"]["monthly_cost_usd"]
    od_mo = baselines["full_on_demand_autoscaling"]["monthly_cost_usd"]
    hyb_mo = hybrid["monthly_cost_usd"]

    savings_vs_static_usd = round(static_mo - hyb_mo, 2)
    savings_vs_static_pct = round((savings_vs_static_usd / static_mo) * 100.0, 2)
    savings_vs_od_usd = round(od_mo - hyb_mo, 2)
    savings_vs_od_pct = round((savings_vs_od_usd / od_mo) * 100.0, 2)

    report = {
        "example": "08-scaling_resource_allocation",
        "shacl_conforms": conforms,
        "demand_summary": {
            "days_per_month": DAYS_PER_MONTH,
            "peak_total_rps": max(h["realtime_agent"] + h["async_batch"] for h in hourly),
            "trough_total_rps": min(h["realtime_agent"] + h["async_batch"] for h in hourly),
            "peak_realtime_rps": max(h["realtime_agent"] for h in hourly),
            "trough_realtime_rps": min(h["realtime_agent"] for h in hourly),
            "peak_to_trough_ratio": round(
                max(h["realtime_agent"] + h["async_batch"] for h in hourly)
                / min(h["realtime_agent"] + h["async_batch"] for h in hourly),
                2,
            ),
        },
        "tier_governance": {
            t["tier_label"]: {
                "sla_critical": t["sla_critical"],
                "allowed_pools": sorted(p["pool_key"] for p in t["allowed_pools"]),
            }
            for t in tiers.values()
        },
        "strategies": {
            "static_peak_provisioning": baselines["static_peak_provisioning"],
            "full_on_demand_autoscaling": baselines["full_on_demand_autoscaling"],
            "hybrid_optimal_milp": {
                k: v for k, v in hybrid.items() if k != "hourly_schedule"
            },
        },
        "savings_summary": {
            "vs_static_peak_monthly_usd": savings_vs_static_usd,
            "vs_static_peak_pct": savings_vs_static_pct,
            "vs_static_peak_annual_usd": round(savings_vs_static_usd * 12.0, 2),
            "vs_on_demand_monthly_usd": savings_vs_od_usd,
            "vs_on_demand_pct": savings_vs_od_pct,
            "vs_on_demand_annual_usd": round(savings_vs_od_usd * 12.0, 2),
            "utilization_gain_vs_static_pp": round(
                hybrid["avg_utilization_pct"] - baselines["static_peak_provisioning"]["avg_utilization_pct"],
                2,
            ),
        },
        "hourly_schedule": hybrid["hourly_schedule"],
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    st = report["strategies"]
    sv = report["savings_summary"]
    print("=== Example 08: Scaling & Resource Allocation (Diurnal MILP) ===")
    print(
        f"SHACL Conforms: {report['shacl_conforms']} | "
        f"Peak RPS: {report['demand_summary']['peak_total_rps']:.0f} | "
        f"Trough RPS: {report['demand_summary']['trough_total_rps']:.0f} "
        f"(Ratio {report['demand_summary']['peak_to_trough_ratio']}x)"
    )
    print(f"{'Strategy':<50} {'Monthly ($)':>12} {'Avg Util %':>11}")
    print("-" * 76)
    for key in ("static_peak_provisioning", "full_on_demand_autoscaling", "hybrid_optimal_milp"):
        s = st[key]
        print(f"{s['strategy']:<50} {s['monthly_cost_usd']:>12,.2f} {s['avg_utilization_pct']:>10.2f}%")
    print(
        f"Hybrid Savings vs Static Peak: ${sv['vs_static_peak_monthly_usd']:,.2f}/mo ({sv['vs_static_peak_pct']:.2f}%) | "
        f"vs 100% On-Demand: ${sv['vs_on_demand_monthly_usd']:,.2f}/mo ({sv['vs_on_demand_pct']:.2f}%)"
    )
    print(
        f"Optimal Reserved Baseline: {st['hybrid_optimal_milp']['reserved_baseline_instances']} instances | "
        f"Monthly Mix: {st['hybrid_optimal_milp']['monthly_breakdown_usd']}"
    )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
