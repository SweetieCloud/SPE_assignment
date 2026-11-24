"""
Mock Simulation Runner for BkSys WebSim (SPE-L01 Phase 2).

Provides an offline synthetic simulator based on queuing theory and discrete-event
approximations. Enables building, testing, and verifying the experimentation pipeline
(Dev 4) independently before live integration with the network runner (Dev 2).
"""
from __future__ import annotations

import math
import random
import time
from typing import List, Tuple

from experiments.contracts import (
    SimulationConfig,
    SimulationMode,
    SimulationResult,
    StationResult,
)
from experiments.invariants import validate_simulation_result


def _calc_mmc_state_probs(lam: float, mu: float, c: int, k_limit: int | None) -> Tuple[float, List[float], float]:
    """
    Compute state probabilities for M/M/c or M/M/c/K queue.
    
    Returns:
        Tuple of (p0, probs_list, p_block).
    """
    a = lam / mu
    rho = a / c
    max_k = k_limit if k_limit is not None else max(100, int(c + 10 * math.sqrt(c) + 30))
    
    # Compute unnormalized probabilities
    unnorm = [1.0]
    for n in range(1, max_k + 1):
        if n <= c:
            prev = unnorm[-1]
            unnorm.append(prev * a / n)
        else:
            prev = unnorm[-1]
            unnorm.append(prev * a / c)
            
    total = sum(unnorm)
    probs = [u / total for u in unnorm]
    p0 = probs[0]
    p_block = probs[k_limit] if k_limit is not None and k_limit < len(probs) else 0.0
    return p0, probs, p_block


