# BkSys - BkiTevSim Simulation Framework & Phase 2 Web Server Simulation

**BkiTevSim - System Performance Evaluation Simulation for Course CO3007 (HCMC University of Technology, VNU-HCM)**  
**Project**: Asynchronous Web Server Simulation (M/M/1 → M/M/4/50 ⇄ M/M/8)  
**Team**: SPE-L01-001 | **Role**: Dev 4 (Workloads, Experiments Pipeline, Visualization & User Manual)

---

## 1. Overview

BkitEvsim is a discrete-event simulation (DES) framework providing synchronous and coroutine-based parallel discrete-event simulation (PDES) capabilities. In Phase 2, the framework is extended to model an asynchronous web server consisting of:
1. **Station 1 (Receiver)**: $M/M/1$ socket listener ($\mu_1 = 500$ req/s).
2. **Station 2 (Worker Pool)**: $M/M/c_2/K$ finite capacity worker pool ($c_2 = 4, K = 50, \mu_2 = 50$ req/s).
3. **Station 3 (Database Engine)**: $M/M/c_3$ connection pool ($c_3 = 8, \mu_3 = 20$ req/s, $p = 0.4$).

---

## 2. Phase 2 Dev 4 Execution Commands

Dev 4 provides a unified Makefile interface to test, run, and visualize the entire simulation experiment pipeline:

```bash
# 1. Run unit tests for workload distributions and RNG isolation
make test

# 2. Run baseline simulation experiment (5 seeds, lambda = 90 req/s)
make baseline

# 3. Run complete experiment matrix (baseline, OFAT sweeps, G3 mode comparison, G4 sensitivity)
make experiments

# 4. Generate publication-ready figures with 95% CI error bars
make plots

# 5. One-command complete execution (test + experiments + plots)
make all-dev4
```

---

## 3. Core Modules & Deliverables

- **`websim/workloads.py`**: Synthetic workload generation supporting Exponential ($CV=1$), Deterministic ($CV=0$), Erlang-4 ($CV=0.5$), and Hyperexponential ($CV=2$) with isolated pseudo-random streams for arrival, service, and routing.
- **`experiments/contracts.py`**: Formal typed data schemas (`SimulationConfig` and `SimulationResult`).
- **`experiments/invariants.py`**: Theoretical invariant verification (Little's Law $L = X \cdot W$ and Flow Balance $X = \lambda(1 - P_{\text{block}})$).
- **`experiments/mock_runner.py`**: High-fidelity offline mock runner enabling independent pipeline testing before core integration.
- **`experiments/run_experiments.py`**: Multi-seed batch runner exporting raw CSVs and aggregated summary CSV/JSON files.
- **`experiments/plots.py`**: Automated scientific chart generator with native PyCairo vector rendering and millisecond unit conversions.
- **`docs/experiments.md`**: In-depth analytical evaluation report addressing research questions G2 (capacity planning), G3 (non-blocking vs blocking), and G4 (bursty traffic sensitivity).
- **`docs/user_manual.md`**: Complete user manual and operator guide.

---

## 4. Documentation Links

- [Dev 4 Implementation Plan](file:///mnt/Storage/Projects/SPE_assignment/specs/001-dev4-experiments-pipeline/plan.md)
- [Dev 4 Tasks Breakdown](file:///mnt/Storage/Projects/SPE_assignment/specs/001-dev4-experiments-pipeline/tasks.md)
- [Analytical Evaluation Report (G2–G4)](file:///mnt/Storage/Projects/SPE_assignment/docs/experiments.md)
- [User Manual](file:///mnt/Storage/Projects/SPE_assignment/docs/user_manual.md)
- [Project Constitution](file:///mnt/Storage/Projects/SPE_assignment/.specify/memory/constitution.md)

---

## 5. Sample Apps (Framework Core)

```bash
# Coroutine network simulation
make scenario-coroutine

# Distributed sequential dispatcher
make app-distributed

# Synchronous sequential app
make app-synchronous
```

---

## 6. License

This project is licensed under the terms specified in [LICENSE](LICENSE) - educational use only for course CO3007 at HCMC University of Technology (VNU-HCM).

**Copyright (C) 2026 pdnguyen of HCMC University of Technology VNU-HCM**
*BkitEvsim - System Performance Evaluation Simulation for Course CO3007*
