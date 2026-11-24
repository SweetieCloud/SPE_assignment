# Experimental Performance Evaluation Report: Asynchronous Web Server Simulation

**Course**: CO3007 - System Performance Evaluation (Phase 2)  
**Team**: SPE-L01-001  
**Role Owner**: Dev 4 (Workloads, Experiments Pipeline, Visualization & User Manual)  
**Date**: November 2026  

---

## 0. G1 Verification Cross-Reference (Dev 3)

> [!NOTE]
> Dev 3 completed analytical verification (G1) of six single-queue models and the open Jackson
> network. Results are stored in `results/verification/`. Dev 4's experiment pipeline cross-checks
> every replication run against these theoretical predictions via
> `experiments/theory_crosscheck.py`.

### G1 Summary — Six Single-Queue Models (selected rows)

| Model | $\rho$ / $a$ | $W$ sim (ms) | $W$ theo (ms) | Rel err | Conservation |
|---|---|---:|---:|---:|:---:|
| $M/M/1$ | 0.50 | 39.92 | 40.00 | 0.20% | PASS |
| $M/M/1$ | 0.90 | 170.37 | 200.00 | 14.81% | PASS |
| $M/M/c$ ($c=4$) | 0.80 | 35.11 | 34.91 | 0.57% | PASS |
| $M/M/c/K$ ($c=4,K=20$) | 0.90 | 44.57 | 43.90 | 1.54% | PASS |

### G1 Summary — Open Jackson Network ($\lambda = 90$ req/s, $p = 0.4$)

| Station | $W$ sim (ms) | $W$ theo (ms) | $U$ sim (%) | $U$ theo (%) |
|---|---:|---:|---:|---:|
| Q1 ($M/M/1$) | 2.42 | 2.44 | 17.94% | 18.00% |
| Q2 ($M/M/4$) | 30.28 | 30.19 | 74.72% | 75.00% |
| Q3 ($M/M/8$) | 50.20 | 50.13 | 37.42% | 37.50% |
| **System** | **86.15** | **86.17** | — | — |

> [!IMPORTANT]
> The system-level theoretical value **$W_{\text{theo}} = 86.17\text{ ms}$** is used as the reference for all
> Dev 4 baseline comparisons. See `websim/theory.py::web_server_jackson_theory()` and
> `results/verification/verification_summary.md` for the full G1 tables.

### Invariant Alignment (Dev 3 $\leftrightarrow$ Dev 4)

Both `websim/metrics.py::check_conservation()` (Dev 3) and `experiments/invariants.py` (Dev 4)
enforce **identical thresholds** ($5\%$ relative tolerance) for:

| Invariant | Formula | Threshold |
|---|---|---|
| **Little's Law** | $\lvert L - X \cdot W \rvert / L \le 5\%$ | $5\%$ rel err |
| **Flow Conservation** | $\lvert X - \lambda(1 - P_{\text{block}}) \rvert / X \le 5\%$ | $5\%$ rel err |

This is verified automatically in `tests/test_theory_crosscheck.py` (6 tests).

---

## 1. Experimental Methodology & Workload Architecture

### 1.1. Simulation Environment & Invariant Validation
All experiments execute on the live discrete-event simulation engine (`websim/web_server.py::WebServerSim` bridged via `experiments/live_runner.py::LiveRunner`), modelling an asynchronous web server as an open queueing network with feedback:
- **Station 1 (Receiver / Socket)**: $M/M/1$, service rate $\mu_1 = 500$ req/s ($2.0$ ms).
- **Station 2 (Worker Pool)**: $M/M/c_2/K$, default $c_2 = 4$, service rate $\mu_2 = 50$ req/s ($20.0$ ms), finite reservation limit $K = 50$ spanning the $Q_2 \leftrightarrow Q_3$ zone (HTTP 503 applies only to new admissions).
- **Station 3 (Database Engine)**: $M/M/c_3$, $c_3 = 8$, service rate $\mu_3 = 20$ req/s ($50.0$ ms), query probability $p = 0.4$.

Each replication runs for $T_{\text{sim}} = 1000\text{ s}$ with a warm-up discard window of $T_{\text{warmup}} = 100\text{ s}$ ($T_{\text{measured}} = 900\text{ s}$). Every replication strictly verifies:
1. **Little's Law**: $L = X \cdot W$.
2. **Conservation of Flow**: $X = \lambda(1 - P_{\text{block}})$.

All **36/36** executed scenarios in `results/` passed both invariants within the $5\%$ tolerance.

