---
description: "Task list for Dev 4 Workload Generation, Experimentation Pipeline & Visualization"
---

# Tasks: Dev 4 Workload Generation, Experimentation Pipeline & Visualization

**Input**: Design documents from `specs/001-dev4-experiments-pipeline/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`)  
**Prerequisites**: `plan.md` (completed), `spec.md` (completed), `constitution.md` (ratified v1.0.0)

## Format: `[ID] [P?] [Story] Description`
- **[P]**: Can run in parallel (independent files)
- **[Story]**: Associated User Story (`US1` to `US6`)

---

## Phase 1: Setup & Environment Initialization

**Purpose**: Establish directories and shared baseline configurations for Dev 4.

- [x] T001 Initialize package directories (`websim/`, `experiments/configs/`, `tests/`, `results/`, `docs/`) with `__init__.py` files.
- [x] T002 [P] Create initial contract validation schemas and sample configuration in `experiments/configs/sample_config.json`.
- [x] T003 [P] Add root Makefile targets (`make test`, `make baseline`, `make experiments`, `make plots`) to support automated workflow execution.

---

## Phase 2: Foundational (Core Data Contracts & Mock Runner)

**Purpose**: Blocking prerequisites providing typed interfaces (`SimulationConfig`, `SimulationResult`) and an offline Mock Runner.

