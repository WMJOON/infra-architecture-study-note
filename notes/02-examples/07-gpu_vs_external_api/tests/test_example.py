from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

EXAMPLE_DIR = Path(__file__).resolve().parent.parent


def _load_analyze_module():
    spec = importlib.util.spec_from_file_location("analyze_03", EXAMPLE_DIR / "scripts" / "analyze.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shacl_validation_passes():
    mod = _load_analyze_module()
    _, conforms, report_text = mod.load_and_validate()
    assert conforms, f"SHACL validation should pass, got:\n{report_text}"


def test_compute_only_bep_and_crossover_invariants():
    mod = _load_analyze_module()
    report = mod.analyze()

    p = report["parameters"]
    # Exact BEP formula: 15000 / (0.0030 - 0.0002) = 5,357,142.857 -> 5,357,143 req/mo
    expected_bep = math.ceil(
        p["gpu_base_fixed_monthly_usd"] / (p["api_variable_cost_per_req_usd"] - p["gpu_variable_cost_per_req_usd"])
    )
    assert report["single_cluster_bep"]["requests_per_month"] == expected_bep
    assert expected_bep == 5_357_143

    # Verify API cheaper below BEP and GPU cheaper above BEP (within cluster capacity & at scale)
    curve_by_req = {row["monthly_requests"]: row for row in report["cost_curve_baseline_60pct"]}
    for req in (500_000, 1_000_000, 2_000_000, 3_000_000, 5_000_000):
        row = curve_by_req[req]
        assert row["external_api_cost_usd"] < row["self_hosted_gpu_cost_usd"]
        assert row["recommended_option"] == "External API"

    for req in (6_000_000, 7_000_000, 10_000_000, 15_000_000, 20_000_000):
        row = curve_by_req[req]
        assert row["self_hosted_gpu_cost_usd"] < row["external_api_cost_usd"]
        assert row["recommended_option"] == "Self-Hosted GPU"

    # At 8M req/mo (60% util), adding 2nd cluster creates a step-fixed cliff before 2-cluster BEP (8.96M)
    assert curve_by_req[8_000_000]["gpu_clusters_needed"] == 2
    assert curve_by_req[8_000_000]["recommended_option"] == "External API"

    # Verify utilization sensitivity: 40% util pushes BEP higher than 60% util
    sens = {s["utilization_pct"]: s for s in report["utilization_sensitivity"]}
    assert sens[40]["bep_requests_per_month"] > sens[60]["bep_requests_per_month"]
    assert sens[40]["bep_clusters_required"] == 2
    assert sens[60]["bep_clusters_required"] == 1
    assert sens[80]["bep_clusters_required"] == 1


def test_integrated_network_compute_bep():
    mod = _load_analyze_module()
    report = mod.analyze()
    integ = report["integrated_network_compute_bep"]

    c_only = integ["compute_only"]
    nat = integ["api_nat_vs_gpu_selfhost"]
    vpce = integ["api_vpce_vs_gpu_selfhost"]

    # Example 05 network totals at 10M req/mo must match exactly
    assert nat["api_network_monthly_at_10m_usd"] == 7314.80
    assert vpce["api_network_monthly_at_10m_usd"] == 528.80
    assert nat["gpu_network_monthly_at_10m_usd"] == 214.40

    # NAT Baseline pulls GPU BEP significantly earlier (~4.27M, -20.38%)
    assert nat["single_cluster_bep_requests_per_month"] == 4_265_222
    assert nat["single_cluster_bep_requests_per_month"] < vpce["single_cluster_bep_requests_per_month"] < c_only["single_cluster_bep_requests_per_month"]

    # Private Endpoint narrows the gap drastically (~5.30M vs 5.36M compute-only)
    assert vpce["single_cluster_bep_requests_per_month"] == 5_295_266

    # Under NAT Baseline, even at 40% utilization (4.8M cap/cluster), 1-cluster BEP (4.27M) fits in 1 cluster!
    nat_40 = next(s for s in nat["utilization_sensitivity"] if s["utilization_pct"] == 40)
    vpce_40 = next(s for s in vpce["utilization_sensitivity"] if s["utilization_pct"] == 40)
    assert nat_40["bep_clusters_required"] == 1
    assert vpce_40["bep_clusters_required"] == 2

    # At 10M req/mo (60% util), integrated NAT saving is $10,020.40/mo vs $3,234.40/mo with VPCE
    nat_60 = next(s for s in nat["utilization_sensitivity"] if s["utilization_pct"] == 60)
    vpce_60 = next(s for s in vpce["utilization_sensitivity"] if s["utilization_pct"] == 60)
    assert nat_60["monthly_saving_at_10m_usd"] == 10020.40
    assert vpce_60["monthly_saving_at_10m_usd"] == 3234.40

    # Persisted output check
    out_path = EXAMPLE_DIR / "outputs" / "report.json"
    assert out_path.exists()
    persisted = json.loads(out_path.read_text(encoding="utf-8"))
    assert persisted["shacl_conforms"] is True
