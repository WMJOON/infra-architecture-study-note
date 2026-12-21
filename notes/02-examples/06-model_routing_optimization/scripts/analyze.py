#!/usr/bin/env python3
"""
Example 06: AI Agent Model Routing Optimization (Linear Programming via SciPy HiGHS)
- Topology (RDF/OWL + SHACL): Pure TaskType, ModelTier, RoutingCapability links, QualityConstraint policy keys
- External Data (CSV / YAML): Success rates & latencies (data/routing_matrix.csv), costs/quotas/SLA (data/constraints.yaml)
- Computation (SciPy HiGHS): LP cost minimization + Naive baselines + Shadow prices -> outputs/report.json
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
from scipy.optimize import linprog

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERY_PATH = BASE_DIR / "queries" / "01-extract_routing_matrix.rq"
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


def load_external_data() -> tuple[dict[tuple[str, str], tuple[float, float]], dict[str, Any]]:
    perf_by_key: dict[tuple[str, str], tuple[float, float]] = {}
    with (DATA_DIR / "routing_matrix.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            perf_by_key[(row["task_key"], row["model_key"])] = (
                float(row["success_rate"]),
                float(row["latency_sec"]),
            )

    constraints_cfg = yaml.safe_load((DATA_DIR / "constraints.yaml").read_text(encoding="utf-8"))
    return perf_by_key, constraints_cfg


def evaluate_policy(
    allocation: np.ndarray,
    costs: np.ndarray,
    success_rates: np.ndarray,
    latencies: np.ndarray,
    quotas: dict[str, int],
    model_names: list[str],
    total_demand: int,
    min_success_rate: float,
    max_avg_latency: float,
) -> dict[str, Any]:
    """Evaluate a routing policy given allocation matrix (n_tasks x n_models)."""
    total_cost = float(np.sum(allocation * costs))
    achieved_success = float(np.sum(allocation * success_rates) / total_demand)
    avg_latency = float(np.sum(allocation * latencies) / total_demand)
    model_usage = {m: float(np.sum(allocation[:, j])) for j, m in enumerate(model_names)}
    quota_ok = all(model_usage[m] <= quotas[m] + 1e-6 for m in model_names)

    success_ok = achieved_success + 1e-9 >= min_success_rate
    latency_ok = avg_latency - 1e-9 <= max_avg_latency

    return {
        "monthly_cost_usd": round(total_cost, 2),
        "achieved_success_rate": round(achieved_success, 6),
        "avg_latency_sec": round(avg_latency, 4),
        "model_usage": {m: round(v, 2) for m, v in model_usage.items()},
        "constraints_satisfied": {
            "success_rate": success_ok,
            "avg_latency": latency_ok,
            "quota_caps": quota_ok,
            "all": bool(success_ok and latency_ok and quota_ok),
        },
    }


def run_analysis() -> dict[str, Any]:
    data_graph, conforms, validation_text = load_and_validate()
    if not conforms:
        raise ValueError(f"SHACL validation failed:\n{validation_text}")

    perf_by_key, constraints_cfg = load_external_data()
    query_str = QUERY_PATH.read_text(encoding="utf-8")
    rows = list(data_graph.query(query_str))
    if not rows:
        raise ValueError("SPARQL query returned no routing capability rows.")

    tasks_dict: dict[str, int] = {}
    models_dict: dict[str, tuple[float, int]] = {}
    perf_map: dict[tuple[str, str], tuple[float, float]] = {}
    min_success_rate = 0.0
    max_avg_latency = 0.0

    for row in rows:
        t_key = str(row.taskKey)
        t_name = str(row.taskLabel)
        m_key = str(row.modelKey)
        m_name = str(row.modelLabel)
        p_key = str(row.policyKey)

        t_cfg = constraints_cfg["tasks"][t_key]
        m_cfg = constraints_cfg["models"][m_key]
        p_cfg = constraints_cfg["policies"][p_key]

        tasks_dict[t_name] = int(t_cfg["monthly_demand"])
        models_dict[m_name] = (float(m_cfg["cost_per_request_usd"]), int(m_cfg["monthly_quota_cap"]))
        perf_map[(t_name, m_name)] = perf_by_key[(t_key, m_key)]
        min_success_rate = float(p_cfg["min_overall_success_rate"])
        max_avg_latency = float(p_cfg["max_avg_latency_sec"])

    task_names = list(tasks_dict.keys())
    model_names = list(models_dict.keys())
    n_t = len(task_names)
    n_m = len(model_names)
    n_vars = n_t * n_m

    demands = np.array([tasks_dict[t] for t in task_names], dtype=np.float64)
    total_demand = int(np.sum(demands))
    unit_costs = np.array([models_dict[m][0] for m in model_names], dtype=np.float64)
    quotas = {m: models_dict[m][1] for m in model_names}

    cost_mat = np.tile(unit_costs, (n_t, 1))
    success_mat = np.zeros((n_t, n_m), dtype=np.float64)
    latency_mat = np.zeros((n_t, n_m), dtype=np.float64)
    for i, t in enumerate(task_names):
        for j, m in enumerate(model_names):
            sr, lat = perf_map[(t, m)]
            success_mat[i, j] = sr
            latency_mat[i, j] = lat

    c_obj = cost_mat.flatten()

    A_eq = np.zeros((n_t, n_vars), dtype=np.float64)
    b_eq = demands.copy()
    for i in range(n_t):
        A_eq[i, i * n_m : (i + 1) * n_m] = 1.0

    A_ub_rows = [
        -success_mat.flatten(),
        latency_mat.flatten(),
    ]
    b_ub_vals = [
        -min_success_rate * total_demand,
        max_avg_latency * total_demand,
    ]
    for j, m in enumerate(model_names):
        row_vec = np.zeros(n_vars, dtype=np.float64)
        for i in range(n_t):
            row_vec[i * n_m + j] = 1.0
        A_ub_rows.append(row_vec)
        b_ub_vals.append(float(quotas[m]))

    A_ub = np.vstack(A_ub_rows)
    b_ub = np.array(b_ub_vals, dtype=np.float64)

    res = linprog(
        c=c_obj,
        A_ub=A_ub,
        b_ub=b_ub,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=(0, None),
        method="highs",
    )
    if not res.success:
        raise RuntimeError(f"LP solver failed: {res.message}")

    opt_alloc = res.x.reshape((n_t, n_m))

    all_small_alloc = np.zeros((n_t, n_m), dtype=np.float64)
    all_small_alloc[:, 0] = demands
    all_large_alloc = np.zeros((n_t, n_m), dtype=np.float64)
    all_large_alloc[:, -1] = demands

    eval_small = evaluate_policy(
        all_small_alloc, cost_mat, success_mat, latency_mat, quotas, model_names,
        total_demand, min_success_rate, max_avg_latency,
    )
    eval_large = evaluate_policy(
        all_large_alloc, cost_mat, success_mat, latency_mat, quotas, model_names,
        total_demand, min_success_rate, max_avg_latency,
    )
    eval_opt = evaluate_policy(
        opt_alloc, cost_mat, success_mat, latency_mat, quotas, model_names,
        total_demand, min_success_rate, max_avg_latency,
    )

    savings_vs_large_usd = round(eval_large["monthly_cost_usd"] - eval_opt["monthly_cost_usd"], 2)
    savings_vs_large_pct = round(
        (savings_vs_large_usd / eval_large["monthly_cost_usd"]) * 100.0, 2
    )

    ineq_duals = [float(v) for v in res.ineqlin.marginals]
    eq_duals = [float(v) for v in res.eqlin.marginals]

    cost_per_1pp_success_usd = round(-ineq_duals[0] * (0.01 * total_demand), 2)
    cost_per_01s_latency_usd = round(ineq_duals[1] * (0.1 * total_demand), 2)

    allocation_table: list[dict[str, Any]] = []
    for i, t in enumerate(task_names):
        row_entry: dict[str, Any] = {
            "task": t,
            "monthly_demand": int(demands[i]),
            "allocations": {},
            "shares_pct": {},
        }
        for j, m in enumerate(model_names):
            val = float(opt_alloc[i, j])
            row_entry["allocations"][m] = round(val, 2)
            row_entry["shares_pct"][m] = round((val / demands[i]) * 100.0, 2)
        allocation_table.append(row_entry)

    quota_duals = {}
    for j, m in enumerate(model_names):
        quota_duals[m] = {
            "quota_cap": quotas[m],
            "used": round(eval_opt["model_usage"][m], 2),
            "utilization_pct": round((eval_opt["model_usage"][m] / quotas[m]) * 100.0, 2),
            "shadow_price_per_req_usd": round(ineq_duals[2 + j], 6),
            "shadow_price_per_100k_req_usd": round(ineq_duals[2 + j] * 100000.0, 2),
        }

    report = {
        "example": "06-model_routing_optimization",
        "shacl_conforms": conforms,
        "lp_status": {
            "success": bool(res.success),
            "message": str(res.message),
            "method": "highs",
        },
        "problem": {
            "total_monthly_requests": total_demand,
            "min_overall_success_rate": min_success_rate,
            "max_avg_latency_sec": max_avg_latency,
            "tasks": tasks_dict,
            "models": {
                m: {"cost_per_request_usd": models_dict[m][0], "monthly_quota_cap": models_dict[m][1]}
                for m in model_names
            },
        },
        "baselines": {
            "naive_all_small": eval_small,
            "naive_all_large": eval_large,
            "optimal_lp": eval_opt,
        },
        "comparison_vs_all_large": {
            "monthly_savings_usd": savings_vs_large_usd,
            "savings_pct": savings_vs_large_pct,
            "annual_savings_usd": round(savings_vs_large_usd * 12.0, 2),
        },
        "optimal_allocation": allocation_table,
        "shadow_prices": {
            "success_rate_constraint_dual_per_success": round(ineq_duals[0], 6),
            "marginal_monthly_cost_per_plus_1pp_success_usd": cost_per_1pp_success_usd,
            "latency_constraint_dual_per_sec_req": round(ineq_duals[1], 6),
            "marginal_monthly_cost_per_plus_0_1s_latency_cap_usd": cost_per_01s_latency_usd,
            "task_demand_marginals_usd_per_req": {
                t: round(eq_duals[i], 6) for i, t in enumerate(task_names)
            },
            "model_quota_duals": quota_duals,
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_analysis()
    print(json.dumps(result, indent=2, ensure_ascii=False))
