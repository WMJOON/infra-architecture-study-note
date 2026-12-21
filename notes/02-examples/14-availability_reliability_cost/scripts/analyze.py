#!/usr/bin/env python3
"""
Example 14: Availability & Reliability Cost Optimization
1. Validate pure redundancy topology (topology/{tbox,abox,shapes}.ttl) via pySHACL.
2. Extract candidate architectures and Series/Parallel component groups via SPARQL.
3. Load component MTBF/MTTR/cost parameters (data/components.csv) and SLA economics
   (data/sla_economics.yaml).
4. Compute analytical composite availability (series/parallel formula), expected annual
   downtime, Monte Carlo P95 annual downtime & SLA breach probability (numpy, seed=42),
   and Total Cost of Reliability = Annual Infra Cost + Expected Downtime Loss + SLA Penalty.
5. Save structured report to outputs/report.json.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pyshacl import validate
from rdflib import Graph, Namespace

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

REL = Namespace("http://example.org/infra/reliability#")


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


def extract_architectures(data_graph: Graph) -> dict[str, dict[str, Any]]:
    query = (QUERIES_DIR / "01-extract_architectures.rq").read_text(encoding="utf-8")
    archs: dict[str, dict[str, Any]] = {}
    groups_by_arch: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in data_graph.query(query):
        arch_key = str(row.archKey)
        if arch_key not in archs:
            archs[arch_key] = {
                "arch_key": arch_key,
                "deployment_scope": str(row.deploymentScope),
            }
        groups_by_arch[arch_key].append(
            {
                "group_key": str(row.groupKey),
                "component_key": str(row.componentKey),
                "group_type": str(row.groupType),
                "redundancy_mode": str(row.redundancyMode),
            }
        )

    for arch_key, info in archs.items():
        info["groups"] = groups_by_arch[arch_key]
    return archs


def load_component_metrics() -> dict[tuple[str, str], dict[str, float | int]]:
    metrics: dict[tuple[str, str], dict[str, float | int]] = {}
    with (DATA_DIR / "components.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            metrics[(row["arch_key"], row["component_key"])] = {
                "mtbf_hours": float(row["mtbf_hours"]),
                "mttr_hours": float(row["mttr_hours"]),
                "monthly_cost_per_node_usd": float(row["monthly_cost_per_node_usd"]),
                "replica_count": int(row["replica_count"]),
                "failover_minutes": float(row["failover_minutes"]),
            }
    return metrics


def load_sla_economics() -> dict[str, Any]:
    return yaml.safe_load((DATA_DIR / "sla_economics.yaml").read_text(encoding="utf-8"))


def compute_group_availability(
    group_type: str,
    mtbf_hours: float,
    mttr_hours: float,
    replica_count: int,
    failover_minutes: float,
) -> float:
    a_node = mtbf_hours / (mtbf_hours + mttr_hours)
    u_node = 1.0 - a_node
    if group_type == "Series" or replica_count <= 1:
        return a_node

    u_simultaneous = u_node**replica_count
    u_failover = (failover_minutes / 60.0) / (mtbf_hours + mttr_hours)
    u_total = min(1.0, u_simultaneous + u_failover)
    return 1.0 - u_total


def simulate_architecture_downtime_minutes(
    groups: list[dict[str, Any]],
    econ: dict[str, Any],
    rng: np.random.Generator,
) -> np.ndarray:
    n_years = int(econ["monte_carlo_years"])
    hours_per_year = float(econ["hours_per_year"])
    minutes_per_year = float(econ["minutes_per_year"])

    total_downtime_hours = np.zeros(n_years, dtype=np.float64)

    for g in groups:
        mtbf = float(g["mtbf_hours"])
        mttr = float(g["mttr_hours"])
        n = int(g["replica_count"])
        failover_hr = float(g["failover_minutes"]) / 60.0
        group_type = str(g["group_type"])

        lam_primary = hours_per_year / (mtbf + mttr)
        if group_type == "Series" or n <= 1:
            n_events = rng.poisson(lam_primary, size=n_years)
            # Sum of k Exponential(scale=mttr) variables is Gamma(shape=k, scale=mttr)
            nonzero = n_events > 0
            durations = np.zeros(n_years, dtype=np.float64)
            durations[nonzero] = rng.gamma(shape=n_events[nonzero], scale=mttr)
            total_downtime_hours += durations
        else:
            # 1) Failover switchover interruption on primary failure events
            if failover_hr > 0.0:
                n_failovers = rng.poisson(lam_primary, size=n_years)
                total_downtime_hours += n_failovers * failover_hr

            # 2) Simultaneous multi-node outage events
            u_node = mttr / (mtbf + mttr)
            u_sim = u_node**n
            mean_sim_mttr = mttr / n
            lam_sim = (hours_per_year * u_sim) / mean_sim_mttr
            n_sim = rng.poisson(lam_sim, size=n_years)
            nonzero = n_sim > 0
            sim_durations = np.zeros(n_years, dtype=np.float64)
            sim_durations[nonzero] = rng.gamma(shape=n_sim[nonzero], scale=mean_sim_mttr)
            total_downtime_hours += sim_durations

    return np.minimum(total_downtime_hours * 60.0, minutes_per_year)


def evaluate_sla_penalties(
    sim_downtime_minutes: np.ndarray,
    econ: dict[str, Any],
) -> np.ndarray:
    minutes_per_year = float(econ["minutes_per_year"])
    sim_avail_pct = (1.0 - sim_downtime_minutes / minutes_per_year) * 100.0
    tiers = sorted(econ["sla_penalty_tiers"], key=lambda t: float(t["threshold_sla_pct"]))

    penalties = np.zeros_like(sim_avail_pct)
    assigned = np.zeros(sim_avail_pct.shape, dtype=bool)
    for tier in tiers:
        threshold = float(tier["threshold_sla_pct"])
        penalty = float(tier["annual_penalty_usd"])
        mask = (~assigned) & (sim_avail_pct < threshold)
        penalties[mask] = penalty
        assigned |= mask
    return penalties


def run_analysis() -> dict[str, Any]:
    graph, conforms, report_text = load_and_validate_topology()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    archs = extract_architectures(graph)
    comp_metrics = load_component_metrics()
    econ = load_sla_economics()

    minutes_per_year = float(econ["minutes_per_year"])
    hourly_loss = float(econ["hourly_revenue_loss_usd"])
    target_sla_pct = float(econ["target_sla_pct"])
    stretch_sla_pct = float(econ["stretch_sla_pct"])
    max_target_downtime_min = minutes_per_year * (1.0 - target_sla_pct / 100.0)
    max_stretch_downtime_min = minutes_per_year * (1.0 - stretch_sla_pct / 100.0)

    rng = np.random.default_rng(int(econ["random_seed"]))
    arch_order = ["SingleAZ_Baseline", "MultiAZ_ActiveActive", "MultiRegion_ActivePassive"]
    ordered_keys = [k for k in arch_order if k in archs] + [
        k for k in sorted(archs) if k not in arch_order
    ]

    results: list[dict[str, Any]] = []
    for arch_key in ordered_keys:
        arch = archs[arch_key]
        enriched_groups: list[dict[str, Any]] = []
        composite_avail = 1.0
        monthly_infra_usd = 0.0

        for g in arch["groups"]:
            m = comp_metrics[(arch_key, g["component_key"])]
            g_avail = compute_group_availability(
                group_type=g["group_type"],
                mtbf_hours=float(m["mtbf_hours"]),
                mttr_hours=float(m["mttr_hours"]),
                replica_count=int(m["replica_count"]),
                failover_minutes=float(m["failover_minutes"]),
            )
            composite_avail *= g_avail
            group_monthly_usd = float(m["monthly_cost_per_node_usd"]) * int(m["replica_count"])
            monthly_infra_usd += group_monthly_usd
            enriched_groups.append(
                {
                    **g,
                    **m,
                    "group_availability_pct": round(g_avail * 100.0, 6),
                    "group_monthly_cost_usd": round(group_monthly_usd, 2),
                }
            )

        analytical_avail_pct = composite_avail * 100.0
        expected_downtime_min = (1.0 - composite_avail) * minutes_per_year
        expected_downtime_hr = expected_downtime_min / 60.0

        sim_downtime_min = simulate_architecture_downtime_minutes(enriched_groups, econ, rng)
        sim_penalties = evaluate_sla_penalties(sim_downtime_min, econ)

        mc_mean_downtime_min = float(np.mean(sim_downtime_min))
        mc_p95_downtime_min = float(np.percentile(sim_downtime_min, 95))
        sla_breach_prob_pct = float(np.mean(sim_downtime_min > max_target_downtime_min) * 100.0)
        stretch_sla_breach_prob_pct = float(
            np.mean(sim_downtime_min > max_stretch_downtime_min) * 100.0
        )

        annual_infra_usd = monthly_infra_usd * 12.0
        expected_downtime_loss_usd = expected_downtime_hr * hourly_loss
        expected_sla_penalty_usd = float(np.mean(sim_penalties))
        total_reliability_cost_usd = (
            annual_infra_usd + expected_downtime_loss_usd + expected_sla_penalty_usd
        )

        results.append(
            {
                "arch_key": arch_key,
                "deployment_scope": arch["deployment_scope"],
                "analytical_availability_pct": round(analytical_avail_pct, 5),
                "expected_annual_downtime_minutes": round(expected_downtime_min, 2),
                "mc_mean_downtime_minutes": round(mc_mean_downtime_min, 2),
                "mc_p95_downtime_minutes": round(mc_p95_downtime_min, 2),
                "meets_target_sla": analytical_avail_pct >= target_sla_pct,
                "meets_stretch_sla": analytical_avail_pct >= stretch_sla_pct,
                "target_sla_breach_probability_pct": round(sla_breach_prob_pct, 2),
                "stretch_sla_breach_probability_pct": round(stretch_sla_breach_prob_pct, 2),
                "monthly_infra_cost_usd": round(monthly_infra_usd, 2),
                "annual_infra_cost_usd": round(annual_infra_usd, 2),
                "expected_annual_downtime_loss_usd": round(expected_downtime_loss_usd, 2),
                "expected_annual_sla_penalty_usd": round(expected_sla_penalty_usd, 2),
                "total_cost_of_reliability_usd": round(total_reliability_cost_usd, 2),
                "components": enriched_groups,
            }
        )

    optimal = min(results, key=lambda r: r["total_cost_of_reliability_usd"])
    report = {
        "example": "14-availability_reliability_cost",
        "shacl_conforms": conforms,
        "sla_economics": {
            "target_sla_pct": target_sla_pct,
            "target_max_downtime_minutes": round(max_target_downtime_min, 2),
            "stretch_sla_pct": stretch_sla_pct,
            "stretch_max_downtime_minutes": round(max_stretch_downtime_min, 2),
            "hourly_revenue_loss_usd": hourly_loss,
            "monte_carlo_years": int(econ["monte_carlo_years"]),
            "random_seed": int(econ["random_seed"]),
        },
        "optimal_architecture": optimal["arch_key"],
        "architectures": results,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    report = run_analysis()
    print(
        f"SHACL conforms={report['shacl_conforms']} | Target SLA={report['sla_economics']['target_sla_pct']}% "
        f"| Optimal Architecture={report['optimal_architecture']}"
    )
    for r in report["architectures"]:
        print(
            f"  - {r['arch_key']:26s} | Avail={r['analytical_availability_pct']:8.4f}% "
            f"| Downtime={r['expected_annual_downtime_minutes']:7.1f}m (P95={r['mc_p95_downtime_minutes']:7.1f}m) "
            f"| Infra=${r['annual_infra_cost_usd']:9,.0f} "
            f"| Outage=${r['expected_annual_downtime_loss_usd']:9,.0f} "
            f"| Penalty=${r['expected_annual_sla_penalty_usd']:8,.0f} "
            f"| Total=${r['total_cost_of_reliability_usd']:9,.0f}"
        )
    print(f"Report saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
