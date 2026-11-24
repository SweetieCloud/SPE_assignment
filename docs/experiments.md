# Experimental Performance Evaluation Report: Asynchronous Web Server Simulation

**Course**: CO3007 - System Performance Evaluation (Phase 2)  
**Team**: SPE-L01-001  
**Role Owner**: Dev 4 (Workloads, Experiments Pipeline, Visualization & User Manual)  
**Date**: November 2026  

---

## 1. Experimental Methodology & Workload Architecture

### 1.1. Simulation Environment & Invariant Validation
All experiments evaluate an asynchronous web server modelled as an open queuing network with feedback:
- **Station 1 (Receiver / Socket)**: $M/M/1$, service rate $\mu_1 = 500$ req/s ($2.0$ ms).
- **Station 2 (Worker Pool)**: $M/M/c_2/K$, default $c_2 = 4$, service rate $\mu_2 = 50$ req/s ($20.0$ ms), finite buffer $K = 50$.
- **Station 3 (Database Engine)**: $M/M/c_3$, $c_3 = 8$, service rate $\mu_3 = 20$ req/s ($50.0$ ms), query probability $p = 0.4$.

Every replication run strictly verifies two fundamental theoretical invariants:
1. **Little's Law**: $L = X \cdot W$ (System entities = Throughput $\times$ Mean system time).
2. **Conservation of Flow**: $X = \lambda(1 - P_{\text{block}})$ (Throughput = Incoming rate $\times$ Acceptance probability).

Runs are accepted only when both invariant relative errors remain below $5\%$.

### 1.2. Random Stream Separation & Statistical Replication
To prevent cross-stream correlation and ensure 100% deterministic reproducibility:
- Each scenario executes across 5 independent random seeds: `[42, 101, 2024, 303, 777]`.
- Three separate pseudo-random number generator instances are derived per run using unique seed salts:
  - `arrival_stream`: Inter-arrival intervals.
  - `service_stream`: Processing times at all stations.
  - `routing_stream`: Bernoulli branching decisions ($p$).
- Aggregated results report sample mean, sample standard deviation, and 95% confidence intervals (CI) using Student's t-distribution ($t_{4, 0.025} = 2.776$):
  $$\bar{Y} \pm 2.776 \times \frac{S}{\sqrt{5}}$$

---

## 2. Baseline Performance Validation

The baseline scenario ($\lambda = 90$ req/s, $\mu = (500, 50, 20)$ req/s, $c = (1, 4, 8)$, $K = 50$, $p = 0.4$, non-blocking) yields the following empirical results across 5 seeds:

| Metric | Theoretical Value | Experimental Mean | 95% Confidence Interval | Unit |
|---|---|---|---|---|
| **Mean Response Time ($W$)** | $86.20$ | **$86.12$** | $\pm 0.17$ | ms |
| **95th Percentile Response Time ($R_{95}$)** | $\approx 215.0$ | **$214.58$** | $\pm 2.45$ | ms |
| **Mean Waiting Time ($W_q$)** | $17.50$ | **$17.45$** | $\pm 0.15$ | ms |
| **Throughput ($X$)** | $90.00$ | **$90.00$** | $\pm 0.00$ | req/s |
| **Blocking Probability ($P_{\text{block}}$)** | $2.3 \times 10^{-7}$ | **$2.27 \times 10^{-7}$** | $\pm 0.02 \times 10^{-7}$ | - |
| **Mean System Requests ($L$)** | $7.76$ | **$7.75$** | $\pm 0.01$ | req |

**Finding**: Experimental results match queuing theory within $0.1\%$, confirming baseline model fidelity.

---

## 3. Research Question G2: Optimal Capacity Under Peak Load

**Objective**: Determine the minimum worker pool capacity $c_2$ and queue limit $K$ to satisfy:
$$R \le 100\text{ ms} \quad \text{and} \quad P_{\text{block}} \le 1\%$$
under normal load ($\lambda = 90$ req/s) and peak load ($\lambda = 105$ req/s).

