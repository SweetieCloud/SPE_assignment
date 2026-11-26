"""Network Simulation Runner bridging WebServerSim, MetricsCollector, and SimulationResult.

Provides two entry points:
1. ``run_simulation(config: SimulationConfig, seed: int) -> SimulationResult``
   Exact signature expected by ``experiments.run_experiments.ExperimentBatchRunner``.
2. ``run_experiment(...) -> Tuple[WebServerSim, SimulationMetrics]``
   Convenient programmatic / CLI runner returning both the simulation object and
   a summary dataclass backed by ``MetricsCollector``.
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from typing import List, Optional, Tuple, Union

from experiments.contracts import (
    SimulationConfig,
    SimulationMode,
    SimulationResult,
    StationResult,
)
from experiments.invariants import validate_simulation_result
from websim.metrics import MetricsReport
from websim.web_server import WebServerSim


@dataclass
class SimulationMetrics:
    """Summary metrics for ``run_experiment`` (backed by Dev 3 MetricsCollector)."""
    mode: str
    virtual_time_ms: float
    wall_time_ms: float
    total_generated: int
    completed_200: int
    rejected_503: int
    in_flight: int
    rejection_rate_pct: float
    throughput_req_per_sec: float
    mean_latency_200_ms: float
    mean_waiting_ms: float
    r95_ms: float
    L: float
    Lq: float
    utilization_q1: float
    utilization_q2: float
    utilization_q3: float
    p_block: float
    metrics_report: MetricsReport


def _finite_or_zero(val: float) -> float:
    return 0.0 if math.isnan(val) else float(val)


def run_simulation(
    config: SimulationConfig,
    seed: int,
    backend: str = "sequential",
    resume_policy: str = "hold",
    track_requests: bool = False,
) -> SimulationResult:
    """Execute one replication for ``config`` and ``seed``, returning ``SimulationResult``."""
    mode_str = config.mode.value if isinstance(config.mode, SimulationMode) else str(config.mode)
    sim = WebServerSim(
        mode=mode_str,
        lam_per_sec=config.rates.lambda_rate,
        mu_per_sec=(config.rates.mu1, config.rates.mu2, config.rates.mu3),
        capacities=(config.capacities.c1, config.capacities.c2, config.capacities.c3),
        k2_max=config.capacities.K,
        p_db=config.routing_p,
        cv_a=config.variance.cv_a,
        cv_s=config.variance.cv_s,
        seed=seed,
        warmup_sec=config.warmup_time,
        duration_sec=config.simulation_time,
        resume_policy=resume_policy,
        backend=backend,
        track_requests=track_requests,
    )
    report = sim.run()
    sys_m = report.system
    per_st = report.per_station

    station_defs = [
        (1, "Q1", f"Front-end Receiver (M/M/{config.capacities.c1})"),
        (
            2,
            "Q2",
            f"Worker Pool (M/M/{config.capacities.c2}/{config.capacities.K if config.capacities.K is not None else 'inf'})",
        ),
        (3, "Q3", f"Database Engine (M/M/{config.capacities.c3})"),
    ]
    stations: List[StationResult] = []
    for st_num, sid, name in station_defs:
        stm = per_st[sid]
        stations.append(
            StationResult(
                station_id=st_num,
                station_name=name,
                throughput=_finite_or_zero(stm["X"]),
                utilization=_finite_or_zero(stm["U"]),
                avg_queue_length=_finite_or_zero(stm["Lq"]),
                avg_system_length=_finite_or_zero(stm["L"]),
                avg_waiting_time=_finite_or_zero(stm["Wq"]),
                avg_response_time=_finite_or_zero(stm["W"]),
            )
        )

    sys_counts = report.counts["system"]
    result = SimulationResult(
        scenario_id=config.scenario_id,
        seed=seed,
        mode=mode_str,
        response_time_mean=_finite_or_zero(sys_m["W"]),
        response_time_p95=_finite_or_zero(sys_m["R95"]),
        waiting_time_mean=_finite_or_zero(sys_m["Wq"]),
        throughput=_finite_or_zero(sys_m["X"]),
        blocking_prob=_finite_or_zero(sys_m["P_block"]),
        queue_length_mean=_finite_or_zero(sys_m["L"]),
        waiting_queue_mean=_finite_or_zero(sys_m["Lq"]),
        stations=stations,
        duration_simulated=report.window["measured_duration"],
        wall_clock_time=sim.wall_time_sec,
        completed_requests=int(sys_counts["exits_in_window"]),
        blocked_requests=int(sys_counts["rejects_in_window"]),
    )
    validate_simulation_result(result, arrival_rate=config.rates.lambda_rate)
    return result


def run_experiment(
    mode: str = "non-blocking",
    duration_sec: float = 100.0,
    lam_per_sec: float = 90.0,
    mu_per_sec: Tuple[float, float, float] = (500.0, 50.0, 20.0),
    capacities: Tuple[int, int, int] = (1, 4, 8),
    k2_max: Optional[Union[int, float]] = 50,
    p_db: float = 0.4,
    cv_a: float = 1.0,
    cv_s: float = 1.0,
    seed: int = 42,
    warmup_sec: float = 0.0,
    resume_policy: str = "hold",
    backend: str = "sequential",
) -> Tuple[WebServerSim, SimulationMetrics]:
    """Run one DES network simulation and return ``(WebServerSim, SimulationMetrics)``."""
    sim = WebServerSim(
        mode=mode,
        lam_per_sec=lam_per_sec,
        mu_per_sec=mu_per_sec,
        capacities=capacities,
        k2_max=k2_max,
        p_db=p_db,
        cv_a=cv_a,
        cv_s=cv_s,
        seed=seed,
        warmup_sec=warmup_sec,
        duration_sec=duration_sec,
        resume_policy=resume_policy,
        backend=backend,
        track_requests=True,
    )
    report = sim.run()
    sys_m = report.system
    per_st = report.per_station

    completed = [r for r in sim.completed_requests if r.outcome == "COMPLETED"]
    rejected = [r for r in sim.completed_requests if r.outcome == "REJECTED"]

    p_block = _finite_or_zero(sys_m["P_block"])
    metrics = SimulationMetrics(
        mode=mode,
        virtual_time_ms=duration_sec * 1000.0,
        wall_time_ms=sim.wall_time_sec * 1000.0,
        total_generated=sim.total_generated,
        completed_200=len(completed),
        rejected_503=len(rejected),
        in_flight=len(sim.active_requests),
        rejection_rate_pct=p_block * 100.0,
        throughput_req_per_sec=_finite_or_zero(sys_m["X"]),
        mean_latency_200_ms=_finite_or_zero(sys_m["W"]) * 1000.0,
        mean_waiting_ms=_finite_or_zero(sys_m["Wq"]) * 1000.0,
        r95_ms=_finite_or_zero(sys_m["R95"]) * 1000.0,
        L=_finite_or_zero(sys_m["L"]),
        Lq=_finite_or_zero(sys_m["Lq"]),
        utilization_q1=_finite_or_zero(per_st["Q1"]["U"]),
        utilization_q2=_finite_or_zero(per_st["Q2"]["U"]),
        utilization_q3=_finite_or_zero(per_st["Q3"]["U"]),
        p_block=p_block,
        metrics_report=report,
    )
    return sim, metrics


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Run unified BkiTevSim 3-station web server simulation")
    ap.add_argument("--config", type=str, default=None, help="Optional SimulationConfig JSON path")
    ap.add_argument("--mode", choices=["non-blocking", "blocking"], default="non-blocking")
    ap.add_argument("--lam", type=float, default=90.0)
    ap.add_argument("--c2", type=int, default=4)
    ap.add_argument("--K", type=int, default=50)
    ap.add_argument("--p", type=float, default=0.4)
    ap.add_argument("--cv-a", type=float, default=1.0)
    ap.add_argument("--cv-s", type=float, default=1.0)
    ap.add_argument("--warmup", type=float, default=20.0)
    ap.add_argument("--duration", type=float, default=120.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--backend", choices=["sequential", "coroutine"], default="sequential")
    args = ap.parse_args(argv)

    if args.config is not None:
        cfg = SimulationConfig.from_json_file(args.config)
        res = run_simulation(cfg, seed=args.seed, backend=args.backend)
        print(f"Scenario {res.scenario_id} [{res.mode}] seed={res.seed}")
        print(
            f"  W={res.response_time_mean*1000:.2f}ms R95={res.response_time_p95*1000:.2f}ms "
            f"Wq={res.waiting_time_mean*1000:.2f}ms X={res.throughput:.2f}/s "
            f"P_block={res.blocking_prob*100:.3f}% L={res.queue_length_mean:.2f}"
        )
        print(
            f"  Invariants: Little_err={res.littles_law_error:.4f}, "
            f"Flow_err={res.flow_balance_error:.4f}"
        )
        return

    print("=== UNIFIED BKITEVSIM DES: Q1(M/M/1) -> Q2(M/M/c2/K) <-> Q3(M/M/8) ===")
    for mode in ("non-blocking", "blocking"):
        _, m = run_experiment(
            mode=mode,
            duration_sec=args.duration,
            warmup_sec=args.warmup,
            lam_per_sec=args.lam,
            capacities=(1, args.c2, 8),
            k2_max=args.K,
            p_db=args.p,
            cv_a=args.cv_a,
            cv_s=args.cv_s,
            seed=args.seed,
            backend=args.backend,
        )
        print(f"[{m.mode.upper()}]")
        print(f"  - Virtual Time : {m.virtual_time_ms/1000:.1f}s (warmup={args.warmup:.1f}s) | Wall: {m.wall_time_ms:.1f}ms")
        print(f"  - Requests     : gen={m.total_generated}, 200={m.completed_200}, 503={m.rejected_503}, in_flight={m.in_flight}")
        print(f"  - Latency      : W={m.mean_latency_200_ms:.2f}ms | Wq={m.mean_waiting_ms:.2f}ms | R95={m.r95_ms:.2f}ms")
        print(f"  - Flow & Load  : X={m.throughput_req_per_sec:.2f} req/s | P_block={m.rejection_rate_pct:.3f}% | L={m.L:.2f} | Lq={m.Lq:.2f}")
        print(f"  - Utilizations : Q1={m.utilization_q1*100:.1f}% | Q2={m.utilization_q2*100:.1f}% | Q3={m.utilization_q3*100:.1f}%\n")


if __name__ == "__main__":
    main()
