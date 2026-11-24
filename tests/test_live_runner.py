"""
Unit and Integration Tests for LiveRunner Adapter (Step 2 Integration).

Validates that Dev 4's SimulationConfig and SimulationResult contracts seamlessly
execute against Dev 2's WebServerSim discrete-event simulation engine.
"""
import copy
import unittest

from experiments.contracts import (
    SimulationCapacities,
    SimulationConfig,
    SimulationMode,
    SimulationRates,
)
from experiments.live_runner import LiveRunner


class TestLiveRunnerIntegration(unittest.TestCase):
    """Test suite verifying LiveRunner interaction with WebServerSim."""

    def setUp(self) -> None:
        """Create a lightweight baseline configuration for fast, deterministic testing."""
        self.config = SimulationConfig(
            scenario_id="test_live_baseline",
            rates=SimulationRates(
                lambda_rate=90.0,
                mu1=500.0,
                mu2=50.0,
                mu3=20.0,
            ),
            capacities=SimulationCapacities(
                c1=1,
                c2=4,
                c3=8,
                K=50,
            ),
            routing_p=0.4,
            mode=SimulationMode.NON_BLOCKING,
            warmup_time=2.0,
            simulation_time=10.0,
            seeds=[42, 101],
        )

    def test_live_runner_baseline_execution(self) -> None:
        """Verify baseline non-blocking simulation execution and result schema integrity."""
        result = LiveRunner.run(self.config, seed=42)

        # Verify identification and mode
        self.assertEqual(result.scenario_id, "test_live_baseline")
        self.assertEqual(result.seed, 42)
        self.assertEqual(result.mode, "non-blocking")

        # Verify performance metrics are non-zero and physically plausible
        self.assertGreater(result.completed_requests, 500)
        self.assertGreater(result.throughput, 70.0)
        self.assertGreater(result.response_time_mean, 0.05)  # > 50 ms
        self.assertLess(result.response_time_mean, 0.20)     # < 200 ms
        self.assertGreater(result.response_time_p95, result.response_time_mean)

        # Invariant validation checks
        self.assertLessEqual(result.littles_law_error, 0.05, f"Little's Law error {result.littles_law_error:.2%}")
        self.assertLessEqual(result.flow_balance_error, 0.05, f"Flow Balance error {result.flow_balance_error:.2%}")

        # Verify station-level breakdown
        self.assertEqual(len(result.stations), 3)
        station_names = [st.station_name for st in result.stations]
        self.assertIn("Front-end Receiver (M/M/1)", station_names[0])
        self.assertIn("Worker Pool (M/M/c2/K)", station_names[1])
        self.assertIn("Database Engine (M/M/c3)", station_names[2])

        for st in result.stations:
            self.assertGreater(st.throughput, 0.0)
            self.assertGreaterEqual(st.utilization, 0.0)
            self.assertLessEqual(st.utilization, 1.0)

    def test_live_runner_blocking_mode(self) -> None:
        """Verify blocking mode execution and rejection tracking."""
        blocking_cfg = copy.deepcopy(self.config)
        blocking_cfg.mode = SimulationMode.BLOCKING

        result = LiveRunner.run(blocking_cfg, seed=42)
        self.assertEqual(result.mode, "blocking")
        self.assertGreater(result.completed_requests, 200)
        # Blocking mode has higher latency due to workers held during DB round-trips
        self.assertGreater(result.response_time_mean, 0.08)

    def test_live_runner_infinite_k(self) -> None:
        """Verify handling of infinite buffer capacity (K = None)."""
        inf_k_cfg = copy.deepcopy(self.config)
        inf_k_cfg.capacities = SimulationCapacities(c1=1, c2=4, c3=8, K=None)

        result = LiveRunner.run(inf_k_cfg, seed=42)
        self.assertEqual(result.blocked_requests, 0)
        self.assertEqual(result.blocking_prob, 0.0)

    def test_live_runner_seed_reproducibility(self) -> None:
        """Verify identical seed yields identical completed counts and latencies."""
        res1 = LiveRunner.run(self.config, seed=777)
        res2 = LiveRunner.run(self.config, seed=777)

        self.assertEqual(res1.completed_requests, res2.completed_requests)
        self.assertAlmostEqual(res1.response_time_mean, res2.response_time_mean, places=6)
        self.assertAlmostEqual(res1.throughput, res2.throughput, places=6)


if __name__ == "__main__":
    unittest.main()
