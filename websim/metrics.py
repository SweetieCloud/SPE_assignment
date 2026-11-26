"""MetricsCollector and multi-seed statistical summary (Dev 3: D3.1, D3.2, D3.5).

Consumes the team-wide event hooks (websim/events.py) emitted by QueueStation or
any compatible simulation runner:

    hook(event_type, req_or_None, station_id, timestamp, payload)

All time values inside this module are in **seconds (s)**; throughput is in **req/s**;
utilization and blocking probability are dimensionless ratios in [0.0, 1.0]. Use
``to_display_units()`` (or the ``*_ms`` / ``*_pct`` helpers) when formatting reports.

Window-boundary rules (D3.5):
1. Time-weighted integrals (L, L_q, U_i, mean_busy_i) are integrated strictly over
   the measured window ``[warmup, end_time]``. State transitions outside the window
   update current counts without adding area outside ``[warmup, end_time]``.
2. Event counts (arrivals, rejections, departures/exits) include events with
   ``warmup <= timestamp <= end_time``.
3. Response time W, total wait W_q, and R95 are measured over requests whose
   ``REQUEST_EXIT`` occurs inside ``[warmup, end_time]`` (using ``exit_time - born_at``).
   A request that arrived before ``warmup`` and exits inside the window is included;
   requests still in-flight at ``end_time`` are excluded (their occupancy is already
   captured in the time-weighted L and L_q).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from .events import EventType

INF = math.inf

# Student's t critical values for two-sided 95% CI (alpha = 0.05 -> t_{0.975, df})
_T_CRIT_975: Dict[int, float] = {
    1: 12.7062, 2: 4.3027, 3: 3.1824, 4: 2.7764, 5: 2.5706,
    6: 2.4469, 7: 2.3646, 8: 2.3060, 9: 2.2622, 10: 2.2281,
    11: 2.2010, 12: 2.1788, 13: 2.1604, 14: 2.1448, 15: 2.1314,
    16: 2.1199, 17: 2.1098, 18: 2.1009, 19: 2.0930, 20: 2.0860,
    21: 2.0796, 22: 2.0739, 23: 2.0687, 24: 2.0639, 25: 2.0595,
    26: 2.0555, 27: 2.0518, 28: 2.0484, 29: 2.0452, 30: 2.0423,
}

# Accept both EventType enums and string names (including Phase 2 aliases)
_EV_REQUEST_ARRIVE = EventType.REQUEST_ARRIVE.value
_EV_QUEUE_ENTER = EventType.QUEUE_ENTER.value
_EV_SERVICE_START = EventType.SERVICE_START.value
_EV_SERVICE_END = EventType.SERVICE_END.value
_EV_REQUEST_REJECT = EventType.REQUEST_REJECT.value
_EV_REQUEST_EXIT = EventType.REQUEST_EXIT.value
_EV_STATE_CHANGE = EventType.STATE_CHANGE.value
_EV_RESUME_HOLD = EventType.RESUME_HOLD.value

_EVENT_ALIASES: Dict[Any, str] = {
    EventType.REQUEST_ARRIVE: _EV_REQUEST_ARRIVE,
    EventType.QUEUE_ENTER: _EV_QUEUE_ENTER,
    EventType.SERVICE_START: _EV_SERVICE_START,
    EventType.SERVICE_END: _EV_SERVICE_END,
    EventType.REQUEST_REJECT: _EV_REQUEST_REJECT,
    EventType.REQUEST_EXIT: _EV_REQUEST_EXIT,
    EventType.STATE_CHANGE: _EV_STATE_CHANGE,
    EventType.RESUME_HOLD: _EV_RESUME_HOLD,
    "REQUEST_ARRIVE": _EV_REQUEST_ARRIVE,
    "ARRIVAL": _EV_REQUEST_ARRIVE,
    "QUEUE_ENTER": _EV_QUEUE_ENTER,
    "SERVICE_START": _EV_SERVICE_START,
    "SERVICE_END": _EV_SERVICE_END,
    "SERVICE_DONE": _EV_SERVICE_END,
    "REQUEST_REJECT": _EV_REQUEST_REJECT,
    "REJECT": _EV_REQUEST_REJECT,
    "REQUEST_EXIT": _EV_REQUEST_EXIT,
    "EXIT": _EV_REQUEST_EXIT,
    "STATE_CHANGE": _EV_STATE_CHANGE,
    "TIME_ADVANCE": _EV_STATE_CHANGE,
    "RESUME_HOLD": _EV_RESUME_HOLD,
}


def _normalize_event_type(etype: Union[EventType, str]) -> str:
    norm = _EVENT_ALIASES.get(etype)
    if norm is not None:
        return norm
    raw = etype.value if isinstance(etype, EventType) else str(etype)
    norm = _EVENT_ALIASES.get(raw)
    if norm is None:
        raise ValueError(f"Unknown event type: {etype!r}")
    return norm


def percentile_nearest_rank(values: Sequence[float], q: float) -> float:
    """Compute the q-th quantile (0 <= q <= 1) using nearest-rank indexing."""
    if not 0.0 <= q <= 1.0:
        raise ValueError(f"quantile q must be in [0, 1], got {q!r}")
    n = len(values)
    if n == 0:
        return math.nan
    ordered = sorted(values)
    idx = max(0, min(n - 1, math.ceil(q * n) - 1))
    return ordered[idx]


def t_critical_95(df: int) -> float:
    """Two-sided 95% Student's t critical value for ``df >= 1`` degrees of freedom."""
    if df < 1:
        raise ValueError(f"degrees of freedom must be >= 1, got {df}")
    if df in _T_CRIT_975:
        return _T_CRIT_975[df]
    # Cornish-Fisher approximation for df > 30 (accurate to < 1e-4)
    z = 1.959963984540054
    z3 = z ** 3
    z5 = z ** 5
    return z + (z3 + z) / (4.0 * df) + (5.0 * z5 + 16.0 * z3 + 3.0 * z) / (96.0 * df * df)


