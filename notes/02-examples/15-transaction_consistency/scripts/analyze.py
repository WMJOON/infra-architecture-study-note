#!/usr/bin/env python3
"""
Example 15: Distributed Transaction Consistency (AI Agent Refund & Order Cancellation Saga)
1. Validate misconfigured (abox.ttl) and remediated (abox_remediated.ttl) Saga topologies via pySHACL.
2. Extract ordered Saga steps, side-effect types, compensation links, idempotency, and outbox flags via SPARQL.
3. Load runtime failure probabilities, retry probabilities, and unit losses from data/failure_rates.yaml.
4. Run both closed-form deterministic probability analysis and Monte Carlo simulation (seed=42)
   to quantify monthly consistency incidents and financial loss Before vs After remediation.
5. Save structured report to outputs/report.json.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pyshacl import validate
from rdflib import Graph, Namespace, RDF

BASE_DIR = Path(__file__).resolve().parent.parent
TOPOLOGY_DIR = BASE_DIR / "topology"
DATA_DIR = BASE_DIR / "data"
QUERIES_DIR = BASE_DIR / "queries"
OUTPUT_PATH = BASE_DIR / "outputs" / "report.json"

TX = Namespace("http://example.org/infra/tx#")
SH = Namespace("http://www.w3.org/ns/shacl#")


def load_and_validate_topology(abox_filename: str) -> tuple[Graph, bool, list[dict[str, str]], str]:
    data_graph = Graph()
    data_graph.parse(TOPOLOGY_DIR / "tbox.ttl", format="turtle")
    data_graph.parse(TOPOLOGY_DIR / abox_filename, format="turtle")

    shapes_graph = Graph()
    shapes_graph.parse(TOPOLOGY_DIR / "shapes.ttl", format="turtle")

    conforms, results_graph, report_text = validate(
        data_graph,
        shacl_graph=shapes_graph,
        inference="rdfs",
        abort_on_first=False,
    )

    violations: list[dict[str, str]] = []
    for res in results_graph.subjects(RDF.type, SH.ValidationResult):
        focus = results_graph.value(res, SH.focusNode)
        shape = results_graph.value(res, SH.sourceShape)
        msg = results_graph.value(res, SH.resultMessage)
        violations.append(
            {
                "focus_node": str(focus).split("#")[-1] if focus else "",
                "source_shape": str(shape).split("#")[-1] if shape else "",
                "message": str(msg) if msg else "",
            }
        )
    violations.sort(key=lambda v: (v["focus_node"], v["source_shape"]))
    return data_graph, bool(conforms), violations, str(report_text)


def extract_saga_steps(data_graph: Graph) -> list[dict[str, Any]]:
    query = (QUERIES_DIR / "01-extract_saga_steps.rq").read_text(encoding="utf-8")
    steps: list[dict[str, Any]] = []
    for row in data_graph.query(query):
        steps.append(
            {
                "step_key": str(row.stepKey),
                "step_order": int(row.stepOrder),
                "side_effect": str(row.sideEffect),
                "has_idempotency_key": bool(row.hasIdempotencyKey.toPython()),
                "publishes_event": bool(row.publishesEvent.toPython()),
                "uses_transactional_outbox": bool(row.usesTransactionalOutbox.toPython()),
                "compensation_key": str(row.compensationKey) if row.compensationKey else None,
                "next_step_key": str(row.nextStepKey) if row.nextStepKey else None,
            }
        )
    steps.sort(key=lambda s: s["step_order"])
    return steps


def load_failure_config() -> dict[str, Any]:
    with (DATA_DIR / "failure_rates.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def compute_deterministic_incidents(
    steps: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    n_tx = int(cfg["simulation"]["monthly_transactions"])
    losses = cfg["unit_losses_usd"]
    step_rates = cfg["steps"]

    fail_probs = [float(step_rates[s["step_key"]]["failure_prob"]) for s in steps]

    dup_prob = 0.0
    orphan_prob = 0.0
    missed_notif_prob = 0.0

    reach_prob = 1.0
    for idx, step in enumerate(steps):
        p_fail = fail_probs[idx]
        p_succ = 1.0 - p_fail
        rates = step_rates[step["step_key"]]

        # 1. Duplicate refund on ExternalPayment step without idempotency key
        if step["side_effect"] == "ExternalPayment" and not step["has_idempotency_key"]:
            dup_prob += reach_prob * p_succ * float(rates["network_retry_prob"])

        # 2. Orphan mutated state when step succeeds but a downstream step fails & no compensation exists
        if step["side_effect"] in ("Mutating", "ExternalPayment") and step["compensation_key"] is None:
            downstream_all_succeed = 1.0
            for d_idx in range(idx + 1, len(steps)):
                downstream_all_succeed *= 1.0 - fail_probs[d_idx]
            downstream_fail_prob = 1.0 - downstream_all_succeed
            orphan_prob += reach_prob * p_succ * downstream_fail_prob

        # 3. Dual-write missed notification on event-publishing step without transactional outbox
        if step["publishes_event"] and not step["uses_transactional_outbox"]:
            missed_notif_prob += reach_prob * p_succ * float(rates["broker_fail_prob"])

        reach_prob *= p_succ

    dup_count = round(n_tx * dup_prob, 2)
    orphan_count = round(n_tx * orphan_prob, 2)
    missed_count = round(n_tx * missed_notif_prob, 2)

    dup_loss = round(dup_count * float(losses["duplicate_refund"]), 2)
    orphan_loss = round(orphan_count * float(losses["orphan_cancelled_order"]), 2)
    missed_loss = round(missed_count * float(losses["missed_notification_cs"]), 2)
    total_loss = round(dup_loss + orphan_loss + missed_loss, 2)

    return {
        "monthly_transactions": n_tx,
        "expected_incidents": {
            "duplicate_refund": dup_count,
            "orphan_cancelled_order": orphan_count,
            "missed_notification_cs": missed_count,
            "total": round(dup_count + orphan_count + missed_count, 2),
        },
        "expected_monthly_loss_usd": {
            "duplicate_refund": dup_loss,
            "orphan_cancelled_order": orphan_loss,
            "missed_notification_cs": missed_loss,
            "total": total_loss,
        },
    }


def run_monte_carlo_simulation(
    steps: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    seed = int(cfg["simulation"]["monte_carlo_seed"])
    n_runs = int(cfg["simulation"]["monte_carlo_runs"])
    losses = cfg["unit_losses_usd"]
    step_rates = cfg["steps"]

    rng = np.random.default_rng(seed)

    # Vectorized step-by-step Saga simulation across n_runs transactions
    active = np.ones(n_runs, dtype=bool)
    completed_steps: dict[str, np.ndarray] = {}

    dup_refund_events = np.zeros(n_runs, dtype=bool)
    missed_notif_events = np.zeros(n_runs, dtype=bool)
    failed_any = np.zeros(n_runs, dtype=bool)

    for step in steps:
        key = step["step_key"]
        rates = step_rates[key]

        step_fail = active & (rng.random(n_runs) < float(rates["failure_prob"]))
        step_succ = active & (~step_fail)

        completed_steps[key] = step_succ
        failed_any |= step_fail

        if step["side_effect"] == "ExternalPayment" and not step["has_idempotency_key"]:
            dup_refund_events |= step_succ & (rng.random(n_runs) < float(rates["network_retry_prob"]))

        if step["publishes_event"] and not step["uses_transactional_outbox"]:
            missed_notif_events |= step_succ & (rng.random(n_runs) < float(rates["broker_fail_prob"]))

        # Only succeeding transactions advance to next Saga step
        active = step_succ

    # Reverse compensation phase for transactions that failed downstream
    orphan_events = np.zeros(n_runs, dtype=bool)
    for step in steps:
        if step["side_effect"] in ("Mutating", "ExternalPayment") and step["compensation_key"] is None:
            orphan_events |= completed_steps[step["step_key"]] & failed_any

    dup_count = int(np.sum(dup_refund_events))
    orphan_count = int(np.sum(orphan_events))
    missed_count = int(np.sum(missed_notif_events))
    total_incidents = dup_count + orphan_count + missed_count

    dup_loss = round(dup_count * float(losses["duplicate_refund"]), 2)
    orphan_loss = round(orphan_count * float(losses["orphan_cancelled_order"]), 2)
    missed_loss = round(missed_count * float(losses["missed_notification_cs"]), 2)
    total_loss = round(dup_loss + orphan_loss + missed_loss, 2)

    return {
        "seed": seed,
        "runs": n_runs,
        "completed_saga_count": int(np.sum(active)),
        "aborted_saga_count": int(np.sum(failed_any)),
        "simulated_incidents": {
            "duplicate_refund": dup_count,
            "orphan_cancelled_order": orphan_count,
            "missed_notification_cs": missed_count,
            "total": total_incidents,
        },
        "simulated_monthly_loss_usd": {
            "duplicate_refund": dup_loss,
            "orphan_cancelled_order": orphan_loss,
            "missed_notification_cs": missed_loss,
            "total": total_loss,
        },
    }


def evaluate_scenario(abox_filename: str, cfg: dict[str, Any]) -> dict[str, Any]:
    graph, conforms, violations, _ = load_and_validate_topology(abox_filename)
    steps = extract_saga_steps(graph)
    deterministic = compute_deterministic_incidents(steps, cfg)
    monte_carlo = run_monte_carlo_simulation(steps, cfg)
    return {
        "abox_file": abox_filename,
        "shacl_conforms": conforms,
        "violation_count": len(violations),
        "violations": violations,
        "step_count": len(steps),
        "steps": steps,
        "deterministic": deterministic,
        "monte_carlo": monte_carlo,
    }


def run_analysis() -> dict[str, Any]:
    cfg = load_failure_config()
    before = evaluate_scenario("abox.ttl", cfg)
    after = evaluate_scenario("abox_remediated.ttl", cfg)

    det_before = before["deterministic"]["expected_monthly_loss_usd"]["total"]
    det_after = after["deterministic"]["expected_monthly_loss_usd"]["total"]
    mc_before = before["monte_carlo"]["simulated_monthly_loss_usd"]["total"]
    mc_after = after["monte_carlo"]["simulated_monthly_loss_usd"]["total"]

    report = {
        "example": "15-transaction_consistency",
        "monthly_transactions": int(cfg["simulation"]["monthly_transactions"]),
        "unit_losses_usd": cfg["unit_losses_usd"],
        "before_remediation": before,
        "after_remediation": after,
        "impact_summary": {
            "shacl_violations_eliminated": before["violation_count"] - after["violation_count"],
            "deterministic_monthly_savings_usd": round(det_before - det_after, 2),
            "deterministic_annual_savings_usd": round((det_before - det_after) * 12.0, 2),
            "monte_carlo_monthly_savings_usd": round(mc_before - mc_after, 2),
            "monte_carlo_annual_savings_usd": round((mc_before - mc_after) * 12.0, 2),
            "consistency_loss_reduction_pct": round(
                ((det_before - det_after) / det_before) * 100.0 if det_before > 0 else 0.0, 2
            ),
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> None:
    report = run_analysis()
    b = report["before_remediation"]
    a = report["after_remediation"]
    s = report["impact_summary"]

    print(
        f"[Before] SHACL conforms={b['shacl_conforms']} (violations={b['violation_count']}) | "
        f"Det Loss=${b['deterministic']['expected_monthly_loss_usd']['total']:,.2f}/mo | "
        f"MC Loss=${b['monte_carlo']['simulated_monthly_loss_usd']['total']:,.2f}/mo"
    )
    for v in b["violations"]:
        print(f"  - Violation: {v['focus_node']} [{v['source_shape']}] -> {v['message']}")

    print(
        f"[After ] SHACL conforms={a['shacl_conforms']} (violations={a['violation_count']}) | "
        f"Det Loss=${a['deterministic']['expected_monthly_loss_usd']['total']:,.2f}/mo | "
        f"MC Loss=${a['monte_carlo']['simulated_monthly_loss_usd']['total']:,.2f}/mo"
    )
    print(
        f"[Impact] Monthly Savings (Det)=${s['deterministic_monthly_savings_usd']:,.2f}/mo "
        f"(Annual=${s['deterministic_annual_savings_usd']:,.2f}/yr) | "
        f"Reduction={s['consistency_loss_reduction_pct']:.2f}%"
    )
    print(f"Report saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
