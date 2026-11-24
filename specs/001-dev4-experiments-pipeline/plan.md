# Implementation Plan: Dev 4 Workload Generation, Experimentation Pipeline & Visualization

**Branch**: `001-dev4-experiments-pipeline` | **Date**: 2026-11-24 | **Spec**: [spec.md](file:///mnt/Storage/Projects/SPE_assignment/specs/001-dev4-experiments-pipeline/spec.md)

**Input**: Feature specification from `specs/001-dev4-experiments-pipeline/spec.md`

---

## Summary

Build the end-to-end experimental evaluation pipeline for the CO3007 Phase 2 Asynchronous Web Server simulation project. The technical approach encompasses:
1. Mathematical workload generators (`websim/workloads.py`) with independent random streams for deterministic, Erlang-4, Exponential, and Hyperexponential distributions.
2. Formal data contracts (`SimulationConfig` and `SimulationResult`) and an offline Mock Runner.
3. Multi-seed batch runner (`experiments/run_experiments.py`) producing raw CSV metrics and summary CSV/JSON with 95% confidence intervals and theoretical invariant checks.
4. Parameter sweep configurations (OFAT) and comparative setups addressing research questions G2, G3, and G4.
5. Automated visualization script (`experiments/plots.py`) rendering graphs with millisecond conversion and CI error bars.
6. Documentation (`docs/experiments.md`, `docs/user_manual.md`) and one-command execution via `Makefile`.

---

## Technical Context

**Language/Version**: Python 3.10+ (Standard Library `random`, `math`, `dataclasses`, `json`, `csv`, `pathlib`)  
**Primary Dependencies**: `numpy`, `scipy` (statistical moments, Student's t CI), `matplotlib` (publication plots)  
**Storage**: CSV and JSON flat files under `results/`  
**Testing**: Python `unittest` (`tests/test_workloads.py`)  
**Target Platform**: Linux (Ubuntu/Debian / POSIX environments)  
**Project Type**: Simulation framework extension & experimental analytics pipeline  
**Performance Goals**: Generate 100,000 workload events in < 0.5s; batch run 5-seed baseline in < 15s  
**Constraints**: Invariant error (Little's Law and flow balance) < 5%; execution 100% reproducible per seed  
**Scale/Scope**: 1 Baseline + 12 OFAT parameter points + 2 Mode comparison points + 8 Variance points = ~23 experiment configurations $\times 5$ seeds = 115 simulation runs  

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle / Gate | Status | Evidence / Implementation Plan |
|---|---|---|
| **I. Random Stream Separation & Exact Reproducibility** | **PASS** | `WorkloadGenerator` derives 3 isolated RNG streams (`arrival`, `service`, `routing`) from master seed. |
| **II. Contract-Driven & Mock-First Integration** | **PASS** | Defined typed `SimulationConfig` and `SimulationResult` schemas; offline `MockRunner` created before Dev 2 integration. Core `bkitevsim/` left untouched. |
| **III. Standardized Units & Theoretical Invariants** | **PASS** | Internal clocks/configs use seconds (s); summary outputs/plots convert to milliseconds (ms). Every run validates $L = \lambda W$ and $X = \lambda(1 - P_{\text{block}})$. |
| **IV. Structured Experimentation & Scientific Comparison** | **PASS** | Strictly OFAT sweeps and comparative matrices for G2, G3, G4. Full metadata (seed, git hash, timestamp, parameters) stored per run. |
| **V. Test-First Quality Gates & Deliverable Audit** | **PASS** | Comprehensive unit tests in `tests/test_workloads.py` checking $\mathbb{E}[X]$, $CV$, and seed reproducibility. One-line `Makefile` execution. |

---

## Project Structure

### Documentation (this feature)

```text
specs/001-dev4-experiments-pipeline/
├── plan.md              # Implementation Plan
├── research.md          # Mathematical formulas, distributions & RNG isolation
├── data-model.md        # Python dataclass contracts and schemas
├── quickstart.md        # Execution guide for experiments and plots
├── contracts/
│   └── simulation_contract.json # JSON Schema definition for Dev 2 <-> Dev 4
└── checklists/
    └── requirements.md  # Specification quality checklist
```

### Source Code (repository root)

```text
websim/
├── __init__.py
└── workloads.py         # Workload generators (Exp, Const, Erlang-4, HyperExp, Bursty)

experiments/
├── __init__.py
├── mock_runner.py       # Offline mock simulation runner
├── run_experiments.py   # Multi-seed batch runner & statistical aggregator
├── plots.py             # Automated graph generation (ms units, 95% CI)
└── configs/
    ├── sample_config.json
    ├── baseline.json    # Default baseline configuration
    ├── sweeps/          # OFAT configurations (lambda, mu2, c2, K, p)
    ├── g3_modes/        # Non-blocking vs Blocking comparison
    └── g4_sensitivity/  # CV_A and CV_S sensitivity configurations

tests/
├── __init__.py
└── test_workloads.py    # Unit tests for statistical moments and seed reproducibility

docs/
├── experiments.md       # Analytical evaluation report for G2, G3, G4
└── user_manual.md       # User guide and reproduction instructions

results/
├── baseline/            # Baseline CSV and summary JSON
├── param_sweeps/        # OFAT sweep results
├── g3_modes/            # G3 comparison results
├── g4_sensitivity/      # G4 sensitivity results
└── figures/             # Output PNG/PDF plots
```

**Structure Decision**: Clean modular architecture separating workload models (`websim/`), experiment orchestration (`experiments/`), testing (`tests/`), documentation (`docs/`), and artifacts (`results/`), strictly preserving `bkitevsim/`.

---

## Complexity Tracking

*No violations of project constitution or engineering principles.*
