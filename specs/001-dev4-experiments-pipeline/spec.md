# Feature Specification: Dev 4 Workload Generation, Experimentation Pipeline, and Performance Visualization

**Feature Branch**: `001-dev4-experiments-pipeline`  
**Created**: 2026-11-24  
**Status**: Ready  
**Input**: User description: "Workload generator, experiment pipeline, and performance visualization for Asynchronous Web Server Simulation (CO3007 Phase 2 SPE-L01)"

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Workload Generation with Independent Random Streams (Priority: P0)

As an experimental researcher, I need synthetic workload generators that produce inter-arrival times, service times, and routing decisions from dedicated, independent random streams, so that each stochastic factor can be controlled, verified, and reproduced 100% deterministically.

**Why this priority**: Without correct, independent, and reproducible random streams, simulation results cannot be trusted or verified against queuing theory (G1, G4).

**Independent Test**: Can be validated via unit tests generating 50,000+ samples from fixed seeds, verifying statistical moments ($\mathbb{E}[X]$, $CV$) match theory within 5% tolerance, and two runs with identical seeds yield identical sequences.

**Acceptance Scenarios**:
1. **Given** a seed and mean rate $\lambda$ or $\mu$, **When** sampling from exponential distribution ($CV=1$), **Then** the empirical mean converges to $1/\text{rate}$ and empirical $CV \approx 1.0$.
2. **Given** $CV_S \in \{0, 0.5, 1, 2\}$, **When** service generator is sampled, **Then** samples exhibit deterministic ($CV=0$), Erlang-4 ($CV=0.5$), Exponential ($CV=1$), or Hyperexponential ($CV=2$) characteristics.
3. **Given** independent streams for arrival, service, and routing, **When** altering the routing seed, **Then** arrival and service sample sequences remain completely unchanged.

---

### User Story 2 - Contract-Driven Simulation Pipeline & Mock Runner (Priority: P0)

As a pipeline developer (Dev 4), I need a standardized configuration (`SimulationConfig`) and result schema (`SimulationResult`), coupled with a Mock Runner, so that I can build, test, and validate the batch experiment pipeline independently before integration with the core network runner (Dev 2).

**Why this priority**: Decouples Dev 4 from Dev 2's implementation timeline, preventing integration bottlenecks and ensuring clean interface contracts.

**Independent Test**: Can be executed against the Mock Runner to produce valid raw metrics, summary statistics, and files without requiring live simulation execution.

**Acceptance Scenarios**:
1. **Given** a valid `SimulationConfig` JSON file, **When** passed to the runner, **Then** the runner parses and executes all specified parameters ($\lambda, \mu, c, K, p, \text{mode}, \text{seeds}$).
2. **Given** execution completion, **Then** the output conforms to `SimulationResult` schema containing all metrics ($W, W_q, R_{95}, L, L_q, X, P_{\text{block}}$) and metadata.
3. **Given** an invalid or incomplete config, **When** parsed, **Then** clear descriptive validation errors are raised.

---

### User Story 3 - Multi-Seed Batch Runner & Statistical Aggregation (Priority: P0)

As a performance analyst, I need a batch runner that executes multiple replications across diverse random seeds and computes aggregated summary statistics (mean, standard deviation, 95% confidence intervals), so that experimental variability is quantified scientifically.

**Why this priority**: Single-run simulation results are susceptible to stochastic noise; confidence intervals are required for academic validity (G2, G3).

**Independent Test**: Execute baseline configuration across 5+ seeds; verify raw CSV contains individual seed records and summary CSV/JSON contains mean, SD, and 95% CI.

**Acceptance Scenarios**:
1. **Given** a baseline configuration and a list of 5 seeds, **When** the batch runner executes, **Then** 5 individual simulation runs are performed and recorded.
2. **Given** raw metric outputs, **When** aggregation runs, **Then** 95% confidence intervals are computed using Student's t-distribution or standard normal approximation.
3. **Given** each run, **Then** Little's Law ($L = \lambda W$) and flow balance ($X = \lambda(1 - P_{\text{block}})$) are verified as internal sanity checks.

---

### User Story 4 - Parameter Sweeps & Comparative Studies (Priority: P1)

As a performance evaluator, I need automated test matrices executing One-Factor-At-A-Time (OFAT) sweeps across arrival rates, worker counts, buffer sizes, routing probabilities, architectural modes (G3), and variance levels (G4).

