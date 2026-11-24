"""
Live Simulation Runner Adapter for BkSys WebSim (SPE-L01 Phase 2).

Connects Dev 4's experiment pipeline contracts (SimulationConfig, SimulationResult)
directly with Dev 2's core discrete-event web server simulation engine (WebServerSim).
"""
from __future__ import annotations

import time
from typing import Dict, List

import simpy

from experiments.contracts import (
    SimulationCapacities,
    SimulationConfig,
    SimulationMode,
    SimulationResult,
    StationResult,
)
from experiments.invariants import validate_simulation_result
from websim.request import Request
from websim.web_server import WebServerSim
from websim.workloads import WorkloadGenerator


class LiveRunner:
    """Live simulation adapter bridging SimulationConfig to WebServerSim."""

    @staticmethod
    def run(config: SimulationConfig, seed: int) -> SimulationResult:
        """
        Execute a live discrete-event simulation run using WebServerSim.
        
        Args:
            config: Full scenario configuration.
            seed: Pseudo-random integer seed for this replication.
            
        Returns:
            Fully populated SimulationResult instance.
        """
        wall_start = time.perf_counter()

        # Extract timing parameters (internal simulation engine operates in milliseconds)
        sim_time_s = config.simulation_time
        warmup_s = config.warmup_time
        sim_time_ms = sim_time_s * 1000.0
        warmup_ms = warmup_s * 1000.0
        measured_duration_s = max(sim_time_s - warmup_s, 1.0)

        # Handle buffer capacity: None or inf mapped to large integer
        k_cap = config.capacities.K if config.capacities.K is not None else 10**9

        mode_str = config.mode.value if isinstance(config.mode, SimulationMode) else str(config.mode)

        # Initialize SimPy environment, isolated-stream WorkloadGenerator, and WebServerSim
        env = simpy.Environment()
        wg = WorkloadGenerator(master_seed=seed)
        cv_s = config.variance.cv_s
        sim = WebServerSim(
            env=env,
            mode=mode_str,
            lam_per_sec=config.rates.lambda_rate,
            mu_per_sec=(config.rates.mu1, config.rates.mu2, config.rates.mu3),
            capacities=(config.capacities.c1, config.capacities.c2, config.capacities.c3),
            k2_max=k_cap,
            p_db=config.routing_p,
            seed=seed,
            workload_generator=wg,
            cv_a=config.variance.cv_a,
            cv_s=(cv_s, cv_s, cv_s),
        )

        # Schedule arrival process and run simulation until horizon
        env.process(sim.arrival_process())
        env.run(until=sim_time_ms)
        wall_time_s = time.perf_counter() - wall_start

        # Filter completed and rejected requests exiting within the measurement window [warmup, end_time]
        completed_window: List[Request] = [
            r for r in sim.completed_requests
            if r.outcome == "COMPLETED" and r.finished_at is not None and r.finished_at >= warmup_ms
        ]
        rejected_window: List[Request] = [
            r for r in sim.completed_requests
            if r.outcome == "REJECTED" and r.finished_at is not None and r.finished_at >= warmup_ms
        ]

        total_exited = len(completed_window) + len(rejected_window)
        num_completed = len(completed_window)
        num_rejected = len(rejected_window)

        # 1. Throughput (X) and Blocking Probability (P_block)
        throughput = num_completed / measured_duration_s
        blocking_prob = (num_rejected / total_exited) if total_exited > 0 else 0.0

        # 2. End-to-end Response Time (W) and 95th Percentile (R95) in seconds
        latencies_s: List[float] = sorted([
            (r.total_latency_ms / 1000.0) for r in completed_window if r.total_latency_ms is not None
        ])
        if latencies_s:
            w_mean = sum(latencies_s) / len(latencies_s)
            p95_idx = min(int(0.95 * len(latencies_s)), len(latencies_s) - 1)
            r95 = latencies_s[p95_idx]
        else:
            w_mean = 0.0
            r95 = 0.0

        # 3. Mean Waiting Time (Wq) in seconds
        waiting_times_s: List[float] = [
            sum(
                (v.start_svc - v.enter_q) / 1000.0
                for v in r.history
                if v.start_svc is not None and v.enter_q is not None
            )
            for r in completed_window
        ]
        wq_mean = sum(waiting_times_s) / len(waiting_times_s) if waiting_times_s else 0.0

        # 4. System Customers (L) and Queue Customers (Lq) via Little's Law
        l_mean = throughput * w_mean
        lq_mean = throughput * wq_mean

        # 5. Station-Specific Statistics (Q1 Receiver, Q2 Worker Pool, Q3 Database)
        station_configs = [
            (1, "Q1", "Front-end Receiver (M/M/1)", config.capacities.c1),
            (2, "Q2", "Worker Pool (M/M/c2/K)", config.capacities.c2),
            (3, "Q3", "Database Engine (M/M/c3)", config.capacities.c3),
        ]

        stations: List[StationResult] = []
        for station_id, station_key, station_name, server_count in station_configs:
            total_svc_time_s = 0.0
            total_wait_time_s = 0.0
            visit_count = 0

            for req in completed_window:
                for v in req.history:
                    if v.station == station_key and v.start_svc is not None and v.finish_svc is not None:
                        visit_count += 1
                        total_svc_time_s += (v.finish_svc - v.start_svc) / 1000.0
                        total_wait_time_s += (v.start_svc - v.enter_q) / 1000.0

            if visit_count > 0:
                st_w = (total_svc_time_s + total_wait_time_s) / visit_count
                st_wq = total_wait_time_s / visit_count
                st_throughput = visit_count / measured_duration_s
                st_utilization = total_svc_time_s / (server_count * measured_duration_s)
                st_l = st_throughput * st_w
                st_lq = st_throughput * st_wq
            else:
                st_w = 0.0
                st_wq = 0.0
                st_throughput = 0.0
                st_utilization = 0.0
                st_l = 0.0
                st_lq = 0.0

            stations.append(
                StationResult(
                    station_id=station_id,
                    station_name=station_name,
                    throughput=st_throughput,
                    utilization=min(max(st_utilization, 0.0), 1.0),
                    avg_queue_length=st_lq,
                    avg_system_length=st_l,
                    avg_waiting_time=st_wq,
                    avg_response_time=st_w,
                )
            )

        # Assemble result
        result = SimulationResult(
            scenario_id=config.scenario_id,
            seed=seed,
            mode=mode_str,
            response_time_mean=w_mean,
            response_time_p95=r95,
            waiting_time_mean=wq_mean,
            throughput=throughput,
            blocking_prob=blocking_prob,
            queue_length_mean=l_mean,
            waiting_queue_mean=lq_mean,
            stations=stations,
            duration_simulated=sim_time_s,
            wall_clock_time=wall_time_s,
            completed_requests=num_completed,
            blocked_requests=num_rejected,
        )

        # Validate theoretical invariants
        validate_simulation_result(result, arrival_rate=config.rates.lambda_rate)
        return result
