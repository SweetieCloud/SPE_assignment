"""Integration tests: Dev 3 theory cross-check vs unified BkiTevSim DES runner.

Uses standard library ``unittest`` so it runs cleanly under both
``python -m unittest`` and ``pytest``.
"""
from __future__ import annotations

import unittest

from experiments.contracts import (
    SimulationCapacities,
    SimulationConfig,
    SimulationMode,
    SimulationRates,
    WorkloadVariance,
)
from experiments.invariants import check_flow_balance, check_littles_law
from experiments.theory_crosscheck import TheoreticalComparison, cross_check, cross_check_batch
from websim.metrics import check_conservation
from websim.network_runner import run_simulation
from websim.theory import web_server_jackson_theory


def _baseline_config() -> SimulationConfig:
    return SimulationConfig(
        scenario_id="baseline",
        simulation_time=120.0,
        warmup_time=20.0,
        rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
        capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
        routing_p=0.4,
        mode=SimulationMode.NON_BLOCKING,
        variance=WorkloadVariance(cv_a=1.0, cv_s=1.0),
    )


class TestInvariantConsistency(unittest.TestCase):
    """Ensure Dev 3 (check_conservation) and Dev 4 (invariants.py) agree."""

    def test_littles_law_same_verdict(self):
        L, X, W = 7.75, 90.0, 0.08611
        dev4_pass, _, _ = check_littles_law(L, X, W, tolerance=0.05)
        stats = {"W": W, "Wq": 0.017, "L": L, "Lq": 1.5, "X": X, "P_block": 0.0}
        dev3_result = check_conservation(stats, lam=90.0, rel_tol=0.05)
        self.assertEqual(dev4_pass, dev3_result["passed"])

    def test_flow_conservation_same_verdict(self):
        X, lam, p_blk = 90.0, 90.0, 0.0
        dev4_pass, _, _ = check_flow_balance(X, lam, p_blk, tolerance=0.05)
        stats = {"W": 0.08611, "Wq": 0.017, "L": 7.75, "Lq": 1.5, "X": X, "P_block": p_blk}
        dev3_result = check_conservation(stats, lam=lam, rel_tol=0.05)
        self.assertEqual(dev4_pass, dev3_result["passed"])

    def test_both_fail_on_bad_values(self):
        L_bad, X, W = 100.0, 90.0, 0.08611
        dev4_pass, _, _ = check_littles_law(L_bad, X, W, tolerance=0.05)
        stats = {"W": W, "Wq": 0.017, "L": L_bad, "Lq": 1.5, "X": X, "P_block": 0.0}
        dev3_result = check_conservation(stats, lam=90.0, rel_tol=0.05)
        self.assertFalse(dev4_pass)
        self.assertFalse(dev3_result["passed"])


class TestTheoryCrossCheck(unittest.TestCase):
    def test_baseline_all_invariants_pass(self):
        cfg = _baseline_config()
        result = run_simulation(cfg, seed=42)
        cmp_res: TheoreticalComparison = cross_check(result, arrival_rate=90.0)
        self.assertTrue(cmp_res.littles_law_ok, cmp_res.summary())
        self.assertTrue(cmp_res.flow_balance_ok, cmp_res.summary())
        self.assertTrue(cmp_res.theory_agreement_ok, cmp_res.summary())
        self.assertTrue(cmp_res.all_passed, cmp_res.summary())

    def test_cross_check_batch_multiple_seeds(self):
        cfg = _baseline_config()
        results = [run_simulation(cfg, seed=s) for s in (42, 101)]
        batch = cross_check_batch(results, arrival_rate=90.0)
        self.assertEqual(set(batch.keys()), {42, 101})
        for cmp_res in batch.values():
            self.assertTrue(cmp_res.all_passed, cmp_res.summary())

    def test_jackson_theory_values_match_g1_report(self):
        theo = web_server_jackson_theory(lam=90.0, mu=(500.0, 50.0, 20.0), c=(1, 4, 8), p=0.4)
        W_ms = theo.system["W"] * 1000.0
        self.assertLess(abs(W_ms - 86.17), 1.0)


if __name__ == "__main__":
    unittest.main()
