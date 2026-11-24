"""
Synthetic Workload Generation Module for BkSys WebSim (SPE-L01 Phase 2).

Provides stochastic inter-arrival, service time, and routing distributions with
dedicated, independent pseudo-random streams to guarantee 100% reproducibility.
"""
from __future__ import annotations

import math
import random
from typing import Optional


class WorkloadStream:
    """
    Dedicated pseudo-random stream providing sampling for stochastic distributions.
    
    Encapsulates a standard library `random.Random` instance, isolating generator state
    from global random state and other simulation processes.
    """

    def __init__(self, seed: int) -> None:
        """Initialize the stream with a dedicated integer seed."""
        self._seed = seed
        self._rng = random.Random(seed)

    @property
    def seed(self) -> int:
        """Return the initial seed of this stream."""
        return self._seed

    def reset(self, new_seed: Optional[int] = None) -> None:
        """Reset the internal generator to its initial seed or a new seed."""
        if new_seed is not None:
            self._seed = new_seed
        self._rng.seed(self._seed)

    def uniform(self, a: float = 0.0, b: float = 1.0) -> float:
        """Sample from Uniform(a, b). Avoids exact 0.0 to prevent log(0) domain errors."""
        u = self._rng.random()
        while u <= 0.0:
            u = self._rng.random()
        return a + (b - a) * u

    def exponential(self, rate: float) -> float:
        """
        Sample inter-event time from an Exponential distribution: Exp(rate).
        
        PDF: f(x) = rate * exp(-rate * x)
        E[X] = 1 / rate, Var(X) = 1 / rate^2, CV = 1.0
        """
        if rate <= 0.0:
            raise ValueError(f"Exponential rate must be strictly positive, got {rate}")
        u = self.uniform(0.0, 1.0)
        return -math.log(u) / rate

    def constant(self, rate: float) -> float:
        """
        Sample deterministic time: Const(1 / rate).
        
        E[X] = 1 / rate, Var(X) = 0.0, CV = 0.0
        """
        if rate <= 0.0:
            raise ValueError(f"Rate must be strictly positive, got {rate}")
        return 1.0 / rate

    def deterministic(self, rate: float) -> float:
        """Alias for constant()."""
        return self.constant(rate)

    def erlang(self, rate: float, k: int = 4) -> float:
        """
        Sample from an Erlang-k distribution: Erlang(k, k * rate).
        
        Sum of k independent Exp(k * rate) random variables.
        E[X] = 1 / rate, Var(X) = 1 / (k * rate^2), CV = 1 / sqrt(k).
        For k = 4: CV = 0.5.
        """
        if rate <= 0.0:
            raise ValueError(f"Erlang rate must be strictly positive, got {rate}")
        if k < 1:
            raise ValueError(f"Erlang shape parameter k must be >= 1, got {k}")
        
        # Product formula: sum(-1/(k*rate) * ln(U_i)) = -1/(k*rate) * ln(prod(U_i))
        prod_u = 1.0
        for _ in range(k):
            prod_u *= self.uniform(0.0, 1.0)
        return -math.log(prod_u) / (k * rate)

    def hyperexponential(self, rate: float, cv: float = 2.0) -> float:
        """
        Sample from a 2-phase Hyperexponential distribution: H2(p1, mu1, mu2).
        
        Uses balanced means formulation:
            p1 = 0.5 * (1 + sqrt((cv^2 - 1) / (cv^2 + 1)))
            p2 = 1 - p1
            mu1 = 2 * p1 * rate
            mu2 = 2 * p2 * rate
            
        Yields:
            E[X] = p1/mu1 + p2/mu2 = 1 / rate
            CV(X) = cv
        """
        if rate <= 0.0:
            raise ValueError(f"Hyperexponential rate must be strictly positive, got {rate}")
        if cv <= 1.0:
            raise ValueError(f"Hyperexponential CV must be > 1.0, got {cv}. Use exponential for CV=1.0.")

        cv_sq = cv * cv
        term = math.sqrt((cv_sq - 1.0) / (cv_sq + 1.0))
        p1 = 0.5 * (1.0 + term)
        p2 = 1.0 - p1

        mu1 = 2.0 * p1 * rate
        mu2 = 2.0 * p2 * rate

        branch_choice = self.uniform(0.0, 1.0)
        if branch_choice < p1:
            return self.exponential(mu1)
        else:
            return self.exponential(mu2)

    def bernoulli(self, p: float) -> bool:
        """Sample a Bernoulli decision: True with probability p."""
        if not (0.0 <= p <= 1.0):
            raise ValueError(f"Probability p must be in [0.0, 1.0], got {p}")
        return self._rng.random() < p

    def sample_service_time(self, mu: float, cv_s: float = 1.0) -> float:
        """
        Sample service duration according to target service rate mu and coefficient of variation cv_s.
        
        Supports CV_S levels:
        - 0.0: Deterministic / Constant
        - 0.5: Erlang-4
        - 1.0: Exponential
        - > 1.0 (e.g. 2.0): Hyperexponential-2
        """
        if cv_s == 0.0:
            return self.constant(mu)
        elif abs(cv_s - 0.5) < 1e-4:
            return self.erlang(mu, k=4)
        elif abs(cv_s - 1.0) < 1e-4:
            return self.exponential(mu)
        elif cv_s > 1.0:
            return self.hyperexponential(mu, cv=cv_s)
        else:
            # Fallback for arbitrary CV between 0 and 1: approximate using Erlang-k
            k = max(1, round(1.0 / (cv_s * cv_s)))
            return self.erlang(mu, k=k)

    def sample_interarrival_time(self, lambda_rate: float, cv_a: float = 1.0) -> float:
        """
        Sample inter-arrival time according to arrival rate lambda and coefficient of variation cv_a.
        
        Supports:
        - 1.0: Standard Poisson arrival process (Exponential inter-arrivals)
        - 2.0: Bursty arrival process (Hyperexponential inter-arrivals with CV=2)
        - 0.0: Periodic arrivals (Deterministic)
        """
        if abs(cv_a - 1.0) < 1e-4:
            return self.exponential(lambda_rate)
        elif cv_a > 1.0:
            return self.hyperexponential(lambda_rate, cv=cv_a)
        elif cv_a == 0.0:
            return self.constant(lambda_rate)
        else:
            k = max(1, round(1.0 / (cv_a * cv_a)))
            return self.erlang(lambda_rate, k=k)


