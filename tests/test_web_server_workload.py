"""
Tests for WorkloadGenerator integration with WebServerSim (Step 3).

Verifies that the stochastic workload generator:
  - Supplies isolated arrival, service, and routing streams.
  - Supports bursty arrivals (CV_a = 2) and variable service (CV_s ∈ {0, 0.5, 1, 2}).
  - Maintains backward compatibility when no generator is passed.
  - Produces reproducible results given the same seed.
"""
from __future__ import annotations

import math
import statistics

import pytest
import simpy

from experiments.contracts import (
    SimulationCapacities,
    SimulationConfig,
    SimulationMode,
    SimulationRates,
    WorkloadVariance,
)
from experiments.invariants import validate_simulation_result
from experiments.live_runner import LiveRunner
from websim.web_server import WebServerSim
from websim.workloads import WorkloadGenerator, WorkloadStream


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _make_config(
    cv_a: float = 1.0,
    cv_s: float = 1.0,
    sim_time: float = 10.0,
    warmup_time: float = 0.0,
) -> SimulationConfig:
    return SimulationConfig(
        scenario_id=f"test_wg_cva{cv_a}_cvs{cv_s}",
        simulation_time=sim_time,
        warmup_time=warmup_time,
        rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
        capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
        routing_p=0.4,
        mode=SimulationMode.NON_BLOCKING,
        variance=WorkloadVariance(cv_a=cv_a, cv_s=cv_s),
    )


def _run_web_server_sim(seed: int = 42, cv_a: float = 1.0, cv_s: float = 1.0,
                        duration_ms: float = 10_000.0) -> WebServerSim:
    """Spin up a short WebServerSim with a WorkloadGenerator and return it after run."""
    env = simpy.Environment()
    wg = WorkloadGenerator(master_seed=seed)
    sim = WebServerSim(
        env=env,
        mode="non-blocking",
        lam_per_sec=90.0,
        mu_per_sec=(500.0, 50.0, 20.0),
        capacities=(1, 4, 8),
        k2_max=50,
        p_db=0.4,
        seed=seed,
        workload_generator=wg,
        cv_a=cv_a,
        cv_s=(cv_s, cv_s, cv_s),
    )
    env.process(sim.arrival_process())
    env.run(until=duration_ms)
    return sim


# ---------------------------------------------------------------------------
# 1. Stream isolation
# ---------------------------------------------------------------------------
class TestStreamIsolation:
    """WorkloadGenerator must expose three distinct, non-overlapping RNG streams."""

    def test_three_streams_have_different_seeds(self):
        wg = WorkloadGenerator(master_seed=0)
        assert wg.arrival_stream.seed != wg.service_stream.seed
        assert wg.service_stream.seed != wg.routing_stream.seed
        assert wg.arrival_stream.seed != wg.routing_stream.seed

    def test_arrival_stream_independent_of_service_stream(self):
        """Drawing from arrival stream must not change service stream output."""
        wg1 = WorkloadGenerator(master_seed=42)
        wg2 = WorkloadGenerator(master_seed=42)

        # Exhaust arrival stream on wg1 only
        for _ in range(100):
            wg1.arrival_stream.exponential(1.0)

        # Service stream must still produce identical samples
        s1 = wg1.service_stream.exponential(50.0)
        s2 = wg2.service_stream.exponential(50.0)
        assert math.isclose(s1, s2), "Service stream was contaminated by arrival stream draws"

    def test_routing_stream_independent_of_others(self):
        """Routing decisions must not change after drawing from arrival/service streams."""
        wg1 = WorkloadGenerator(master_seed=7)
        wg2 = WorkloadGenerator(master_seed=7)

        for _ in range(200):
            wg1.arrival_stream.exponential(90.0)
            wg1.service_stream.exponential(50.0)

        # Routing stream must remain unaffected
        decisions_1 = [wg1.routing_stream.bernoulli(0.4) for _ in range(50)]
        decisions_2 = [wg2.routing_stream.bernoulli(0.4) for _ in range(50)]
        assert decisions_1 == decisions_2