@dataclass
class _StationTracker:
    """Per-station time-weighted and event-count accumulator."""
    station_id: str
    c: float
    warmup: float
    end_time: float

    last_t: float = 0.0
    n_waiting: int = 0
    n_busy: int = 0
    n_in_system: int = 0
    n_held: int = 0

    area_L: float = 0.0
    area_Lq: float = 0.0
    area_B: float = 0.0
    area_held: float = 0.0

    arrivals_new: int = 0
    arrivals_resume: int = 0
    rejects: int = 0
    starts: int = 0
    completes: int = 0

    waits: List[float] = field(default_factory=list)
    residency_times: List[float] = field(default_factory=list)
    pending_held_wait: Dict[Any, float] = field(default_factory=dict)

    def advance(self, t: float) -> None:
        lo = max(self.last_t, self.warmup)
        hi = min(t, self.end_time)
        if hi > lo:
            dt = hi - lo
            self.area_L += self.n_in_system * dt
            self.area_Lq += (self.n_waiting + self.n_held) * dt
            self.area_B += self.n_busy * dt
            self.area_held += self.n_held * dt
        self.last_t = max(self.last_t, t)

    def finalize(self) -> Dict[str, float]:
        self.advance(self.end_time)
        T = self.end_time - self.warmup
        n_comp = len(self.residency_times)
        mean_busy = self.area_B / T
        u = mean_busy / self.c if self.c != INF else math.nan
        return {
            "W": sum(self.residency_times) / n_comp if n_comp else math.nan,
            "Wq": sum(self.waits) / n_comp if n_comp else math.nan,
            "R95": percentile_nearest_rank(self.residency_times, 0.95),
            "L": self.area_L / T,
            "Lq": self.area_Lq / T,
            "U": u,
            "mean_busy": mean_busy,
            "X": self.completes / T,
            "P_block": (self.rejects / self.arrivals_new) if self.arrivals_new else math.nan,
            "L_held": self.area_held / T,
        }

    def get_counts(self) -> Dict[str, int]:
        return {
            "arrivals_new": self.arrivals_new,
            "arrivals_resume": self.arrivals_resume,
            "rejects": self.rejects,
            "starts": self.starts,
            "completes": self.completes,
        }


