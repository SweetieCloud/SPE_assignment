# Verification Report (G1 — Dev 3)

- Replications: `5` seeds (`[1, 2, 3, 4, 5]`)
- Measurement window: `warmup=40.0s`, `end_time=440.0s`, `T_measured=400.0s`
- Time unit in code: seconds (s); reported below in ms / % / req/s.

## 1. Six Single-Queue Models vs Analytical Theory

| Model | c | K | rho/a | W sim (ms) | W theo (ms) | Rel err (%) | L sim | L theo | P_block sim (%) | P_block theo (%) | Conservation |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| M/M/1 | 1 | inf | 0.30 | 28.806 | 28.571 | 0.82% | 0.430 | 0.429 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.50 | 40.087 | 40.000 | 0.22% | 1.004 | 1.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.70 | 66.073 | 66.667 | 0.89% | 2.322 | 2.333 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.80 | 96.826 | 100.000 | 3.17% | 3.883 | 4.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.90 | 185.563 | 200.000 | 7.22% | 8.376 | 9.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.95 | 411.256 | 400.000 | 2.81% | 19.578 | 19.000 | 0.000% | 0.000% | PASS |
| M/M/1/K | 1 | 10 | 0.30 | 28.806 | 28.570 | 0.83% | 0.430 | 0.429 | 0.000% | 0.000% | PASS |
| M/M/1/K | 1 | 10 | 0.50 | 40.013 | 39.804 | 0.52% | 1.001 | 0.995 | 0.056% | 0.049% | PASS |
| M/M/1/K | 1 | 10 | 0.70 | 61.728 | 60.853 | 1.44% | 2.151 | 2.111 | 0.854% | 0.865% | PASS |
| M/M/1/K | 1 | 10 | 0.80 | 75.834 | 75.942 | 0.14% | 2.971 | 2.966 | 2.278% | 2.349% | PASS |
| M/M/1/K | 1 | 10 | 0.90 | 92.840 | 92.932 | 0.10% | 3.977 | 3.969 | 5.067% | 5.081% | PASS |
| M/M/1/K | 1 | 10 | 0.95 | 101.149 | 101.574 | 0.42% | 4.480 | 4.490 | 6.965% | 6.943% | PASS |
| M/M/1/K | 1 | 10 | 1.20 | 138.001 | 138.523 | 0.38% | 6.703 | 6.711 | 19.156% | 19.259% | PASS |
| M/M/inf | inf | inf | 1.20 | 19.985 | 20.000 | 0.08% | 1.201 | 1.200 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 2.00 | 19.962 | 20.000 | 0.19% | 1.999 | 2.000 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 2.80 | 20.001 | 20.000 | 0.00% | 2.803 | 2.800 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.20 | 20.025 | 20.000 | 0.12% | 3.210 | 3.200 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.60 | 20.030 | 20.000 | 0.15% | 3.613 | 3.600 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.80 | 20.030 | 20.000 | 0.15% | 3.816 | 3.800 | 0.000% | 0.000% | PASS |
| M/M/n/n | 4 | 4 | 0.30 | 19.985 | 20.000 | 0.07% | 1.169 | 1.169 | 2.654% | 2.623% | PASS |
| M/M/n/n | 4 | 4 | 0.50 | 19.968 | 20.000 | 0.16% | 1.808 | 1.810 | 9.592% | 9.524% | PASS |
| M/M/n/n | 4 | 4 | 0.70 | 19.989 | 20.000 | 0.06% | 2.283 | 2.286 | 18.493% | 18.372% | PASS |
| M/M/n/n | 4 | 4 | 0.80 | 19.991 | 20.000 | 0.05% | 2.473 | 2.470 | 22.815% | 22.814% | PASS |
| M/M/n/n | 4 | 4 | 0.90 | 19.993 | 20.000 | 0.03% | 2.625 | 2.626 | 27.203% | 27.069% | PASS |
| M/M/n/n | 4 | 4 | 0.95 | 20.001 | 20.000 | 0.01% | 2.697 | 2.694 | 29.212% | 29.102% | PASS |
| M/M/n/n | 4 | 4 | 1.20 | 20.018 | 20.000 | 0.09% | 2.970 | 2.965 | 38.276% | 38.221% | PASS |
| M/M/c | 4 | inf | 0.30 | 20.261 | 20.265 | 0.02% | 1.218 | 1.216 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.50 | 21.710 | 21.739 | 0.13% | 2.174 | 2.174 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.70 | 27.234 | 27.144 | 0.33% | 3.817 | 3.800 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.80 | 35.194 | 34.911 | 0.81% | 5.641 | 5.586 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.90 | 60.222 | 59.388 | 1.41% | 10.866 | 10.690 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.95 | 117.580 | 109.142 | 7.73% | 22.403 | 20.737 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.30 | 20.261 | 20.265 | 0.02% | 1.218 | 1.216 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.50 | 21.710 | 21.739 | 0.13% | 2.174 | 2.174 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.70 | 27.020 | 27.017 | 0.01% | 3.785 | 3.781 | 0.043% | 0.043% | PASS |
| M/M/c/K | 4 | 20 | 0.80 | 33.527 | 33.373 | 0.46% | 5.355 | 5.321 | 0.357% | 0.340% | PASS |
| M/M/c/K | 4 | 20 | 0.90 | 43.996 | 43.900 | 0.22% | 7.801 | 7.769 | 1.710% | 1.680% | PASS |
| M/M/c/K | 4 | 20 | 0.95 | 50.977 | 50.479 | 0.98% | 9.399 | 9.291 | 3.216% | 3.127% | PASS |
| M/M/c/K | 4 | 20 | 1.20 | 78.956 | 78.493 | 0.59% | 15.685 | 15.600 | 17.364% | 17.191% | PASS |