# ---------------------------------------------------------------------------
# 2. CV levels for arrival process
# ---------------------------------------------------------------------------
class TestArrivalVariance:
    """Sample CV of inter-arrival times must match the requested distribution."""

    def _sample_cv(self, cv_a: float, n: int = 5000) -> float:
        stream = WorkloadStream(seed=42)
        samples = [stream.sample_interarrival_time(90.0, cv_a=cv_a) for _ in range(n)]
        mean = statistics.mean(samples)
        std  = statistics.stdev(samples)
        return std / mean

    def test_cv_a_1_gives_exponential(self):
        """CV_a=1 (Poisson) must produce sample CV ≈ 1.0."""
        cv = self._sample_cv(cv_a=1.0)
        assert 0.85 <= cv <= 1.15, f"Expected CV≈1 for Poisson, got {cv:.3f}"

    def test_cv_a_2_gives_bursty(self):
        """CV_a=2 (Hyperexponential) must produce sample CV ≈ 2.0 (bursty)."""
        cv = self._sample_cv(cv_a=2.0)
        assert cv > 1.5, f"Expected CV>1.5 for bursty arrivals, got {cv:.3f}"

    def test_cv_a_0_gives_deterministic(self):
        """CV_a=0 (constant) must produce zero variance."""
        stream = WorkloadStream(seed=1)
        samples = [stream.sample_interarrival_time(90.0, cv_a=0.0) for _ in range(100)]
        assert len(set(samples)) == 1, "Deterministic arrivals must all be equal"


# ---------------------------------------------------------------------------
# 3. CV levels for service process
# ---------------------------------------------------------------------------
class TestServiceVariance:
    """sample_service_time must respect the requested CV_s distribution."""

    def _sample_cv(self, cv_s: float, n: int = 5000) -> float:
        stream = WorkloadStream(seed=99)
        samples = [stream.sample_service_time(50.0, cv_s=cv_s) for _ in range(n)]
        mean = statistics.mean(samples)
        std  = statistics.stdev(samples)
        return std / mean

    def test_cv_s_0_deterministic(self):
        stream = WorkloadStream(seed=1)
        samples = [stream.sample_service_time(50.0, cv_s=0.0) for _ in range(50)]
        assert len(set(samples)) == 1, "CV_s=0 must produce constant service times"

    def test_cv_s_05_erlang4(self):
        """CV_s=0.5 (Erlang-4) must produce sample CV ≈ 0.5."""
        cv = self._sample_cv(cv_s=0.5)
        assert 0.40 <= cv <= 0.65, f"Expected CV≈0.5 for Erlang-4, got {cv:.3f}"

    def test_cv_s_1_exponential(self):
        """CV_s=1.0 (Exponential) must produce sample CV ≈ 1.0."""
        cv = self._sample_cv(cv_s=1.0)
        assert 0.85 <= cv <= 1.15, f"Expected CV≈1 for exponential service, got {cv:.3f}"

    def test_cv_s_2_hyperexponential(self):
        """CV_s=2.0 (Hyperexponential) must produce sample CV ≈ 2.0."""
        cv = self._sample_cv(cv_s=2.0)
        assert cv > 1.5, f"Expected CV>1.5 for hyperexponential service, got {cv:.3f}"


