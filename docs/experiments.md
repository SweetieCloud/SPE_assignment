# Experimental Performance Evaluation Report: Asynchronous Web Server Simulation

**Course**: CO3007 – System Performance Evaluation (Phase 2)  
**Team**: SPE-L01  
**Simulation Backend**: `bkitevsim_des` (`WebServerSim` on `bkitevsim` + `QueueStation` + `WorkloadGenerator` + `MetricsCollector`)  
**Reference Verification**: [Verification Summary (G1)](../results/verification/verification_summary.md) | [Architecture & Class Diagrams](architecture.md)

---

## 1. Experimental Methodology & Workload Architecture

### 1.1. Simulation Model & Unified Semantics
All experiments evaluate the asynchronous web server modeled as a 3-station open queueing network with feedback in **seconds (`s`)** internally (converted to **ms** and **`%`** in reports and figures):
- **Q1 (Receiver / Event Loop)**: $M/M/1$, service rate $\mu_1 = 500\text{ req/s}$ ($2.0\text{ ms}$), infinite buffer.
- **Q2 (Worker Pool)**: $M/M/c_2/K$, default $c_2 = 4$, $\mu_2 = 50\text{ req/s}$ ($20.0\text{ ms}$ per burst), finite capacity $K = 50$ (`n_waiting + n_busy`).
- **Q3 (Database Pool)**: $M/M/c_3$, $c_3 = 8$, $\mu_3 = 20\text{ req/s}$ ($50.0\text{ ms}$), infinite buffer, DB routing probability $p = 0.4$.

**Mode and Admission Policy:**
- New arrivals from Q1 are rejected with HTTP 503 (`REQUEST_REJECT`) when `Q2.n_in_system >= K`.
- In **`non-blocking`** mode, Q2 releases the worker when awaiting Q3; DB resumes (`is_resume=True`) are never dropped (under `resume_policy="hold"`, resumes wait in a priority holding queue outside Q2 while `n_in_system <= K`).
- In **`blocking`** mode, a request holds its Q2 worker (`Q2._in_service`) throughout Q3 queueing and execution, while Q3 capacity ($c_3 = 8$) and FCFS queueing remain explicitly simulated.

### 1.2. Windowing, Replications, and Invariant Checks
- **Baseline / G2–G4 runs**: `warmup_time = 100.0 s`, `simulation_time = 1000.0 s` ($T_{\text{measured}} = 900.0\text{ s}$), replicated across **5 independent seeds** `[42, 101, 2024, 303, 777]`, with three isolated PRNG streams (`arrival_stream`, `service_stream`, `routing_stream`) via `WorkloadGenerator`.
- **G1 Verification (`--long`)**: `warmup = 40.0 s`, `end_time = 440.0 s` ($T_{\text{measured}} = 400.0\text{ s}$), **5 seeds** `[1, 2, 3, 4, 5]`.
- **Confidence Intervals**: Two-sided 95% Student-$t$ intervals ($\bar{Y} \pm t_{0.975, 4} \cdot S / \sqrt{5}$, $t_{0.975, 4} = 2.7764$).
- **Conservation Invariants**: Every single scenario passed both Little's Law ($L = X \cdot W$) and Flow Balance ($X = \lambda(1 - P_{\text{block}})$) within the $5\%$ tolerance (`36/36` matrix scenarios + `4/4` G2 peak/bursty runs + `39/39` single-queue G1 cases + `8/8` network G1 cases), and alignment between Dev 3 (`check_conservation`) and Dev 4 (`invariants.py` / `theory_crosscheck.py`) is verified by `tests/test_theory_crosscheck.py`.

---

## 2. G1 Verification & Baseline Validation