### 1.2. Random Stream Separation & Statistical Replication
To prevent cross-stream correlation and ensure $100\%$ deterministic reproducibility:
- Each scenario executes across 5 independent master seeds: `[42, 101, 2024, 303, 777]`.
- `websim/workloads.py::WorkloadGenerator` derives three isolated pseudo-random streams per replication using fixed seed offsets:
  - `arrival_stream` (`seed + 1000`): Inter-arrival intervals ($CV_A \in \{1.0, 2.0\}$).
  - `service_stream` (`seed + 2000`): Processing times across Q1, Q2, and Q3 ($CV_S \in \{0.0, 0.5, 1.0, 2.0\}$).
  - `routing_stream` (`seed + 3000`): Bernoulli DB branching decisions ($p$).
- Aggregated results report sample mean, sample standard deviation, and $95\%$ confidence intervals (CI) using Student's $t$-distribution ($t_{4, 0.025} = 2.776$):
  $$\bar{Y} \pm 2.776 \times \frac{S}{\sqrt{5}}$$

---

## 2. Baseline Performance Validation

The baseline scenario ($\lambda = 90$ req/s, $\mu = (500, 50, 20)$ req/s, $c = (1, 4, 8)$, $K = 50$, $p = 0.4$, $CV_A = 1.0$, $CV_S = 1.0$, non-blocking) yields the following live empirical results across 5 seeds (`results/baseline/summary.json`):

| Metric | Theoretical Value (Jackson) | Experimental Mean | 95% Confidence Interval | Unit |
|---|---:|---:|---:|---|
| **Mean Response Time ($W$)** | $86.17$ | **$86.36$** | $\pm 0.66$ | ms |
| **95th Percentile Response Time ($R_{95}$)** | $292.58$ *(G1 sim)* | **$294.40$** | $\pm 1.80$ | ms |
| **Mean Waiting Time ($W_q$)** | $17.50$ | **$17.65$** | $\pm 0.67$ | ms |
| **Throughput ($X$)** | $90.00$ | **$90.03$** | $\pm 0.21$ | req/s |
| **Blocking Probability ($P_{\text{block}}$)** | $2.3 \times 10^{-7}$ | **$0.000\%$** | $\pm 0.000\%$ | — |
| **Mean System Requests ($L$)** | $7.76$ | **$7.78$** | $\pm 0.07$ | req |

**Finding**: The live discrete-event simulation agrees with analytical Jackson network theory within **$0.22\%$** on mean response time ($86.36$ ms vs $86.17$ ms), and the theoretical value falls squarely inside the $95\%$ confidence interval $[85.70, 87.02]$ ms. The 95th percentile ($294.40 \pm 1.80$ ms) also matches Dev 3's G1 BkiTevSim verification ($292.58$ ms).

---

## 3. Research Question G2: Optimal Capacity Under Peak Load

**Objective**: Determine the minimum worker pool capacity $c_2$ and buffer limit $K$ to satisfy:
$$W \le 100\text{ ms} \quad \text{and} \quad P_{\text{block}} \le 1\%$$
under normal load ($\lambda = 90$ req/s) and peak load ($\lambda = 105$ req/s).

### 3.1. One-Factor-At-A-Time (OFAT) Sweep Results

#### Arrival Rate ($\lambda$) Sweep (at $c_2 = 4$, $K = 50$):
*(Figures: `results/figures/fig_ofat_arrival_rates.png`, `results/figures/fig_throughput_vs_lambda.png`)*

| Arrival Rate ($\lambda$) | $\rho_2$ | Mean $W$ (ms) | $R_{95}$ (ms) | Throughput $X$ (req/s) | $P_{\text{block}}$ (%) |
|---:|---:|---:|---:|---:|---:|
| $30$ req/s | $0.250$ | $69.28 \pm 1.12$ | $252.61$ | $29.95$ | $0.000\%$ |
| $60$ req/s | $0.500$ | $71.80 \pm 0.73$ | $257.01$ | $60.00$ | $0.000\%$ |
| **$90$ req/s (Baseline)** | **$0.750$** | **$86.36 \pm 0.66$** | **$294.40$** | **$90.03$** | **$0.000\%$** |
| **$105$ req/s (Peak)** | **$0.875$** | **$118.65 \pm 3.97$** | **$385.06$** | **$104.93$** | **$0.033\%$** |
| $115$ req/s (Near-sat) | $0.958$ | $188.47 \pm 5.95$ | $573.26$ | $114.16$ | $0.763\%$ |

