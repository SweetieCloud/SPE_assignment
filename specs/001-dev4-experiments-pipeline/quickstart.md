# Quickstart: Dev 4 Workload, Experiments, and Visualization Pipeline

This guide outlines how to execute tests, run baseline simulations, execute parameter sweeps, and generate analysis figures.

---

## 1. Setup & Dependencies

Ensure Python 3.10+ is available with scientific libraries:
```bash
python3 -m pip install numpy scipy matplotlib
```

---

## 2. Running Unit Tests

To verify workload distribution accuracy ($\mathbb{E}[X]$, $CV$) and deterministic seed reproducibility:
```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## 3. Running Simulations

### 3.1. Baseline Run
Run the baseline experiment ($\lambda=90$, $\mu=(500,50,20)$, $c=(1,4,8)$, $K=50$, $p=0.4$) across 5 seeds:
```bash
python3 -m experiments.run_experiments --config experiments/configs/baseline.json
```
Results will be exported to:
- Raw metrics: `results/baseline/raw_results.csv`
- Aggregated summary: `results/baseline/summary.json` and `results/baseline/summary.csv`

### 3.2. Parameter Sweeps (One-Factor-At-A-Time)
Run sweeps across arrival rates $\lambda \in \{30, 60, 90, 105, 115\}$, workers $c_2 \in \{3, 4, 5, 6\}$, and queue limits $K \in \{10, 20, 50, \infty\}$:
```bash
python3 -m experiments.run_experiments --config-dir experiments/configs/sweeps/
```

### 3.3. Comparative Scenarios (G3 & G4)
- **G3 Mode Comparison** (Non-blocking vs Blocking):
  ```bash
  python3 -m experiments.run_experiments --config experiments/configs/g3_mode_comparison.json
  ```
- **G4 Variance Sensitivity** ($CV_A \in \{1, 2\}$, $CV_S \in \{0, 0.5, 1, 2\}$):
  ```bash
  python3 -m experiments.run_experiments --config experiments/configs/g4_sensitivity.json
  ```

---

## 4. Generating Visualization Figures

Generate all publication-ready plots with millisecond conversion and 95% confidence intervals:
```bash
python3 -m experiments.plots --results-dir results/ --output-dir results/figures/
```
Generated figures include:
- `results/figures/fig_baseline_convergence.png`
- `results/figures/fig_ofat_arrival_rates.png`
- `results/figures/fig_ofat_worker_capacity.png`
- `results/figures/fig_g3_mode_comparison.png`
- `results/figures/fig_g4_variance_sensitivity.png`

---

## 5. One-Command Master Execution

To run the complete verification suite, all experiments, and plot generation from scratch:
```bash
make experiments
```