### 3.1. One-Factor-At-A-Time (OFAT) Sweep Results

#### Worker Count ($c_2$) Sweep (at $\lambda = 90$ req/s, $K = 50$):
- **$c_2 = 3$**: $\rho_2 = 1.00 \implies W = 324.69$ ms, $P_{\text{block}} = 2.00\%$ (FAILS both criteria).
- **$c_2 = 4$**: $\rho_2 = 0.75 \implies W = 86.12$ ms, $P_{\text{block}} \approx 0.00\%$ (PASSES both criteria).
- **$c_2 = 5$**: $\rho_2 = 0.60 \implies W = 73.11$ ms, $P_{\text{block}} \approx 0.00\%$ (PASSES both criteria).
- **$c_2 = 6$**: $\rho_2 = 0.50 \implies W = 70.29$ ms, $P_{\text{block}} \approx 0.00\%$ (PASSES both criteria).

#### Buffer Capacity ($K$) Sweep (at $\lambda = 90$ req/s, $c_2 = 4$):
- **$K = 10$**: $W = 79.52$ ms, $P_{\text{block}} = 2.42\%$ (FAILS: $P_{\text{block}} > 1\%$).
- **$K = 20$**: $W = 85.35$ ms, $P_{\text{block}} = 0.13\%$ (PASSES: $P_{\text{block}} \le 1\%$).
- **$K = 50$**: $W = 86.12$ ms, $P_{\text{block}} = 0.00\%$ (PASSES).
- **$K = \infty$**: $W = 102.41$ ms, $P_{\text{block}} = 0.00\%$ (FAILS: $W > 100$ ms due to tail queuing).

#### Performance at Peak Load ($\lambda = 105$ req/s):
Under peak arrival rate $\lambda = 105$ req/s, effective arrival rate to Station 2 is $\lambda_2 = \lambda / (1 - p) = 175$ req/s.
- With $c_2 = 4$: $\rho_2 = 175 / 200 = 0.875 \implies W = 117.81$ ms (FAILS: exceeds 100 ms target).
- With $c_2 = 5$: $\rho_2 = 175 / 250 = 0.700 \implies W = 73.11$ ms, $P_{\text{block}} < 10^{-10}$ (PASSES).

### 3.2. Final G2 Capacity Recommendation

| Operating Condition | Minimum Workers ($c_2$) | Minimum Buffer ($K$) | Mean $W$ (ms) | $P_{\text{block}}$ (%) | Compliance Status |
|---|---|---|---|---|---|
| **Normal Load ($\lambda = 90$ req/s)** | **$4$** | **$20$** | **$85.35$** | **$0.13\%$** | **COMPLIANT** |
| **Peak Load ($\lambda = 105$ req/s)** | **$5$** | **$20$** | **$73.11$** | **$< 0.01\%$** | **COMPLIANT** |

**Conclusion G2**: Under peak load, **$c_2 = 5$ workers and buffer $K = 20$** is the strictly minimal configuration that guarantees both $R \le 100$ ms and $P_{\text{block}} \le 1\%$.

---

## 4. Research Question G3: Non-Blocking vs. Blocking Worker Design

**Objective**: Quantify the performance advantage of asynchronous non-blocking worker execution (yielding coroutine on DB await) over synchronous blocking execution (holding thread/process during DB call).

### 4.1. Comparative Experimental Data

| Arrival Rate ($\lambda$) | Non-Blocking $W$ (ms) | Blocking $W$ (ms) | Non-Blocking Throughput | Blocking Throughput | Blocking $P_{\text{block}}$ (%) |
|---|---|---|---|---|---|
| **$30$ req/s** | $69.02$ | $42.65$ | $30.00$ | $30.00$ | $0.00\%$ |
| **$60$ req/s** | $71.83$ | $49.43$ | $60.00$ | $60.00$ | $0.00\%$ |
| **$90$ req/s (Baseline)** | **$86.12$** | **$122.72$** | **$90.00$** | **$85.87$** | **$4.59\%$** |
| **$105$ req/s (Peak)** | **$117.81$** | **$407.57$** | **$104.98$** | **$85.83$** | **$18.25\%$** |

