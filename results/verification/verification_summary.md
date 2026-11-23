# Verification Report (G1 — Dev 3)

- Replications: `5` seeds (`[1, 2, 3, 4, 5]`)
- Measurement window: `warmup=20.0s`, `end_time=170.0s`, `T_measured=150.0s`
- Time unit in code: seconds (s); reported below in ms / % / req/s.

## 1. Six Single-Queue Models vs Analytical Theory

| Model | c | K | rho/a | W sim (ms) | W theo (ms) | Rel err (%) | L sim | L theo | P_block sim (%) | P_block theo (%) | Conservation |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| M/M/1 | 1 | inf | 0.30 | 29.459 | 28.571 | 3.11% | 0.434 | 0.429 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.50 | 40.298 | 40.000 | 0.75% | 0.998 | 1.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.70 | 66.056 | 66.667 | 0.92% | 2.300 | 2.333 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.80 | 97.304 | 100.000 | 2.70% | 3.874 | 4.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.90 | 185.931 | 200.000 | 7.03% | 8.345 | 9.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.95 | 388.685 | 400.000 | 2.83% | 18.468 | 19.000 | 0.000% | 0.000% | PASS |
| M/M/1/K | 1 | 10 | 0.30 | 29.459 | 28.570 | 3.11% | 0.434 | 0.429 | 0.000% | 0.000% | PASS |
| M/M/1/K | 1 | 10 | 0.50 | 39.580 | 39.804 | 0.56% | 0.979 | 0.995 | 0.076% | 0.049% | PASS |
| M/M/1/K | 1 | 10 | 0.70 | 61.323 | 60.853 | 0.77% | 2.120 | 2.111 | 0.723% | 0.865% | PASS |
| M/M/1/K | 1 | 10 | 0.80 | 76.004 | 75.942 | 0.08% | 2.961 | 2.966 | 2.179% | 2.349% | PASS |
| M/M/1/K | 1 | 10 | 0.90 | 93.583 | 92.932 | 0.70% | 3.984 | 3.969 | 5.101% | 5.081% | PASS |
| M/M/1/K | 1 | 10 | 0.95 | 103.170 | 101.574 | 1.57% | 4.529 | 4.490 | 7.270% | 6.943% | PASS |
| M/M/1/K | 1 | 10 | 1.20 | 139.124 | 138.523 | 0.43% | 6.718 | 6.711 | 19.717% | 19.259% | PASS |
| M/M/inf | inf | inf | 1.20 | 20.048 | 20.000 | 0.24% | 1.206 | 1.200 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 2.00 | 19.985 | 20.000 | 0.08% | 2.004 | 2.000 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 2.80 | 19.968 | 20.000 | 0.16% | 2.801 | 2.800 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.20 | 19.962 | 20.000 | 0.19% | 3.201 | 3.200 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.60 | 19.963 | 20.000 | 0.18% | 3.602 | 3.600 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.80 | 19.953 | 20.000 | 0.24% | 3.802 | 3.800 | 0.000% | 0.000% | PASS |
| M/M/n/n | 4 | 4 | 0.30 | 20.069 | 20.000 | 0.34% | 1.174 | 1.169 | 2.693% | 2.623% | PASS |
| M/M/n/n | 4 | 4 | 0.50 | 19.992 | 20.000 | 0.04% | 1.808 | 1.810 | 9.850% | 9.524% | PASS |
| M/M/n/n | 4 | 4 | 0.70 | 19.950 | 20.000 | 0.25% | 2.282 | 2.286 | 18.483% | 18.372% | PASS |
| M/M/n/n | 4 | 4 | 0.80 | 19.976 | 20.000 | 0.12% | 2.471 | 2.470 | 22.857% | 22.814% | PASS |
| M/M/n/n | 4 | 4 | 0.90 | 19.956 | 20.000 | 0.22% | 2.624 | 2.626 | 27.125% | 27.069% | PASS |
| M/M/n/n | 4 | 4 | 0.95 | 19.952 | 20.000 | 0.24% | 2.691 | 2.694 | 29.221% | 29.102% | PASS |
| M/M/n/n | 4 | 4 | 1.20 | 19.983 | 20.000 | 0.08% | 2.964 | 2.965 | 38.271% | 38.221% | PASS |
| M/M/c | 4 | inf | 0.30 | 20.309 | 20.265 | 0.22% | 1.221 | 1.216 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.50 | 21.754 | 21.739 | 0.07% | 2.182 | 2.174 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.70 | 26.943 | 27.144 | 0.74% | 3.780 | 3.800 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.80 | 34.083 | 34.911 | 2.37% | 5.465 | 5.586 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.90 | 54.693 | 59.388 | 7.90% | 9.868 | 10.690 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.95 | 104.840 | 109.142 | 3.94% | 19.978 | 20.737 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.30 | 20.309 | 20.265 | 0.22% | 1.221 | 1.216 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.50 | 21.754 | 21.739 | 0.07% | 2.182 | 2.174 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.70 | 26.795 | 27.017 | 0.82% | 3.758 | 3.781 | 0.027% | 0.043% | PASS |
| M/M/c/K | 4 | 20 | 0.80 | 32.944 | 33.373 | 1.28% | 5.268 | 5.321 | 0.271% | 0.340% | PASS |
| M/M/c/K | 4 | 20 | 0.90 | 43.238 | 43.900 | 1.51% | 7.684 | 7.769 | 1.505% | 1.680% | PASS |
| M/M/c/K | 4 | 20 | 0.95 | 50.056 | 50.479 | 0.84% | 9.245 | 9.291 | 3.073% | 3.127% | PASS |
| M/M/c/K | 4 | 20 | 1.20 | 78.647 | 78.493 | 0.20% | 15.667 | 15.600 | 17.097% | 17.191% | PASS |

