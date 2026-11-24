"""Runner for the six single-queue models (D1.4).

    python -m websim.single_queue_runner --model M/M/c/K --c 4 --K 50 --rho 0.9 \
        --mu 50 --seed 1 --trace 25

STAND-IN SCHEDULER: the BkiTevSim sources were not available when this was written,
so ``EventLoop`` below is a minimal heap-based loop used ONLY by this runner and its
tests. QueueStation itself does not depend on it. When the BkiTevSim API is
confirmed, replace EventLoop by an adapter that registers completion/arrival events
with the framework; nothing in queue_station.py changes.

STAND-IN STATS: the ``_Collector`` here only exists so the runner is testable on its
own. Dev 3's MetricsCollector (websim/metrics.py) is the official metrics owner and
should consume the same hooks. Window rule used here: time averages (L, Lq, U) are
integrated over [warmup, end_time]; W, Wq, R95 use requests that DEPART inside the
window; X = departures in window / T; P_block = rejects / arrivals in the window.
"""
from __future__ import annotations

import argparse
import heapq
import math
import random
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .events import EventType
from .queue_station import INF, QueueStation

MODEL_NAMES = ("M/M/1", "M/M/1/K", "M/M/inf", "M/M/n/n", "M/M/c", "M/M/c/K")
_ALIASES = {"M/M/∞": "M/M/inf", "M/M/INF": "M/M/inf", "M/M/N/N": "M/M/n/n",
            "M/M/C": "M/M/c", "M/M/C/K": "M/M/c/K", "M/M/1/k": "M/M/1/K"}


class UnstableModelError(ValueError):
    """Raised when an infinite-capacity model is asked to run with rho >= 1."""


# ------------------------------------------------------------------ config
@dataclass
class SingleQueueConfig:
    model: str
    mu: float = 50.0                  # service rate of ONE server, 1/s
    lam: Optional[float] = None       # arrival rate, 1/s   (give exactly one of lam/rho/a)
    rho: Optional[float] = None       # lam / (c*mu), only for finite c
    a: Optional[float] = None         # offered load lam/mu (use for M/M/inf)
    c: Optional[int] = None
    K: Optional[int] = None
    seed: int = 1
    end_time: Optional[float] = None  # seconds; default T = 400 s (Phase 1 spec, table 5.3)
    warmup: Optional[float] = None    # seconds; default T_w = 40 s
    trace_limit: int = 0              # keep the first N hook events (0 = none)


def canonical_model(name: str) -> str:
    n = _ALIASES.get(name, name)
    if n not in MODEL_NAMES:
        raise ValueError(f"unknown model {name!r}; choose from {MODEL_NAMES}")
    return n


def resolve_c_K(model: str, c: Optional[int], K: Optional[int]) -> Tuple[float, float]:
    m = canonical_model(model)
    def need(v, nm):
        if v is None:
            raise ValueError(f"{m} requires {nm}")
        return v
    if m == "M/M/1":
        if c not in (None, 1) or K not in (None, INF):
            raise ValueError("M/M/1 has c=1, K=inf")
        return 1, INF
    if m == "M/M/1/K":
        if c not in (None, 1):
            raise ValueError("M/M/1/K has c=1")
        return 1, need(K, "K")
    if m == "M/M/inf":
        if c not in (None, INF) or K not in (None, INF):
            raise ValueError("M/M/inf has c=inf, K=inf")
        return INF, INF
    if m == "M/M/n/n":
        n = need(c, "c (=n)")
        if K not in (None, n):
            raise ValueError("M/M/n/n has K=c")
        return n, n
    if m == "M/M/c":
        if K not in (None, INF):
            raise ValueError("M/M/c has K=inf")
        return need(c, "c"), INF
    return need(c, "c"), need(K, "K")          # M/M/c/K


def resolve_lambda(cfg: SingleQueueConfig, c: float) -> float:
    given = [x for x in (cfg.lam, cfg.rho, cfg.a) if x is not None]
    if len(given) != 1:
        raise ValueError("give exactly one of lam, rho, a")
    if cfg.mu <= 0:
        raise ValueError("mu must be > 0")
    if cfg.lam is not None:
        lam = cfg.lam
    elif cfg.a is not None:
        lam = cfg.a * cfg.mu
    else:
        if c == INF:
            raise ValueError("rho = lam/(c*mu) is undefined for c=inf; use lam or a")
        lam = cfg.rho * c * cfg.mu
    if lam <= 0:
        raise ValueError("arrival rate must be > 0")
    return lam


