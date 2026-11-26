"""
Batch Experimentation Runner and Results Exporter for BkSys WebSim.

Loads scenario configurations, executes multi-seed DES runs (defaulting to
``websim.network_runner.run_simulation``; ``MockRunner`` kept for ``--mock``
smoke tests), verifies theoretical invariants, and exports raw replication CSVs
and aggregated summary CSV/JSON files.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import logging
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from experiments.contracts import (
    SimulationConfig,
    SimulationResult,
)
from experiments.mock_runner import MockRunner
from experiments.stats import aggregate_metric
from websim.network_runner import run_simulation

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_experiments")


def _configure_worker_logging() -> None:
    """Keep per-run bkitevsim INFO chatter quiet during parallel batch execution."""
    logging.getLogger("bkitevsim").setLevel(logging.WARNING)


def get_git_commit_hash() -> str:
    """Retrieve current Git commit hash for provenance metadata."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def _runner_label(runner_fn: Callable[[SimulationConfig, int], SimulationResult]) -> str:
    if runner_fn is run_simulation:
        return "bkitevsim_des"
    if runner_fn is MockRunner.run:
        return "mock_analytical"
    return getattr(runner_fn, "__name__", "custom")


def _export_scenario_results(
    config: SimulationConfig,
    results: List[SimulationResult],
    output_dir: Path,
    runner_name: str,
) -> Dict[str, Any]:
    """Write raw_results.csv, summary.json, and summary.csv for one scenario."""
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_csv_path = output_dir / "raw_results.csv"
    summary_json_path = output_dir / "summary.json"
    summary_csv_path = output_dir / "summary.csv"

    # 1. Export Raw Replication CSV
    raw_fieldnames = [
        "scenario_id",
        "seed",
        "mode",
        "runner",
        "lambda_rate",
        "mu1",
        "mu2",
        "mu3",
        "c1",
        "c2",
        "c3",
        "K",
        "routing_p",
        "cv_a",
        "cv_s",
        "response_time_ms",
        "response_time_p95_ms",
        "waiting_time_ms",
        "throughput_req_s",
        "blocking_probability",
        "queue_length_L",
        "queue_waiting_Lq",
        "littles_law_error",
        "flow_balance_error",
        "completed_requests",
        "blocked_requests",
        "duration_simulated_s",
        "wall_clock_time_s",
    ]

    with open(raw_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=raw_fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow({
                "scenario_id": r.scenario_id,
                "seed": r.seed,
                "mode": r.mode,
                "runner": runner_name,
                "lambda_rate": config.rates.lambda_rate,
                "mu1": config.rates.mu1,
                "mu2": config.rates.mu2,
                "mu3": config.rates.mu3,
                "c1": config.capacities.c1,
                "c2": config.capacities.c2,
                "c3": config.capacities.c3,
                "K": config.capacities.K if config.capacities.K is not None else "inf",
                "routing_p": config.routing_p,
                "cv_a": config.variance.cv_a,
                "cv_s": config.variance.cv_s,
                "response_time_ms": r.response_time_mean * 1000.0,
                "response_time_p95_ms": r.response_time_p95 * 1000.0,
                "waiting_time_ms": r.waiting_time_mean * 1000.0,
                "throughput_req_s": r.throughput,
                "blocking_probability": r.blocking_prob,
                "queue_length_L": r.queue_length_mean,
                "queue_waiting_Lq": r.waiting_queue_mean,
                "littles_law_error": r.littles_law_error,
                "flow_balance_error": r.flow_balance_error,
                "completed_requests": r.completed_requests,
                "blocked_requests": r.blocked_requests,
                "duration_simulated_s": r.duration_simulated,
                "wall_clock_time_s": r.wall_clock_time,
            })

    # 2. Compute Summary Statistics (Time metrics converted to ms)
    w_ms = aggregate_metric([r.response_time_mean for r in results], scale=1000.0)
    r95_ms = aggregate_metric([r.response_time_p95 for r in results], scale=1000.0)
    wq_ms = aggregate_metric([r.waiting_time_mean for r in results], scale=1000.0)
    x_rate = aggregate_metric([r.throughput for r in results], scale=1.0)
    p_block = aggregate_metric([r.blocking_prob for r in results], scale=1.0)
    l_stat = aggregate_metric([r.queue_length_mean for r in results], scale=1.0)
    lq_stat = aggregate_metric([r.waiting_queue_mean for r in results], scale=1.0)
    ll_err = aggregate_metric([r.littles_law_error for r in results], scale=1.0)
    fb_err = aggregate_metric([r.flow_balance_error for r in results], scale=1.0)

    # Aggregate per-station summaries if available
    station_summaries: Dict[str, Any] = {}
    if results and results[0].stations:
        for idx, st in enumerate(results[0].stations):
            station_summaries[f"Q{st.station_id}"] = {
                "station_name": st.station_name,
                "utilization": aggregate_metric([r.stations[idx].utilization for r in results], scale=1.0),
                "throughput_req_s": aggregate_metric([r.stations[idx].throughput for r in results], scale=1.0),
                "response_time_ms": aggregate_metric([r.stations[idx].avg_response_time for r in results], scale=1000.0),
                "waiting_time_ms": aggregate_metric([r.stations[idx].avg_waiting_time for r in results], scale=1000.0),
                "queue_length_L": aggregate_metric([r.stations[idx].avg_system_length for r in results], scale=1.0),
                "waiting_queue_Lq": aggregate_metric([r.stations[idx].avg_queue_length for r in results], scale=1.0),
            }

    summary_data: Dict[str, Any] = {
        "scenario_id": config.scenario_id,
        "runner": runner_name,
        "git_commit": get_git_commit_hash(),
        "timestamp": datetime.datetime.now().isoformat(),
        "parameters": config.to_dict(),
        "seeds": config.seeds,
        "sample_count": len(results),
        "metrics": {
            "response_time_ms": w_ms,
            "response_time_p95_ms": r95_ms,
            "waiting_time_ms": wq_ms,
            "throughput_req_s": x_rate,
            "blocking_probability": p_block,
            "queue_length_L": l_stat,
            "waiting_queue_Lq": lq_stat,
            "littles_law_rel_error": ll_err,
            "flow_balance_rel_error": fb_err,
        },
        "stations": station_summaries,
        "invariants_passed": (ll_err["mean"] <= 0.05 and fb_err["mean"] <= 0.05),
    }

    # 3. Export Summary JSON
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2)

    # 4. Export Summary CSV
    summary_row = {
        "scenario_id": config.scenario_id,
        "runner": runner_name,
        "mode": config.mode.value,
        "lambda_rate": config.rates.lambda_rate,
        "c2": config.capacities.c2,
        "K": config.capacities.K if config.capacities.K is not None else "inf",
        "routing_p": config.routing_p,
        "cv_a": config.variance.cv_a,
        "cv_s": config.variance.cv_s,
        "W_mean_ms": w_ms["mean"],
        "W_ci95_half": w_ms["ci95_half_width"],
        "R95_mean_ms": r95_ms["mean"],
        "R95_ci95_half": r95_ms["ci95_half_width"],
        "Wq_mean_ms": wq_ms["mean"],
        "X_mean_req_s": x_rate["mean"],
        "P_block_mean": p_block["mean"],
        "P_block_ci95_half": p_block["ci95_half_width"],
        "L_mean": l_stat["mean"],
        "invariants_passed": summary_data["invariants_passed"],
    }
    with open(summary_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_row.keys()))
        writer.writeheader()
        writer.writerow(summary_row)

    logger.info(
        "Completed '%s' [%s] -> W=%.2f ± %.2f ms | R95=%.2f ms | X=%.2f req/s | P_block=%.3f%%",
        config.scenario_id,
        runner_name,
        w_ms["mean"],
        w_ms["ci95_half_width"],
        r95_ms["mean"],
        x_rate["mean"],
        p_block["mean"] * 100.0,
    )
    return summary_data