## 2. Open Jackson Network ($K = \infty$, $\lambda = 90\text{ req/s}$, $p = 0.4$) — Per Station

| Station | W sim (ms) | W theo (ms) | Wq sim (ms) | Wq theo (ms) | L sim | L theo | U sim (%) | U theo (%) | X sim | X theo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Q1 | 2.446 | 2.439 | 0.445 | 0.439 | 0.221 | 0.220 | 18.04% | 18.00% | 90.15 | 90.00 |
| Q2 | 30.388 | 30.189 | 10.334 | 10.189 | 4.561 | 4.528 | 75.24% | 75.00% | 150.07 | 150.00 |
| Q3 | 50.176 | 50.129 | 0.121 | 0.129 | 3.006 | 3.008 | 37.49% | 37.50% | 59.91 | 60.00 |

## 3. 3-Station Network Scenarios (Jackson vs Finite-$K_2$)

| Scenario | lam | K2 | Policy | W sim (ms) | W Jackson (ms) | Wq sim (ms) | R95 sim (ms) | L sim | X sim | P_block sim (%) | P_block FK-approx (%) | Conservation |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Jackson_Kinf_lam90 | 90 | inf | hold | 86.38 | 86.17 | 17.73 | 294.51 | 7.788 | 90.15 | 0.0000% | 0.0000% | PASS |
| Baseline_K50_lam90 | 90 | 50 | hold | 86.38 | 86.17 | 17.73 | 294.51 | 7.788 | 90.15 | 0.0000% | 0.0000% | PASS |
| HighLoad_K50_lam115_hold | 115 | 50 | hold | 194.96 | 251.48 | 126.29 | 593.92 | 22.301 | 114.44 | 0.7189% | 0.6098% | PASS |
| HighLoad_K50_lam115_overflow | 115 | 50 | overflow | 194.96 | 251.48 | 126.29 | 593.92 | 22.301 | 114.44 | 0.7189% | 0.6098% | PASS |
| TightCap_K10_lam90_hold | 90 | 10 | hold | 79.74 | 86.17 | 11.12 | 276.14 | 6.988 | 87.57 | 2.8690% | 2.4321% | PASS |
| TightCap_K10_lam90_overflow | 90 | 10 | overflow | 79.74 | 86.17 | 11.12 | 276.14 | 6.988 | 87.57 | 2.8690% | 2.4321% | PASS |
| Overload_K10_lam115_hold | 115 | 10 | hold | 89.07 | 251.48 | 20.37 | 298.15 | 9.263 | 103.65 | 10.0631% | 9.0278% | PASS |
| Overload_K10_lam115_overflow | 115 | 10 | overflow | 89.07 | 251.48 | 20.37 | 298.15 | 9.263 | 103.65 | 10.0631% | 9.0278% | PASS |

## 4. Interpretation: Finite Capacity & Feedback Deviations from Jackson (D3.7)

1. **Jackson $K = \infty$ exactness:** With $K_2 = \infty$ at $\lambda = 90\text{ req/s}$, simulation closely matches Phase 1 Tables 5.2 & 5.3 ($W \approx 86.2\text{ ms}$, $W_q \approx 17.5\text{ ms}$, $L \approx 7.76$, $\rho_2 \approx 75\%$).
2. **Baseline $K_2 = 50, \lambda = 90$:** Since $P_{\text{block}} \approx 2.3 \times 10^{-7}$, finite capacity rarely triggers and Jackson remains an accurate approximation.
3. **High load ($\lambda = 115$) or tight capacity ($K_2 = 10$):** Blocking at Q2 drops external arrivals before they enter the $Q_2 \rightleftarrows Q_3$ loop, reducing effective throughput $X = \lambda(1 - P_{\text{block}}) < \lambda$ and lowering actual $W, L$ compared to an unbounded Jackson network.
4. **Resume policy (`hold` vs `overflow`):** Because returning DB requests are never dropped and service times are i.i.d. exponential, both policies admit the same new-arrival stream and yield identical `W`, `L`, and `P_block`; they differ in state accounting (`hold` parks resumes in `n_held` outside Q2 so $N_2(t) \le K_2$, whereas `overflow` admits them directly into Q2 so $N_2(t)$ can exceed $K_2$ via `n_overflow`).
