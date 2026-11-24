"""
Integration tests: Dev 3 theory cross-check vs Dev 4 LiveRunner (Step 4).

Verifies:
  1. Little's Law and Flow Conservation use identical thresholds (5%) in both
     Dev 3's check_conservation() and Dev 4's invariants module.
  2. Baseline simulation W matches Jackson theory within 10%.
  3. cross_check() returns all_passed=True for the standard baseline scenario.
"""
from __future__ import annotations

import math
import pytest

from experiments.contracts import (
    SimulationCapacities,
    SimulationConfig,
    SimulationMode,
    SimulationRates,
    WorkloadVariance,
)
from experiments.invariants import check_littles_law, check_flow_balance
from experiments.live_runner import LiveRunner
from experiments.theory_crosscheck import cross_check, TheoreticalComparison
from websim.metrics import check_conservation
from websim.theory import web_server_jackson_theory


# ---------------------------------------------------------------------------
# Shared fixture: baseline config (λ=90, exponential arrivals/service)
# ---------------------------------------------------------------------------
@pytest.fixture
def baseline_config() -> SimulationConfig:
    return SimulationConfig(
        scenario_id="baseline",
        simulation_time=100.0,
        warmup_time=10.0,
        rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
        capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
        routing_p=0.4,
        mode=SimulationMode.NON_BLOCKING,
        variance=WorkloadVariance(cv_a=1.0, cv_s=1.0),
    )


# ---------------------------------------------------------------------------
# 1. Invariant threshold consistency: Dev 3 vs Dev 4 use same 5% tolerance
# ---------------------------------------------------------------------------
class TestInvariantConsistency:
    """Ensure Dev 3 (check_conservation) and Dev 4 (invariants.py) agree."""

    def test_littles_law_same_verdict(self):
        """Both modules must pass or both fail on the same values."""
        L, X, W = 7.75, 90.0, 0.08611  # typical baseline numbers

        # Dev 4 verdict
        dev4_pass, _, _ = check_littles_law(L, X, W, tolerance=0.05)

        # Dev 3 verdict (check_conservation checks L via Little's Law internally)
        stats = {"W": W, "Wq": 0.017, "L": L, "Lq": 1.5, "X": X, "P_block": 0.0}
        dev3_result = check_conservation(stats, lam=90.0, rel_tol=0.05)

        assert dev4_pass == dev3_result["passed"], (
            f"Invariant verdict mismatch: Dev4={dev4_pass}, Dev3={dev3_result['passed']}"
        )

    def test_flow_conservation_same_verdict(self):
        """Flow Conservation check must agree between modules."""
        X, lam, p_blk = 90.0, 90.0, 0.0

        dev4_pass, _, _ = check_flow_balance(X, lam, p_blk, tolerance=0.05)

        stats = {"W": 0.08611, "Wq": 0.017, "L": 7.75, "Lq": 1.5, "X": X, "P_block": p_blk}
        dev3_result = check_conservation(stats, lam=lam, rel_tol=0.05)

        assert dev4_pass == dev3_result["passed"]

    def test_both_fail_on_bad_values(self):
        """Both modules must flag a deliberately bad L value as failing."""
        L_bad = 100.0   # obviously wrong
        X, W  = 90.0, 0.08611

        dev4_pass, _, _ = check_littles_law(L_bad, X, W, tolerance=0.05)

        stats = {"W": W, "Wq": 0.017, "L": L_bad, "Lq": 1.5, "X": X, "P_block": 0.0}
        dev3_result = check_conservation(stats, lam=90.0, rel_tol=0.05)

        assert not dev4_pass
        assert not dev3_result["passed"]


# ---------------------------------------------------------------------------
# 2. Baseline cross-check: sim W must match theory within 10%
# ---------------------------------------------------------------------------
class TestTheoryCrossCheck:

    def test_baseline_all_invariants_pass(self, baseline_config):
        """LiveRunner baseline must satisfy all three cross-check criteria."""
        result = LiveRunner.run(baseline_config, seed=42)
        cmp: TheoreticalComparison = cross_check(result, arrival_rate=90.0)

        assert cmp.littles_law_ok,      f"Little's Law failed: err={cmp.littles_law_err:.2%}"
        assert cmp.flow_balance_ok,     f"Flow Conservation failed: err={cmp.flow_balance_err:.2%}"
        assert cmp.theory_agreement_ok, (
            f"W_sim={cmp.sim_W_s*1000:.2f}ms vs W_theo={cmp.theory_W_s*1000:.2f}ms "
            f"(err={cmp.theory_W_rel_err:.2%} > 10%)"
        )
        assert cmp.all_passed

    def test_theory_W_within_10pct(self, baseline_config):
        """W from simulation must agree with Jackson theory within 10%."""
        result = LiveRunner.run(baseline_config, seed=101)
        cmp = cross_check(result, arrival_rate=90.0, theory_tol=0.10)
        assert cmp.theory_W_rel_err <= 0.10, (
            f"Theory agreement too loose: {cmp.theory_W_rel_err:.2%}"
        )

    def test_jackson_theory_values_match_g1_report(self):
        """Dev 3's G1 verification: Jackson theory at λ=90 must yield W≈86.2ms."""
        theo = web_server_jackson_theory(lam=90.0, mu=(500.0, 50.0, 20.0), c=(1, 4, 8), p=0.4)
        W_ms = theo.system["W"] * 1000.0
        # G1 report (verification_summary.md) says W_theo=86.17ms
        assert abs(W_ms - 86.17) < 1.0, f"Jackson W_theo={W_ms:.2f}ms, expected ≈86.17ms"
