# Research Document: Workload Generation, Experimentation Pipeline & Metrics

**Feature**: `001-dev4-experiments-pipeline`  
**Date**: 2026-11-24  
**Author**: Dev 4 (SPE-L01)

---

## 1. Workload Generation & Mathematical Formulations

To ensure strict compliance with queuing theory and project specifications, the workload module must support deterministic, Erlang, exponential, and hyperexponential distributions with exact parameter fitting and independent pseudo-random streams.

### 1.1. Inter-arrival & Service Time Distributions

Let $\mu$ be the target service rate (or $\lambda$ for arrival rate), and target mean $E[X] = 1/\mu$. The coefficient of variation is defined as $CV = \sigma / E[X] = \sigma \mu$.

1. **Deterministic ($CV = 0$)**:
   $$X = \frac{1}{\mu}$$
   Variance is zero; used as the lower-bound baseline for service variance.

2. **Erlang-4 ($CV = 0.5$)**:
   An Erlang-$k$ distribution with shape $k=4$ has $CV = 1/\sqrt{k} = 1/\sqrt{4} = 0.5$.
   Generated as the sum of 4 independent exponential random variables with rate $k\mu = 4\mu$:
   $$X = -\frac{1}{4\mu} \sum_{i=1}^4 \ln(U_i) = -\frac{1}{4\mu} \ln\left(\prod_{i=1}^4 U_i\right), \quad U_i \sim \text{Uniform}(0, 1)$$

3. **Exponential ($CV = 1.0$)**:
   Standard Poisson process inter-event times:
   $$X = -\frac{1}{\mu} \ln(U), \quad U \sim \text{Uniform}(0, 1)$$

4. **Hyperexponential ($CV = 2.0$)**:
   A 2-phase hyperexponential distribution $H_2$ models high-variance service times and bursty arrivals.
   Using the standard balanced mean approach:
   $$p_1 = \frac{1}{2} \left(1 + \sqrt{\frac{CV^2 - 1}{CV^2 + 1}}\right), \quad p_2 = 1 - p_1$$
   For $CV = 2$:
   $$p_1 = \frac{1}{2} \left(1 + \sqrt{\frac{3}{5}}\right) \approx 0.8872983, \quad p_2 \approx 0.1127017$$
   To ensure balanced means ($E[X_1] / p_1 = E[X_2] / p_2$):
   $$\mu_1 = 2 p_1 \mu \approx 1.7745967 \mu, \quad \mu_2 = 2 p_2 \mu \approx 0.2254033 \mu$$
   Sampling:
   - Generate $U_0 \sim \text{Uniform}(0, 1)$.
   - If $U_0 < p_1$, sample $X \sim \text{Exp}(\mu_1) = -\frac{1}{\mu_1} \ln(U_1)$.
   - Else, sample $X \sim \text{Exp}(\mu_2) = -\frac{1}{\mu_2} \ln(U_2)$.
   Expected value:
   $$E[X] = \frac{p_1}{\mu_1} + \frac{p_2}{\mu_2} = \frac{1}{2\mu} + \frac{1}{2\mu} = \frac{1}{\mu}$$
   Second moment:
   $$E[X^2] = 2 \left(\frac{p_1}{\mu_1^2} + \frac{p_2}{\mu_2^2}\right) = 2 \left(\frac{1}{4 p_1 \mu^2} + \frac{1}{4 p_2 \mu^2}\right) = \frac{1}{2\mu^2}\left(\frac{1}{p_1} + \frac{1}{p_2}\right) = \frac{1}{2 p_1 p_2 \mu^2}$$
   Since $p_1 p_2 = \frac{1}{4}(1 - \frac{3}{5}) = \frac{1}{10}$:
   $$E[X^2] = \frac{5}{\mu^2} \implies \text{Var}(X) = \frac{5}{\mu^2} - \frac{1}{\mu^2} = \frac{4}{\mu^2} \implies \sigma = \frac{2}{\mu} \implies CV = 2$$
   The formula is exact and numerically stable.

---

## 2. Random Stream Isolation Architecture

To ensure 100% reproducibility and prevent cross-stream contamination:
- Each simulation run is initialized with a primary master seed $S$.
- Three distinct pseudo-random number generator instances are derived using fixed stream salts:
  - `arrival_stream`: `random.Random(f"{S}_arrival")` or `random.Random(S + 1000)`
  - `service_stream`: `random.Random(f"{S}_service")` or `random.Random(S + 2000)`
  - `routing_stream`: `random.Random(f"{S}_routing")` or `random.Random(S + 3000)`
- This guarantees that varying routing decisions or DB queries will never shift arrival schedules.

---

## 3. Statistical Aggregation & Confidence Intervals

For $N$ replication runs with seeds $s_1, s_2, \dots, s_N$, sample statistics for metric $Y$:
- Sample mean:
  $$\bar{Y} = \frac{1}{N} \sum_{i=1}^N Y_i$$
- Sample standard deviation ($N > 1$):
  $$S = \sqrt{\frac{1}{N - 1} \sum_{i=1}^N (Y_i - \bar{Y})^2}$$
- 95% Confidence Interval half-width using Student's t-distribution:
  $$\Delta = t_{N-1, 0.025} \cdot \frac{S}{\sqrt{N}}$$
  where $t_{4, 0.025} = 2.776$ for $N = 5$ replications.
  Reported interval: $[\bar{Y} - \Delta, \bar{Y} + \Delta]$.

---

## 4. Contract Schema Definition & Mock Runner Strategy

### 4.1. Contract Separation
- **`SimulationConfig`**: Immutable configuration dataclass/dict specifying rates, capacities, mode, duration, warm-up, and seeds.
- **`SimulationResult`**: Immutable result dataclass/dict containing:
  - Performance metrics: $W, W_q, R_{95}, L, L_q, X, P_{\text{block}}$
  - Per-station metrics: $W_1, W_2, W_3, \rho_1, \rho_2, \rho_3$
  - Validation metrics: Little's Law check, flow conservation check
  - Metadata: seeds, warm_up, end_time, mode, timestamp

### 4.2. Mock Runner Implementation
The Mock Runner uses analytical Jackson network formulas and finite-capacity $M/M/c/K$ approximations with added stochastic perturbation to simulate multi-seed variance. This allows Dev 4 to test:
- Config loading and parsing
- Multi-seed execution loops
- Raw CSV export
- Summary JSON aggregation
- Plotting pipeline
completely offline before Dev 2 completes the integrated `network_runner.py`.
