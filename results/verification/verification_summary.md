# Verification Report (G1 — Dev 3)

- Replications: `3` seeds (`[1, 2, 3]`)
- Measurement window: `warmup=20.0s`, `end_time=120.0s`, `T_measured=100.0s`
- Time unit in code: seconds (s); reported below in ms / % / req/s.

## 1. Six Single-Queue Models vs Analytical Theory

| Model | c | K | rho/a | W sim (ms) | W theo (ms) | Rel err (%) | L sim | L theo | P_block sim (%) | P_block theo (%) | Conservation |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| M/M/1 | 1 | inf | 0.30 | 28.850 | 28.571 | 0.98% | 0.424 | 0.429 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.50 | 39.920 | 40.000 | 0.20% | 0.976 | 1.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.70 | 64.610 | 66.667 | 3.08% | 2.222 | 2.333 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.80 | 94.698 | 100.000 | 5.30% | 3.729 | 4.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.90 | 170.374 | 200.000 | 14.81% | 7.590 | 9.000 | 0.000% | 0.000% | PASS |
| M/M/1 | 1 | inf | 0.95 | 292.697 | 400.000 | 26.83% | 13.790 | 19.000 | 0.000% | 0.000% | PASS |
| M/M/1/K | 1 | 10 | 0.30 | 28.850 | 28.570 | 0.98% | 0.424 | 0.429 | 0.000% | 0.000% | PASS |
| M/M/1/K | 1 | 10 | 0.50 | 38.934 | 39.804 | 2.19% | 0.951 | 0.995 | 0.109% | 0.049% | PASS |
| M/M/1/K | 1 | 10 | 0.70 | 60.553 | 60.853 | 0.49% | 2.067 | 2.111 | 0.717% | 0.865% | PASS |
| M/M/1/K | 1 | 10 | 0.80 | 72.651 | 75.942 | 4.33% | 2.800 | 2.966 | 2.081% | 2.349% | PASS |
| M/M/1/K | 1 | 10 | 0.90 | 92.934 | 92.932 | 0.00% | 3.946 | 3.969 | 4.730% | 5.081% | PASS |
| M/M/1/K | 1 | 10 | 0.95 | 101.526 | 101.574 | 0.05% | 4.434 | 4.490 | 7.166% | 6.943% | PASS |
| M/M/1/K | 1 | 10 | 1.20 | 138.081 | 138.523 | 0.32% | 6.657 | 6.711 | 19.093% | 19.259% | PASS |
| M/M/inf | inf | inf | 1.20 | 20.151 | 20.000 | 0.75% | 1.201 | 1.200 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 2.00 | 20.012 | 20.000 | 0.06% | 2.004 | 2.000 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 2.80 | 20.068 | 20.000 | 0.34% | 2.825 | 2.800 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.20 | 20.031 | 20.000 | 0.15% | 3.224 | 3.200 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.60 | 20.038 | 20.000 | 0.19% | 3.621 | 3.600 | 0.000% | 0.000% | PASS |
| M/M/inf | inf | inf | 3.80 | 20.016 | 20.000 | 0.08% | 3.818 | 3.800 | 0.000% | 0.000% | PASS |
| M/M/n/n | 4 | 4 | 0.30 | 20.131 | 20.000 | 0.66% | 1.167 | 1.169 | 2.728% | 2.623% | PASS |
| M/M/n/n | 4 | 4 | 0.50 | 20.049 | 20.000 | 0.24% | 1.810 | 1.810 | 9.802% | 9.524% | PASS |
| M/M/n/n | 4 | 4 | 0.70 | 20.031 | 20.000 | 0.15% | 2.288 | 2.286 | 18.823% | 18.372% | PASS |
| M/M/n/n | 4 | 4 | 0.80 | 20.033 | 20.000 | 0.17% | 2.479 | 2.470 | 23.110% | 22.814% | PASS |
| M/M/n/n | 4 | 4 | 0.90 | 20.068 | 20.000 | 0.34% | 2.629 | 2.626 | 27.481% | 27.069% | PASS |
| M/M/n/n | 4 | 4 | 0.95 | 20.092 | 20.000 | 0.46% | 2.694 | 2.694 | 29.691% | 29.102% | PASS |
| M/M/n/n | 4 | 4 | 1.20 | 20.087 | 20.000 | 0.43% | 2.965 | 2.965 | 38.560% | 38.221% | PASS |
| M/M/c | 4 | inf | 0.30 | 20.429 | 20.265 | 0.81% | 1.217 | 1.216 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.50 | 21.853 | 21.739 | 0.52% | 2.188 | 2.174 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.70 | 27.447 | 27.144 | 1.12% | 3.864 | 3.800 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.80 | 35.111 | 34.911 | 0.57% | 5.651 | 5.586 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.90 | 57.855 | 59.388 | 2.58% | 10.450 | 10.690 | 0.000% | 0.000% | PASS |
| M/M/c | 4 | inf | 0.95 | 120.893 | 109.142 | 10.77% | 23.073 | 20.737 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.30 | 20.429 | 20.265 | 0.81% | 1.217 | 1.216 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.50 | 21.853 | 21.739 | 0.52% | 2.188 | 2.174 | 0.000% | 0.000% | PASS |
| M/M/c/K | 4 | 20 | 0.70 | 27.350 | 27.017 | 1.23% | 3.849 | 3.781 | 0.028% | 0.043% | PASS |
| M/M/c/K | 4 | 20 | 0.80 | 33.761 | 33.373 | 1.16% | 5.416 | 5.321 | 0.323% | 0.340% | PASS |
| M/M/c/K | 4 | 20 | 0.90 | 44.574 | 43.900 | 1.54% | 7.922 | 7.769 | 1.609% | 1.680% | PASS |
| M/M/c/K | 4 | 20 | 0.95 | 50.485 | 50.479 | 0.01% | 9.331 | 9.291 | 3.098% | 3.127% | PASS |
| M/M/c/K | 4 | 20 | 1.20 | 79.410 | 78.493 | 1.17% | 15.779 | 15.600 | 17.296% | 17.191% | PASS |