# ---------------------------------------------------------------------------
# 4. End-to-end simulation integration
# ---------------------------------------------------------------------------
class TestSimulationIntegration:
    """WorkloadGenerator must integrate cleanly with WebServerSim via LiveRunner."""

    def test_bursty_arrivals_complete_requests(self):
        """Simulation with CV_a=2 must generate and complete requests."""
        sim = _run_web_server_sim(seed=123, cv_a=2.0, cv_s=1.0)
        assert sim.total_generated > 0, "No requests were generated"
        assert len(sim.completed_requests) > 0, "No requests were completed"

    def test_p95_geq_mean_under_bursty_arrivals(self):
        """With bursty arrivals, P95 response time must be >= mean."""
        result = LiveRunner.run(_make_config(cv_a=2.0, cv_s=2.0), seed=123)
        assert result.response_time_p95 >= result.response_time_mean

    def test_throughput_positive(self):
        """Throughput must be strictly positive for all CV combinations."""
        for cv_a, cv_s in [(1.0, 0.0), (1.0, 0.5), (1.0, 1.0), (2.0, 2.0)]:
            result = LiveRunner.run(_make_config(cv_a=cv_a, cv_s=cv_s), seed=42)
            assert result.throughput > 0, f"Zero throughput for CV_a={cv_a}, CV_s={cv_s}"

    def test_invariants_pass_for_bursty_scenario(self):
        """Little's Law and Flow Conservation must hold for CV_a=2, CV_s=2 over steady-state window."""
        result = LiveRunner.run(
            _make_config(cv_a=2.0, cv_s=2.0, sim_time=120.0, warmup_time=20.0),
            seed=42,
        )
        passed, ll_err, fb_err = validate_simulation_result(result, arrival_rate=90.0)
        assert passed, f"Invariants failed: Little's err={ll_err:.2%}, Flow err={fb_err:.2%}"

    def test_reproducibility_same_seed(self):
        """Two runs with the same seed must produce identical results."""
        cfg = _make_config(cv_a=2.0, cv_s=1.0)
        r1 = LiveRunner.run(cfg, seed=777)
        r2 = LiveRunner.run(cfg, seed=777)
        assert math.isclose(r1.response_time_mean, r2.response_time_mean), \
            "Same seed must yield identical response time"
        assert math.isclose(r1.throughput, r2.throughput), \
            "Same seed must yield identical throughput"

    def test_different_seeds_produce_different_results(self):
        """Two runs with different seeds must produce distinct outcomes."""
        cfg = _make_config(cv_a=1.0, cv_s=1.0)
        r1 = LiveRunner.run(cfg, seed=1)
        r2 = LiveRunner.run(cfg, seed=2)
        # Extremely unlikely to be exactly equal across different seeds
        assert not math.isclose(r1.response_time_mean, r2.response_time_mean, rel_tol=1e-9), \
            "Different seeds produced identical results"

    def test_variance_parameters_affect_live_runner_latency(self):
        """Bursty arrivals & high service variance must strictly increase mean latency W."""
        r_det = LiveRunner.run(_make_config(cv_a=1.0, cv_s=0.0, sim_time=100.0), seed=42)
        r_exp = LiveRunner.run(_make_config(cv_a=1.0, cv_s=1.0, sim_time=100.0), seed=42)
        r_burst = LiveRunner.run(_make_config(cv_a=2.0, cv_s=2.0, sim_time=100.0), seed=42)
        assert r_det.response_time_mean < r_exp.response_time_mean < r_burst.response_time_mean, (
            f"Expected W(det) < W(exp) < W(bursty), got "
            f"{r_det.response_time_mean*1000:.2f}ms, "
            f"{r_exp.response_time_mean*1000:.2f}ms, "
            f"{r_burst.response_time_mean*1000:.2f}ms"
        )


# ---------------------------------------------------------------------------
# 5. Backward compatibility (no generator)
# ---------------------------------------------------------------------------
class TestBackwardCompatibility:
    """WebServerSim must still work without a WorkloadGenerator (legacy path)."""

    def test_no_generator_produces_results(self):
        """WebServerSim without workload_generator must still run and complete requests."""
        env = simpy.Environment()
        sim = WebServerSim(
            env=env,
            mode="non-blocking",
            lam_per_sec=90.0,
            seed=42,
            workload_generator=None,   # legacy path
        )
        env.process(sim.arrival_process())
        env.run(until=5_000.0)
        assert sim.total_generated > 0
        assert len(sim.completed_requests) > 0