#### Worker Count ($c_2$) Sweep (at $\lambda = 90$ req/s, $K = 50$):
*(Figure: `results/figures/fig_ofat_worker_capacity.png`)*
- **$c_2 = 3$**: $\rho_2 = 1.00 \implies W = 318.06 \pm 5.43$ ms, $R_{95} = 909.00$ ms, $P_{\text{block}} = 2.205\%$ (**FAILS** both criteria).
- **$c_2 = 4$**: $\rho_2 = 0.75 \implies W = 86.36 \pm 0.66$ ms, $R_{95} = 294.40$ ms, $P_{\text{block}} = 0.000\%$ (**PASSES** both criteria).
- **$c_2 = 5$**: $\rho_2 = 0.60 \implies W = 73.23 \pm 0.28$ ms, $R_{95} = 261.26$ ms, $P_{\text{block}} = 0.000\%$ (**PASSES**).
- **$c_2 = 6$**: $\rho_2 = 0.50 \implies W = 70.31 \pm 0.23$ ms, $R_{95} = 253.59$ ms, $P_{\text{block}} = 0.000\%$ (**PASSES**, diminishing returns approaching pure service time $68.67$ ms).

#### Buffer Capacity ($K$) Sweep (at $\lambda = 90$ req/s, $c_2 = 4$):
- **$K = 10$**: $W = 75.34 \pm 0.32$ ms, $X = 83.35$ req/s, $P_{\text{block}} = 7.428\%$ (**FAILS**: $P_{\text{block}} > 1\%$).
- **$K = 20$**: $W = 84.63 \pm 0.23$ ms, $X = 89.71$ req/s, $P_{\text{block}} = 0.356\%$ (**PASSES**: $W \le 100$ ms and $P_{\text{block}} \le 1\%$).
- **$K = 50$**: $W = 86.36 \pm 0.66$ ms, $X = 90.03$ req/s, $P_{\text{block}} = 0.000\%$ (**PASSES**).
- **$K = \infty$**: $W = 86.36 \pm 0.66$ ms, $X = 90.03$ req/s, $P_{\text{block}} = 0.000\%$ (**PASSES**; matches Jackson $K = \infty$ theory $86.17$ ms because $K=50$ already has negligible blocking at $\rho_2 = 0.75$).

#### Worker Service Rate ($\mu_2$) & DB Routing Probability ($p$) Sweeps:
- **$\mu_2$ sweep ($\lambda = 90$, $c_2 = 4$)**: $\mu_2 = 40$ req/s ($\rho_2 = 0.938$) degrades latency to $W = 196.79 \pm 7.44$ ms ($P_{\text{block}} = 0.366\%$); $\mu_2 = 50$ yields $86.36$ ms; $\mu_2 = 60$ drops latency to $69.68 \pm 0.23$ ms.
- **$p$ sweep ($c_2 = 4$)**: $p = 0.2$ ($\lambda=90$) gives $W = 43.46 \pm 0.29$ ms; $p = 0.4$ ($\lambda=90$) gives $86.36 \pm 0.66$ ms; $p = 0.6$ (evaluated at stable $\lambda = 60$ req/s, $\rho_2 = 0.75$) gives $W = 154.92 \pm 1.54$ ms due to increased expected DB round-trips ($p/(1-p) = 1.5$ queries/req).

#### Performance at Peak Load ($\lambda = 105$ req/s):
Under peak load $\lambda = 105$ req/s, effective arrival rate to Station 2 is $\lambda_2 = \lambda / (1 - p) = 175$ req/s.
- With $c_2 = 4, K = 50$: $\rho_2 = 175 / 200 = 0.875 \implies W = 118.65 \pm 3.97$ ms (**FAILS**: exceeds $100$ ms SLA).
- With $c_2 = 5, K = 20$: $\rho_2 = 175 / 250 = 0.700 \implies W = 77.44 \pm 0.25$ ms, $R_{95} = 270.98$ ms, $P_{\text{block}} = 0.255\%$ (**PASSES** both criteria).
- With $c_2 = 5, K = 50$: $W = 78.16 \pm 0.28$ ms, $R_{95} = 273.28$ ms, $P_{\text{block}} = 0.000\%$ (**PASSES** with zero drops).

### 3.2. Final G2 Capacity Recommendation

| Operating Condition | Minimum Workers ($c_2$) | Minimum Buffer ($K$) | Mean $W$ (ms) | $R_{95}$ (ms) | $P_{\text{block}}$ (%) | Compliance Status |
|---|---:|---:|---:|---:|---:|---|
| **Normal Load ($\lambda = 90$ req/s)** | **$4$** | **$20$** | **$84.63 \pm 0.23$** | $289.68$ | **$0.356\%$** | **COMPLIANT** |
| **Peak Load ($\lambda = 105$ req/s)** | **$5$** | **$20$** | **$77.44 \pm 0.25$** | $270.98$ | **$0.255\%$** | **COMPLIANT** |

