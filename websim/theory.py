"""Analytical queueing theory & open Jackson network solver (Dev 3: D3.3, D3.4).

Implements exact closed-form / birth-death solutions from Phase 1 Section 3.2 for:
* Six single-queue models: M/M/1, M/M/1/K, M/M/inf, M/M/n/n, M/M/c, M/M/c/K
* Open Jackson network (K = inf) traffic equations and station/system metrics
* Phase 1 finite-K baseline approximation for Q1 -> Q2(M/M/4/50) <-> Q3

All rates are in **req/s**, times in **seconds (s)**, and probabilities /
utilizations in **[0.0, 1.0]** (use ``to_display_units`` for ms / % formatting).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .single_queue_runner import INF, UnstableModelError, canonical_model, resolve_c_K


@dataclass(frozen=True)
class QueueTheoryResult:
    """Theoretical performance metrics for a single queueing station."""
    model: str
    lam: float
    lam_eff: float
    mu: float
    c: float
    K: float
    rho: Optional[float]          # lam / (c * mu), None for c = inf
    W: float                      # s
    Wq: float                     # s
    R95: float                    # s (nan if no simple closed form)
    L: float
    Lq: float
    U: float                      # server utilization in [0, 1] (nan for c = inf)
    mean_busy: float
    X: float                      # throughput = lam_eff (req/s)
    P_block: float                # blocking probability in [0, 1]
    extra: Dict[str, float]

    def as_dict(self) -> Dict[str, float]:
        return {
            "W": self.W,
            "Wq": self.Wq,
            "R95": self.R95,
            "L": self.L,
            "Lq": self.Lq,
            "U": self.U,
            "mean_busy": self.mean_busy,
            "X": self.X,
            "P_block": self.P_block,
        }


def erlang_b(n: int, a: float) -> float:
    """Erlang-B blocking probability B(n, a) via stable recurrence."""
    if n < 0:
        raise ValueError(f"n must be >= 0, got {n}")
    if a < 0:
        raise ValueError(f"offered load a must be >= 0, got {a}")
    b = 1.0
    for k in range(1, n + 1):
        b = (a * b) / (k + a * b)
    return b


def erlang_c(c: int, a: float) -> float:
    """Erlang-C delay probability C(c, a) for M/M/c with rho = a / c < 1."""
    if c <= 0:
        raise ValueError(f"c must be >= 1, got {c}")
    rho = a / c
    if rho >= 1.0:
        raise UnstableModelError(f"M/M/{c} is unstable with rho={rho:.4f} >= 1")
    if a == 0.0:
        return 0.0

    # Iterative computation avoids factorial overflow for larger c
    sum_terms = 1.0
    term = 1.0
    for k in range(1, c):
        term *= a / k
        sum_terms += term
    term_c = term * (a / c)
    tail = term_c / (1.0 - rho)
    return tail / (sum_terms + tail)


def _mmc_r95(c: int, lam: float, mu: float, C: float) -> float:
    """Exact 95th percentile of response time W = W_q + S in M/M/c."""
    alpha = c * mu - lam

    def tail_prob(t: float) -> float:
        e_mu = math.exp(-mu * t)
        if abs(alpha - mu) <= 1e-12 * mu:
            y_tail = (1.0 + mu * t) * e_mu
        else:
            y_tail = (mu * math.exp(-alpha * t) - alpha * e_mu) / (mu - alpha)
        return (1.0 - C) * e_mu + C * y_tail

    hi = max(1.0 / mu, 1.0 / alpha)
    while tail_prob(hi) > 0.05:
        hi *= 2.0
    lo = 0.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if tail_prob(mid) > 0.05:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def mm1_theory(lam: float, mu: float) -> QueueTheoryResult:
    """Exact steady-state metrics for M/M/1."""
    if lam <= 0 or mu <= 0:
        raise ValueError("lam and mu must be > 0")
    rho = lam / mu
    if rho >= 1.0:
        raise UnstableModelError(f"M/M/1 unstable: rho={rho:.4f} >= 1")
    L = rho / (1.0 - rho)
    Lq = (rho * rho) / (1.0 - rho)
    W = 1.0 / (mu - lam)
    Wq = rho / (mu - lam)
    R95 = math.log(20.0) / (mu - lam)
    return QueueTheoryResult(
        model="M/M/1", lam=lam, lam_eff=lam, mu=mu, c=1, K=INF, rho=rho,
        W=W, Wq=Wq, R95=R95, L=L, Lq=Lq, U=rho, mean_busy=rho, X=lam,
        P_block=0.0, extra={"p0": 1.0 - rho},
    )


def mm1k_theory(lam: float, mu: float, K: int) -> QueueTheoryResult:
    """Exact steady-state metrics for M/M/1/K (always stable; handles rho == 1)."""
    if lam <= 0 or mu <= 0 or K < 1:
        raise ValueError("need lam > 0, mu > 0, K >= 1")
    rho = lam / mu
    if abs(rho - 1.0) < 1e-12:
        p = [1.0 / (K + 1)] * (K + 1)
    else:
        # Compute p_n via ratios to avoid overflow when rho > 1 and K is large
        if rho < 1.0:
            p0 = (1.0 - rho) / (1.0 - rho ** (K + 1))
            p = [p0 * (rho ** n) for n in range(K + 1)]
        else:
            inv_rho = 1.0 / rho
            pK = (1.0 - inv_rho) / (1.0 - inv_rho ** (K + 1))
            p = [pK * (inv_rho ** (K - n)) for n in range(K + 1)]

    p0 = p[0]
    pK = p[K]
    lam_eff = lam * (1.0 - pK)
    L = sum(n * pn for n, pn in enumerate(p))
    mean_busy = 1.0 - p0
    Lq = L - mean_busy
    W = L / lam_eff
    Wq = Lq / lam_eff
    return QueueTheoryResult(
        model="M/M/1/K", lam=lam, lam_eff=lam_eff, mu=mu, c=1, K=K, rho=rho,
        W=W, Wq=Wq, R95=math.nan, L=L, Lq=Lq, U=mean_busy, mean_busy=mean_busy,
        X=lam_eff, P_block=pK, extra={"p0": p0, "pK": pK},
    )


def mminf_theory(lam: float, mu: float) -> QueueTheoryResult:
    """Exact steady-state metrics for M/M/inf."""
    if lam <= 0 or mu <= 0:
        raise ValueError("lam and mu must be > 0")
    a = lam / mu
    W = 1.0 / mu
    R95 = math.log(20.0) / mu
    return QueueTheoryResult(
        model="M/M/inf", lam=lam, lam_eff=lam, mu=mu, c=INF, K=INF, rho=None,
        W=W, Wq=0.0, R95=R95, L=a, Lq=0.0, U=math.nan, mean_busy=a,
        X=lam, P_block=0.0, extra={"a": a},
    )


def mmnn_theory(lam: float, mu: float, n: int) -> QueueTheoryResult:
    """Exact steady-state metrics for M/M/n/n (Erlang loss system)."""
    if lam <= 0 or mu <= 0 or n < 1:
        raise ValueError("need lam > 0, mu > 0, n >= 1")
    a = lam / mu
    rho = a / n
    p_block = erlang_b(n, a)
    lam_eff = lam * (1.0 - p_block)
    L = a * (1.0 - p_block)
    W = 1.0 / mu
    R95 = math.log(20.0) / mu
    return QueueTheoryResult(
        model="M/M/n/n", lam=lam, lam_eff=lam_eff, mu=mu, c=n, K=n, rho=rho,
        W=W, Wq=0.0, R95=R95, L=L, Lq=0.0, U=L / n, mean_busy=L,
        X=lam_eff, P_block=p_block, extra={"a": a, "erlang_b": p_block},
    )


def mmc_theory(lam: float, mu: float, c: int) -> QueueTheoryResult:
    """Exact steady-state metrics for M/M/c (Erlang C)."""
    if lam <= 0 or mu <= 0 or c < 1:
        raise ValueError("need lam > 0, mu > 0, c >= 1")
    a = lam / mu
    rho = a / c
    if rho >= 1.0:
        raise UnstableModelError(f"M/M/{c} unstable: rho={rho:.4f} >= 1")
    C = erlang_c(c, a)
    Lq = rho * C / (1.0 - rho)
    Wq = C / (c * mu - lam)
    W = Wq + 1.0 / mu
    L = Lq + a
    R95 = _mmc_r95(c, lam, mu, C)
    return QueueTheoryResult(
        model="M/M/c", lam=lam, lam_eff=lam, mu=mu, c=c, K=INF, rho=rho,
        W=W, Wq=Wq, R95=R95, L=L, Lq=Lq, U=rho, mean_busy=a,
        X=lam, P_block=0.0, extra={"a": a, "erlang_c": C},
    )


def mmck_theory(lam: float, mu: float, c: int, K: int) -> QueueTheoryResult:
    """Exact steady-state metrics for M/M/c/K (birth-death chain with K >= c)."""
    if lam <= 0 or mu <= 0 or c < 1 or K < c:
        raise ValueError("need lam > 0, mu > 0, c >= 1, K >= c")
    a = lam / mu
    rho = a / c
    # Unnormalized state weights scaled to prevent overflow
    weights = [1.0] * (K + 1)
    for n in range(1, K + 1):
        weights[n] = weights[n - 1] * (lam / (min(n, c) * mu))
    # Re-normalize by max weight for numerical stability when rho > 1
    max_w = max(weights)
    scaled = [w / max_w for w in weights]
    total = sum(scaled)
    p = [w / total for w in scaled]

    p0 = p[0]
    pK = p[K]
    lam_eff = lam * (1.0 - pK)
    L = sum(n * pn for n, pn in enumerate(p))
    Lq = sum(max(0, n - c) * pn for n, pn in enumerate(p))
    mean_busy = sum(min(n, c) * pn for n, pn in enumerate(p))
    W = L / lam_eff
    Wq = Lq / lam_eff
    return QueueTheoryResult(
        model="M/M/c/K", lam=lam, lam_eff=lam_eff, mu=mu, c=c, K=K, rho=rho,
        W=W, Wq=Wq, R95=math.nan, L=L, Lq=Lq, U=mean_busy / c,
        mean_busy=mean_busy, X=lam_eff, P_block=pK,
        extra={"a": a, "p0": p0, "pK": pK},
    )


def single_queue_theory(
    model: str,
    mu: float,
    lam: Optional[float] = None,
    rho: Optional[float] = None,
    a: Optional[float] = None,
    c: Optional[int] = None,
    K: Optional[int] = None,
) -> QueueTheoryResult:
    """Dispatch analytical formulas for any of the six mandatory single-queue models."""
    m = canonical_model(model)
    c_val, K_val = resolve_c_K(m, c, K)

    given = [x for x in (lam, rho, a) if x is not None]
    if len(given) != 1:
        raise ValueError("give exactly one of lam, rho, a")
    if lam is not None:
        lam_val = float(lam)
    elif a is not None:
        lam_val = float(a) * mu
    else:
        if c_val == INF:
            raise ValueError("rho is undefined for M/M/inf; pass lam or a")
        lam_val = float(rho) * float(c_val) * mu

    if m == "M/M/1":
        return mm1_theory(lam_val, mu)
    if m == "M/M/1/K":
        return mm1k_theory(lam_val, mu, int(K_val))
    if m == "M/M/inf":
        return mminf_theory(lam_val, mu)
    if m == "M/M/n/n":
        return mmnn_theory(lam_val, mu, int(c_val))
    if m == "M/M/c":
        return mmc_theory(lam_val, mu, int(c_val))
    return mmck_theory(lam_val, mu, int(c_val), int(K_val))


# ---------------------------------------------------------------------------
# Open Jackson Network Solver (D3.4)
# ---------------------------------------------------------------------------
def solve_jackson_traffic(
    external_arrivals: Sequence[float],
    routing_matrix: Sequence[Sequence[float]],
) -> List[float]:
    """Solve traffic equations lambda = (I - P^T)^{-1} a via Gaussian elimination."""
    n = len(external_arrivals)
    if n == 0 or len(routing_matrix) != n or any(len(row) != n for row in routing_matrix):
        raise ValueError("external_arrivals and routing_matrix dimensions must match")

    # Build A = I - P^T and rhs b = a
    A: List[List[float]] = [
        [(1.0 if i == j else 0.0) - float(routing_matrix[j][i]) for j in range(n)]
        for i in range(n)
    ]
    b: List[float] = [float(x) for x in external_arrivals]

    # Partial-pivot Gaussian elimination
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(A[r][col]))
        if abs(A[pivot][col]) < 1e-14:
            raise ValueError("Singular (I - P^T) matrix in Jackson traffic equations")
        if pivot != col:
            A[col], A[pivot] = A[pivot], A[col]
            b[col], b[pivot] = b[pivot], b[col]
        diag = A[col][col]
        for r in range(col + 1, n):
            factor = A[r][col] / diag
            if factor == 0.0:
                continue
            for j in range(col, n):
                A[r][j] -= factor * A[col][j]
            b[r] -= factor * b[col]

    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        rhs = b[i] - sum(A[i][j] * x[j] for j in range(i + 1, n))
        x[i] = rhs / A[i][i]
    return x


@dataclass(frozen=True)
class JacksonNetworkTheoryResult:
    """Analytical results for the 3-station open Jackson network (K = inf)."""
    lam: float
    p: float
    visit_ratios: Dict[str, float]
    station_arrivals: Dict[str, float]
    per_station: Dict[str, QueueTheoryResult]
    system: Dict[str, float]
    max_lam_nonblocking: float


def web_server_jackson_theory(
    lam: float = 90.0,
    mu: Tuple[float, float, float] = (500.0, 50.0, 20.0),
    c: Tuple[int, int, int] = (1, 4, 8),
    p: float = 0.4,
) -> JacksonNetworkTheoryResult:
    """Exact Jackson network solution (K = inf) for Q1(M/M/1) -> Q2(M/M/c2) <-> Q3(M/M/c3)."""
    if not (0.0 <= p < 1.0):
        raise ValueError(f"DB query probability p must be in [0, 1), got {p!r}")
    if lam <= 0:
        raise ValueError(f"arrival rate lam must be > 0, got {lam!r}")

    mu1, mu2, mu3 = mu
    c1, c2, c3 = c

    # Routing matrix P over (Q1, Q2, Q3): Q1->Q2 (1.0), Q2->Q3 (p), Q3->Q2 (1.0)
    P = [
        [0.0, 1.0, 0.0],
        [0.0, 0.0, p],
        [0.0, 1.0, 0.0],
    ]
    lam_vec = solve_jackson_traffic([lam, 0.0, 0.0], P)
    lam1, lam2, lam3 = lam_vec

    visit_ratios = {
        "Q1": 1.0,
        "Q2": 1.0 / (1.0 - p),
        "Q3": p / (1.0 - p),
    }
    station_arrivals = {"Q1": lam1, "Q2": lam2, "Q3": lam3}

    q1 = mmc_theory(lam1, mu1, c1) if c1 > 1 else mm1_theory(lam1, mu1)
    q2 = mmc_theory(lam2, mu2, c2) if c2 > 1 else mm1_theory(lam2, mu2)
    q3 = mmc_theory(lam3, mu3, c3) if c3 > 1 else mm1_theory(lam3, mu3)

    per_station = {"Q1": q1, "Q2": q2, "Q3": q3}
    L = q1.L + q2.L + q3.L
    Lq = q1.Lq + q2.Lq + q3.Lq
    W = L / lam
    Wq = Lq / lam
    sys_U = max(q1.U, q2.U, q3.U)
    sys_mean_busy = q1.mean_busy + q2.mean_busy + q3.mean_busy

    # Bottleneck capacity for non-blocking open Jackson network
    max_lam = min(c1 * mu1, c2 * mu2 * (1.0 - p), (c3 * mu3 * (1.0 - p) / p) if p > 0 else INF)

    return JacksonNetworkTheoryResult(
        lam=lam,
        p=p,
        visit_ratios=visit_ratios,
        station_arrivals=station_arrivals,
        per_station=per_station,
        system={
            "W": W,
            "Wq": Wq,
            "R95": math.nan,
            "L": L,
            "Lq": Lq,
            "U": sys_U,
            "mean_busy": sys_mean_busy,
            "X": lam,
            "P_block": 0.0,
        },
        max_lam_nonblocking=max_lam,
    )


def web_server_finite_k_approx(
    lam: float = 90.0,
    mu: Tuple[float, float, float] = (500.0, 50.0, 20.0),
    c: Tuple[int, int, int] = (1, 4, 8),
    K: int = 50,
    p: float = 0.4,
) -> Dict[str, Any]:
    """Phase 1 Table 5.3 style approximation for finite K2.

    Note (Phase 2 D3.7 / Section 8): ``lam2 = lam / (1 - p)`` is ONLY exact when
    ``K = inf`` (zero blocking). With finite K and feedback, blocking at Q2 reduces
    actual traffic into Q2/Q3 and Q2 resumes bypass admission, so this serves as
    an analytical baseline rather than an exact prediction at high P_block.
    """
    mu1, mu2, mu3 = mu
    c1, c2, c3 = c
    lam1 = lam
    lam2_unblocked = lam / (1.0 - p)
    q2_isolated = mmck_theory(lam2_unblocked, mu2, c2, K)
    p_block_est = q2_isolated.P_block
    lam_eff = lam * (1.0 - p_block_est)
    lam2_eff = lam_eff / (1.0 - p)
    lam3_eff = p * lam2_eff

    q1 = mmc_theory(lam1, mu1, c1) if c1 > 1 else mm1_theory(lam1, mu1)
    q3 = mmc_theory(lam3_eff, mu3, c3) if c3 > 1 else mm1_theory(lam3_eff, mu3)

    # Use effective external throughput lam_eff in Little's Law for system W / Wq
    L = q1.L + q2_isolated.L + q3.L
    Lq = q1.Lq + q2_isolated.Lq + q3.Lq
    W = L / lam_eff
    Wq = Lq / lam_eff
    return {
        "per_station": {"Q1": q1, "Q2": q2_isolated, "Q3": q3},
        "system": {
            "W": W,
            "Wq": Wq,
            "R95": math.nan,
            "L": L,
            "Lq": Lq,
            "U": max(q1.U, q2_isolated.U, q3.U),
            "mean_busy": q1.mean_busy + q2_isolated.mean_busy + q3.mean_busy,
            "X": lam_eff,
            "P_block": p_block_est,
        },
        "note": "Approximate finite-K baseline; exact only in K->inf or P_block->0 limit.",
    }
