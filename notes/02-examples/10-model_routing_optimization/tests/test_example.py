import importlib.util
from pathlib import Path


def _load_analyze():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
    spec = importlib.util.spec_from_file_location("analyze_06_routing", script_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


analyze = _load_analyze()


def test_shacl_validation_passes():
    _, conforms, results_text = analyze.load_and_validate()
    assert conforms, f"SHACL validation failed: {results_text}"


def test_lp_optimization_and_constraints():
    report = analyze.run_analysis()
    assert report["lp_status"]["success"] is True

    opt = report["baselines"]["optimal_lp"]
    all_large = report["baselines"]["naive_all_large"]
    all_small = report["baselines"]["naive_all_small"]

    # Optimal LP must satisfy all constraints
    assert opt["constraints_satisfied"]["all"] is True
    assert opt["achieved_success_rate"] >= report["problem"]["min_overall_success_rate"] - 1e-6
    assert opt["avg_latency_sec"] <= report["problem"]["max_avg_latency_sec"] + 1e-6

    # Optimal LP cost must be strictly lower than Naive All-Large
    assert opt["monthly_cost_usd"] < all_large["monthly_cost_usd"]
    assert report["comparison_vs_all_large"]["savings_pct"] > 50.0

    # Naive All-Small fails quality constraint; Naive All-Large fails latency constraint
    assert all_small["constraints_satisfied"]["success_rate"] is False
    assert all_large["constraints_satisfied"]["avg_latency"] is False

    # Demand balance check
    for row in report["optimal_allocation"]:
        allocated_sum = sum(row["allocations"].values())
        assert abs(allocated_sum - row["monthly_demand"]) < 1e-3