**Conclusion G2**: Under peak load ($\lambda = 105$ req/s), **$c_2 = 5$ workers and buffer $K = 20$** is the strictly minimal configuration guaranteeing both $W \le 100$ ms and $P_{\text{block}} \le 1\%$. Retaining $K = 50$ eliminates blocking entirely ($0.000\%$) with less than $0.8$ ms added latency.

---

## 4. Research Question G3: Non-Blocking vs. Blocking Worker Design

**Objective**: Quantify the performance advantage of asynchronous non-blocking worker execution (yielding coroutine on DB await) over synchronous blocking execution (holding worker thread throughout DB wait and query).

*(Figures: `results/figures/fig_g3_mode_comparison_time.png`, `results/figures/fig_g3_mode_comparison_blocking.png`)*

### 4.1. Comparative Experimental Data ($c_2 = 4$, $K = 50$)

| Arrival Rate ($\lambda$) | Non-Blocking $W$ (ms) | Blocking $W$ (ms) | Non-Blocking $X$ (req/s) | Blocking $X$ (req/s) | Non-Blocking $P_{\text{block}}$ | Blocking $P_{\text{block}}$ |
|---|---:|---:|---:|---:|---:|---:|
| **$30$ req/s** | $69.28 \pm 1.12$ | $76.58 \pm 2.10$ | $29.95$ | $29.95$ | $0.000\%$ | $0.000\%$ |
| **$60$ req/s** | $71.80 \pm 0.73$ | $446.57 \pm 32.06$ | $60.00$ | $58.27$ | $0.000\%$ | $2.886\%$ |
| **$90$ req/s (Baseline)** | **$86.36 \pm 0.66$** | **$794.70 \pm 5.50$** | **$90.03$** | **$59.95$** | **$0.000\%$** | **$33.414\%$** |
| **$105$ req/s (Peak)** | **$118.65 \pm 3.97$** | **$811.40 \pm 4.67$** | **$104.93$** | **$59.81$** | **$0.033\%$** | **$43.019\%$** |

### 4.2. Analytical Findings
1. **Exact Saturation Threshold of Blocking Mode**:
   - In blocking mode, a worker thread is held for the entire request lifecycle inside $Q_2 \leftrightarrow Q_3$: an expected $\frac{1}{1-p} = \frac{5}{3}$ visits to Q2 ($20$ ms each) plus $\frac{p}{1-p} = \frac{2}{3}$ DB round-trips ($W_3 \ge 50$ ms each):
     $$\mathbb{E}[S_{\text{hold}}] = \frac{1}{1-p}\cdot\frac{1}{\mu_2} + \frac{p}{1-p}\cdot W_3 \ge \frac{5}{3}(20\text{ ms}) + \frac{2}{3}(50\text{ ms}) = 66.67\text{ ms}$$
   - With $c_2 = 4$ workers, blocking throughput saturates strictly at:
     $$X_{\max,\text{blocking}} = \frac{c_2}{\mathbb{E}[S_{\text{hold}}]} \approx \frac{4}{0.06667\text{ s}} = 60.0\text{ req/s}$$
   - The simulation reproduces this ceiling with remarkable accuracy: $X_{\text{blocking}} = 59.95$ req/s at $\lambda = 90$ and $59.81$ req/s at $\lambda = 105$, with blocking fractions matching $1 - 60/\lambda$ ($33.41\%$ vs $33.33\%$ at $\lambda = 90$; $43.02\%$ vs $42.86\%$ at $\lambda = 105$).
   - By contrast, non-blocking workers release threads during DB I/O, achieving twice the theoretical ceiling: $\lambda_{\max,\text{non-blocking}} = c_2 \mu_2 (1-p) = 120.0$ req/s.
2. **Collapse Under Overload**:
   - Even at moderate load ($\lambda = 60$ req/s), blocking mode hits saturation ($\rho_{\text{eff}} \approx 1.0$), driving latency up **$6.2\times$** ($446.57$ ms vs $71.80$ ms) and dropping $2.89\%$ of requests.
   - At baseline load ($\lambda = 90$ req/s), blocking mode fills the $K=50$ queue ($L = 47.64$ requests), resulting in **$9.2\times$ higher latency** ($794.70$ ms vs $86.36$ ms) and rejecting **$33.41\%$** of incoming traffic.
   - Non-blocking execution remains completely stable across $\lambda \in [30, 105]$ req/s with virtually zero drops ($\le 0.033\%$).

---

## 5. Research Question G4: Sensitivity to High Variance & Bursty Arrivals

