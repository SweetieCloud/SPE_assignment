"""
Unit Tests for Workload Generation & Random Stream Isolation.

Validates statistical moments (E[X], Var(X), CV) for all supported distributions
and verifies 100% deterministic seed reproducibility and stream isolation.
"""
import math
import statistics
import unittest

from websim.workloads import WorkloadStream, WorkloadGenerator


class TestWorkloadDistributions(unittest.TestCase):
    """Test mathematical accuracy of workload sampling distributions."""

    def setUp(self) -> None:
        self.sample_size = 50_000
        self.rate = 50.0  # target mu = 50 req/s, target mean = 0.02s
        self.target_mean = 1.0 / self.rate
        self.stream = WorkloadStream(seed=12345)

    def test_deterministic_distribution(self) -> None:
        """Verify constant/deterministic sampling produces exact value with zero variance."""
        samples = [self.stream.constant(self.rate) for _ in range(1000)]
        for s in samples:
            self.assertAlmostEqual(s, self.target_mean, places=9)
        self.assertAlmostEqual(statistics.variance(samples), 0.0, places=9)

    def test_exponential_distribution(self) -> None:
        """Verify exponential sampling yields E[X] ≈ 1/rate and CV ≈ 1.0."""
        samples = [self.stream.exponential(self.rate) for _ in range(self.sample_size)]
        mean = statistics.mean(samples)
        std_dev = statistics.stdev(samples)
        cv = std_dev / mean

        # Check mean within 2.5% of theoretical target
        rel_mean_err = abs(mean - self.target_mean) / self.target_mean
        self.assertLess(rel_mean_err, 0.025, f"Exponential mean {mean} deviates {rel_mean_err:.2%}")

        # Check CV within 2.5% of 1.0
        self.assertLess(abs(cv - 1.0), 0.025, f"Exponential CV {cv} deviates from 1.0")

    def test_erlang4_distribution(self) -> None:
        """Verify Erlang-4 sampling yields E[X] ≈ 1/rate and CV ≈ 0.5."""
        samples = [self.stream.erlang(self.rate, k=4) for _ in range(self.sample_size)]
        mean = statistics.mean(samples)
        std_dev = statistics.stdev(samples)
        cv = std_dev / mean

        rel_mean_err = abs(mean - self.target_mean) / self.target_mean
        self.assertLess(rel_mean_err, 0.025, f"Erlang-4 mean {mean} deviates {rel_mean_err:.2%}")
        self.assertLess(abs(cv - 0.5), 0.025, f"Erlang-4 CV {cv} deviates from 0.5")

    def test_hyperexponential2_distribution(self) -> None:
        """Verify Hyperexponential-2 sampling yields E[X] ≈ 1/rate and CV ≈ 2.0."""
        samples = [self.stream.hyperexponential(self.rate, cv=2.0) for _ in range(self.sample_size)]
        mean = statistics.mean(samples)
        std_dev = statistics.stdev(samples)
        cv = std_dev / mean

        rel_mean_err = abs(mean - self.target_mean) / self.target_mean
        self.assertLess(rel_mean_err, 0.035, f"Hyperexponential mean {mean} deviates {rel_mean_err:.2%}")
        self.assertLess(abs(cv - 2.0), 0.07, f"Hyperexponential CV {cv} deviates from 2.0")

    def test_bursty_arrival_distribution(self) -> None:
        """Verify bursty inter-arrival generator with CV_A = 2.0."""
        lam = 90.0
        target_interarrival = 1.0 / lam
        samples = [self.stream.sample_interarrival_time(lam, cv_a=2.0) for _ in range(self.sample_size)]
        mean = statistics.mean(samples)
        std_dev = statistics.stdev(samples)
        cv = std_dev / mean

        rel_mean_err = abs(mean - target_interarrival) / target_interarrival
        self.assertLess(rel_mean_err, 0.035, f"Bursty arrival mean {mean} deviates {rel_mean_err:.2%}")
        self.assertLess(abs(cv - 2.0), 0.07, f"Bursty arrival CV {cv} deviates from 2.0")

    def test_bernoulli_distribution(self) -> None:
        """Verify Bernoulli routing branching decisions match probability p."""
        p = 0.4
        n = 50_000
        successes = sum(self.stream.bernoulli(p) for _ in range(n))
        p_emp = successes / n
        self.assertAlmostEqual(p_emp, p, delta=0.01)


class TestReproducibilityAndStreamIsolation(unittest.TestCase):
    """Test deterministic reproducibility and independent stream isolation."""

    def test_seed_reproducibility(self) -> None:
        """Verify identical seed generates bitwise identical sample sequences."""
        stream1 = WorkloadStream(seed=42)
        stream2 = WorkloadStream(seed=42)

        samples1 = [stream1.exponential(50.0) for _ in range(100)]
        samples2 = [stream2.exponential(50.0) for _ in range(100)]
        self.assertEqual(samples1, samples2)

    def test_stream_independence(self) -> None:
        """
        Verify routing stream sampling does not perturb arrival or service streams.
        
        Two WorkloadGenerators initialized with identical master seeds:
        - Generator A: Samples arrivals, services, and routing.
        - Generator B: Samples arrivals and services only (omitting routing).
        Arrival and service sequences must be 100% identical between A and B.
        """
        gen_a = WorkloadGenerator(master_seed=999)
        gen_b = WorkloadGenerator(master_seed=999)

        arrivals_a = []
        services_a = []
        for _ in range(100):
            arrivals_a.append(gen_a.next_interarrival(90.0, cv_a=1.0))
            services_a.append(gen_a.next_service_time(50.0, cv_s=1.0))
            # Perform arbitrary routing decisions on A
            _ = gen_a.should_query_database(0.4)

        arrivals_b = []
        services_b = []
        for _ in range(100):
            arrivals_b.append(gen_b.next_interarrival(90.0, cv_a=1.0))
            services_b.append(gen_b.next_service_time(50.0, cv_s=1.0))
            # No routing decisions made on B

        self.assertEqual(arrivals_a, arrivals_b)
        self.assertEqual(services_a, services_b)


if __name__ == "__main__":
    unittest.main()