**Why this priority**: Required to answer research questions G2 (minimum $c_2, K$), G3 (non-blocking vs blocking), and G4 (sensitivity to bursty traffic and high variance).

**Independent Test**: Run parameter sweep scripts to generate complete dataset partitions under `results/param_sweeps/`, `results/g3_modes/`, and `results/g4_sensitivity/`.

**Acceptance Scenarios**:
1. **Given** $\lambda \in \{30, 60, 90, 105, 115\}$ req/s, **When** OFAT sweep executes, **Then** system response time and blocking metrics demonstrate saturation behavior.
2. **Given** mode comparison across non-blocking vs blocking, **When** load increases, **Then** blocking mode exhibits earlier saturation and higher queuing delays as predicted theoretically.
3. **Given** $CV_A = 2$ (bursty) and $CV_S = 2$ (hyperexponential), **When** evaluated against baseline, **Then** queuing delays and blocking probabilities increase noticeably compared to Poisson/exponential assumptions.

---

### User Story 5 - Automated Plotting & Analytical Reporting (Priority: P1)

As a course instructor or team member, I need an automated plotting script that generates publication-quality figures with millisecond units, legends, and 95% CI error bars, alongside an analytical report (`docs/experiments.md`).

**Why this priority**: Visualizations and analytical write-ups are primary evaluation deliverables for Phase 2.

**Independent Test**: Execute `python3 -m experiments.plots` and verify PNG/PDF figures are generated in `results/figures/` with correct labels and no visual glitches.

**Acceptance Scenarios**:
1. **Given** summary CSV results, **When** plotting script executes, **Then** curves for $W$, $R_{95}$, $X$, and $P_{\text{block}}$ are rendered against $\lambda$, $c_2$, and $K$.
2. **Given** time-based metrics, **When** plotted or tabulated, **Then** all values are presented in milliseconds (ms) with explicit unit labels.
3. **Given** `docs/experiments.md`, **When** reviewed, **Then** it clearly states the minimum configuration $(c_2, K)$ achieving $R \le 100$ ms and $P_{\text{block}} \le 1\%$ at peak load.

---

### User Story 6 - User Manual & Clean-Room Packaging (Priority: P1)

As an evaluator, I need comprehensive user documentation (`docs/user_manual.md`, `README.md`) and a single command to reproduce the entire experiment pipeline in a fresh environment.

**Why this priority**: Mandated deliverable criterion for grading and project submission.

**Independent Test**: Extract deliverable zip file to a temporary directory and execute `make test` and `make experiments` without path or missing package errors.

**Acceptance Scenarios**:
1. **Given** a clean environment with dependencies installed, **When** executing the unified reproduction command, **Then** all workloads, tests, experiments, and plots execute sequentially to completion.
2. **Given** the final zip archive `Spe-Ass-final-SPE-L01.zip`, **When** extracted and inspected, **Then** all required directories, source files, reports, and data files are present.

---

## Edge Cases

- **Heavy Traffic / Saturation ($\lambda \ge c_2 \mu_2$ or $\lambda(1 + p) \ge c_3 \mu_3$)**: Ensure the runner does not hang indefinitely; verify buffer limit $K$ forces request drops ($P_{\text{block}} > 0$) to keep the system stable.
- **Extreme Variance Values**:
  - $CV_S = 0$ (Constant/Deterministic service): Inter-event spacing must be identical without floating-point precision collapse.
  - $CV_S = 2$ (Hyperexponential): Parameter fitting ($p_1, \mu_a, \mu_b$) must produce positive, valid rates and non-negative timestamps.
  - $CV_A = 2$ (Bursty arrivals): Two-phase hyperexponential or batch Markovian arrival must preserve the overall mean arrival rate $\lambda$.