# ------------------------------------------------------------------ stand-ins
class EventLoop:
    """Minimal discrete-event loop (stand-in for BkiTevSim)."""
    def __init__(self) -> None:
        self.now = 0.0
        self._heap: List[Tuple[float, int, Callable[[], None]]] = []
        self._seq = 0

    def schedule(self, t: float, fn: Callable[[], None]) -> None:
        heapq.heappush(self._heap, (t, self._seq, fn))
        self._seq += 1

    def run(self, end_time: float) -> None:
        while self._heap and self._heap[0][0] <= end_time:
            t, _, fn = heapq.heappop(self._heap)
            self.now = t
            fn()
        self.now = end_time


@dataclass
class SimpleRequest:                  # Dev 2's Request dataclass replaces this in the network
    request_id: int
    born_at: float


class _Collector:
    def __init__(self, warmup: float, end: float, c: float) -> None:
        self.warmup, self.end, self.c = warmup, end, c
        self.last_t = 0.0
        self.n_sys = self.n_wait = self.n_busy = 0
        self.area_L = self.area_Lq = self.area_B = 0.0
        self.arrivals = self.rejects = self.departures = 0
        self.resp: List[float] = []
        self.wait: List[float] = []

    def _advance(self, t: float) -> None:
        lo, hi = max(self.last_t, self.warmup), min(t, self.end)
        if hi > lo:
            dt = hi - lo
            self.area_L += self.n_sys * dt
            self.area_Lq += self.n_wait * dt
            self.area_B += self.n_busy * dt
        self.last_t = t

    def __call__(self, etype, req, sid, t, p) -> None:
        in_win = self.warmup <= t <= self.end
        if etype is EventType.STATE_CHANGE:
            self._advance(t)
            self.n_sys, self.n_wait, self.n_busy = p["n_in_system"], p["n_waiting"], p["n_busy"]
        elif etype is EventType.REQUEST_ARRIVE and in_win and not p.get("is_resume"):
            self.arrivals += 1          # P_block = rejected / EXTERNAL arrivals
        elif etype is EventType.REQUEST_REJECT and in_win:
            self.rejects += 1
        elif etype is EventType.SERVICE_END and in_win:
            self.departures += 1
            self.resp.append(t - p["enter"])
            self.wait.append(p["start"] - p["enter"])

    def finalize(self) -> Dict[str, float]:
        self._advance(self.end)
        T = self.end - self.warmup
        n = len(self.resp)
        r95 = sorted(self.resp)[max(0, math.ceil(0.95 * n) - 1)] if n else float("nan")
        mean_busy = self.area_B / T
        return {
            "W": sum(self.resp) / n if n else float("nan"),
            "Wq": sum(self.wait) / n if n else float("nan"),
            "R95": r95,
            "L": self.area_L / T,
            "Lq": self.area_Lq / T,
            "U": mean_busy / self.c if self.c != INF else float("nan"),
            "mean_busy": mean_busy,
            "X": self.departures / T,
            "P_block": self.rejects / self.arrivals if self.arrivals else float("nan"),
        }


class _Exponential:
    def __init__(self, rate: float, rng: random.Random) -> None:
        self.rate, self.rng = rate, rng

    def __call__(self, req: Any) -> float:
        return self.rng.expovariate(self.rate)


# ------------------------------------------------------------------ result / run
@dataclass
class SingleQueueResult:
    model: str
    c: float
    K: float
    lam: float
    mu: float
    rho: Optional[float]              # lam/(c*mu); None for c=inf
    stats: Dict[str, float]           # seconds / requests / 1/s
    counts: Dict[str, int]            # whole-run station counters (incl. warm-up)
    run_metadata: Dict[str, Any]
    trace: List[Tuple[float, str, Any, str, Dict[str, Any]]] = field(default_factory=list)
    final_snapshot: Any = None