### 2.1. G1 Verification Summary (`results/verification/verification_summary.md`)
- **Six single-queue models (`39` cases across $\rho \in \{0.3, 0.5, 0.7, 0.8, 0.9, 0.95\}$ plus $\rho = 1.2$ for finite-$K$):** `39/39` conservation PASS; finite-$K$ (`M/M/1/K`, `M/M/n/n`, `M/M/c/K`) and `M/M/inf` match closed-form theory within $\le 1.44\%$, and heavy-traffic infinite-buffer cases (`M/M/1` $\rho=0.95$ at $2.81\%$ error, `M/M/c` $\rho=0.90$ at $1.41\%$ error) align closely with analytical values.
- **Open Jackson network ($K = \infty$, $\lambda = 90\text{ req/s}$, $p = 0.4$):** $W_{\text{sim}} = 86.38\text{ ms}$ vs. $W_{\text{Jackson}} = 86.17\text{ ms}$ ($0.24\%$ relative error); per-station utilizations $\rho_1 = 18.04\%$, $\rho_2 = 75.24\%$, $\rho_3 = 37.49\%$ match Phase 1 Table 5.2.

### 2.2. Baseline DES Results ($\lambda = 90\text{ req/s}$, $c_2 = 4$, $K = 50$, `non-blocking`)

| Metric | Phase 1 Theory | DES Mean (5 seeds) | 95% CI | Unit |
| --- | ---: | ---: | ---: | --- |
| **Mean Response Time ($W$)** | $86.17$ | **$86.30$** | $\pm 0.18$ | ms |
| **95th Percentile Response Time ($R_{95}$)** | – | **$294.71$** | $\pm 1.26$ | ms |
| **Mean Waiting Time ($W_q$)** | $17.51$ | **$17.51$** | $\pm 0.12$ | ms |
| **Throughput ($X$)** | $90.00$ | **$90.03$** | $\pm 0.21$ | req/s |
| **Blocking Probability ($P_{\text{block}}$)** | $2.28 \times 10^{-5}\%$ | **$0.0000\%$** | $\pm 0.0000\%$ | % |
| **Mean System Requests ($L$)** | $7.756$ | **$7.770$** | $\pm 0.017$ | req |
| **Bottleneck Utilization ($\rho_2$)** | $75.00\%$ | **$75.12\%$** | $\pm 0.20\%$ | % |

Per-station DES breakdown (`results/baseline/summary.json`):
- **Q1 (Receiver):** $U_1 = 18.00\%$, $W_1 = 2.44\text{ ms}$, $W_{q,1} = 0.44\text{ ms}$, $L_1 = 0.220$.
- **Q2 (Worker Pool):** $U_2 = 75.12\%$, $W_2 = 30.21\text{ ms}$, $W_{q,2} = 10.19\text{ ms}$, $L_2 = 4.535$.
- **Q3 (DB Pool):** $U_3 = 37.60\%$, $W_3 = 50.19\text{ ms}$, $W_{q,3} = 0.12\text{ ms}$, $L_3 = 3.016$.

---

## 3. Research Question G2: Optimal Capacity Under Peak Load

**Objective:** Find the minimal worker count $c_2$ and buffer limit $K$ satisfying $W \le 100\text{ ms}$ and $P_{\text{block}} \le 1\%$ at peak load ($\lambda = 105\text{ req/s}$), while characterizing sensitivity to $\lambda$, $\mu_2$, $c_2$, $K$, and $p$.

### 3.1. One-Factor-At-A-Time (OFAT) Sweeps (around $\lambda = 90, c_2 = 4, K = 50, p = 0.4$)