## 2. Open Jackson Network ($K = \infty$, $\lambda = 90\text{ req/s}$, $p = 0.4$) — Per Station

| Station | W sim (ms) | W theo (ms) | Wq sim (ms) | Wq theo (ms) | L sim | L theo | U sim (%) | U theo (%) | X sim | X theo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Q1 | 2.420 | 2.439 | 0.427 | 0.439 | 0.218 | 0.220 | 17.94% | 18.00% | 90.03 | 90.00 |
| Q2 | 30.280 | 30.189 | 10.328 | 10.189 | 4.536 | 4.528 | 74.72% | 75.00% | 149.84 | 150.00 |
| Q3 | 50.202 | 50.129 | 0.120 | 0.129 | 3.001 | 3.008 | 37.42% | 37.50% | 59.79 | 60.00 |

## 3. 3-Station Network Scenarios (Jackson vs Finite-$K_2$)

| Scenario | lam | K2 | Policy | W sim (ms) | W Jackson (ms) | Wq sim (ms) | R95 sim (ms) | L sim | X sim | P_block sim (%) | P_block FK-approx (%) | Conservation |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Jackson_Kinf_lam90 | 90 | inf | hold | 86.15 | 86.17 | 17.70 | 292.58 | 7.755 | 90.04 | 0.0000% | 0.0000% | PASS |
| Baseline_K50_lam90 | 90 | 50 | hold | 86.15 | 86.17 | 17.70 | 292.58 | 7.755 | 90.04 | 0.0000% | 0.0000% | PASS |
| HighLoad_K50_lam115_hold | 115 | 50 | hold | 185.85 | 251.48 | 117.33 | 573.94 | 21.331 | 114.80 | 0.6773% | 0.6098% | PASS |
| HighLoad_K50_lam115_overflow | 115 | 50 | overflow | 185.85 | 251.48 | 117.33 | 573.94 | 21.331 | 114.80 | 0.6773% | 0.6098% | PASS |
| TightCap_K10_lam90_hold | 90 | 10 | hold | 79.36 | 86.17 | 10.98 | 277.16 | 6.947 | 87.39 | 2.8977% | 2.4321% | PASS |
| TightCap_K10_lam90_overflow | 90 | 10 | overflow | 79.36 | 86.17 | 10.98 | 277.16 | 6.947 | 87.39 | 2.8977% | 2.4321% | PASS |
| Overload_K10_lam115_hold | 115 | 10 | hold | 88.76 | 251.48 | 20.17 | 301.50 | 9.237 | 103.78 | 10.1919% | 9.0278% | PASS |
| Overload_K10_lam115_overflow | 115 | 10 | overflow | 88.76 | 251.48 | 20.17 | 301.50 | 9.237 | 103.78 | 10.1919% | 9.0278% | PASS |

## 4. Interpretation: Finite Capacity & Feedback Deviations from Jackson (D3.7)

1. **Jackson $K = \infty$ exactness:** With $K_2 = \infty$ at $\lambda = 90\text{ req/s}$, simulation closely matches Phase 1 Tables 5.2 & 5.3 ($W \approx 86.2\text{ ms}$, $W_q \approx 17.5\text{ ms}$, $L \approx 7.76$, $\rho_2 \approx 75\%$).
2. **Baseline $K_2 = 50, \lambda = 90$:** Since $P_{\text{block}} \approx 2.3 \times 10^{-7}$, finite capacity rarely triggers and Jackson remains an accurate approximation.
3. **High load ($\lambda = 115$) or tight capacity ($K_2 = 10$):** Blocking at Q2 drops external arrivals before they enter the $Q_2 \rightleftarrows Q_3$ loop, reducing effective throughput $X = \lambda(1 - P_{\text{block}}) < \lambda$ and lowering actual $W, L$ compared to an unbounded Jackson network.
4. **Resume policy (`hold` vs `overflow`):** Because returning DB requests are never dropped and service times are i.i.d. exponential, both policies admit the same new-arrival stream and yield identical `W`, `L`, and `P_block`; they differ in state accounting (`hold` parks resumes in `n_held` outside Q2 so $N_2(t) \le K_2$, whereas `overflow` admits them directly into Q2 so $N_2(t)$ can exceed $K_2$ via `n_overflow`).