class ExperimentBatchRunner:
    """Orchestrates multi-seed batch execution and statistical reporting."""

    def __init__(
        self,
        runner_fn: Optional[Callable[[SimulationConfig, int], SimulationResult]] = None,
        max_workers: int = 1,
    ) -> None:
        """
        Initialize runner.

        Args:
            runner_fn: Callable taking (config, seed) and returning SimulationResult.
                       Defaults to ``websim.network_runner.run_simulation``.
            max_workers: Optional worker processes for parallel replications.
        """
        self.runner_fn = runner_fn if runner_fn is not None else run_simulation
        self.max_workers = max(1, int(max_workers))
        self.runner_name = _runner_label(self.runner_fn)

    def execute_scenario(
        self,
        config: SimulationConfig,
        output_dir: Path,
    ) -> Dict[str, Any]:
        """Execute one scenario across all defined seeds and export CSV/JSON."""
        logger.info(
            "Executing scenario '%s' [%s] across %d seeds (lambda=%.1f, mode=%s, c2=%d, K=%s)",
            config.scenario_id,
            self.runner_name,
            len(config.seeds),
            config.rates.lambda_rate,
            config.mode.value,
            config.capacities.c2,
            str(config.capacities.K),
        )

        if self.max_workers > 1 and len(config.seeds) > 1:
            results_by_seed: Dict[int, SimulationResult] = {}
            with ProcessPoolExecutor(
                max_workers=min(self.max_workers, len(config.seeds)),
                initializer=_configure_worker_logging,
            ) as pool:
                fut_map = {
                    pool.submit(self.runner_fn, config, seed): seed
                    for seed in config.seeds
                }
                for fut in as_completed(fut_map):
                    seed = fut_map[fut]
                    results_by_seed[seed] = fut.result()
            results = [results_by_seed[s] for s in config.seeds]
        else:
            results = [self.runner_fn(config, seed) for seed in config.seeds]

        return _export_scenario_results(config, results, output_dir, self.runner_name)