| Sweep Factor | Level | $W$ (ms) | $R_{95}$ (ms) | $W_q$ (ms) | $X$ (req/s) | $P_{\text{block}}$ (%) | $L$ (req) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Arrival rate ($\lambda$)** | `30` req/s | $69.24 \pm 1.01$ | $252.61$ | $0.36$ | $29.95$ | $0.0000\%$ | $2.074$ |
| | `60` req/s | $71.93 \pm 0.77$ | $257.99$ | $3.13$ | $60.00$ | $0.0000\%$ | $4.316$ |
| | `90` req/s | $86.30 \pm 0.18$ | $294.71$ | $17.51$ | $90.03$ | $0.0000\%$ | $7.770$ |
| | `105` req/s | $119.48 \pm 1.33$ | $388.11$ | $50.62$ | $104.95$ | $0.0121\%$ | $12.540$ |
| | `115` req/s | $194.69 \pm 8.98$ | $594.38$ | $125.75$ | $114.30$ | $0.6409\%$ | $22.255$ |
| **Workers ($c_2$)** | `3` | $324.98 \pm 18.48$ | $930.56$ | $256.24$ | $88.30$ | $1.9573\%$ | $28.683$ |
| | `4` | $86.30 \pm 0.18$ | $294.71$ | $17.51$ | $90.03$ | $0.0000\%$ | $7.770$ |
| | `5` | $73.18 \pm 0.32$ | $260.71$ | $4.48$ | $90.03$ | $0.0000\%$ | $6.589$ |
| | `6` | $70.35 \pm 0.22$ | $253.75$ | $1.64$ | $90.03$ | $0.0000\%$ | $6.334$ |
| **Buffer ($K$)** | `10` | $79.62 \pm 0.23$ | $276.18$ | $10.85$ | $87.56$ | $2.7554\%$ | $6.977$ |
| | `20` | $85.56 \pm 0.54$ | $291.66$ | $16.77$ | $89.91$ | $0.1404\%$ | $7.693$ |
| | `50` | $86.30 \pm 0.18$ | $294.71$ | $17.51$ | $90.03$ | $0.0000\%$ | $7.770$ |
| | `inf` | $86.30 \pm 0.18$ | $294.71$ | $17.51$ | $90.03$ | $0.0000\%$ | $7.770$ |
| **Worker rate ($\mu_2$)** | `40` req/s | $201.63 \pm 5.97$ | $621.72$ | $124.51$ | $89.79$ | $0.2887\%$ | $18.098$ |
| | `50` req/s | $86.30 \pm 0.18$ | $294.71$ | $17.51$ | $90.03$ | $0.0000\%$ | $7.770$ |
| | `60` req/s | $69.57 \pm 0.22$ | $251.93$ | $6.39$ | $90.03$ | $0.0000\%$ | $6.265$ |
| **DB prob ($p$, $\lambda=60$)** | `0.2` | $43.47 \pm 0.29$ | $151.32$ | $3.90$ | $90.04$ | $0.0000\%$ | $3.914$ |
| *(note: configs `sweep_p_20/40` use $\lambda=90$; `sweep_p_60` uses $\lambda=60$)* | `0.4` | $86.30 \pm 0.18$ | $294.71$ | $17.51$ | $90.03$ | $0.0000\%$ | $7.770$ |
| | `0.6` | $154.60 \pm 1.53$ | $511.09$ | $27.51$ | $60.00$ | $0.0000\%$ | $9.276$ |

Note: At $\lambda = 90\text{ req/s}$, $K = \infty$ matches $K = 50$ (`86.30 ms`, consistent with Jackson theory `86.17 ms`), confirming that $K = 50$ is practically non-blocking at nominal load.

### 3.2. Direct Peak-Load Verification ($\lambda = 105\text{ req/s}$, `results/g2_peak/`)

| Configuration | $\lambda$ (req/s) | $c_2$ | $K$ | $\rho_2$ | $W$ (ms) | $R_{95}$ (ms) | $X$ (req/s) | $P_{\text{block}}$ (%) | SLA Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline (`sweep_lambda_105`) | $105$ | $4$ | $50$ | $0.875$ | $119.48 \pm 1.33$ | $388.11$ | $104.95$ | $0.0121\%$ | **FAIL** ($W > 100$) |
| Peak candidate (`g2_lam105_c2_5_K_20`) | $105$ | $5$ | $20$ | $0.700$ | **$77.91 \pm 0.21$** | **$272.33$** | **$104.90$** | **$0.0631\%$** | **PASS** |
| Peak candidate (`g2_lam105_c2_5_K_50`) | $105$ | $5$ | $50$ | $0.700$ | **$78.00 \pm 0.37$** | **$272.11$** | **$104.96$** | **$0.0000\%$** | **PASS** |

