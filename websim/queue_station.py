"""QueueStation: one FIFO station with c servers and capacity K (D1.1 - D1.3).

All six single-queue models and the three stations Q1/Q2/Q3 are special cases:

    M/M/1    c=1,   K=inf        M/M/1/K  c=1, K finite
    M/M/inf  c=inf, K=inf        M/M/n/n  c=n, K=n
    M/M/c    c,     K=inf        M/M/c/K  c, K finite (K >= c)

Design rules
* No scheduler inside. The station never advances time or owns an event list.
  When a job starts service it calls ``schedule_completion(station, req, finish_time)``;
  the host (BkiTevSim adapter, or the stand-in loop in single_queue_runner.py)
  must later call ``station.on_service_done(req, finish_time)``.
* K counts jobs in service + waiting.
* Admission: a NEW request is rejected when n_in_system >= K.
  A RESUME request (``is_resume=True``, e.g. coming back from the DB) is never
  dropped. If the station is full, ``resume_policy`` decides:
    "hold"     (default, Phase 1 spec 2.1 / 5.5 / 6.2): the resume waits in a FIFO
               holding area OUTSIDE the station and is admitted as soon as a slot
               frees. n_in_system never exceeds K; held requests are not counted in
               n_in_system (N2(t) in the spec) and have priority over new arrivals.
    "overflow" (Phase 1 spec 2.3, last bullet): accepted at once, so n_in_system may
               exceed K; the excess is reported as ``n_overflow``.
  The two statements conflict inside the spec; the team must pick one.
* Requests are duck-typed; only a hashable ``request_id`` attribute is needed.
* Time is in seconds. Timestamps given to one station must be non-decreasing.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, Deque, Dict, Optional, Tuple

from .events import EventType

INF = math.inf

# hook(event_type, request_or_None, station_id, timestamp, payload)
Hook = Callable[[EventType, Any, str, float, Dict[str, Any]], None]
ServiceSampler = Callable[[Any], float]
CompletionScheduler = Callable[["QueueStation", Any, float], None]
CompleteCallback = Callable[[Any, float], None]


@dataclass(frozen=True)
class StationSnapshot:
    station_id: str
    time: float
    n_waiting: int
    n_busy: int
    n_in_system: int
    n_overflow: int                       # max(0, n_in_system - K); only with policy "overflow"
    n_held: int                           # resumes waiting outside the station (policy "hold")
    waiting_ids: Tuple[Any, ...]          # FIFO order, head first
    in_service_ids: Tuple[Any, ...]
    held_ids: Tuple[Any, ...] = ()


class QueueStation:
    def __init__(
        self,
        station_id: str,
        c: float,
        K: float,
        service_sampler: ServiceSampler,
        schedule_completion: CompletionScheduler,
        on_complete: Optional[CompleteCallback] = None,
        hook: Optional[Hook] = None,
        resume_policy: str = "hold",
    ) -> None:
        if resume_policy not in ("hold", "overflow"):
            raise ValueError("resume_policy must be 'hold' or 'overflow'")
        self.resume_policy = resume_policy
        self.station_id = station_id
        self.c = self._check_c(c)
        self.K = self._check_K(K, self.c)
        self._sample = service_sampler
        self._schedule_completion = schedule_completion
        self._on_complete = on_complete
        self._hook = hook

        self._waiting: Deque[Any] = deque()
        self._held: Deque[Any] = deque()            # resumes waiting for a free slot
        self._held_since: Dict[Any, float] = {}
        self._in_service: Dict[Any, float] = {}     # request_id -> service start time
        self._enter_time: Dict[Any, float] = {}     # request_id -> time it joined the line
        self._last_time = 0.0

        self._n_arrivals = 0
        self._n_accepted = 0
        self._n_rejected = 0
        self._n_resume_accepted = 0
        self._n_overflow_accepted = 0
        self._n_resume_held = 0
        self._max_held = 0
        self._n_started = 0
        self._n_completed = 0
        self._max_in_system = 0

    # ---------------------------------------------------------------- validation
    @staticmethod
    def _check_c(c: float) -> float:
        if c == INF:
            return INF
        if not isinstance(c, int) or isinstance(c, bool) or c <= 0:
            raise ValueError(f"c must be a positive integer or math.inf, got {c!r}")
        return c

    @staticmethod
    def _check_K(K: float, c: float) -> float:
        if K == INF:
            return INF
        if not isinstance(K, int) or isinstance(K, bool) or K <= 0:
            raise ValueError(f"K must be a positive integer or math.inf, got {K!r}")
        if c == INF:
            raise ValueError("c = inf requires K = inf (K >= c cannot hold)")
        if K < c:
            raise ValueError(f"K must be >= c (got K={K}, c={c})")
        return K

    def _check_time(self, t: float) -> None:
        if not math.isfinite(t) or t < 0:
            raise ValueError(f"invalid timestamp {t!r}")
        if t < self._last_time - 1e-12:
            raise ValueError(
                f"{self.station_id}: timestamp {t} is earlier than last seen {self._last_time}"
            )
        self._last_time = max(self._last_time, t)

    # ---------------------------------------------------------------- state
    @property
    def n_waiting(self) -> int:
        return len(self._waiting)

    @property
    def n_busy(self) -> int:
        return len(self._in_service)

    @property
    def n_in_system(self) -> int:
        return self.n_waiting + self.n_busy

    @property
    def n_held(self) -> int:
        return len(self._held)

    @property
    def n_overflow(self) -> int:
        return 0 if self.K == INF else max(0, self.n_in_system - int(self.K))

    def snapshot(self) -> StationSnapshot:
        return StationSnapshot(
            station_id=self.station_id,
            time=self._last_time,
            n_waiting=self.n_waiting,
            n_busy=self.n_busy,
            n_in_system=self.n_in_system,
            n_overflow=self.n_overflow,
            n_held=self.n_held,
            waiting_ids=tuple(r.request_id for r in self._waiting),
            in_service_ids=tuple(self._in_service.keys()),
            held_ids=tuple(r.request_id for r in self._held),
        )

    def get_counts(self) -> Dict[str, int]:
        return {
            "arrivals": self._n_arrivals,            # accepted + rejected (new and resume)
            "accepted": self._n_accepted,
            "rejected": self._n_rejected,
            "resume_accepted": self._n_resume_accepted,
            "overflow_accepted": self._n_overflow_accepted,   # resumes accepted beyond K (policy overflow)
            "resume_held": self._n_resume_held,               # resumes that had to wait outside (policy hold)
            "max_held": self._max_held,
            "started": self._n_started,
            "completed": self._n_completed,
            "max_in_system": self._max_in_system,
        }

    # ---------------------------------------------------------------- hooks
    def _emit(self, etype: EventType, req: Any, t: float, **payload: Any) -> None:
        if self._hook is not None:
            self._hook(etype, req, self.station_id, t, payload)

    def _emit_state(self, t: float) -> None:
        self._emit(
            EventType.STATE_CHANGE, None, t,
            n_waiting=self.n_waiting, n_busy=self.n_busy,
            n_in_system=self.n_in_system, n_overflow=self.n_overflow,
            n_held=self.n_held,
        )

    # ---------------------------------------------------------------- dynamics
    def arrive(self, req: Any, timestamp: float, is_resume: bool = False) -> bool:
        """Offer ``req`` to the station.

        Returns False only when a NEW request is rejected (503). True means the request
        is now inside the station or, for a resume under policy "hold", waiting in the
        holding area (check ``snapshot().held_ids``).
        """
        self._check_time(timestamp)
        rid = req.request_id
        if rid in self._enter_time or rid in self._in_service or rid in self._held_since:
            raise ValueError(f"{self.station_id}: request {rid!r} is already in the station")

        self._n_arrivals += 1
        self._emit(EventType.REQUEST_ARRIVE, req, timestamp, is_resume=is_resume)

        if not is_resume and self.n_in_system >= self.K:
            self._n_rejected += 1
            self._emit(EventType.REQUEST_REJECT, req, timestamp, n_in_system=self.n_in_system)
            return False

        if is_resume and self.resume_policy == "hold" and self.n_in_system >= self.K:
            self._n_resume_held += 1
            self._held.append(req)
            self._held_since[rid] = timestamp
            self._max_held = max(self._max_held, self.n_held)
            self._emit(EventType.RESUME_HOLD, req, timestamp, n_held=self.n_held)
            self._emit_state(timestamp)
            return True

        self._n_accepted += 1
        if is_resume:
            self._n_resume_accepted += 1
            if self.n_in_system >= self.K:
                self._n_overflow_accepted += 1
        self._enter_time[rid] = timestamp
        self._waiting.append(req)
        self._max_in_system = max(self._max_in_system, self.n_in_system)
        self._emit(EventType.QUEUE_ENTER, req, timestamp, is_resume=is_resume)
        self._dispatch(timestamp)
        self._emit_state(timestamp)
        return True

    def on_service_done(self, req: Any, timestamp: float) -> None:
        """Called by the host at the completion time previously requested."""
        self._check_time(timestamp)
        rid = req.request_id
        if rid not in self._in_service:
            raise ValueError(f"{self.station_id}: request {rid!r} is not in service")
        start = self._in_service.pop(rid)
        enter = self._enter_time.pop(rid)
        if timestamp < start - 1e-12:
            raise ValueError(f"{self.station_id}: completion before service start for {rid!r}")
        self._n_completed += 1
        self._emit(EventType.SERVICE_END, req, timestamp, enter=enter, start=start)
        self._promote_held(timestamp)      # held resumes take the freed slot first
        self._dispatch(timestamp)          # freed server takes the next job (FCFS)
        self._emit_state(timestamp)
        if self._on_complete is not None:
            self._on_complete(req, timestamp)

    def _promote_held(self, t: float) -> None:
        while self._held and self.n_in_system < self.K:
            req = self._held.popleft()
            since = self._held_since.pop(req.request_id)
            self._n_accepted += 1
            self._n_resume_accepted += 1
            self._enter_time[req.request_id] = t
            self._waiting.append(req)
            self._max_in_system = max(self._max_in_system, self.n_in_system)
            self._emit(EventType.QUEUE_ENTER, req, t, is_resume=True, held_wait=t - since)

    def _dispatch(self, t: float) -> None:
        while self._waiting and self.n_busy < self.c:
            req = self._waiting.popleft()
            s = self._sample(req)
            if not math.isfinite(s) or s < 0:
                raise ValueError(f"service sampler returned invalid time {s!r}")
            self._in_service[req.request_id] = t
            self._n_started += 1
            enter = self._enter_time[req.request_id]
            self._emit(EventType.SERVICE_START, req, t, service_time=s, wait=t - enter)
            self._schedule_completion(self, req, t + s)