def _collect_matrix_jobs() -> List[Tuple[SimulationConfig, Path]]:
    jobs: List[Tuple[SimulationConfig, Path]] = []

    baseline_path = Path("experiments/configs/baseline.json")
    if baseline_path.exists():
        jobs.append((SimulationConfig.from_json_file(baseline_path), Path("results/baseline")))

    for cfg_dir, out_root in (
        (Path("experiments/configs/sweeps"), Path("results/param_sweeps")),
        (Path("experiments/configs/g3_modes"), Path("results/g3_modes")),
        (Path("experiments/configs/g4_sensitivity"), Path("results/g4_sensitivity")),
    ):
        if cfg_dir.exists():
            for p in sorted(cfg_dir.glob("*.json")):
                cfg = SimulationConfig.from_json_file(p)
                jobs.append((cfg, out_root / cfg.scenario_id))

    return jobs


def run_all_matrices(runner: ExperimentBatchRunner) -> List[Dict[str, Any]]:
    """Run baseline, OFAT sweeps, G3 mode comparisons, and G4 sensitivity tests."""
    logger.info("=== Running Complete SPE-L01 Phase 2 Experiment Matrix (%s) ===", runner.runner_name)
    jobs = _collect_matrix_jobs()
    summaries: List[Dict[str, Any]] = []

    if runner.max_workers > 1 and jobs:
        # Fan out all (scenario, seed) tasks across worker pool for high CPU utilization
        per_scenario: Dict[int, Dict[int, SimulationResult]] = {i: {} for i in range(len(jobs))}
        with ProcessPoolExecutor(
            max_workers=runner.max_workers,
            initializer=_configure_worker_logging,
        ) as pool:
            fut_map = {}
            for idx, (cfg, _out_dir) in enumerate(jobs):
                for seed in cfg.seeds:
                    fut = pool.submit(runner.runner_fn, cfg, seed)
                    fut_map[fut] = (idx, seed)

            for fut in as_completed(fut_map):
                idx, seed = fut_map[fut]
                per_scenario[idx][seed] = fut.result()
                cfg, out_dir = jobs[idx]
                if len(per_scenario[idx]) == len(cfg.seeds):
                    ordered = [per_scenario[idx][s] for s in cfg.seeds]
                    summaries.append(
                        _export_scenario_results(cfg, ordered, out_dir, runner.runner_name)
                    )
    else:
        for cfg, out_dir in jobs:
            summaries.append(runner.execute_scenario(cfg, out_dir))

    logger.info("=== Completed %d Scenarios Successfully ===", len(summaries))
    return summaries


def main() -> None:
    default_workers = min(os.cpu_count() or 1, 8)
    parser = argparse.ArgumentParser(description="BkSys WebSim Experiment Runner")
    parser.add_argument("--config", type=str, help="Path to single config JSON file")
    parser.add_argument("--config-dir", type=str, help="Path to directory containing config JSON files")
    parser.add_argument("--output-dir", type=str, default=None, help="Output destination directory")
    parser.add_argument("--all", action="store_true", help="Execute all experiment matrices")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use analytical MockRunner for smoke-testing instead of real DES simulation",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=default_workers,
        help=f"Parallel worker processes (default: {default_workers})",
    )
    args = parser.parse_args()

    _configure_worker_logging()
    runner_fn = MockRunner.run if args.mock else run_simulation
    runner = ExperimentBatchRunner(runner_fn=runner_fn, max_workers=args.workers)

    if args.all:
        run_all_matrices(runner)
    elif args.config:
        cfg = SimulationConfig.from_json_file(args.config)
        out = Path(args.output_dir) if args.output_dir else Path("results") / cfg.scenario_id
        runner.execute_scenario(cfg, out)
    elif args.config_dir:
        config_dir = Path(args.config_dir)
        for cfg_file in sorted(config_dir.glob("*.json")):
            cfg = SimulationConfig.from_json_file(cfg_file)
            out = Path(args.output_dir) / cfg.scenario_id if args.output_dir else Path("results") / cfg.scenario_id
            runner.execute_scenario(cfg, out)
    else:
        baseline_path = Path("experiments/configs/baseline.json")
        if baseline_path.exists():
            cfg = SimulationConfig.from_json_file(baseline_path)
            runner.execute_scenario(cfg, Path("results/baseline"))
        else:
            parser.print_help()


if __name__ == "__main__":
    main()
