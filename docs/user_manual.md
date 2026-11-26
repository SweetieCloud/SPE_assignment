# User Manual & Operator Guide: Asynchronous Web Server Simulation

**Course**: CO3007 - System Performance Evaluation (Phase 2)  
**Package**: `BkSys WebSim (SPE-L01)`  
**Runtime**: Python 3.10–3.12 (standard library; optional `pytest` / `matplotlib`)

---

## 1. System Requirements & Setup

### 1.1. Prerequisites
- **Operating System**: Windows 10/11 or Linux (Ubuntu 22.04+ / macOS).
- **Python Runtime**: Python 3.10, 3.11, or 3.12 (`stdlib` only is sufficient to run all DES simulations, `unittest` suites, G1 verification, and built-in `PurePngChart` plotting).
- **Optional Packages** ([requirements.txt](../requirements.txt)): `pytest>=8.0` (needed only for `tests/test_queues.py` and `tests/test_adapter.py`) and `matplotlib>=3.8` (optional higher-DPI plotting backend; `PurePngChart` is used automatically when neither `matplotlib` nor `cairo` is installed).

### 1.2. Verification
Check Python version and run the built-in test suites:
```bash
python --version
python -m unittest tests.test_network tests.test_metrics tests.test_workloads tests.test_theory_crosscheck -v
```
Optional install of `pytest` and `matplotlib`:
```bash
pip install -r requirements.txt
```

---

## 2. Project Directory Layout

```text
SPE_assignment/
├── bkitevsim/                        # Core discrete-event simulation engine
│   ├── core/                         # Simulation, Event, LP, CoLP abstractions
│   ├── dispatchers/                  # Sequential & distributed event dispatchers
│   └── queues/                       # PriorityQueue and LadderQueue
├── websim/                           # Integrated simulation modules (Dev 1-4)
│   ├── __init__.py
│   ├── events.py                     # Shared EventType hooks
│   ├── queue_station.py              # Reusable FIFO QueueStation(c, K)
│   ├── bkitevsim_adapter.py          # BkiTevSim sync/coroutine station adapters
│   ├── single_queue_runner.py        # 6 single-queue models CLI runner
│   ├── request.py                    # Request & VisitRecord lifecycle (seconds)
│   ├── web_server.py                 # Unified BkiTevSim 3-station WebServerSim
│   ├── network_runner.py             # run_simulation(SimulationConfig) -> SimulationResult
│   ├── metrics.py                    # MetricsCollector (8 metrics, time-weighted L/Lq, CI95)
│   ├── theory.py                     # 6 queue models + open Jackson network solver
│   └── workloads.py                  # WorkloadGenerator (isolated arrival/service/routing streams)
├── experiments/                      # Experimentation & verification pipeline
│   ├── __init__.py
│   ├── contracts.py                  # SimulationConfig and SimulationResult schemas
│   ├── invariants.py                 # Little's Law & Flow Balance checks
│   ├── stats.py                      # Sample stats and Student's t 95% CI
│   ├── theory_crosscheck.py          # Cross-check SimulationResult vs Jackson theory
│   ├── verification.py               # G1 single-queue & Jackson verification runner
│   ├── run_experiments.py            # Parallel multi-seed DES batch runner (--mock fallback)
│   ├── mock_runner.py                # Offline analytical mock runner (smoke test only)
│   ├── plots.py                      # Matplotlib / PyCairo / PurePngChart generator
│   └── configs/                      # Scenario JSON configs
│       ├── baseline.json
│       ├── sample_config.json
│       ├── g2_peak/                  # G2 peak-load & bursty mitigation configs
│       ├── sweeps/                   # OFAT sweeps (lambda, c2, K, mu2, p)
│       ├── g3_modes/                 # Non-blocking vs Blocking comparisons
│       └── g4_sensitivity/           # CV_A and CV_S sensitivity matrix
├── tests/
│   ├── test_queues.py                # Dev 1 QueueStation & 6-model tests (pytest)
│   ├── test_adapter.py               # Dev 1 BkiTevSim adapter tests (pytest)
│   ├── test_network.py               # Unified BkiTevSim network integration tests
│   ├── test_metrics.py               # Dev 3 MetricsCollector & theory tests
│   ├── test_workloads.py             # Dev 4 distribution & RNG stream isolation tests
│   └── test_theory_crosscheck.py     # Dev 3 x Dev 4 invariant & Jackson tests
├── docs/
│   ├── architecture.md               # Architecture & class diagrams
│   ├── experiments.md                # Evaluation report (G1-G4)
│   └── user_manual.md                # This document
├── results/
│   ├── verification/                 # G1 verification CSV/JSON/summary
│   ├── baseline/                     # Baseline DES outputs
│   ├── g2_peak/                      # Peak-load c2=5 verification outputs
│   ├── param_sweeps/                 # OFAT sweep outputs
│   ├── g3_modes/                     # Mode comparison outputs
│   ├── g4_sensitivity/               # Variance sensitivity outputs
│   └── figures/                      # Generated PNG figures
├── Makefile
├── requirements.txt
└── README.md
```

