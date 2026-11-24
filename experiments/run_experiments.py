"""
Batch Experimentation Runner and Results Exporter for BkSys WebSim.

Loads scenario configurations, iterates across multiple seeds, verifies theoretical
invariants, and exports raw replication CSVs and aggregated summary CSV/JSON files.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from experiments.contracts import (
    SimulationConfig,
    SimulationResult,
)
from experiments.live_runner import LiveRunner
from experiments.mock_runner import MockRunner
from experiments.stats import aggregate_metric

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_experiments")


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


class ExperimentBatchRunner:
    """Orchestrates multi-seed batch execution and statistical reporting."""

    def __init__(self, runner_fn: Optional[Callable[[SimulationConfig, int], SimulationResult]] = None) -> None:
        """
        Initialize runner.
        
        Args:
            runner_fn: Callable taking (config, seed) and returning SimulationResult.
                       Defaults to MockRunner.run.
        """
        self.runner_fn = runner_fn if runner_fn is not None else MockRunner.run

    def execute_scenario(
        self,
        config: SimulationConfig,
        output_dir: Path,
    ) -> Dict[str, Any]:
        """
        Execute a full scenario across all defined seeds.
        
        Exports:
        - raw_results.csv
        - summary.json
        - summary.csv
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        raw_csv_path = output_dir / "raw_results.csv"
        summary_json_path = output_dir / "summary.json"
        summary_csv_path = output_dir / "summary.csv"

        logger.info(
            "Executing scenario '%s' across %d seeds (lambda=%.1f, mode=%s, c2=%d, K=%s)",
            config.scenario_id,
            len(config.seeds),
            config.rates.lambda_rate,
            config.mode.value,
            config.capacities.c2,
            str(config.capacities.K),
        )

        results: List[SimulationResult] = []
        for seed in config.seeds:
            res = self.runner_fn(config, seed)
            results.append(res)

        # 1. Export Raw Replication CSV
        raw_fieldnames = [
            "scenario_id",
            "seed",
            "mode",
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

        summary_data: Dict[str, Any] = {
            "scenario_id": config.scenario_id,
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
            "invariants_passed": (ll_err["mean"] <= 0.05 and fb_err["mean"] <= 0.05),
        }

        # 3. Export Summary JSON
        with open(summary_json_path, "w", encoding="utf-8") as f:
            json.dump(summary_data, f, indent=2)

        # 4. Export Summary CSV
        summary_row = {
            "scenario_id": config.scenario_id,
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
            "Completed '%s' -> W=%.2f ± %.2f ms | R95=%.2f ms | X=%.2f req/s | P_block=%.4e",
            config.scenario_id,
            w_ms["mean"],
            w_ms["ci95_half_width"],
            r95_ms["mean"],
            x_rate["mean"],
            p_block["mean"],
        )
        return summary_data


def run_all_matrices(runner: ExperimentBatchRunner) -> None:
    """Run baseline, OFAT sweeps, G3 mode comparisons, and G4 sensitivity tests."""
    logger.info("=== Running Complete SPE-L01 Phase 2 Experiment Matrix ===")

    # 1. Baseline
    baseline_path = Path("experiments/configs/baseline.json")
    if baseline_path.exists():
        cfg = SimulationConfig.from_json_file(baseline_path)
        runner.execute_scenario(cfg, Path("results/baseline"))

    # 2. OFAT Sweeps
    sweep_dir = Path("experiments/configs/sweeps")
    if sweep_dir.exists():
        for p in sorted(sweep_dir.glob("*.json")):
            cfg = SimulationConfig.from_json_file(p)
            runner.execute_scenario(cfg, Path("results/param_sweeps") / cfg.scenario_id)

    # 3. G3 Mode Comparisons
    g3_dir = Path("experiments/configs/g3_modes")
    if g3_dir.exists():
        for p in sorted(g3_dir.glob("*.json")):
            cfg = SimulationConfig.from_json_file(p)
            runner.execute_scenario(cfg, Path("results/g3_modes") / cfg.scenario_id)

    # 4. G4 Sensitivity Tests
    g4_dir = Path("experiments/configs/g4_sensitivity")
    if g4_dir.exists():
        for p in sorted(g4_dir.glob("*.json")):
            cfg = SimulationConfig.from_json_file(p)
            runner.execute_scenario(cfg, Path("results/g4_sensitivity") / cfg.scenario_id)

    logger.info("=== All Experiment Matrices Completed Successfully ===")


def main() -> None:
    parser = argparse.ArgumentParser(description="BkSys WebSim Experiment Runner")
    parser.add_argument("--config", type=str, help="Path to single config JSON file")
    parser.add_argument("--config-dir", type=str, help="Path to directory containing config JSON files")
    parser.add_argument("--output-dir", type=str, default=None, help="Output destination directory")
    parser.add_argument("--all", action="store_true", help="Execute all experiment matrices")
    parser.add_argument("--runner", choices=["live", "mock"], default="live", help="Simulation runner engine (default: live)")
    parser.add_argument("--live", action="store_true", help="Use live WebServerSim engine")
    parser.add_argument("--mock", action="store_true", help="Use offline MockRunner engine")
    args = parser.parse_args()

    # Determine runner callable
    if args.mock:
        selected_runner = MockRunner.run
        logger.info("Selected runner engine: MockRunner (offline analytical)")
    else:
        selected_runner = LiveRunner.run
        logger.info("Selected runner engine: LiveRunner (discrete-event simulation)")

    runner = ExperimentBatchRunner(runner_fn=selected_runner)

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
        # Default fallback: run baseline
        baseline_path = Path("experiments/configs/baseline.json")
        if baseline_path.exists():
            cfg = SimulationConfig.from_json_file(baseline_path)
            runner.execute_scenario(cfg, Path("results/baseline"))
        else:
            parser.print_help()


if __name__ == "__main__":
    main()
