import importlib.util
from pathlib import Path
import numpy as np

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "analyze.py"
spec = importlib.util.spec_from_file_location("ex01_analyze", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_shacl_topology_conforms():
    _, conforms, report = mod.load_and_validate_topology()
    assert conforms, f"SHACL failed: {report}"


def test_billing_resource_instance_fixed_costs():
    report = mod.run_analysis()
    archs = report["architectures"]
    # Baseline has 2 NAT Gateways (AZ-A, AZ-B): 2 * 720 * 0.045 = $64.80
    assert archs["arch_baseline"]["billing_resource_count"] == 2
    assert archs["arch_baseline"]["fixed_cost_usd"] == 64.80
    # Option B has 4 Private Endpoint ENIs: 4 * 720 * 0.010 = $28.80
    assert archs["arch_option_b"]["billing_resource_count"] == 4
    assert archs["arch_option_b"]["fixed_cost_usd"] == 28.80
    # Option C has 2 Private Endpoint ENIs: 2 * 720 * 0.010 = $14.40
    assert archs["arch_option_c"]["billing_resource_count"] == 2
    assert archs["arch_option_c"]["fixed_cost_usd"] == 14.40


def test_matrix_cost_formula_and_ordering():
    report = mod.run_analysis()
    d = np.array(report["base_usage_gb"], dtype=float)
    p = np.array(report["segment_unit_prices_usd"], dtype=float)
    archs = report["architectures"]

    for aid, info in archs.items():
        H = np.array(info["path_link_matrix_H"], dtype=float)
        expected_var = round(float(p @ (H.T @ d)), 2)
        base_sc = info["scenarios"]["base_1.0x"]
        assert base_sc["variable_cost_usd"] == expected_var
        assert base_sc["total_monthly_usd"] == round(expected_var + info["fixed_cost_usd"], 2)

    t_base = archs["arch_baseline"]["scenarios"]["base_1.0x"]["total_monthly_usd"]
    t_optb = archs["arch_option_b"]["scenarios"]["base_1.0x"]["total_monthly_usd"]
    t_optc = archs["arch_option_c"]["scenarios"]["base_1.0x"]["total_monthly_usd"]
    assert t_optc < t_optb < t_base


def test_demand_scenario_scaling():
    report = mod.run_analysis()
    base = report["architectures"]["arch_baseline"]["scenarios"]
    assert base["peak_2.0x"]["variable_cost_usd"] == round(base["base_1.0x"]["variable_cost_usd"] * 2.0, 2)
    assert base["low_0.5x"]["variable_cost_usd"] == round(base["base_1.0x"]["variable_cost_usd"] * 0.5, 2)
    # Fixed cost remains constant across traffic demand changes
    assert base["peak_2.0x"]["fixed_cost_usd"] == base["base_1.0x"]["fixed_cost_usd"]