---

## 3. Quick Start Commands

### 3.1. Single-Queue & Network CLI Runs
```bash
# Single-queue model via BkiTevSim
python -m websim.single_queue_runner --model M/M/c/K --c 4 --K 50 --rho 0.75 --mu 50 --seed 1 --backend sequential

# Unified 3-station network (non-blocking vs blocking comparison)
python -m websim.network_runner --duration 120 --warmup 20 --seed 42
```

### 3.2. Verification & Full Experiment Matrix
```bash
# G1 Verification (6 single-queue models + Jackson network, 5 seeds, 400s window)
python -m experiments.verification --long

# Full DES matrix (baseline, sweeps, G3, G4; parallel across CPU cores)
python -m experiments.run_experiments --all

# G2 peak-load & bursty mitigation configs
python -m experiments.run_experiments --config-dir experiments/configs/g2_peak --output-dir results/g2_peak

# Generate all PNG figures into results/figures/
python -m experiments.plots
```

Or via `Makefile`:
```bash
make test
make verification
make baseline
make experiments
make plots
make all-dev4
```

---

## 4. Configuration Schema (`SimulationConfig`)

Configuration files use JSON format under `experiments/configs/` (rates in `req/s`, durations in `s`):

```json
{
  "scenario_id": "baseline",
  "rates": {
    "lambda_rate": 90.0,
    "mu1": 500.0,
    "mu2": 50.0,
    "mu3": 20.0
  },
  "capacities": {
    "c1": 1,
    "c2": 4,
    "c3": 8,
    "K": 50
  },
  "routing_p": 0.4,
  "variance": {
    "cv_a": 1.0,
    "cv_s": 1.0
  },
  "mode": "non-blocking",
  "warmup_time": 100.0,
  "simulation_time": 1000.0,
  "seeds": [42, 101, 2024, 303, 777]
}
```

### Parameter Reference
- `rates`: `lambda_rate`, `mu1`, `mu2`, `mu3` in `req/s`.
- `capacities`: `c1`, `c2`, `c3`, and `K` (`int` or `null` for unbounded queue at Q2).
- `routing_p`: probability $p \in [0, 1)$ that a request queries Q3 DB after a Q2 burst.
- `variance`: `cv_a` ($1.0$ = Poisson, $2.0$ = Hyperexponential-2 bursty), `cv_s` ($0.0$ = Constant, $0.5$ = Erlang-4, $1.0$ = Exp, $2.0$ = Hyperexponential-2).
- `mode`: `"non-blocking"` or `"blocking"`.
- `warmup_time`, `simulation_time`: warm-up discard horizon and simulation end time in **seconds (`s`)**.

---

## 5. Output Data & Figures

Each executed scenario writes to its output directory:
1. `raw_results.csv`: Per-seed metrics (`response_time_ms`, `response_time_p95_ms`, `waiting_time_ms`, `throughput_req_s`, `blocking_probability`, `queue_length_L`, `queue_waiting_Lq`, `littles_law_error`, `flow_balance_error`, `wall_clock_time_s`).
2. `summary.csv`: Aggregated sample means and 95% Student-$t$ confidence intervals.
3. `summary.json`: Full metadata (`runner`, `git_commit`, parameters, system metrics, per-station `Q1`–`Q3` summaries, `invariants_passed`).

Figures exported to `results/figures/`:
- `fig_ofat_arrival_rates.png`
- `fig_throughput_vs_lambda.png`
- `fig_ofat_worker_capacity.png`
- `fig_ofat_buffer_capacity.png`
- `fig_ofat_buffer_blocking.png`
- `fig_g3_mode_comparison_time.png`
- `fig_g3_mode_comparison_blocking.png`
- `fig_g4_variance_sensitivity.png`