- [x] T004 Implement `SimulationConfig`, `SimulationResult`, and metric data structures in `experiments/contracts.py` per `data-model.md`.
- [x] T005 Implement offline `MockRunner` in `experiments/mock_runner.py` computing Jackson network formulas and synthetic variances to enable pipeline development independent of Dev 2.
- [x] T006 Implement theoretical invariant validation functions (Little's Law and flow balance) in `experiments/invariants.py`.

**Checkpoint**: Foundational contracts and Mock Runner ready; workload and runner development can proceed.

---

## Phase 3: User Story 1 - Workload Generation & Random Streams (Priority: P0) 🎯 MVP Core

**Goal**: Build stochastic workload generator with independent random streams for deterministic, Erlang-4, Exponential, and Hyperexponential distributions.  
**Independent Test**: Unit tests in `tests/test_workloads.py` pass 100% with empirical means and CV matching theory within $\pm 3\%$, and 100% reproducible sequences given identical seeds.

### Tests for User Story 1
- [x] T007 [P] [US1] Create unit tests in `tests/test_workloads.py` for Exponential ($CV=1$) and Deterministic ($CV=0$) distributions testing mean, variance, and seed reproducibility.
- [x] T008 [P] [US1] Create unit tests in `tests/test_workloads.py` for Erlang-4 ($CV=0.5$) and Hyperexponential-2 ($CV=2.0$) distributions testing statistical moments and balanced means.
- [x] T009 [P] [US1] Create unit tests in `tests/test_workloads.py` for multi-stream isolation (ensuring varying routing seed does not alter arrival sequence).

### Implementation for User Story 1
- [x] T010 [US1] Implement `WorkloadStream` and core distribution generators (`exponential`, `constant`, `erlang`, `hyperexponential`) in `websim/workloads.py`.
- [x] T011 [US1] Implement `WorkloadGenerator` class managing arrival, service, and routing random streams with seed management in `websim/workloads.py`.
- [x] T012 [US1] Run unit tests and verify 100% pass rate: `python3 -m unittest discover -s tests -p "test_*.py"`.

**Checkpoint**: Workload generator module complete, independently verified, and ready for integration.

---

## Phase 4: User Story 2 & 3 - Batch Runner, Statistical Aggregator & Baseline (Priority: P0)

**Goal**: Execute multi-seed simulation batches, validate theoretical invariants, export raw CSV and summary CSV/JSON with 95% confidence intervals, and execute baseline scenario.  
**Independent Test**: Run baseline scenario across 5 seeds; verify `results/baseline/raw_results.csv` and `results/baseline/summary.json` exist with valid metrics in ms.

### Implementation for User Stories 2 & 3
- [x] T013 [P] [US2] Implement statistical aggregation functions (mean, SD, Student's t 95% CI half-width) in `experiments/stats.py`.
- [x] T014 [US3] Create baseline scenario configuration in `experiments/configs/baseline.json` ($\lambda=90, \mu=(500,50,20), c=(1,4,8), K=50, p=0.4, 5\text{ seeds}$).
- [x] T015 [US3] Implement batch runner in `experiments/run_experiments.py` supporting config parsing, multi-seed iteration, mock/live runner dispatch, invariant checks, raw CSV export, and summary JSON/CSV export.
- [x] T016 [US3] Execute baseline experiment batch and verify outputs in `results/baseline/`.

**Checkpoint**: Batch runner operational, exports validated, baseline benchmarks established.

---

## Phase 5: User Story 4 - Parameter Sweeps & Comparative Studies (G2 – G4) (Priority: P1)

**Goal**: Automate One-Factor-At-A-Time (OFAT) parameter sweeps and comparative setups for G2, G3, and G4.  
**Independent Test**: Parameter sweep runner populates `results/param_sweeps/`, `results/g3_modes/`, and `results/g4_sensitivity/` with raw CSVs and summary JSONs.

### Implementation for User Story 4
- [x] T017 [P] [US4] Generate OFAT sweep configuration files in `experiments/configs/sweeps/` for $\lambda \in \{30, 60, 90, 105, 115\}$, $\mu_2 \in \{40, 50, 60\}$, $c_2 \in \{3, 4, 5, 6\}$, $K \in \{10, 20, 50, \infty\}$, and $p \in \{0.2, 0.4, 0.6\}$.
- [x] T018 [P] [US4] Generate G3 mode comparison configurations in `experiments/configs/g3_modes/` (non-blocking vs blocking across arrival rates).
- [x] T019 [P] [US4] Generate G4 sensitivity configurations in `experiments/configs/g4_sensitivity/` ($CV_A \in \{1, 2\}$, $CV_S \in \{0, 0.5, 1, 2\}$).
- [x] T020 [US4] Execute full experiment matrix via batch runner and verify completeness across all partitions.

**Checkpoint**: Complete experimental datasets available across baseline, OFAT, G3, and G4.

---

## Phase 6: User Story 5 - Automated Visualization & Analytical Report (Priority: P1)

**Goal**: Build automated plotting script with millisecond conversion, error bars (95% CI), and complete analytical report answering G2, G3, and G4.  
**Independent Test**: Running `python3 -m experiments.plots` produces all publication-quality PNG figures in `results/figures/` without warning/error.

### Implementation for User Story 5
- [x] T021 [US5] Implement plotting pipeline in `experiments/plots.py` reading summary CSVs, converting seconds to ms, rendering $W, R_{95}, X, P_{\text{block}}$ curves with 95% CI error bars, and exporting to `results/figures/`.
- [x] T022 [US5] Generate comparison plots for G3 (non-blocking vs blocking) and sensitivity plots for G4 ($CV_A, CV_S$).
- [x] T023 [US5] Author comprehensive experimental analysis in `docs/experiments.md` detailing workload methodology, G2 minimum configuration table ($R \le 100$ ms, $P_{\text{block}} \le 1\%$), G3 quantitative assessment, and G4 sensitivity findings.

**Checkpoint**: Visualizations and analytical report finalized and compliant with Phase 2 requirements.

---

## Phase 7: User Story 6 - User Manual, Audit & Clean Packaging (Priority: P1)

**Goal**: Provide clear execution manual, audit all deliverables against Dev 4 Checklist, and verify one-command reproduction in clean directory.  
**Independent Test**: Extraction of archive and running `make experiments && make plots` completes with zero errors in a clean Python environment.

### Implementation for User Story 6
- [x] T024 [P] [US6] Author comprehensive user manual in `docs/user_manual.md` documenting installation, configuration schema, CLI arguments, and reproduction commands.
- [x] T025 [P] [US6] Update root `README.md` to incorporate Phase 2 Dev 4 documentation, test commands, and architecture diagrams.
- [x] T026 [US6] Run full audit against `Checklist_Dev4_Phase2_SPE-L01.docx` acceptance criteria, verifying all 5 checkboxes pass.
- [x] T027 [US6] Execute packaging script to generate `Spe-Ass-final-SPE-L01.zip` and verify clean extraction and execution.

---

## Dependencies & Execution Order

```text
Phase 1 (Setup)
    │
    ▼
Phase 2 (Foundational: Contracts & MockRunner)
    │
    ├─────────────────────────────┐
    ▼                             ▼
Phase 3 (US1: Workloads & Tests) Phase 4 (US2 & US3: Batch Runner & Baseline)
    │                             │
    └──────────────┬──────────────┘
                   ▼
Phase 5 (US4: OFAT Sweeps, G3 & G4 Matrix)
                   │
                   ▼
Phase 6 (US5: Plots & Analytical Report)
                   │
                   ▼
Phase 7 (US6: User Manual & Final Packaging Audit)
```