class MockRunner:
    """Mock simulation runner producing deterministic, theoretically-grounded results."""

    @staticmethod
    def run(config: SimulationConfig, seed: int) -> SimulationResult:
        """Execute a mock simulation run for a given configuration and seed."""
        start_time = time.time()
        rng = random.Random(seed)

        lam = config.rates.lambda_rate
        mu1 = config.rates.mu1
        mu2 = config.rates.mu2
        mu3 = config.rates.mu3

        c1 = config.capacities.c1
        c2 = config.capacities.c2
        c3 = config.capacities.c3
        k_cap = config.capacities.K

        p = config.routing_p
        cv_a = config.variance.cv_a
        cv_s = config.variance.cv_s
        mode = config.mode

        # Factor for Allen-Cunneen / Kingman variance correction: (CV_A^2 + CV_S^2) / 2
        var_factor = (cv_a ** 2 + cv_s ** 2) / 2.0

        # Small stochastic jitter (±1.5%) deterministic to seed
        jitter = 1.0 + rng.uniform(-0.015, 0.015)

        # 1. Receiver / Socket Station (M/M/1)
        lam1 = lam
        rho1 = lam1 / (c1 * mu1)
        if rho1 >= 1.0:
            rho1 = 0.99
        w_service1 = 1.0 / mu1
        wq1 = (rho1 / (mu1 * (1.0 - rho1))) * var_factor * jitter
        w1 = wq1 + w_service1
        lq1 = lam1 * wq1
        l1 = lam1 * w1

        # 2. Database Station (M/M/c3)
        # In baseline, each visit to DB has rate lambda_db
        # Visit counts: V1 = 1, V2 = 1 / (1 - p), V3 = p / (1 - p)
        v2 = 1.0 / max(1.0 - p, 0.01)
        v3 = p / max(1.0 - p, 0.01)

        lam3 = lam * v3
        rho3 = lam3 / (c3 * mu3)
        if rho3 >= 1.0:
            rho3 = 0.99
        w_service3 = 1.0 / mu3
        
        # M/M/c approximation for DB queue
        a3 = lam3 / mu3
        p0_3, _, _ = _calc_mmc_state_probs(lam3, mu3, c3, None)
        c_erlang3 = (a3 ** c3 / math.factorial(c3)) * (1.0 / (1.0 - rho3)) * p0_3 if rho3 < 1.0 else 1.0
        c_erlang3 = min(max(c_erlang3, 0.0), 1.0)
        wq3 = (c_erlang3 / (c3 * mu3 - lam3)) * var_factor * jitter if (c3 * mu3 > lam3) else 0.05
        w3 = wq3 + w_service3
        lq3 = lam3 * wq3
        l3 = lam3 * w3

        # 3. Worker Pool Station
        if mode == SimulationMode.NON_BLOCKING:
            # Workers are released during DB query await
            lam2 = lam * v2
            mu2_effective = mu2
        else:
            # BLOCKING mode: Worker holds execution during DB round-trip
            # Effective service time = 1/mu2 + p * w3
            service_blocking = (1.0 / mu2) + p * w3
            mu2_effective = 1.0 / max(service_blocking, 1e-4)
            lam2 = lam  # Single consolidated pass

        rho2_raw = lam2 / (c2 * mu2_effective)

        # Handle finite capacity K and blocking
        if k_cap is not None:
            _, probs2, p_block_raw = _calc_mmc_state_probs(lam2, mu2_effective, c2, k_cap)
            p_block = p_block_raw * jitter
            p_block = min(max(p_block, 0.0), 1.0)
            
            # If blocking mode and heavily loaded, queue fills rapidly
            if mode == SimulationMode.BLOCKING and rho2_raw > 0.85:
                # Overload condition in blocking mode
                excess_ratio = max(0.0, (rho2_raw - 0.85) / 0.5)
                p_block = min(0.65, max(p_block, excess_ratio * 0.45 * jitter))
        else:
            p_block = 0.0
            probs2 = []

        lam_eff = lam * (1.0 - p_block)
        throughput = lam_eff

        # Worker waiting time and response time
        a2 = lam2 / mu2_effective
        rho2 = min(a2 / c2, 0.999)
        if rho2 < 1.0 and len(probs2) > 0:
            l2 = sum(i * p for i, p in enumerate(probs2))
            lq2 = max(0.0, sum((i - c2) * p for i, p in enumerate(probs2) if i > c2))
            wq2 = (lq2 / max(lam2 * (1.0 - p_block), 1e-6)) * var_factor * jitter
            w2 = wq2 + (1.0 / mu2_effective)
        else:
            # Saturated fallback
            wq2 = (1.0 / max(c2 * mu2_effective - lam2, 0.1)) * var_factor * jitter
            w2 = wq2 + (1.0 / mu2_effective)
            lq2 = lam2 * wq2
            l2 = lq2 + (lam2 / mu2_effective)

        # End-to-end Response Time (W)
        if mode == SimulationMode.NON_BLOCKING:
            w_total = w1 + v2 * w2 + v3 * w3
            wq_total = wq1 + v2 * wq2 + v3 * wq3
        else:
            w_total = w1 + w2
            wq_total = wq1 + wq2

        # 95th Percentile Response Time R95 (approx 1.8 to 2.5x mean depending on variance)
        r95 = w_total * (1.8 + 0.35 * (cv_a + cv_s)) * jitter

        # Overall system entities L and Lq via Little's Law
        l_total = throughput * w_total
        lq_total = throughput * wq_total

        # Station Results
        stations = [
            StationResult(
                station_id=1,
                station_name="Front-end Receiver (M/M/1)",
                throughput=lam1 * (1.0 - p_block),
                utilization=min(rho1, 1.0),
                avg_queue_length=lq1,
                avg_system_length=l1,
                avg_waiting_time=wq1,
                avg_response_time=w1,
            ),
            StationResult(
                station_id=2,
                station_name="Worker Pool (M/M/c2/K)",
                throughput=lam2 * (1.0 - p_block),
                utilization=min(rho2, 1.0),
                avg_queue_length=lq2,
                avg_system_length=l2,
                avg_waiting_time=wq2,
                avg_response_time=w2,
            ),
            StationResult(
                station_id=3,
                station_name="Database Engine (M/M/c3)",
                throughput=lam3 * (1.0 - p_block),
                utilization=min(rho3, 1.0),
                avg_queue_length=lq3,
                avg_system_length=l3,
                avg_waiting_time=wq3,
                avg_response_time=w3,
            ),
        ]

        total_reqs = int(config.simulation_time * lam)
        blocked_reqs = int(total_reqs * p_block)
        completed_reqs = total_reqs - blocked_reqs

        result = SimulationResult(
            scenario_id=config.scenario_id,
            seed=seed,
            mode=config.mode.value if isinstance(config.mode, SimulationMode) else str(config.mode),
            response_time_mean=w_total,
            response_time_p95=r95,
            waiting_time_mean=wq_total,
            throughput=throughput,
            blocking_prob=p_block,
            queue_length_mean=l_total,
            waiting_queue_mean=lq_total,
            stations=stations,
            duration_simulated=config.simulation_time,
            wall_clock_time=time.time() - start_time,
            completed_requests=completed_reqs,
            blocked_requests=blocked_reqs,
        )

        validate_simulation_result(result, arrival_rate=lam)
        return result
