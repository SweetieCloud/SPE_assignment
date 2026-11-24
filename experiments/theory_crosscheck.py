"""
Theory Cross-Check Module (Dev 3 x Dev 4 Integration).

Bridges Dev 3's analytical queueing theory (websim/theory.py) with Dev 4's
SimulationResult contract to verify theoretical predictions against
discrete-event simulation outcomes.

Invariants checked (identical thresholds as Dev 3's check_conservation):
  1. Little's Law:        L   ≈ X · W          (rel_tol = 5%)
  2. Flow Conservation:   X   ≈ λ · (1 - P_block) (rel_tol = 5%)
  3. Theory Agreement:    W_sim ≈ W_theo       (rel_tol = 10% by default)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from experiments.contracts import SimulationResult
from websim.theory import web_server_jackson_theory, JacksonNetworkTheoryResult


@dataclass(frozen=True)
class TheoreticalComparison:
    """Side-by-side comparison of theoretical and simulated performance metrics."""

    # Theoretical predictions from Dev 3's Jackson network solver
    theory_W_s: float          # Mean response time (s)
    theory_Wq_s: float         # Mean waiting time (s)
    theory_X: float            # Throughput (req/s)
    theory_L: float            # Mean system population
    theory_Lq: float           # Mean queue population
    theory_rho2: float         # Worker pool utilisation

    # Simulation observations (from SimulationResult)
    sim_W_s: float
    sim_Wq_s: float
    sim_X: float
    sim_L: float
    sim_blocking_prob: float

    # Invariant error magnitudes
    littles_law_err: float      # |L_sim - X_sim · W_sim| / L_sim
    flow_balance_err: float     # |X_sim - λ·(1-P_block)| / X_sim
    theory_W_rel_err: float     # |W_sim - W_theo| / W_theo

    # Pass / fail flags
    littles_law_ok: bool
    flow_balance_ok: bool
    theory_agreement_ok: bool

    @property
    def all_passed(self) -> bool:
        """True when all three checks pass simultaneously."""
        return self.littles_law_ok and self.flow_balance_ok and self.theory_agreement_ok

    def summary(self) -> str:
        """Human-readable one-line summary."""
        status = "PASS" if self.all_passed else "FAIL"
        return (
            f"[{status}] "
            f"W={self.sim_W_s * 1000:.2f}ms (theo={self.theory_W_s * 1000:.2f}ms, "
            f"err={self.theory_W_rel_err:.1%}), "
            f"Little's err={self.littles_law_err:.1%}, "
            f"Flow err={self.flow_balance_err:.1%}"
        )


def _rel_err(observed: float, expected: float) -> float:
    """Relative error; returns nan when both values are near-zero or nan."""
    if math.isnan(observed) or math.isnan(expected):
        return math.nan
    denom = max(abs(expected), 1e-12)
    return abs(observed - expected) / denom


def cross_check(
    result: SimulationResult,
    arrival_rate: float,
    mu: Tuple[float, float, float] = (500.0, 50.0, 20.0),
    c: Tuple[int, int, int] = (1, 4, 8),
    routing_p: float = 0.4,
    invariant_tol: float = 0.05,
    theory_tol: float = 0.10,
) -> TheoreticalComparison:
    """
    Compare a SimulationResult against Dev 3's Jackson-network theory.

    Args:
        result:        Single-replication SimulationResult from LiveRunner.
        arrival_rate:  Nominal λ in req/s (from SimulationConfig).
        mu:            Station service rates (mu1, mu2, mu3) in req/s.
        c:             Server counts (c1, c2, c3).
        routing_p:     DB query probability p.
        invariant_tol: Tolerance for Little's Law and Flow Conservation (default 5%).
        theory_tol:    Tolerance for W_sim vs W_theoretical agreement (default 10%).

    Returns:
        TheoreticalComparison dataclass with all computed errors and pass/fail flags.
    """
    # --- Theoretical prediction via Dev 3's Jackson solver ---
    theo: JacksonNetworkTheoryResult = web_server_jackson_theory(
        lam=arrival_rate,
        mu=mu,
        c=c,
        p=routing_p,
    )
    theo_sys = theo.system   # Dict[str, float]: W, Wq, L, Lq, X, U, P_block …
    # --- Extract simulation values ---
    sim_W  = result.response_time_mean    # seconds
    sim_Wq = result.waiting_time_mean     # seconds
    sim_X  = result.throughput            # req/s
    sim_L  = result.queue_length_mean
    p_blk  = result.blocking_prob

    # --- Invariant 1: Little's Law  L ≈ X · W ---
    expected_L = sim_X * sim_W
    ll_err = _rel_err(sim_L, expected_L)
    ll_ok  = math.isnan(ll_err) or ll_err <= invariant_tol

    # --- Invariant 2: Flow Conservation  X ≈ λ · (1 - P_block) ---
    expected_X = arrival_rate * (1.0 - p_blk)
    fb_err = _rel_err(sim_X, expected_X)
    fb_ok  = math.isnan(fb_err) or fb_err <= invariant_tol

    # --- Theory Agreement: W_sim ≈ W_theo ---
    th_err = _rel_err(sim_W, theo_sys["W"])
    th_ok  = math.isnan(th_err) or th_err <= theory_tol

    # Worker pool utilisation from theory (rho_2 = lambda_eff_2 / (c2 * mu2))
    lam_eff_2 = arrival_rate / (1.0 - routing_p)   # visits/s to Q2 (geometric feedback)
    rho2 = lam_eff_2 / (c[1] * mu[1])

    return TheoreticalComparison(
        theory_W_s=theo_sys["W"],
        theory_Wq_s=theo_sys["Wq"],
        theory_X=theo_sys["X"],
        theory_L=theo_sys["L"],
        theory_Lq=theo_sys["Lq"],
        theory_rho2=rho2,
        sim_W_s=sim_W,
        sim_Wq_s=sim_Wq,
        sim_X=sim_X,
        sim_L=sim_L,
        sim_blocking_prob=p_blk,
        littles_law_err=ll_err,
        flow_balance_err=fb_err,
        theory_W_rel_err=th_err,
        littles_law_ok=ll_ok,
        flow_balance_ok=fb_ok,
        theory_agreement_ok=th_ok,
    )


def cross_check_batch(
    results: list[SimulationResult],
    arrival_rate: float,
    mu: Tuple[float, float, float] = (500.0, 50.0, 20.0),
    c: Tuple[int, int, int] = (1, 4, 8),
    routing_p: float = 0.4,
    invariant_tol: float = 0.05,
    theory_tol: float = 0.10,
) -> Dict[int, TheoreticalComparison]:
    """
    Run cross_check for each replication in a batch.

    Returns a dict mapping seed → TheoreticalComparison.
    """
    return {
        r.seed: cross_check(
            result=r,
            arrival_rate=arrival_rate,
            mu=mu,
            c=c,
            routing_p=routing_p,
            invariant_tol=invariant_tol,
            theory_tol=theory_tol,
        )
        for r in results
    }
