#!/usr/bin/env python3
"""
Example 04: FinOps & Cost Attribution (Proportional Usage-based ABC vs Naive Equal Split)
- Topology (RDF/OWL + SHACL): Tenant -> Feature -> Direct CostPool & Shared CostPool -> AllocationDriver
- External Data (CSV): tenant_revenue.csv, usage_metrics.csv, cost_pools.csv
- Computation (NumPy): Direct cost + ABC shared allocation vs Naive equal split -> outputs/report.json
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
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


def load_external_data() -> tuple[
    dict[str, dict[str, float]],
    dict[tuple[str, str], dict[str, float]],
    dict[str, dict[str, Any]],
]:
    tenant_rev: dict[str, dict[str, float]] = {}
    with (DATA_DIR / "tenant_revenue.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tenant_rev[row["tenant_key"]] = {
                "monthly_revenue_usd": float(row["monthly_revenue_usd"]),
                "active_seats": int(row["active_seats"]),
            }

    usage_metrics: dict[tuple[str, str], dict[str, float]] = {}
    with (DATA_DIR / "usage_metrics.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            usage_metrics[(row["tenant_key"], row["feature_key"])] = {
                "tokens_1m": float(row["tokens_1m"]),
                "vector_queries_1k": float(row["vector_queries_1k"]),
            }

    cost_pools: dict[str, dict[str, Any]] = {}
    with (DATA_DIR / "cost_pools.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cost_pools[row["cost_pool_key"]] = {
                "cost_type": row["cost_type"],
                "unit_rate_usd": float(row["unit_rate_usd"]),
                "monthly_fixed_usd": float(row["monthly_fixed_usd"]),
            }

    return tenant_rev, usage_metrics, cost_pools


def extract_topology(data_graph: Graph) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    direct_q = (QUERIES_DIR / "01-extract_direct_topology.rq").read_text(encoding="utf-8")
    shared_q = (QUERIES_DIR / "02-extract_shared_pools.rq").read_text(encoding="utf-8")

    direct_rows = [
        {
            "tenant_key": str(r.tenantKey),
            "tenant_label": str(r.tenantLabel),
            "tier_label": str(r.tierLabel),
            "feature_key": str(r.featureKey),
            "feature_label": str(r.featureLabel),
            "pool_key": str(r.poolKey),
            "pool_label": str(r.poolLabel),
            "usage_metric_key": str(r.usageMetricKey),
        }
        for r in data_graph.query(direct_q)
    ]

    shared_rows = [
        {
            "pool_key": str(r.poolKey),
            "pool_label": str(r.poolLabel),
            "driver_key": str(r.driverKey),
            "driver_label": str(r.driverLabel),
        }
        for r in data_graph.query(shared_q)
    ]

    return direct_rows, shared_rows


def analyze() -> dict[str, Any]:
    data_graph, conforms, report_text = load_and_validate()
    if not conforms:
        raise RuntimeError(f"SHACL validation failed:\n{report_text}")

    direct_rows, shared_rows = extract_topology(data_graph)
    if not direct_rows or not shared_rows:
        raise RuntimeError("SPARQL queries returned incomplete FinOps topology.")

    tenant_rev, usage_metrics, cost_pools = load_external_data()

    # Ordered unique tenants and features
    tenants_meta: dict[str, dict[str, str]] = {}
    features_meta: dict[str, str] = {}
    for r in direct_rows:
        tenants_meta.setdefault(
            r["tenant_key"],
            {"tenant_label": r["tenant_label"], "tier_label": r["tier_label"]},
        )
        features_meta.setdefault(r["feature_key"], r["feature_label"])

    tenant_keys = list(tenants_meta.keys())
    feature_keys = list(features_meta.keys())
    n_tenants = len(tenant_keys)
    t_idx = {tk: i for i, tk in enumerate(tenant_keys)}
    f_idx = {fk: j for j, fk in enumerate(feature_keys)}

    # 1. Direct cost attribution matrix (tenants x features)
    direct_cost_tf = np.zeros((n_tenants, len(feature_keys)), dtype=np.float64)
    direct_pool_totals: dict[str, float] = {}
    for r in direct_rows:
        tk = r["tenant_key"]
        fk = r["feature_key"]
        pk = r["pool_key"]
        metric_key = r["usage_metric_key"]
        usage_val = usage_metrics[(tk, fk)][metric_key]
        unit_rate = cost_pools[pk]["unit_rate_usd"]
        cost = usage_val * unit_rate
        direct_cost_tf[t_idx[tk], f_idx[fk]] += cost
        direct_pool_totals[pk] = direct_pool_totals.get(pk, 0.0) + cost

    direct_cost_by_tenant = direct_cost_tf.sum(axis=1)
    direct_cost_by_feature = direct_cost_tf.sum(axis=0)

    # 2. Compute driver share vectors across tenants
    tokens_by_tenant = np.array(
        [
            sum(usage_metrics[(tk, fk)]["tokens_1m"] for fk in feature_keys)
            for tk in tenant_keys
        ],
        dtype=np.float64,
    )
    queries_by_tenant = np.array(
        [
            sum(usage_metrics[(tk, fk)]["vector_queries_1k"] for fk in feature_keys)
            for tk in tenant_keys
        ],
        dtype=np.float64,
    )
    seats_by_tenant = np.array(
        [tenant_rev[tk]["active_seats"] for tk in tenant_keys],
        dtype=np.float64,
    )

    driver_shares: dict[str, np.ndarray] = {
        "token_share": tokens_by_tenant / tokens_by_tenant.sum(),
        "query_share": queries_by_tenant / queries_by_tenant.sum(),
        "seat_share": seats_by_tenant / seats_by_tenant.sum(),
    }

    # 3. Shared cost attribution: ABC (driver-based) vs Naive Equal Split
    abc_shared_by_tenant = np.zeros(n_tenants, dtype=np.float64)
    naive_shared_by_tenant = np.zeros(n_tenants, dtype=np.float64)
    shared_pool_breakdown: list[dict[str, Any]] = []

    for sr in shared_rows:
        pk = sr["pool_key"]
        dk = sr["driver_key"]
        fixed_usd = cost_pools[pk]["monthly_fixed_usd"]
        shares = driver_shares[dk]
        abc_alloc = fixed_usd * shares
        naive_alloc = np.full(n_tenants, fixed_usd / n_tenants, dtype=np.float64)

        abc_shared_by_tenant += abc_alloc
        naive_shared_by_tenant += naive_alloc

        shared_pool_breakdown.append(
            {
                "pool_key": pk,
                "pool_label": sr["pool_label"],
                "driver_key": dk,
                "driver_label": sr["driver_label"],
                "monthly_fixed_usd": round(fixed_usd, 2),
                "abc_allocation_usd": {
                    tenants_meta[tk]["tenant_label"]: round(float(abc_alloc[i]), 2)
                    for i, tk in enumerate(tenant_keys)
                },
                "naive_equal_allocation_usd": {
                    tenants_meta[tk]["tenant_label"]: round(float(naive_alloc[i]), 2)
                    for i, tk in enumerate(tenant_keys)
                },
            }
        )

    # 4. Per-tenant profitability comparison
    revenues = np.array([tenant_rev[tk]["monthly_revenue_usd"] for tk in tenant_keys], dtype=np.float64)
    contribution_margins = revenues - direct_cost_by_tenant
    abc_total_costs = direct_cost_by_tenant + abc_shared_by_tenant
    naive_total_costs = direct_cost_by_tenant + naive_shared_by_tenant
    abc_gross_margins = revenues - abc_total_costs
    naive_gross_margins = revenues - naive_total_costs

    tenant_results: list[dict[str, Any]] = []
    hidden_unprofitable_tenants: list[str] = []

    for i, tk in enumerate(tenant_keys):
        rev = float(revenues[i])
        direct_c = float(direct_cost_by_tenant[i])
        cm = float(contribution_margins[i])
        abc_shared = float(abc_shared_by_tenant[i])
        naive_shared = float(naive_shared_by_tenant[i])
        abc_tot = float(abc_total_costs[i])
        naive_tot = float(naive_total_costs[i])
        abc_gm = float(abc_gross_margins[i])
        naive_gm = float(naive_gross_margins[i])

        label = tenants_meta[tk]["tenant_label"]
        if naive_gm > 0 and abc_gm < 0:
            hidden_unprofitable_tenants.append(label)

        feature_direct_usd = {
            features_meta[fk]: round(float(direct_cost_tf[i, j]), 2)
            for j, fk in enumerate(feature_keys)
        }

        tenant_results.append(
            {
                "tenant_key": tk,
                "tenant_label": label,
                "tier": tenants_meta[tk]["tier_label"],
                "monthly_revenue_usd": round(rev, 2),
                "active_seats": int(seats_by_tenant[i]),
                "tokens_1m": round(float(tokens_by_tenant[i]), 2),
                "vector_queries_1k": round(float(queries_by_tenant[i]), 2),
                "driver_shares_pct": {
                    "token_share": round(float(driver_shares["token_share"][i] * 100.0), 2),
                    "query_share": round(float(driver_shares["query_share"][i] * 100.0), 2),
                    "seat_share": round(float(driver_shares["seat_share"][i] * 100.0), 2),
                },
                "direct_cost_usd": round(direct_c, 2),
                "direct_cost_by_feature_usd": feature_direct_usd,
                "contribution_margin_usd": round(cm, 2),
                "contribution_margin_pct": round((cm / rev) * 100.0, 2),
                "abc_shared_cost_usd": round(abc_shared, 2),
                "abc_total_cost_usd": round(abc_tot, 2),
                "abc_gross_margin_usd": round(abc_gm, 2),
                "abc_gross_margin_pct": round((abc_gm / rev) * 100.0, 2),
                "naive_shared_cost_usd": round(naive_shared, 2),
                "naive_total_cost_usd": round(naive_tot, 2),
                "naive_gross_margin_usd": round(naive_gm, 2),
                "naive_gross_margin_pct": round((naive_gm / rev) * 100.0, 2),
                "allocation_distortion_usd": round(abc_shared - naive_shared, 2),
            }
        )

    # 5. Feature-level direct cost summary
    total_direct = float(direct_cost_by_tenant.sum())
    feature_summary = [
        {
            "feature_key": fk,
            "feature_label": features_meta[fk],
            "total_direct_cost_usd": round(float(direct_cost_by_feature[j]), 2),
            "share_of_direct_cost_pct": round(float((direct_cost_by_feature[j] / total_direct) * 100.0), 2),
            "by_tenant_usd": {
                tenants_meta[tk]["tenant_label"]: round(float(direct_cost_tf[i, j]), 2)
                for i, tk in enumerate(tenant_keys)
            },
        }
        for j, fk in enumerate(feature_keys)
    ]

    total_rev = float(revenues.sum())
    total_shared = float(abc_shared_by_tenant.sum())
    total_cost = total_direct + total_shared
    total_cm = total_rev - total_direct
    total_gm = total_rev - total_cost

    # Actionable PM recommendations
    recommendations: list[dict[str, str]] = []
    for t in tenant_results:
        if t["abc_gross_margin_usd"] < 0:
            gap = abs(t["abc_gross_margin_usd"])
            target_rev_50pct = round(t["abc_total_cost_usd"] / 0.50, 2)
            recommendations.append(
                {
                    "tenant": t["tenant_label"],
                    "finding": (
                        f"Naive 균등 배부에서는 월 +${t['naive_gross_margin_usd']:,.2f} 흑자로 보이나, "
                        f"실제 ABC 귀속 기준 월 -${gap:,.2f} ({t['abc_gross_margin_pct']:.2f}%) 적자"
                    ),
                    "action": (
                        f"Growth 티어에 월간 토큰/쿼리 초과 과금(Overage Metering) 도입 또는 "
                        f"Enterprise 플랜 업셀링(목표 마진 50% 기준 월 최소 ${target_rev_50pct:,.2f}) 및 "
                        f"AnalyticsCopilot 배치 쿼리 Rate Limit 적용"
                    ),
                }
            )
        elif t["allocation_distortion_usd"] < -1000:
            recommendations.append(
                {
                    "tenant": t["tenant_label"],
                    "finding": (
                        f"Naive 균등 배부로 월 ${abs(t['allocation_distortion_usd']):,.2f} 과대 배부되어 "
                        f"마진이 {t['naive_gross_margin_pct']:.2f}%로 저평가됨(실제 ABC 마진 {t['abc_gross_margin_pct']:.2f}%)"
                    ),
                    "action": "불필요한 가격 인상 대신 고마진 우량 고객으로 분류해 유지(Retention) 및 좌석 확장 유도",
                }
            )

    report = {
        "example": "04-finops_cost_attribution",
        "shacl_conforms": conforms,
        "platform_summary": {
            "total_monthly_revenue_usd": round(total_rev, 2),
            "total_direct_cost_usd": round(total_direct, 2),
            "total_shared_cost_usd": round(total_shared, 2),
            "total_cost_usd": round(total_cost, 2),
            "total_contribution_margin_usd": round(total_cm, 2),
            "total_contribution_margin_pct": round((total_cm / total_rev) * 100.0, 2),
            "total_gross_margin_usd": round(total_gm, 2),
            "total_gross_margin_pct": round((total_gm / total_rev) * 100.0, 2),
            "hidden_unprofitable_tenants": hidden_unprofitable_tenants,
        },
        "tenants": tenant_results,
        "features": feature_summary,
        "shared_pools": shared_pool_breakdown,
        "pm_recommendations": recommendations,
    }

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUTS_DIR / "report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def print_summary(report: dict[str, Any]) -> None:
    s = report["platform_summary"]
    print("=== Example 04: FinOps & Cost Attribution (ABC vs Naive Equal Split) ===")
    print(
        f"SHACL Conforms: {report['shacl_conforms']} | "
        f"Revenue: ${s['total_monthly_revenue_usd']:,.2f} | "
        f"Total Cost: ${s['total_cost_usd']:,.2f} | "
        f"Gross Margin: ${s['total_gross_margin_usd']:,.2f} ({s['total_gross_margin_pct']:.2f}%)"
    )
    print(f"Hidden Unprofitable Tenants (exposed by ABC): {s['hidden_unprofitable_tenants']}")
    print(
        f"{'Tenant':<14} {'Rev ($)':>10} {'Direct ($)':>11} {'ABC Sh($)':>10} "
        f"{'ABC GM($)':>11} {'ABC %':>8} {'Naive GM($)':>12} {'Naive %':>8}"
    )
    print("-" * 92)
    for t in report["tenants"]:
        print(
            f"{t['tenant_label']:<14} "
            f"{t['monthly_revenue_usd']:>10,.2f} "
            f"{t['direct_cost_usd']:>11,.2f} "
            f"{t['abc_shared_cost_usd']:>10,.2f} "
            f"{t['abc_gross_margin_usd']:>+11,.2f} "
            f"{t['abc_gross_margin_pct']:>+7.2f}% "
            f"{t['naive_gross_margin_usd']:>+12,.2f} "
            f"{t['naive_gross_margin_pct']:>+7.2f}%"
        )


if __name__ == "__main__":
    result = analyze()
    print_summary(result)