**Conclusion G2:** With $c_2 = 4$, peak load $\lambda = 105\text{ req/s}$ reaches $W = 119.48\text{ ms}$ and violates $R \le 100\text{ ms}$. Raising worker count to **$c_2 = 5$** with buffer **$K = 20$** (or **$K = 50$** for zero drops) keeps $W \approx 77.9\text{–}78.0\text{ ms}$ ($\le 100\text{ ms}$) and $P_{\text{block}} = 0.063\%$ ($\le 1\%$), matching Phase 1's analytical estimate ($77.8\text{ ms}$).

---

## 4. Research Question G3: Non-Blocking vs. Blocking Worker Design

**Objective:** Quantify the throughput, latency, and rejection advantage of releasing workers during DB `await` (`non-blocking`) vs. holding workers while waiting on and querying Q3 (`blocking`).

### 4.1. DES Mode Comparison (`results/g3_modes/`, $c_2 = 4, K = 50$)

| $\lambda$ (req/s) | Non-Blocking $W$ (ms) | Blocking $W$ (ms) | Non-Blocking $X$ (req/s) | Blocking $X$ (req/s) | Non-Blocking $P_{\text{block}}$ | Blocking $P_{\text{block}}$ |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `30` | $69.24 \pm 1.01$ | $76.60 \pm 2.12$ | $29.95$ | $29.95$ | $0.0000\%$ | $0.0000\%$ |
| `60` | $71.93 \pm 0.77$ | $447.59 \pm 31.74$ | $60.00$ | $58.27$ | $0.0000\%$ | $2.8584\%$ |
| `90` | $86.30 \pm 0.18$ | $797.27 \pm 6.94$ | $90.03$ | $59.76$ | $0.0000\%$ | $33.6225\%$ |
| `105` | $119.48 \pm 1.33$ | $812.54 \pm 7.10$ | $104.95$ | $59.73$ | $0.0121\%$ | $43.0966\%$ |

### 4.2. Findings
1. **Capacity Collapse in Blocking Mode:** Because a blocking worker stays occupied for $\approx 1.67 \times 20\text{ ms} + 0.67 \times 50\text{ ms} \approx 66.7\text{ ms}$ per request (plus any Q3 wait), the 4-worker pool saturates around **$\lambda_{\max,\text{blocking}} \approx 60\text{ req/s}$**, only half of the non-blocking limit ($\lambda_{\max} = 120\text{ req/s}$).
2. **Behavior Across Loads:**
   - Even at $\lambda = 60\text{ req/s}$ ($\rho_{2,\text{blocking}} \approx 1.0$), blocking already builds deep queues ($W = 447.59\text{ ms}$, $2.86\%$ rejected).
   - At baseline $\lambda = 90\text{ req/s}$, blocking saturates $Q_2$ ($L = 47.72$ of $K = 50$), collapses throughput to $59.76\text{ req/s}$, rejects **$33.62\%$** of arrivals, and inflates $W$ by **$9.2\times$** ($797.27\text{ ms}$ vs. $86.30\text{ ms}$).
   - At peak $\lambda = 105\text{ req/s}$, blocking drops **$43.10\%$** of traffic while non-blocking sustains $104.95\text{ req/s}$ with $0.012\%$ drops.

---

## 5. Research Question G4: Sensitivity to Arrival & Service Variability

**Objective:** Test whether the baseline ($c_2 = 4, K = 50, \lambda = 90$) and G2 conclusions hold when arrivals are bursty ($CV_A = 2$, Hyperexponential-2) and service times vary across $CV_S \in \{0, 0.5, 1, 2\}$ (Constant, Erlang-4, Exponential, Hyperexponential-2).