**Objective**: Evaluate whether G2 capacity conclusions remain valid when inter-arrival times are bursty ($CV_A = 2.0$, Hyperexponential-2) and service times deviate from exponential ($CV_S \in \{0.0, 0.5, 1.0, 2.0\}$).

*(Figure: `results/figures/fig_g4_variance_sensitivity.png`)*

### 5.1. Experimental Response Time Matrix ($W$ in ms at $\lambda = 90$ req/s, $c_2 = 4$, $K = 50$)

| Service Variance ($CV_S$) | Distribution | Poisson Arrivals ($CV_A = 1.0$) | Bursty Arrivals ($CV_A = 2.0$) | Burstiness Penalty ($\Delta W$) |
|---|---|---:|---:|---:|
| **$CV_S = 0.0$** | Deterministic / Constant | $78.50 \pm 0.39$ ms *(R95: 243.5)* | $105.25 \pm 2.15$ ms *(R95: 321.5)* | $+26.75$ ms ($+34.1\%$) |
| **$CV_S = 0.5$** | Erlang-4 | $81.31 \pm 0.42$ ms *(R95: 259.5)* | $108.45 \pm 1.99$ ms *(R95: 337.4)* | $+27.14$ ms ($+33.4\%$) |
| **$CV_S = 1.0$** | Exponential (Baseline) | $86.36 \pm 0.66$ ms *(R95: 294.4)* | $114.69 \pm 3.08$ ms *(R95: 373.4)* | $+28.33$ ms ($+32.8\%$) |
| **$CV_S = 2.0$** | Hyperexponential-2 | $100.72 \pm 0.30$ ms *(R95: 376.6)* | $127.65 \pm 2.33$ ms *(R95: 455.0)* | $+26.93$ ms ($+26.7\%$) |

### 5.2. Analytical Findings
1. **Consistency with Kingman's VUT Approximation**:
   - In $G/G/c$ queues, mean waiting time scales approximately with $\frac{CV_A^2 + CV_S^2}{2}$. Both curves increase monotonically with $CV_S^2 \in \{0, 0.25, 1, 4\}$, while shifting from $CV_A = 1.0$ ($CV_A^2 = 1$) to $CV_A = 2.0$ ($CV_A^2 = 4$) adds a consistent **$+26.8$ to $+28.3$ ms** across all service distributions.
2. **Impact of Bursty Traffic ($CV_A = 2.0$)**:
   - Under bursty arrivals, **every single configuration with $c_2 = 4$ breaches the $100$ ms SLA** at nominal load ($\lambda = 90$ req/s), even with perfectly deterministic service ($W = 105.25$ ms).
   - For exponential service ($CV_S = 1.0$), bursty arrivals raise $W$ from $86.36$ ms to **$114.69 \pm 3.08$ ms** and push $R_{95}$ from $294.4$ ms to **$373.4$ ms**.
3. **Impact of Service Time Variance ($CV_S$)**:
   - Deterministic processing ($CV_S = 0.0$) cuts mean response time by **$9.1\%$** relative to exponential service ($78.50$ ms vs $86.36$ ms; $W_q$ drops nearly in half from $17.65$ ms to $9.79$ ms, matching the $M/D/c$ Pollaczek-Khinchine factor of $1/2$).
   - High service variance ($CV_S = 2.0$) pushes $W$ slightly above the SLA even under Poisson arrivals ($100.72 \pm 0.30$ ms), and up to **$127.65 \pm 2.33$ ms** ($R_{95} = 455.0$ ms, $P_{\text{block}} = 0.290\%$) under combined bursty arrivals and heavy-tailed service.
4. **Robustness & Implications for G2 Design**:
   - The normal-load G2 configuration $(c_2 = 4, K = 50)$ is **not robust** under bursty traffic ($CV_A = 2$) or heavy-tailed service ($CV_S = 2$).
   - Verification runs with **$c_2 = 5, K = 50$** at $\lambda = 90$ req/s confirm full SLA recovery:
     - Bursty + Exponential ($CV_A = 2.0, CV_S = 1.0$): $W = 81.44 \pm 0.45$ ms, $R_{95} = 280.09$ ms, $P_{\text{block}} = 0.000\%$ (**COMPLIANT**).
     - Bursty + Heavy-tailed ($CV_A = 2.0, CV_S = 2.0$): $W = 87.51 \pm 1.44$ ms, $R_{95} = 333.36$ ms, $P_{\text{block}} = 0.020\%$ (**COMPLIANT**).
   - Therefore, deploying **$c_2 = 5$ workers** simultaneously satisfies both Peak Load (G2) and High-Variance Robustness (G4).