## 2. Open Jackson Network ($K = \infty$, $\lambda = 90\text{ req/s}$, $p = 0.4$) — Per Station

| Station | W sim (ms) | W theo (ms) | Wq sim (ms) | Wq theo (ms) | L sim | L theo | U sim (%) | U theo (%) | X sim | X theo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Q1 | 2.432 | 2.439 | 0.439 | 0.439 | 0.220 | 0.220 | 18.01% | 18.00% | 90.40 | 90.00 |
| Q2 | 30.676 | 30.189 | 10.643 | 10.189 | 4.622 | 4.528 | 75.46% | 75.00% | 150.69 | 150.00 |
| Q3 | 50.341 | 50.129 | 0.126 | 0.129 | 3.034 | 3.008 | 37.83% | 37.50% | 60.27 | 60.00 |

## 3. 3-Station Network Scenarios (Jackson vs Finite-$K_2$)

| Scenario | lam | K2 | Policy | W sim (ms) | W Jackson (ms) | Wq sim (ms) | R95 sim (ms) | L sim | X sim | P_block sim (%) | P_block FK-approx (%) | Conservation |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Jackson_Kinf_lam90 | 90 | inf | hold | 87.14 | 86.17 | 18.27 | 295.81 | 7.876 | 90.42 | 0.0000% | 0.0000% | PASS |
| Baseline_K50_lam90 | 90 | 50 | hold | 87.14 | 86.17 | 18.27 | 295.81 | 7.876 | 90.42 | 0.0000% | 0.0000% | PASS |
| HighLoad_K50_lam115_hold | 115 | 50 | hold | 200.23 | 251.48 | 131.39 | 608.55 | 22.945 | 114.49 | 0.8163% | 0.6098% | PASS |
| HighLoad_K50_lam115_overflow | 115 | 50 | overflow | 200.23 | 251.48 | 131.39 | 608.55 | 22.945 | 114.49 | 0.8163% | 0.6098% | PASS |
| TightCap_K10_lam90_hold | 90 | 10 | hold | 80.03 | 86.17 | 11.15 | 277.54 | 7.022 | 87.64 | 3.0216% | 2.4321% | PASS |
| TightCap_K10_lam90_overflow | 90 | 10 | overflow | 80.03 | 86.17 | 11.15 | 277.54 | 7.022 | 87.64 | 3.0216% | 2.4321% | PASS |
| Overload_K10_lam115_hold | 115 | 10 | hold | 89.40 | 251.48 | 20.46 | 301.40 | 9.295 | 103.61 | 10.2568% | 9.0278% | PASS |
| Overload_K10_lam115_overflow | 115 | 10 | overflow | 89.40 | 251.48 | 20.46 | 301.40 | 9.295 | 103.61 | 10.2568% | 9.0278% | PASS |

## 4. Interpretation: Finite Capacity & Feedback Deviations from Jackson (D3.7)

1. **Jackson $K = \infty$ exactness:** With $K_2 = \infty$ at $\lambda = 90\text{ req/s}$, simulation closely matches Phase 1 Tables 5.2 & 5.3 ($W \approx 86.2\text{ ms}$, $W_q \approx 17.5\text{ ms}$, $L \approx 7.76$, $\rho_2 \approx 75\%$).
2. **Baseline $K_2 = 50, \lambda = 90$:** Since $P_{\text{block}} \approx 2.3 \times 10^{-7}$, finite capacity rarely triggers and Jackson remains an accurate approximation.
3. **High load ($\lambda = 115$) or tight capacity ($K_2 = 10$):** Blocking at Q2 drops external arrivals before they enter the $Q_2 \rightleftarrows Q_3$ loop, reducing effective throughput $X = \lambda(1 - P_{\text{block}}) < \lambda$ and lowering actual $W, L$ compared to an unbounded Jackson network.
4. **Resume policy (`hold` vs `overflow`):** Because returning DB requests are never dropped and service times are i.i.d. exponential, both policies admit the same new-arrival stream and yield identical `W`, `L`, and `P_block`; they differ in state accounting (`hold` parks resumes in `n_held` outside Q2 so $N_2(t) \le K_2$, whereas `overflow` admits them directly into Q2 so $N_2(t)$ can exceed $K_2$ via `n_overflow`).