@dataclass(frozen=True)
class MetricsReport:
    """Structured metrics output (all times in seconds, rates in 1/s, ratios in [0, 1])."""
    system: Dict[str, float]
    per_station: Dict[str, Dict[str, float]]
    counts: Dict[str, Any]
    window: Dict[str, float]

    def to_display_dict(self) -> Dict[str, Any]:
        """Convert to Phase 1 report units (ms for times, % for U and P_block)."""
        def _fmt_station(d: Dict[str, float]) -> Dict[str, float]:
            return {
                "W_ms": d["W"] * 1000.0,
                "Wq_ms": d["Wq"] * 1000.0,
                "R95_ms": d["R95"] * 1000.0,
                "L": d["L"],
                "Lq": d["Lq"],
                "U_pct": d["U"] * 100.0,
                "mean_busy": d["mean_busy"],
                "X_req_s": d["X"],
                "P_block_pct": d["P_block"] * 100.0,
            }

        return {
            "system": _fmt_station(self.system),
            "per_station": {sid: _fmt_station(st) for sid, st in self.per_station.items()},
            "counts": self.counts,
            "window": self.window,
        }


class MetricsCollector:
    """Official DES metrics collector supporting single-station and multi-station networks.

    Attach ``collector`` (it is callable) as the ``hook`` to ``QueueStation`` /
    ``QueueStationLP`` or invoke ``collector.record(...)`` from any runner.
    """

    def __init__(
        self,
        warmup: float,
        end_time: float,
        station_capacities: Optional[Mapping[str, float]] = None,
    ) -> None:
        if not (0.0 <= warmup < end_time):
            raise ValueError(f"need 0 <= warmup < end_time (got warmup={warmup}, end_time={end_time})")
        self.warmup = float(warmup)
        self.end_time = float(end_time)
        self._capacities: Dict[str, float] = dict(station_capacities or {})
        self._stations: Dict[str, _StationTracker] = {
            sid: _StationTracker(sid, c, self.warmup, self.end_time)
            for sid, c in self._capacities.items()
        }

        # System-level tracking (handles multi-station networks & blocking mode cleanly)
        self._last_sys_t: float = 0.0
        self._sys_n: int = 0
        self._area_sys_L: float = 0.0
        self._active_ids: set[Any] = set()
        self._born_at: Dict[Any, float] = {}
        self._req_wait_sum: Dict[Any, float] = {}

        self._sys_arrivals: int = 0
        self._sys_rejects: int = 0
        self._sys_exits: int = 0
        self._sys_resp: List[float] = []
        self._sys_wait: List[float] = []

        self._total_events_seen: int = 0
        self._finalized_report: Optional[MetricsReport] = None

    def _get_station(self, sid: str) -> _StationTracker:
        st = self._stations.get(sid)
        if st is None:
            c = self._capacities.get(sid, INF)
            st = _StationTracker(sid, c, self.warmup, self.end_time)
            self._stations[sid] = st
        return st

    def _advance_system(self, t: float) -> None:
        lo = max(self._last_sys_t, self.warmup)
        hi = min(t, self.end_time)
        if hi > lo:
            self._area_sys_L += self._sys_n * (hi - lo)
        self._last_sys_t = max(self._last_sys_t, t)

    def __call__(
        self,
        etype: Union[EventType, str],
        req: Any,
        station_id: str,
        timestamp: float,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.record(etype, req, station_id, timestamp, payload)

    def record(
        self,
        etype: Union[EventType, str],
        req: Any,
        station_id: str,
        timestamp: float,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Process one simulation hook event."""
        if timestamp < -1e-12:
            raise ValueError(f"negative timestamp {timestamp!r}")
        t = max(0.0, float(timestamp))
        p = payload or {}
        norm = _normalize_event_type(etype)
        self._total_events_seen += 1
        in_win = self.warmup <= t <= self.end_time

        st = self._get_station(station_id)
        rid = getattr(req, "request_id", None) if req is not None else p.get("request_id")

        if norm == _EV_STATE_CHANGE:
            st.advance(t)
            st.n_waiting = int(p.get("n_waiting", st.n_waiting))
            st.n_busy = int(p.get("n_busy", st.n_busy))
            st.n_in_system = int(p.get("n_in_system", st.n_waiting + st.n_busy))
            st.n_held = int(p.get("n_held", st.n_held))
            return

        if norm == _EV_REQUEST_ARRIVE:
            is_resume = bool(p.get("is_resume", False))
            if in_win:
                if is_resume:
                    st.arrivals_resume += 1
                else:
                    st.arrivals_new += 1

            # System-level entry occurs the first time a request_id is seen
            if rid is not None and rid not in self._active_ids:
                self._advance_system(t)
                self._active_ids.add(rid)
                self._sys_n += 1
                born = getattr(req, "born_at", None)
                if born is None:
                    born = p.get("born_at", t)
                self._born_at[rid] = float(born)
                self._req_wait_sum[rid] = 0.0
                if in_win:
                    self._sys_arrivals += 1
            elif rid is None and not is_resume and in_win:
                self._sys_arrivals += 1
            return

        if norm == _EV_QUEUE_ENTER:
            if rid is not None and "held_wait" in p:
                hw = float(p["held_wait"])
                st.pending_held_wait[rid] = hw
                if rid in self._req_wait_sum:
                    self._req_wait_sum[rid] += hw
            return

        if norm == _EV_SERVICE_START:
            if in_win:
                st.starts += 1
            return

        if norm == _EV_SERVICE_END:
            enter = float(p["enter"])
            start = float(p["start"])
            wait = start - enter
            held_wait = st.pending_held_wait.pop(rid, 0.0) if rid is not None else 0.0
            total_station_wait = wait + held_wait
            total_station_residency = (t - enter) + held_wait

            if rid is not None and rid in self._req_wait_sum:
                self._req_wait_sum[rid] += wait

            if in_win:
                st.completes += 1
                st.waits.append(total_station_wait)
                st.residency_times.append(total_station_residency)
            return

        if norm == _EV_REQUEST_REJECT:
            if in_win:
                st.rejects += 1
                self._sys_rejects += 1
            if rid is not None and rid in self._active_ids:
                self._advance_system(t)
                self._active_ids.discard(rid)
                self._sys_n -= 1
                self._born_at.pop(rid, None)
                self._req_wait_sum.pop(rid, None)
            return

        if norm == _EV_REQUEST_EXIT:
            born_at = p.get("born_at")
            if born_at is None and req is not None:
                born_at = getattr(req, "born_at", None)
            if born_at is None and rid is not None:
                born_at = self._born_at.get(rid)

            total_wait = self._req_wait_sum.pop(rid, None) if rid is not None else None
            if rid is not None and rid in self._active_ids:
                self._advance_system(t)
                self._active_ids.discard(rid)
                self._sys_n -= 1
                self._born_at.pop(rid, None)

            if in_win:
                self._sys_exits += 1
                if born_at is not None:
                    self._sys_resp.append(t - float(born_at))
                if total_wait is not None:
                    self._sys_wait.append(total_wait)
            return

        if norm == _EV_RESUME_HOLD:
            return

    def finalize(self) -> MetricsReport:
        """Close the measurement window at ``end_time`` and compute all 8 metrics."""
        self._advance_system(self.end_time)
        T = self.end_time - self.warmup

        per_station: Dict[str, Dict[str, float]] = {}
        per_station_counts: Dict[str, Dict[str, int]] = {}
        for sid, st in self._stations.items():
            per_station[sid] = st.finalize()
            per_station_counts[sid] = st.get_counts()

        # System L_q is the sum of time-weighted queue lengths across stations
        sys_Lq = sum(m["Lq"] for m in per_station.values())
        sys_L = self._area_sys_L / T

        # System utilization is reported as the bottleneck station's utilization
        finite_utils = [m["U"] for m in per_station.values() if not math.isnan(m["U"])]
        sys_U = max(finite_utils) if finite_utils else math.nan
        sys_mean_busy = sum(m["mean_busy"] for m in per_station.values())

        # Fallback if a single-station caller did not emit REQUEST_EXIT
        if self._sys_exits == 0 and len(per_station) == 1:
            only = next(iter(per_station.values()))
            only_counts = next(iter(per_station_counts.values()))
            sys_W = only["W"]
            sys_Wq = only["Wq"]
            sys_R95 = only["R95"]
            sys_X = only["X"]
            exits_count = only_counts["completes"]
        else:
            n_resp = len(self._sys_resp)
            n_wait = len(self._sys_wait)
            sys_W = sum(self._sys_resp) / n_resp if n_resp else math.nan
            sys_Wq = sum(self._sys_wait) / n_wait if n_wait else math.nan
            sys_R95 = percentile_nearest_rank(self._sys_resp, 0.95)
            sys_X = self._sys_exits / T
            exits_count = self._sys_exits

        sys_P_block = (self._sys_rejects / self._sys_arrivals) if self._sys_arrivals else math.nan

        system_metrics = {
            "W": sys_W,
            "Wq": sys_Wq,
            "R95": sys_R95,
            "L": sys_L,
            "Lq": sys_Lq,
            "U": sys_U,
            "mean_busy": sys_mean_busy,
            "X": sys_X,
            "P_block": sys_P_block,
        }

        report = MetricsReport(
            system=system_metrics,
            per_station=per_station,
            counts={
                "system": {
                    "arrivals_in_window": self._sys_arrivals,
                    "rejects_in_window": self._sys_rejects,
                    "exits_in_window": exits_count,
                    "in_flight_at_end": len(self._active_ids),
                    "total_events_seen": self._total_events_seen,
                },
                "per_station": per_station_counts,
            },
            window={
                "warmup": self.warmup,
                "end_time": self.end_time,
                "measured_duration": T,
            },
        )
        self._finalized_report = report
        return report


@dataclass(frozen=True)
class SampleSummary:
    """Mean, sample SD, and 95% Student-t CI over multiple independent seeds."""
    n: int
    mean: float
    sd: float
    ci95_halfwidth: float
    ci95_low: float
    ci95_high: float


def summarize_samples(values: Iterable[float]) -> SampleSummary:
    """Compute mean, sample SD (ddof=1), and two-sided 95% confidence interval."""
    clean = [float(v) for v in values if not math.isnan(float(v))]
    n = len(clean)
    if n == 0:
        return SampleSummary(0, math.nan, math.nan, math.nan, math.nan, math.nan)
    mean = sum(clean) / n
    if n == 1:
        return SampleSummary(1, mean, 0.0, math.nan, math.nan, math.nan)
    var = sum((x - mean) ** 2 for x in clean) / (n - 1)
    sd = math.sqrt(var)
    hw = t_critical_95(n - 1) * sd / math.sqrt(n)
    return SampleSummary(
        n=n,
        mean=mean,
        sd=sd,
        ci95_halfwidth=hw,
        ci95_low=mean - hw,
        ci95_high=mean + hw,
    )


def summarize_replications(
    reports: Sequence[Union[MetricsReport, Mapping[str, float]]],
) -> Dict[str, SampleSummary]:
    """Aggregate system-level metrics across multiple seed replications."""
    if not reports:
        raise ValueError("reports must not be empty")
    dicts = [r.system if isinstance(r, MetricsReport) else dict(r) for r in reports]
    keys = list(dicts[0].keys())
    return {k: summarize_samples([d.get(k, math.nan) for d in dicts]) for k in keys}


def check_conservation(
    stats: Mapping[str, float],
    lam: float,
    rel_tol: float = 0.05,
) -> Dict[str, Any]:
    """Verify Little's Law and throughput balance X ~ lam * (1 - P_block) (D3.6)."""
    W = stats["W"]
    Wq = stats["Wq"]
    L = stats["L"]
    Lq = stats["Lq"]
    X = stats["X"]
    p_block = stats.get("P_block", 0.0)
    if math.isnan(p_block):
        p_block = 0.0

    expected_X = lam * (1.0 - p_block)
    expected_L = X * W
    expected_Lq = X * Wq

    def _rel_err(obs: float, exp: float) -> float:
        if math.isnan(obs) or math.isnan(exp):
            return math.nan
        denom = max(abs(exp), 1e-12)
        return abs(obs - exp) / denom

    err_X = _rel_err(X, expected_X)
    err_L = _rel_err(L, expected_L)
    err_Lq = abs(Lq - expected_Lq) if abs(expected_Lq) < 1e-4 else _rel_err(Lq, expected_Lq)

    passed = (
        (math.isnan(err_X) or err_X <= rel_tol)
        and (math.isnan(err_L) or err_L <= rel_tol)
        and (math.isnan(err_Lq) or err_Lq <= max(rel_tol, 0.08 if expected_Lq > 0 else 1e-3))
    )
    return {
        "passed": passed,
        "X_observed": X,
        "X_expected": expected_X,
        "X_rel_err": err_X,
        "L_observed": L,
        "L_littles": expected_L,
        "L_rel_err": err_L,
        "Lq_observed": Lq,
        "Lq_littles": expected_Lq,
        "Lq_err": err_Lq,
    }
