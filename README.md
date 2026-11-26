# BkSys - BkiTevSim Simulation Framework & Phase 2 Web Server Simulation

**BkiTevSim - System Performance Evaluation Simulation for Course CO3007 (HCMC University of Technology, VNU-HCM)**  
**Project**: Asynchronous Web Server Simulation ($M/M/1 \rightarrow M/M/4/50 \rightleftarrows M/M/8$)  
**Team**: SPE-L01 (Dev 1–4 Integrated on `bkitevsim`)

---

## 1. Overview

`bkitevsim` is a discrete-event simulation (DES) framework providing synchronous and coroutine-based simulation capabilities. In Phase 2, the framework is extended via `websim/` and `experiments/` to model and evaluate an asynchronous web server:
1. **Q1 (Receiver / Event Loop)**: $M/M/1$ ($\mu_1 = 500\text{ req/s}$).
2. **Q2 (Worker Pool)**: $M/M/c_2/K$ ($c_2 = 4, K = 50, \mu_2 = 50\text{ req/s}$), supporting both **non-blocking** (worker released on DB await) and **blocking** (worker held through DB query) modes.
3. **Q3 (Database Connection Pool)**: $M/M/c_3$ ($c_3 = 8, \mu_3 = 20\text{ req/s}$, query probability $p = 0.4$).

---

## 2. Quick Execution Commands

All core simulations, verification checks, unit tests, and chart generation (`PurePngChart`) run on **Python 3.10–3.12 standard library** with no mandatory external installs (see [requirements.txt](requirements.txt) for optional `pytest` / `matplotlib`):

```bash
# 1. Run unittest suites (works out of the box on Python stdlib; uses pytest if installed)
make test

# 2. Run G1 verification (6 single-queue models + open Jackson network)
make verification

# 3. Run baseline DES experiment (5 seeds, lambda = 90 req/s)
make baseline

# 4. Run full experiment matrix (baseline, OFAT sweeps, G3 modes, G4 sensitivity)
make experiments

# 5. Generate PNG charts under results/figures/ (95% CI, ms / %)
make plots

# 6. Full pipeline (test + experiments + plots)
make all-dev4
```

Equivalent direct Python CLI commands (Windows / Linux):
```bash
python -m unittest tests.test_network tests.test_metrics tests.test_workloads tests.test_theory_crosscheck -v
python -m experiments.verification --long
python -m experiments.run_experiments --all
python -m experiments.plots
```

---

## 3. Core Modules & Deliverables

- **Queue Engine & Single-Queue Models (`websim/`)**:
  - [websim/events.py](websim/events.py): Locked `EventType` hook names.
  - [websim/queue_station.py](websim/queue_station.py): Reusable FIFO `QueueStation(c, K)` covering all 6 mandatory models (`M/M/1`, `M/M/1/K`, `M/M/inf`, `M/M/n/n`, `M/M/c`, `M/M/c/K`) and `hold`/`overflow` resume policy.
  - [websim/bkitevsim_adapter.py](websim/bkitevsim_adapter.py) & [websim/single_queue_runner.py](websim/single_queue_runner.py): `bkitevsim` synchronous/coroutine adapters and CLI single-queue runner.
- **Unified Web Server Network (`websim/`)**:
  - [websim/request.py](websim/request.py): `Request` & `VisitRecord` lifecycle tracking in seconds (`s`).
  - [websim/web_server.py](websim/web_server.py): `WebServerSim` on `bkitevsim` (`Sequential` & `Coroutine` LPs) integrating `QueueStation`, `WorkloadGenerator`, and `MetricsCollector` for both `non-blocking` and `blocking` modes.
  - [websim/network_runner.py](websim/network_runner.py): `run_simulation(config, seed) -> SimulationResult` and `run_experiment(...)` CLI runner.
- **Metrics, Theory & Verification (`websim/` & `experiments/`)**:
  - [websim/metrics.py](websim/metrics.py): `MetricsCollector` (8 metrics, time-weighted `L`/`Lq`/`U`, warm-up clipping, Student's $t$ 95% CI, conservation checks).
  - [websim/theory.py](websim/theory.py): Analytical queueing formulas for 6 single-queue models + open Jackson network solver.
  - [experiments/verification.py](experiments/verification.py) & [experiments/theory_crosscheck.py](experiments/theory_crosscheck.py): G1 verification tables and Jackson cross-check helper.
- **Workloads, Batch Pipeline & Plotting (`websim/` & `experiments/`)**:
  - [websim/workloads.py](websim/workloads.py): `WorkloadGenerator` with 3 isolated streams (`arrival`, `service`, `routing`) supporting $CV_A, CV_S \in \{0, 0.5, 1, 2\}$.
  - [experiments/contracts.py](experiments/contracts.py), [experiments/invariants.py](experiments/invariants.py), [experiments/stats.py](experiments/stats.py), [experiments/run_experiments.py](experiments/run_experiments.py), [experiments/mock_runner.py](experiments/mock_runner.py), [experiments/plots.py](experiments/plots.py).

---

## 4. Documentation Links

- [System Architecture & Class Diagrams](docs/architecture.md)
- [Analytical Evaluation Report (G1–G4)](docs/experiments.md)
- [G1 Verification Summary](results/verification/verification_summary.md)
- [User Manual & Operator Guide](docs/user_manual.md)

---

## 5. Sample Apps (Framework Core)

```bash
make scenario-coroutine
make app-distributed
make app-synchronous
```

---

## 6. License

This project is licensed under the terms specified in [LICENSE](LICENSE) - educational use only for course CO3007 at HCMC University of Technology (VNU-HCM).

**Copyright (C) 2026 pdnguyen of HCMC University of Technology VNU-HCM**  
*BkitEvsim - System Performance Evaluation Simulation for Course CO3007*
