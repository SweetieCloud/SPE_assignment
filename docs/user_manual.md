# User Manual & Operator Guide: Asynchronous Web Server Simulation

**Course**: CO3007 - System Performance Evaluation (Phase 2)  
**Package**: `BkSys WebSim (SPE-L01)`  
**Author**: Dev 4 (Workloads, Experiments Pipeline, Visualization & User Manual)  

---

## 1. System Requirements & Setup

### 1.1. Prerequisites
- **Operating System**: Linux (Ubuntu 22.04+ or compatible POSIX distribution).
- **Python Runtime**: Python 3.10, 3.11, or 3.12.
- **System Libraries**: `libcairo2` (standard on modern Linux distributions).

### 1.2. Verification
Check Python and Cairo availability:
```bash
python3 --version
python3 -c "import cairo; print('PyCairo is ready')"
```

---

## 2. Project Directory Layout

```text
SPE_assignment/
├── bkitevsim/               # Core discrete-event simulation engine
│   ├── core/                # Simulation, LP, CoLP, Event abstractions
│   ├── dispatchers/         # Sequential event dispatchers
│   └── queues/              # PriorityQueue and LadderQueue
├── websim/                  # Web server simulation extension (Dev 4 & Dev 2)
│   ├── __init__.py
│   └── workloads.py         # Stochastic workload generators & random streams
├── experiments/             # Experimentation pipeline (Dev 4)
│   ├── __init__.py
│   ├── contracts.py         # Typed SimulationConfig and SimulationResult schemas
│   ├── invariants.py        # Little's Law and Flow Balance verification
│   ├── mock_runner.py       # Offline analytical mock simulator
│   ├── stats.py             # Sample stats and Student's t 95% CI
│   ├── run_experiments.py   # Multi-seed batch runner & exporter
│   ├── plots.py             # Automated graph generation (ms, 95% CI)
│   └── configs/             # Scenario configuration JSON files
│       ├── baseline.json
│       ├── sample_config.json
│       ├── sweeps/          # OFAT parameter sweep configs
│       ├── g3_modes/        # Non-blocking vs Blocking comparison
│       └── g4_sensitivity/  # CV_A and CV_S variance sensitivity
├── tests/
│   ├── __init__.py
│   └── test_workloads.py    # Unit tests for distributions and stream isolation
├── docs/
│   ├── experiments.md       # Analytical evaluation report for G2, G3, G4
│   └── user_manual.md       # This document
├── results/                 # Experiment output artifacts
│   ├── baseline/            # Baseline CSVs and summary JSON
│   ├── param_sweeps/        # OFAT sweep results
│   ├── g3_modes/            # Non-blocking vs Blocking results
│   ├── g4_sensitivity/      # Variance sensitivity results
│   └── figures/             # Output PNG/PDF plots
├── Makefile                 # Unified execution interface
└── README.md                # Project documentation overview
```

---

## 3. Quick Start: One-Command Execution

To run unit tests, execute all experiment matrices, and generate all visualization plots in a single command:
```bash
make all-dev4
```

Individual commands:
```bash
# 1. Run unit tests
make test

# 2. Run baseline simulation
make baseline

# 3. Run complete experiment matrix (baseline, OFAT, G3, G4)
make experiments

# 4. Generate all visualization charts
make plots
```

---

## 4. Configuration Schema (`SimulationConfig`)

Configuration files are defined in JSON format under `experiments/configs/`. Example:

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
  "seeds": [42, 101, 2024, 303, 777],
  "metadata": {
    "description": "Baseline simulation scenario"
  }
}
```

### Parameter Reference:
- `rates`:
  - `lambda_rate`: Incoming arrival rate to Station 1 (req/s).
  - `mu1`: Front-end receiver service rate (req/s). Default: `500.0`.
  - `mu2`: Worker pool service rate (req/s). Default: `50.0`.
  - `mu3`: Database engine service rate (req/s). Default: `20.0`.
- `capacities`:
  - `c1`: Front-end receiver servers. Default: `1`.
  - `c2`: Worker pool thread/process count. Default: `4`.
  - `c3`: Database connection count. Default: `8`.
  - `K`: Worker queue limit. Integer or `null` for infinite queue. Default: `50`.
- `routing_p`: Probability that a request queries the database ($p$). Default: `0.4`.
- `variance`:
  - `cv_a`: Coefficient of variation for inter-arrivals ($1.0$ = Poisson, $2.0$ = Bursty).
  - `cv_s`: Coefficient of variation for service time ($0.0$ = Const, $0.5$ = Erlang-4, $1.0$ = Exp, $2.0$ = HyperExp).
- `mode`: `"non-blocking"` (workers yield on DB await) or `"blocking"` (workers hold thread).
- `seeds`: List of random integer seeds for multi-replication runs.

---

## 5. Output Data Formats

Each scenario execution produces:
1. `raw_results.csv`: Per-replication measurements including seed, simulated time, wall-clock time, response time $W$, $R_{95}$, throughput $X$, blocking probability $P_{\text{block}}$, and invariant verification errors.
2. `summary.csv`: Single-row tabular summary with sample means and 95% confidence interval half-widths.
3. `summary.json`: Comprehensive structured metadata including parameter dictionary, Git commit hash, timestamps, and per-metric confidence intervals.

---

## 6. Generated Visualization Figures

Plots are automatically exported to `results/figures/`:
- `fig_ofat_arrival_rates.png`: Mean Response Time $W$ and 95th Percentile $R_{95}$ vs. Arrival Rate $\lambda$ with 95% CI error bars.
- `fig_throughput_vs_lambda.png`: Throughput $X$ vs. Arrival Rate $\lambda$.
- `fig_ofat_worker_capacity.png`: Response Time $W$ vs. Worker Pool Threads $c_2$.
- `fig_g3_mode_comparison_time.png`: Response time comparison between Non-blocking and Blocking architectures.
- `fig_g3_mode_comparison_blocking.png`: Rejection probability comparison between Non-blocking and Blocking architectures.
- `fig_g4_variance_sensitivity.png`: Response time impact across $CV_A \in \{1, 2\}$ and $CV_S \in \{0, 0.5, 1, 2\}$.