- **Zero or Near-Zero Duration**: Configurations with zero warm-up or duration must be validated and rejected early.
- **Empty / Single Seed Execution**: If only 1 seed is provided, standard deviation and CI calculation must gracefully degrade (e.g., $SD = 0$, $CI = [\text{mean}, \text{mean}]$) without division-by-zero errors.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide workload generation classes for exponential, deterministic ($CV=0$), Erlang-k ($CV=1/\sqrt{k}$), and hyperexponential ($CV > 1$) distributions.
- **FR-002**: Workload generators MUST encapsulate independent `random.Random` (or NumPy `Generator`) instances for arrival times, service durations, and routing decisions.
- **FR-003**: Workload generators MUST be fully reproducible, returning bitwise identical sample sequences when initialized with identical seed values.
- **FR-004**: System MUST define typed data schemas `SimulationConfig` and `SimulationResult` using Python dataclasses or Pydantic models.
- **FR-005**: All internal configuration and simulation timing MUST use seconds (s) as the fundamental time unit.
- **FR-006**: System MUST provide a Mock Runner capable of synthesizing valid `SimulationResult` payloads to allow offline pipeline verification.
- **FR-007**: System MUST provide an experiment batch runner (`experiments/run_experiments.py`) that reads configuration files, manages multi-seed executions, and logs progress.
- **FR-008**: The batch runner MUST export raw per-run results to CSV and aggregate summary statistics (mean, SD, 95% CI) to summary CSV and JSON files.
- **FR-009**: Output exports MUST convert all time metrics from seconds (s) to milliseconds (ms) for reporting and plotting.
- **FR-010**: Every experiment result file MUST store complete provenance metadata (commit hash, execution timestamp, seeds, warm-up length, simulation horizon, and configuration parameters).
- **FR-011**: System MUST supply configuration templates for Baseline ($\lambda=90, \mu=(500,50,20), c=(1,4,8), K=50, p=0.4$), One-Factor-At-A-Time sweeps, G3 mode comparisons, and G4 sensitivity tests.
- **FR-012**: System MUST provide unit tests (`tests/test_workloads.py`) verifying mean, variance, CV, and seed reproducibility for all workload distributions.
- **FR-013**: System MUST provide an automated plotting module (`experiments/plots.py`) rendering $W, R_{95}, X, P_{\text{block}}$ curves with error bars and clear legends.
- **FR-014**: System MUST supply analytical documentation in `docs/experiments.md` detailing experimental methodology, G2 configuration selection, G3 mode comparisons, and G4 sensitivity findings.
- **FR-015**: System MUST provide `docs/user_manual.md` and Makefile targets allowing one-command reproduction of all experiments and figures.

---

### Key Entities

- **SimulationConfig**: Defines full scenario parameters including rates ($\lambda, \mu_1, \mu_2, \mu_3$), capacities ($c_1, c_2, c_3, K$), routing probability $p$, execution mode (`non-blocking` vs `blocking`), warm-up time, run duration, and random seeds.
- **SimulationResult**: Encapsulates observed performance metrics for a single replication: mean response time $W$, 95th percentile response time $R_{95}$, waiting time $W_q$, queue lengths ($L, L_q$), throughput $X$, and blocking probability $P_{\text{block}}$.
- **ExperimentSummary**: Aggregated statistical metrics across replications for a parameter set: sample mean, standard deviation, and 95% confidence interval half-width for each tracked metric.
- **WorkloadStream**: Object encapsulating a dedicated random number generator instance, ensuring isolation between arrival, service, and routing random streams.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% test pass rate on `tests/test_workloads.py` across all distribution modes and seed reproducibility checks.
- **SC-002**: Empirical mean of generated workload distributions must match theoretical expectation within $\pm 3\%$ for $N = 100,000$ samples.
- **SC-003**: Multi-seed batch runner successfully executes all baseline and parameter sweep matrices, outputting valid CSV and JSON summaries without human intervention.
- **SC-004**: Little's Law error $|L - \lambda_{\text{eff}} W| / L$ and throughput conservation error $|X - \lambda(1 - P_{\text{block}})| / X$ must be $< 5\%$ in steady-state simulation runs.
- **SC-005**: All output charts and tables explicitly display time in milliseconds (ms) with 95% confidence intervals indicated.
- **SC-006**: Clean extraction and one-command execution (`make experiments && make plots`) completes without import, path, or runtime errors in a clean Python 3.10+ environment.

---

## Assumptions

- Internal simulation clock and rate parameters are expressed in seconds ($s$) and rates in requests per second ($req/s$).
- Base simulation engine `bkitevsim` supports event scheduling and coroutine-based execution as verified in existing demo scenarios.
- Dev 2's network simulation runner will implement the agreed `SimulationConfig` $\to$ `SimulationResult` callable interface.
- Database access probability $p = 0.6$ is only tested at $\lambda = 60$ req/s due to the theoretical database capacity bottleneck ($\mu_3 c_3 / p = 160 / 0.6 \approx 266$ req/s, but worker throughput limit restricts it).
- Python standard library along with standard scientific libraries (`numpy`, `scipy`, `matplotlib`) are permitted and available in the execution environment.
