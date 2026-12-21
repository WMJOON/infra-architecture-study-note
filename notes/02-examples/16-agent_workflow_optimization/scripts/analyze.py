#!/usr/bin/env python3
"""
Example 16: Enterprise AI Agent Workflow Optimization (Trace Telemetry + DAG Critical Path + Pareto Plans)
1. Validate workflow DAG topology (topology/{tbox,abox,shapes}.ttl) via pySHACL (including cycle check).
2. Extract workflow DAG edges, eligible model tiers, and prompt-cache flags via SPARQL.
3. Aggregate per-step telemetry from data/traces.csv (500 traces x 6 spans) to identify
   latency bottlenecks and blind-retry waste spans.
4. Compute Sequential vs Parallel DAG Critical Path latency (topological DP).
5. Evaluate 3 optimization plans (Baseline, Plan A, Plan B) on latency, cost, and quality SLA (>= 0.94),
   verifying every tier assignment against ontology eligibleTier constraints.
6. Save structured report to outputs/report.json.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict, deque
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

WF = Namespace("http://example.org/infra/wf#")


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
        advanced=True,
        abort_on_first=False,
    )
    return data_graph, bool(conforms), str(report_text)


def extract_workflow_dag(data_graph: Graph) -> dict[str, dict[str, Any]]:
    query = (QUERIES_DIR / "01-extract_workflow_dag.rq").read_text(encoding="utf-8")
    steps: dict[str, dict[str, Any]] = {}

    for row in data_graph.query(query):
        key = str(row.stepKey)
        if key not in steps:
            steps[key] = {
                "step_key": key,
                "sequential_order": int(row.seqOrder),
                "tool_key": str(row.toolKey),
                "cacheable_prompt": bool(row.cacheablePrompt.toPython()),
                "depends_on": set(),
                "eligible_tiers": set(),
            }
        if row.dependsOnKey:
            steps[key]["depends_on"].add(str(row.dependsOnKey))
        if row.eligibleTierKey:
            steps[key]["eligible_tiers"].add(str(row.eligibleTierKey))

    for info in steps.values():
        info["depends_on"] = sorted(info["depends_on"])
        info["eligible_tiers"] = sorted(info["eligible_tiers"])

    return steps


def topological_sort(steps: dict[str, dict[str, Any]]) -> list[str]:
    in_degree: dict[str, int] = {k: len(v["depends_on"]) for k, v in steps.items()}
    children: dict[str, list[str]] = defaultdict(list)
    for k, v in steps.items():
        for dep in v["depends_on"]:
            children[dep].append(k)

    queue: deque[str] = deque(sorted(k for k, d in in_degree.items() if d == 0))
    order: list[str] = []
    while queue:
        curr = queue.popleft()
        order.append(curr)
        for nxt in sorted(children[curr]):
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(steps):
        raise ValueError("Workflow graph contains a cycle; topological sort failed.")
    return order


def compute_critical_path(
    steps: dict[str, dict[str, Any]],
    step_durations: dict[str, float],
) -> tuple[float, list[str]]:
    order = topological_sort(steps)
    earliest_finish: dict[str, float] = {}
    predecessor: dict[str, str | None] = {}

    for node in order:
        deps = steps[node]["depends_on"]
        if not deps:
            earliest_finish[node] = step_durations[node]
            predecessor[node] = None
        else:
            best_dep = max(deps, key=lambda d: earliest_finish[d])
            earliest_finish[node] = earliest_finish[best_dep] + step_durations[node]
            predecessor[node] = best_dep

    end_node = max(order, key=lambda n: earliest_finish[n])
    path: list[str] = []
    curr: str | None = end_node
    while curr is not None:
        path.append(curr)
        curr = predecessor[curr]
    path.reverse()
    return round(earliest_finish[end_node], 2), path


def load_options() -> dict[str, Any]:
    with (DATA_DIR / "optimization_options.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def analyze_traces(steps: dict[str, dict[str, Any]]) -> tuple[int, dict[str, dict[str, Any]]]:
    by_step: dict[str, list[dict[str, Any]]] = defaultdict(list)
    trace_ids: set[str] = set()

    with (DATA_DIR / "traces.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            trace_ids.add(row["trace_id"])
            by_step[row["step_key"]].append(
                {
                    "base_latency_ms": float(row["base_latency_ms"]),
                    "retry_count": int(row["retry_count"]),
                    "retry_latency_ms": float(row["retry_latency_ms"]),
                    "total_latency_ms": float(row["total_latency_ms"]),
                    "input_tokens": int(row["input_tokens"]),
                    "output_tokens": int(row["output_tokens"]),
                    "failed": int(row["failed"]),
                    "quality_pass": int(row["quality_pass"]),
                }
            )

    telemetry: dict[str, dict[str, Any]] = {}
    for key in sorted(steps, key=lambda k: steps[k]["sequential_order"]):
        rows = by_step[key]
        base_arr = np.array([r["base_latency_ms"] for r in rows], dtype=float)
        retry_lat_arr = np.array([r["retry_latency_ms"] for r in rows], dtype=float)
        total_arr = np.array([r["total_latency_ms"] for r in rows], dtype=float)
        retry_cnt_arr = np.array([r["retry_count"] for r in rows], dtype=float)
        in_tok_arr = np.array([r["input_tokens"] for r in rows], dtype=float)
        out_tok_arr = np.array([r["output_tokens"] for r in rows], dtype=float)
        fail_arr = np.array([r["failed"] for r in rows], dtype=float)
        qual_arr = np.array([r["quality_pass"] for r in rows], dtype=float)

        telemetry[key] = {
            "step_key": key,
            "sequential_order": steps[key]["sequential_order"],
            "span_count": len(rows),
            "avg_base_latency_ms": round(float(np.mean(base_arr)), 2),
            "p95_base_latency_ms": round(float(np.percentile(base_arr, 95)), 2),
            "avg_retry_latency_ms": round(float(np.mean(retry_lat_arr)), 2),
            "p95_retry_latency_ms": round(float(np.percentile(retry_lat_arr, 95)), 2),
            "avg_total_latency_ms": round(float(np.mean(total_arr)), 2),
            "p95_total_latency_ms": round(float(np.percentile(total_arr, 95)), 2),
            "avg_retries_per_span": round(float(np.mean(retry_cnt_arr)), 4),
            "retry_rate": round(float(np.mean(retry_cnt_arr > 0)), 4),
            "failure_rate": round(float(np.mean(fail_arr)), 4),
            "empirical_quality_pass_rate": round(float(np.mean(qual_arr)), 4),
            "avg_input_tokens": round(float(np.mean(in_tok_arr)), 1),
            "avg_output_tokens": round(float(np.mean(out_tok_arr)), 1),
            "retry_latency_share_pct": round(
                float(np.sum(retry_lat_arr) / np.sum(total_arr) * 100.0), 2
            ),
        }

    return len(trace_ids), telemetry


def evaluate_plans(
    steps: dict[str, dict[str, Any]],
    telemetry: dict[str, dict[str, Any]],
    options: dict[str, Any],
) -> list[dict[str, Any]]:
    monthly_workflows = int(options["workload"]["monthly_workflows"])
    quality_sla_min = float(options["workload"]["quality_sla_min"])
    tiers = options["model_tiers"]
    qual_table = options["step_tier_quality_pass_rate"]
    retry_cut = float(options["smart_retry"]["retry_waste_reduction_ratio"])
    cache_in_disc = float(options["prompt_cache"]["input_token_cost_discount"])
    cache_lat_red = float(options["prompt_cache"]["prefill_latency_reduction"])

    evaluated: list[dict[str, Any]] = []
    baseline_metrics: dict[str, float] | None = None

    for plan_key, plan in options["plans"].items():
        tier_map = plan["tier_assignment"]
        use_parallel = bool(plan["parallel_dag"])
        use_smart_retry = bool(plan["smart_retry"])
        use_cache = bool(plan["prompt_cache"])

        step_avg_lat: dict[str, float] = {}
        step_p95_lat: dict[str, float] = {}
        total_cost_per_wf = 0.0
        e2e_quality = 1.0
        step_breakdown: list[dict[str, Any]] = []

        for key in sorted(steps, key=lambda k: steps[k]["sequential_order"]):
            assigned_tier = tier_map[key]
            if assigned_tier not in steps[key]["eligible_tiers"]:
                raise ValueError(
                    f"Plan {plan_key} assigns ineligible tier '{assigned_tier}' to step '{key}' "
                    f"(allowed: {steps[key]['eligible_tiers']})"
                )

            t_spec = tiers[assigned_tier]
            tel = telemetry[key]
            lat_mult = float(t_spec["latency_multiplier"])
            cache_applies = use_cache and steps[key]["cacheable_prompt"]
            prefill_mult = (1.0 - cache_lat_red) if cache_applies else 1.0
            retry_mult = (1.0 - retry_cut) if use_smart_retry else 1.0

            avg_base = tel["avg_base_latency_ms"] * lat_mult * prefill_mult
            avg_retry = tel["avg_retry_latency_ms"] * lat_mult * retry_mult
            p95_base = tel["p95_base_latency_ms"] * lat_mult * prefill_mult
            p95_retry = tel["p95_retry_latency_ms"] * lat_mult * retry_mult

            step_avg_lat[key] = round(avg_base + avg_retry, 2)
            step_p95_lat[key] = round(p95_base + p95_retry, 2)

            # Token cost includes average retry attempts (1 + effective_retries)
            eff_attempts = 1.0 + tel["avg_retries_per_span"] * retry_mult
            in_cost_rate = float(t_spec["cost_per_1k_input_tokens"]) * (
                (1.0 - cache_in_disc) if cache_applies else 1.0
            )
            out_cost_rate = float(t_spec["cost_per_1k_output_tokens"])

            step_cost = eff_attempts * (
                (tel["avg_input_tokens"] / 1000.0) * in_cost_rate
                + (tel["avg_output_tokens"] / 1000.0) * out_cost_rate
            )
            total_cost_per_wf += step_cost

            step_qual = float(qual_table[key][assigned_tier])
            e2e_quality *= step_qual

            step_breakdown.append(
                {
                    "step_key": key,
                    "assigned_tier": assigned_tier,
                    "cache_applied": cache_applies,
                    "avg_latency_ms": step_avg_lat[key],
                    "p95_latency_ms": step_p95_lat[key],
                    "cost_per_workflow_usd": round(step_cost, 6),
                    "quality_pass_rate": step_qual,
                }
            )

        if use_parallel:
            e2e_avg_ms, crit_path_avg = compute_critical_path(steps, step_avg_lat)
            e2e_p95_ms, crit_path_p95 = compute_critical_path(steps, step_p95_lat)
        else:
            seq_order = sorted(steps, key=lambda k: steps[k]["sequential_order"])
            e2e_avg_ms = round(sum(step_avg_lat.values()), 2)
            e2e_p95_ms = round(sum(step_p95_lat.values()), 2)
            crit_path_avg = seq_order
            crit_path_p95 = seq_order

        monthly_cost = round(total_cost_per_wf * monthly_workflows, 2)
        e2e_quality_r = round(e2e_quality, 4)

        if baseline_metrics is None:
            baseline_metrics = {
                "avg_ms": e2e_avg_ms,
                "p95_ms": e2e_p95_ms,
                "monthly_cost": monthly_cost,
            }

        avg_lat_red_pct = round(
            (baseline_metrics["avg_ms"] - e2e_avg_ms) / baseline_metrics["avg_ms"] * 100.0, 2
        )
        p95_lat_red_pct = round(
            (baseline_metrics["p95_ms"] - e2e_p95_ms) / baseline_metrics["p95_ms"] * 100.0, 2
        )
        cost_red_pct = round(
            (baseline_metrics["monthly_cost"] - monthly_cost) / baseline_metrics["monthly_cost"] * 100.0, 2
        )

        evaluated.append(
            {
                "plan_key": plan_key,
                "label": plan["label"],
                "parallel_dag": use_parallel,
                "smart_retry": use_smart_retry,
                "prompt_cache": use_cache,
                "e2e_avg_latency_ms": e2e_avg_ms,
                "e2e_p95_latency_ms": e2e_p95_ms,
                "avg_latency_reduction_pct": avg_lat_red_pct,
                "p95_latency_reduction_pct": p95_lat_red_pct,
                "critical_path_avg": crit_path_avg,
                "critical_path_p95": crit_path_p95,
                "cost_per_workflow_usd": round(total_cost_per_wf, 6),
                "monthly_cost_usd": monthly_cost,
                "monthly_savings_usd": round(baseline_metrics["monthly_cost"] - monthly_cost, 2),
                "cost_reduction_pct": cost_red_pct,
                "e2e_quality_pass_rate": e2e_quality_r,
                "meets_quality_sla": e2e_quality_r >= quality_sla_min,
                "step_breakdown": step_breakdown,
            }
        )

    return evaluated


def run_analysis() -> dict[str, Any]:
    graph, conforms, report_text = load_and_validate_topology()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    steps = extract_workflow_dag(graph)
    topo_order = topological_sort(steps)
    options = load_options()
    trace_count, telemetry = analyze_traces(steps)

    # Identify parallelizable step groups (steps sharing identical dependency set & >1 in group)
    by_deps: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for key, info in steps.items():
        by_deps[tuple(info["depends_on"])].append(key)
    parallel_groups = [sorted(grp) for grp in by_deps.values() if len(grp) > 1]

    # Bottleneck & retry-waste rankings from empirical traces
    bottleneck_ranking = sorted(
        telemetry.values(), key=lambda x: -x["avg_total_latency_ms"]
    )
    retry_waste_ranking = sorted(
        telemetry.values(), key=lambda x: -x["avg_retry_latency_ms"]
    )

    plans = evaluate_plans(steps, telemetry, options)

    report = {
        "example": "16-agent_workflow_optimization",
        "shacl_conforms": conforms,
        "step_count": len(steps),
        "trace_count": trace_count,
        "monthly_workflows": int(options["workload"]["monthly_workflows"]),
        "quality_sla_min": float(options["workload"]["quality_sla_min"]),
        "topological_order": topo_order,
        "parallelizable_groups": parallel_groups,
        "top_latency_bottleneck": bottleneck_ranking[0]["step_key"],
        "top_retry_waste_span": retry_waste_ranking[0]["step_key"],
        "step_telemetry": list(telemetry.values()),
        "plans": plans,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    report = run_analysis()
    print(
        f"SHACL conforms={report['shacl_conforms']} | Steps={report['step_count']} | "
        f"Traces={report['trace_count']} | Parallel Groups={report['parallelizable_groups']}"
    )
    print(
        f"Top Latency Bottleneck: {report['top_latency_bottleneck']} | "
        f"Top Retry-Waste Span: {report['top_retry_waste_span']}"
    )
    for p in report["plans"]:
        print(
            f"  - {p['plan_key']:26s} | Avg={p['e2e_avg_latency_ms']:7.1f}ms ({p['avg_latency_reduction_pct']:+6.2f}%) "
            f"| P95={p['e2e_p95_latency_ms']:7.1f}ms | Cost=${p['monthly_cost_usd']:9,.2f}/mo "
            f"({p['cost_reduction_pct']:+6.2f}%) | Quality={p['e2e_quality_pass_rate']*100:.2f}% "
            f"(SLA={'PASS' if p['meets_quality_sla'] else 'FAIL'})"
        )
    print(f"Report saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