### 5.1. Sensitivity Matrix (`results/g4_sensitivity/`, $\lambda = 90\text{ req/s}$, $c_2 = 4$, $K = 50$)

| $CV_S$ | Distribution | $CV_A = 1.0$ $W$ (ms) | $CV_A = 1.0$ $R_{95}$ (ms) | $CV_A = 2.0$ $W$ (ms) | $CV_A = 2.0$ $R_{95}$ (ms) | $CV_A = 2.0$ $P_{\text{block}}$ |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| `0.0` | Deterministic | $78.50 \pm 0.39$ | $243.53$ | $105.50 \pm 2.10$ | $322.66$ | $0.0151\%$ |
| `0.5` | Erlang-4 | $81.30 \pm 0.32$ | $259.58$ | $108.73 \pm 2.10$ | $338.81$ | $0.0242\%$ |
| `1.0` | Exponential | $86.30 \pm 0.18$ | $294.71$ | $114.91 \pm 1.63$ | $374.59$ | $0.0307\%$ |
| `2.0` | Hyperexponential-2 | $101.86 \pm 3.39$ | $381.04$ | $129.81 \pm 2.61$ | $467.18$ | $0.2864\%$ |

### 5.2. Implications for G2 Design
1. **Service Variability ($CV_S$):** Lowering $CV_S$ to deterministic ($0.0$) cuts baseline response time from $86.30\text{ ms}$ to $78.50\text{ ms}$ ($-9.0\%$). Conversely, heavy-tailed service times ($CV_S = 2.0$) push $W$ to **$101.86\text{ ms}$** even under Poisson arrivals, breaching $100\text{ ms}$.
2. **Bursty Traffic ($CV_A = 2.0$):** Bursty arrivals add $\approx 27\text{–}29\text{ ms}$ across all $CV_S$ levels, breaking the $100\text{ ms}$ SLA for every $c_2 = 4$ configuration (even with deterministic service, $W = 105.50\text{ ms}$; at $CV_S = 2.0$, $W = 129.81\text{ ms}$ and $R_{95} = 467.18\text{ ms}$).
3. **Mitigation Verified (`results/g2_peak/`):** Increasing the worker pool to **$c_2 = 5$** at $\lambda = 90, K = 50$ recovers full SLA compliance even under severe variability:
   - Bursty + Exponential ($CV_A = 2.0, CV_S = 1.0$, `g2_lam90_c2_5_K_50_bursty`): **$W = 81.48 \pm 0.64\text{ ms}$**, $R_{95} = 280.79\text{ ms}$, $P_{\text{block}} = 0.0000\%$ (**COMPLIANT**).
   - Bursty + Hyperexponential ($CV_A = 2.0, CV_S = 2.0$, `g2_lam90_c2_5_K_50_bursty_highvar`): **$W = 87.00 \pm 1.36\text{ ms}$**, $R_{95} = 330.31\text{ ms}$, $P_{\text{block}} = 0.0121\%$ (**COMPLIANT**).
   - Thus **$c_2 = 5$ workers** simultaneously satisfies Peak Load (G2) and High-Variance Robustness (G4).

---

## 6. Generated Figures (`results/figures/`)

- `fig_ofat_arrival_rates.png` — $W$ and $R_{95}$ vs. $\lambda$
- `fig_throughput_vs_lambda.png` — $X$ vs. $\lambda$
- `fig_ofat_worker_capacity.png` — $W$ vs. $c_2$
- `fig_ofat_buffer_capacity.png` — $W$ vs. $K$
- `fig_ofat_buffer_blocking.png` — $P_{\text{block}}$ (%) vs. $K$
- `fig_g3_mode_comparison_time.png` — Non-blocking vs. Blocking $W$
- `fig_g3_mode_comparison_blocking.png` — Non-blocking vs. Blocking $P_{\text{block}}$ (%)
- `fig_g4_variance_sensitivity.png` — $W$ vs. $CV_S$ for $CV_A \in \{1.0, 2.0\}$