class WorkloadGenerator:
    """
    Coordinator managing three independent random streams for a simulation run:
    1. Arrival Stream: Inter-arrival intervals
    2. Service Stream: Service durations at receiver, worker pool, and database
    3. Routing Stream: Branching decisions (DB query probability p)
    """

    def __init__(self, master_seed: int) -> None:
        """
        Initialize the generator with a master seed.
        
        Derives three disjoint random stream seeds using fixed salt offsets.
        """
        self._master_seed = master_seed
        self.arrival_stream = WorkloadStream(master_seed + 1000)
        self.service_stream = WorkloadStream(master_seed + 2000)
        self.routing_stream = WorkloadStream(master_seed + 3000)

    @property
    def master_seed(self) -> int:
        """Return the master seed."""
        return self._master_seed

    def reset(self, new_master_seed: Optional[int] = None) -> None:
        """Reset all three streams to the master seed or a new master seed."""
        if new_master_seed is not None:
            self._master_seed = new_master_seed
        self.arrival_stream.reset(self._master_seed + 1000)
        self.service_stream.reset(self._master_seed + 2000)
        self.routing_stream.reset(self._master_seed + 3000)

    def next_interarrival(self, lambda_rate: float, cv_a: float = 1.0) -> float:
        """Generate next inter-arrival interval from the arrival stream."""
        return self.arrival_stream.sample_interarrival_time(lambda_rate, cv_a=cv_a)

    def next_service_time(self, mu: float, cv_s: float = 1.0) -> float:
        """Generate next service duration from the service stream."""
        return self.service_stream.sample_service_time(mu, cv_s=cv_s)

    def should_query_database(self, p: float) -> bool:
        """Generate next DB routing decision from the routing stream."""
        return self.routing_stream.bernoulli(p)