def run_single_queue(cfg: SingleQueueConfig) -> SingleQueueResult:
    model = canonical_model(cfg.model)
    c, K = resolve_c_K(model, cfg.c, cfg.K)
    lam = resolve_lambda(cfg, c)
    rho = None if c == INF else lam / (c * cfg.mu)
    if K == INF and rho is not None and rho >= 1.0:
        raise UnstableModelError(
            f"{model} with rho={rho:.3f} >= 1 and K=inf has no steady state; "
            "use a finite-K model for rho >= 1")

    end = cfg.end_time if cfg.end_time is not None else 400.0
    warm = cfg.warmup if cfg.warmup is not None else min(40.0, 0.1 * end)
    if not (0 <= warm < end):
        raise ValueError("need 0 <= warmup < end_time")

    # independent random streams (arrival / service)
    rng_arr = random.Random(f"{cfg.seed}:arrival")
    rng_srv = random.Random(f"{cfg.seed}:service")

    loop = EventLoop()
    collector = _Collector(warm, end, c)
    trace: List[Tuple[float, str, Any, str, Dict[str, Any]]] = []

    def hook(etype, req, sid, t, payload):
        collector(etype, req, sid, t, payload)
        if len(trace) < cfg.trace_limit and etype is not EventType.STATE_CHANGE:
            trace.append((t, etype.value, getattr(req, "request_id", None), sid, dict(payload)))

    def schedule_completion(station, req, t_fin):
        loop.schedule(t_fin, lambda: station.on_service_done(req, t_fin))

    def on_complete(req, t):                       # request leaves the (single-station) system
        hook(EventType.REQUEST_EXIT, req, "Q", t, {"born_at": req.born_at})

    station = QueueStation("Q", c, K, _Exponential(cfg.mu, rng_srv),
                           schedule_completion, on_complete, hook)

    next_id = [0]
    def arrival():
        t = loop.now
        station.arrive(SimpleRequest(next_id[0], t), t)
        next_id[0] += 1
        loop.schedule(t + rng_arr.expovariate(lam), arrival)

    loop.schedule(rng_arr.expovariate(lam), arrival)
    loop.run(end)

    return SingleQueueResult(
        model=model, c=c, K=K, lam=lam, mu=cfg.mu, rho=rho,
        stats=collector.finalize(), counts=station.get_counts(),
        run_metadata={"seed": cfg.seed, "warmup": warm, "end_time": end,
                      "time_unit": "s", "scheduler": "stand-in EventLoop"},
        trace=trace, final_snapshot=station.snapshot(),
    )


def format_trace(result: SingleQueueResult) -> str:
    lines = []
    for t, et, rid, sid, p in result.trace:
        extra = " ".join(f"{k}={v:.5f}" if isinstance(v, float) else f"{k}={v}" for k, v in p.items())
        lines.append(f"t={t:10.5f}s  {et:<15} req={rid!s:<6} {sid} {extra}")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Run one single-queue model")
    ap.add_argument("--model", required=True, choices=list(MODEL_NAMES))
    ap.add_argument("--mu", type=float, default=50.0)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--lam", type=float)
    g.add_argument("--rho", type=float)
    g.add_argument("--a", type=float)
    ap.add_argument("--c", type=int)
    ap.add_argument("--K", type=int)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--end-time", type=float)
    ap.add_argument("--warmup", type=float)
    ap.add_argument("--trace", type=int, default=0, help="print first N events")
    ap.add_argument("--backend", choices=["standalone", "sequential", "coroutine"],
                    default="standalone",
                    help="standalone = built-in loop; sequential / coroutine = BkiTevSim dispatchers")
    a = ap.parse_args(argv)
    run = run_single_queue
    if a.backend != "standalone":
        from .bkitevsim_adapter import run_single_queue_bkitevsim
        run = lambda cfg: run_single_queue_bkitevsim(cfg, backend=a.backend)  # noqa: E731
    r = run(SingleQueueConfig(
        model=a.model, mu=a.mu, lam=a.lam, rho=a.rho, a=a.a, c=a.c, K=a.K,
        seed=a.seed, end_time=a.end_time, warmup=a.warmup, trace_limit=a.trace))
    print(f"{r.model}  c={r.c} K={r.K}  lam={r.lam:.4g}/s mu={r.mu:g}/s rho={r.rho}")
    print(f"meta: {r.run_metadata}")
    for k in ("W", "Wq", "R95"):
        print(f"  {k:<8} = {r.stats[k]*1000:10.3f} ms")
    for k in ("L", "Lq", "U", "mean_busy", "X", "P_block"):
        print(f"  {k:<8} = {r.stats[k]:10.5f}")
    if r.trace:
        print("\n" + format_trace(r))


if __name__ == "__main__":
    main()
