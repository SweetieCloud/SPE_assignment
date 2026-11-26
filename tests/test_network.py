"""Integration tests for the unified BkiTevSim 3-station web server network.

Uses standard library ``unittest`` so tests run cleanly under both
``python -m unittest`` and ``pytest``.
"""
import math
import tempfile
import unittest
from pathlib import Path

from experiments.contracts import (
    SimulationCapacities,
    SimulationConfig,
    SimulationMode,
    SimulationRates,
    SimulationResult,
    WorkloadVariance,
)
from experiments.invariants import validate_simulation_result
from experiments.run_experiments import ExperimentBatchRunner
from websim.network_runner import run_experiment, run_simulation
from websim.theory import web_server_jackson_theory


class TestUnifiedWebServerNetwork(unittest.TestCase):
    def test_conservation_and_integrity_both_modes_and_backends(self):
        for backend in ("sequential", "coroutine"):
            for mode in ("non-blocking", "blocking"):
                with self.subTest(backend=backend, mode=mode):
                    sim, metrics = run_experiment(
                        mode=mode,
                        duration_sec=40.0,
                        warmup_sec=5.0,
                        lam_per_sec=90.0,
                        k2_max=20,
                        seed=123,
                        backend=backend,
                    )

                    # 1. Whole-run conservation check
                    self.assertEqual(
                        sim.total_generated,
                        metrics.completed_200 + metrics.rejected_503 + metrics.in_flight,
                    )

                    # 2. Unique request exits, disjoint from active_requests
                    exited_ids = [r.request_id for r in sim.completed_requests]
                    self.assertEqual(len(exited_ids), len(set(exited_ids)))
                    self.assertTrue(set(exited_ids).isdisjoint(sim.active_requests.keys()))

                    # 3. Unified K semantics: Q2 occupancy never exceeds K
                    self.assertLessEqual(sim.q2_station.n_in_system, 20)
                    self.assertLessEqual(sim.q2_station.get_counts()["max_in_system"], 20)

                    # 4. Per-request zero-transfer time, causal timestamps, and visit counters
                    for req in sim.completed_requests:
                        self.assertIn(req.outcome, ("COMPLETED", "REJECTED"))
                        self.assertIsNotNone(req.finished_at)
                        self.assertGreaterEqual(req.finished_at, req.born_at)
                        self.assertAlmostEqual(
                            req.total_latency_ms, req.total_latency_s * 1000.0, places=9
                        )

                        prev_time = req.born_at
                        for visit in req.history:
                            self.assertLess(
                                abs(visit.enter_q - prev_time),
                                1e-9,
                                f"zero-transfer violated for req {req.request_id}",
                            )
                            self.assertIsNotNone(visit.start_svc)
                            self.assertIsNotNone(visit.finish_svc)
                            self.assertLessEqual(visit.enter_q, visit.start_svc + 1e-12)
                            self.assertLessEqual(visit.start_svc, visit.finish_svc + 1e-12)
                            prev_time = visit.finish_svc

                        self.assertLess(abs(req.finished_at - prev_time), 1e-9)

                        if req.outcome == "REJECTED":
                            self.assertEqual(req.visit_counters, {"Q1": 1, "Q2": 0, "Q3": 0})
                        else:
                            self.assertEqual(req.visit_counters["Q1"], 1)
                            self.assertEqual(
                                req.visit_counters["Q2"], req.visit_counters["Q3"] + 1
                            )

    def test_blocking_vs_non_blocking_behavior(self):
        _, m_nb = run_experiment(
            mode="non-blocking", duration_sec=100.0, warmup_sec=20.0, seed=42
        )
        _, m_blk = run_experiment(
            mode="blocking", duration_sec=100.0, warmup_sec=20.0, seed=42
        )

        # At lambda=90, non-blocking is stable (~75% Q2 util), blocking saturates (lam_max ~ 60)
        self.assertGreater(m_blk.rejected_503, m_nb.rejected_503)
        self.assertGreater(m_blk.rejection_rate_pct, m_nb.rejection_rate_pct)
        self.assertGreater(m_nb.completed_200, m_blk.completed_200)
        self.assertGreater(m_nb.throughput_req_per_sec, m_blk.throughput_req_per_sec)
        self.assertGreater(m_blk.mean_latency_200_ms, m_nb.mean_latency_200_ms)
        self.assertGreater(m_blk.utilization_q2, m_nb.utilization_q2)

    def test_workload_variability_and_seed_reproducibility(self):
        _, a = run_experiment(
            mode="non-blocking", duration_sec=50.0, warmup_sec=10.0, cv_a=2.0, cv_s=0.5, seed=77
        )
        _, b = run_experiment(
            mode="non-blocking", duration_sec=50.0, warmup_sec=10.0, cv_a=2.0, cv_s=0.5, seed=77
        )
        _, c = run_experiment(
            mode="non-blocking", duration_sec=50.0, warmup_sec=10.0, cv_a=2.0, cv_s=0.5, seed=78
        )
        self.assertAlmostEqual(a.mean_latency_200_ms, b.mean_latency_200_ms, places=12)
        self.assertAlmostEqual(a.throughput_req_per_sec, b.throughput_req_per_sec, places=12)
        self.assertNotEqual(a.mean_latency_200_ms, c.mean_latency_200_ms)

        # Deterministic service (cv_s=0) vs hyperexponential bursty (cv_a=2, cv_s=2)
        _, m_det = run_experiment(
            mode="non-blocking", duration_sec=120.0, warmup_sec=20.0, cv_a=1.0, cv_s=0.0, seed=42
        )
        _, m_bursty = run_experiment(
            mode="non-blocking", duration_sec=120.0, warmup_sec=20.0, cv_a=2.0, cv_s=2.0, seed=42
        )
        self.assertGreater(m_bursty.mean_latency_200_ms, m_det.mean_latency_200_ms)

    def test_run_simulation_contract_and_invariants_across_configs(self):
        configs = [
            SimulationConfig(
                scenario_id="baseline_check",
                rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
                capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
                routing_p=0.4,
                variance=WorkloadVariance(cv_a=1.0, cv_s=1.0),
                mode=SimulationMode.NON_BLOCKING,
                warmup_time=20.0,
                simulation_time=140.0,
            ),
            SimulationConfig(
                scenario_id="infinite_k_jackson",
                rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
                capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=None),
                routing_p=0.4,
                variance=WorkloadVariance(cv_a=1.0, cv_s=1.0),
                mode=SimulationMode.NON_BLOCKING,
                warmup_time=20.0,
                simulation_time=140.0,
            ),
            SimulationConfig(
                scenario_id="blocking_check",
                rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
                capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
                routing_p=0.4,
                variance=WorkloadVariance(cv_a=1.0, cv_s=1.0),
                mode=SimulationMode.BLOCKING,
                warmup_time=20.0,
                simulation_time=140.0,
            ),
            SimulationConfig(
                scenario_id="bursty_g4",
                rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
                capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
                routing_p=0.4,
                variance=WorkloadVariance(cv_a=2.0, cv_s=2.0),
                mode=SimulationMode.NON_BLOCKING,
                warmup_time=20.0,
                simulation_time=140.0,
            ),
        ]

        for cfg in configs:
            with self.subTest(scenario=cfg.scenario_id):
                res = run_simulation(cfg, seed=42)
                self.assertIsInstance(res, SimulationResult)
                self.assertEqual(len(res.stations), 3)
                self.assertAlmostEqual(res.duration_simulated, 120.0, places=9)
                ok, ll_err, fb_err = validate_simulation_result(
                    res, arrival_rate=cfg.rates.lambda_rate, tolerance=0.05
                )
                self.assertTrue(ok, f"{cfg.scenario_id}: ll_err={ll_err:.4f}, fb_err={fb_err:.4f}")

                if cfg.scenario_id == "infinite_k_jackson":
                    theo = web_server_jackson_theory(lam=90.0)
                    self.assertLess(
                        abs(res.response_time_mean - theo.system["W"]) / theo.system["W"], 0.08
                    )
                    self.assertEqual(res.blocking_prob, 0.0)

    def test_batch_runner_integration(self):
        cfg = SimulationConfig(
            scenario_id="batch_smoke",
            rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
            capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
            routing_p=0.4,
            variance=WorkloadVariance(cv_a=1.0, cv_s=1.0),
            mode=SimulationMode.NON_BLOCKING,
            warmup_time=10.0,
            simulation_time=60.0,
            seeds=[1, 2],
        )
        batch_runner = ExperimentBatchRunner()
        self.assertEqual(batch_runner.runner_name, "bkitevsim_des")
        with tempfile.TemporaryDirectory() as tmp:
            summary = batch_runner.execute_scenario(cfg, Path(tmp))
            self.assertEqual(summary["runner"], "bkitevsim_des")
            self.assertTrue((Path(tmp) / "raw_results.csv").exists())
            self.assertTrue((Path(tmp) / "summary.csv").exists())
            self.assertTrue((Path(tmp) / "summary.json").exists())
            self.assertTrue(summary["invariants_passed"])
            self.assertGreater(summary["metrics"]["response_time_ms"]["mean"], 0.0)
            self.assertFalse(math.isnan(summary["metrics"]["throughput_req_s"]["mean"]))


if __name__ == "__main__":
    unittest.main()