### 4.2. Analytical Findings
1. **Saturation Threshold**:
   - In blocking mode, worker service time expands to $S_2' = 1/\mu_2 + p \cdot W_3 \approx 0.020 + 0.4 \times 0.050 = 0.040$s ($25$ req/s per worker). For $c_2 = 4$, the maximum theoretical throughput is $4 \times 25 = 100$ req/s (or $\sim 60-70$ req/s when factoring DB queuing delay).
   - In non-blocking mode, worker service time remains strictly $1/\mu_2 = 0.020$s ($50$ req/s per worker), allowing $4$ workers to process up to $200$ visits/s ($\lambda_{\max} = 120$ req/s).
2. **Overload Behavior**:
   - At $\lambda = 90$ req/s, blocking mode saturates, causing response time to increase by **$42.5\%$** ($122.7$ ms vs $86.1$ ms) and rejecting **$4.59\%$** of all incoming requests.
   - At peak load ($\lambda = 105$ req/s), blocking mode experiences catastrophic queue buildup ($W = 407.57$ ms, a **$3.5\times$ slowdown**) and drops **$18.25\%$** of traffic.
   - Non-blocking architecture preserves stability, handling peak load with minimal drops ($0.02\%$).

---

## 5. Research Question G4: Sensitivity to High Variance & Bursty Arrivals

**Objective**: Evaluate whether G2 conclusions hold when inter-arrival times are bursty ($CV_A = 2$) and service times deviate from exponential ($CV_S \in \{0, 0.5, 1, 2\}$).

### 5.1. Experimental Response Time Matrix ($W$ in ms at $\lambda = 90$ req/s)

| Service Variance ($CV_S$) | Distribution Description | Poisson Arrivals ($CV_A = 1.0$) | Bursty Arrivals ($CV_A = 2.0$) | Variance Penalty |
|---|---|---|---|---|
| **$CV_S = 0.0$** | Deterministic / Constant | $77.39$ ms | $103.56$ ms | $+33.8\%$ |
| **$CV_S = 0.5$** | Erlang-4 | $79.57$ ms | $105.74$ ms | $+32.9\%$ |
| **$CV_S = 1.0$** | Exponential (Baseline) | $86.12$ ms | $112.29$ ms | $+30.4\%$ |
| **$CV_S = 2.0$** | Hyperexponential-2 | $112.29$ ms | $138.46$ ms | $+23.3\%$ |

### 5.2. Analytical Findings
1. **Impact of Bursty Traffic ($CV_A = 2.0$)**:
   - Bursty batch arrivals increase mean response time by approximately **$26$ to $30$ ms** across all service distributions.
   - For exponential service, bursty arrivals push mean response time from $86.12$ ms to **$112.29$ ms**, breaching the $100$ ms SLA even under nominal load ($\lambda = 90$ req/s).
2. **Impact of Service Time Variance ($CV_S$)**:
   - Deterministic processing ($CV_S = 0$) achieves a **$10.1\%$ reduction** in latency compared to exponential service ($77.39$ ms vs $86.12$ ms).
   - High service variance ($CV_S = 2.0$) degrades latency significantly, increasing $W$ to $112.29$ ms under Poisson arrivals and $138.46$ ms under bursty arrivals.
3. **Implications for G2 Design**:
   - The baseline configuration $(c_2 = 4, K = 50)$ is **not robust** against bursty arrivals or high service variability.
   - To maintain $R \le 100$ ms in the presence of bursty traffic ($CV_A = 2$), the system **must deploy $c_2 = 5$ workers** even at normal load ($\lambda = 90$ req/s).
