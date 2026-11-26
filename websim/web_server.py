"""Unified BkiTevSim Discrete-Event Simulation for the Asynchronous Web Server.

Models the 3-station open queueing network with feedback in **seconds (s)**:
    Client -> Q1 Receiver (M/M/c1) -> Q2 Worker Pool (M/M/c2/K2) <-> Q3 DB Pool (M/M/c3)

Integrates all four Phase 2 workstreams:
* Dev 1: ``QueueStation``, ``QueueStationLP`` / ``CoQueueStationLP``, ``EventType`` hooks
* Dev 2: ``Request`` lifecycle, routing (p to Q3, 1-p to Exit), non-blocking vs blocking
* Dev 3: ``MetricsCollector`` (8 system & per-station metrics, warm-up window)
* Dev 4: ``WorkloadGenerator`` (isolated arrival/service/routing streams, CV_A, CV_S)

Unified Q2 capacity semantics (K):
* ``K`` counts requests currently waiting in Q2 plus requests occupying Q2 workers
  (``n_in_system = n_waiting + n_busy``). ``K = None`` or ``math.inf`` means unbounded.
* New arrivals from Q1 are rejected with HTTP 503 (``REQUEST_REJECT``) when
  ``Q2.n_in_system >= K``.
* In ``non-blocking`` mode, workers are released when a request awaits Q3; returning
  DB resumes (``is_resume=True``) are never dropped (under ``resume_policy="hold"``,
  resumes wait in a priority holding area outside Q2 while ``n_in_system <= K``; under
  ``"overflow"``, resumes join Q2 directly).
* In ``blocking`` mode, a request keeps holding its Q2 worker (and 1 of the ``K`` slots)
  while queueing and executing at Q3, then finishes the next burst on the same worker
  without re-queueing at Q2; Q3 capacity ``c3`` and queueing remain explicitly modeled.
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from bkitevsim.core import BkSysLogicalProcess, Event, Simulation, SimulationOptions
from bkitevsim.core.logical_coProcess import BkSysCoLogicalProcess

from .bkitevsim_adapter import (
    ARRIVE,
    BACKENDS,
    GENERATE,
    CoQueueStationLP,
    QueueStationLP,
    _Horizon,
)
from .events import EventType
from .metrics import MetricsCollector, MetricsReport
from .queue_station import INF, QueueStation
from .request import Request
from .workloads import WorkloadGenerator

WORKER_BURST_DONE = "WORKER_BURST_DONE"
BLOCKING_DB_RESUME = "BLOCKING_DB_RESUME"


class _WorkloadSourceMixin(_Horizon):
    """Generates arrivals using Dev 4's WorkloadGenerator (supports CV_A)."""

    def _init_source(
        self,
        station_lp_id: int,
        lam: float,
        cv_a: float,
        workload: WorkloadGenerator,
        stop_time: float,
        on_generate: Optional[Callable[[Request], None]] = None,
    ) -> None:
        self.station_lp_id = station_lp_id
        self.lam = lam
        self.cv_a = cv_a
        self.workload = workload
        self.horizon = stop_time
        self.on_generate = on_generate
        self._next_id = 1

    def _schedule_next(self, now: float) -> None:
        dt = self.workload.next_interarrival(self.lam, cv_a=self.cv_a)
        self.send_within_horizon(Event(now + dt, self.lp_id, self.lp_id, GENERATE))

    def handle_event(self, event: Event) -> None:
        def work() -> None:
            if event.event_type != GENERATE:
                raise ValueError(f"source LP {self.lp_id}: unexpected event {event.event_type!r}")
            t = event.timestamp
            req = Request(request_id=self._next_id, born_at=t)
            self._next_id += 1
            if self.on_generate is not None:
                self.on_generate(req)
            self.send_within_horizon(
                Event(
                    t,
                    self.lp_id,
                    self.station_lp_id,
                    ARRIVE,
                    payload={"req": req, "is_resume": False},
                )
            )
            self._schedule_next(t)

        self._guarded(work)


class WorkloadSourceLP(_WorkloadSourceMixin, BkSysLogicalProcess):
    """Synchronous LP generating arrivals from WorkloadGenerator."""

    def __init__(
        self,
        lp_id: int,
        station_lp_id: int,
        lam: float,
        cv_a: float,
        workload: WorkloadGenerator,
        stop_time: float,
        on_generate: Optional[Callable[[Request], None]] = None,
        **_ignored: Any,
    ) -> None:
        BkSysLogicalProcess.__init__(self, lp_id)
        self._init_source(station_lp_id, lam, cv_a, workload, stop_time, on_generate)

    def initialize(self) -> None:
        self._schedule_next(0.0)


class CoWorkloadSourceLP(_WorkloadSourceMixin, BkSysCoLogicalProcess):
    """Coroutine LP generating arrivals from WorkloadGenerator."""

    def __init__(
        self,
        lp_id: int,
        station_lp_id: int,
        lam: float,
        cv_a: float,
        workload: WorkloadGenerator,
        stop_time: float,
        on_generate: Optional[Callable[[Request], None]] = None,
        **_ignored: Any,
    ) -> None:
        BkSysCoLogicalProcess.__init__(self, lp_id)
        self._init_source(station_lp_id, lam, cv_a, workload, stop_time, on_generate)

    async def coroutine_run(self) -> None:
        self._schedule_next(0.0)


class _BlockingWorkerMixin(_Horizon):
    """Q2 station LP that holds a worker across Q3 DB calls in blocking mode."""

    def _init_blocking_station(
        self,
        station_id: str,
        c: float,
        K: float,
        service_sampler: Callable[[Any], float],
        hook: Optional[Callable],
        on_db_call: Callable[[Request, float], None],
        on_exit: Callable[[Request, float], None],
        should_query_db: Callable[[], bool],
        resume_policy: str,
        horizon: float,
    ) -> None:
        self.horizon = horizon
        self._sample_burst = service_sampler
        self._on_db_call = on_db_call
        self._on_exit = on_exit
        self._should_query_db = should_query_db
        self.station = QueueStation(
            station_id=station_id,
            c=c,
            K=K,
            service_sampler=service_sampler,
            schedule_completion=self._schedule_burst_done,
            on_complete=self._on_exit,
            hook=hook,
            resume_policy=resume_policy,
        )

    def _schedule_burst_done(self, station: QueueStation, req: Request, t_fin: float) -> None:
        self.send_within_horizon(
            Event(t_fin, self.lp_id, self.lp_id, WORKER_BURST_DONE, payload=req)
        )

    def handle_event(self, event: Event) -> None:
        def work() -> None:
            etype = event.event_type
            t = event.timestamp
            if etype == ARRIVE:
                p = event.payload
                self.station.arrive(p["req"], t, is_resume=p.get("is_resume", False))
            elif etype == WORKER_BURST_DONE:
                req: Request = event.payload
                rec = req.current_visit(self.station.station_id)
                if rec is not None:
                    rec.finish_svc = t
                if self._should_query_db():
                    # Keep the worker held in Q2._in_service while req goes to Q3
                    self._on_db_call(req, t)
                else:
                    # Finally done: release Q2 worker and exit server
                    self.station.on_service_done(req, t)
            elif etype == BLOCKING_DB_RESUME:
                req = event.payload
                rec = req.record_arrival(self.station.station_id, t)
                rec.start_svc = t
                s = self._sample_burst(req)
                if not math.isfinite(s) or s < 0.0:
                    raise ValueError(f"service sampler returned invalid time {s!r}")
                self._schedule_burst_done(self.station, req, t + s)
            else:
                raise ValueError(f"blocking station LP {self.lp_id}: unexpected event {etype!r}")

        self._guarded(work)


class BlockingWorkerStationLP(_BlockingWorkerMixin, BkSysLogicalProcess):
    """Synchronous LP for Q2 in blocking mode."""

    def __init__(
        self,
        lp_id: int,
        station_id: str,
        c: float,
        K: float,
        service_sampler: Callable[[Any], float],
        hook: Optional[Callable],
        on_db_call: Callable[[Request, float], None],
        on_exit: Callable[[Request, float], None],
        should_query_db: Callable[[], bool],
        resume_policy: str = "hold",
        horizon: float = math.inf,
        **_ignored: Any,
    ) -> None:
        BkSysLogicalProcess.__init__(self, lp_id)
        self._init_blocking_station(
            station_id,
            c,
            K,
            service_sampler,
            hook,
            on_db_call,
            on_exit,
            should_query_db,
            resume_policy,
            horizon,
        )

    def initialize(self) -> None:
        pass


class CoBlockingWorkerStationLP(_BlockingWorkerMixin, BkSysCoLogicalProcess):
    """Coroutine LP for Q2 in blocking mode."""

    def __init__(
        self,
        lp_id: int,
        station_id: str,
        c: float,
        K: float,
        service_sampler: Callable[[Any], float],
        hook: Optional[Callable],
        on_db_call: Callable[[Request, float], None],
        on_exit: Callable[[Request, float], None],
        should_query_db: Callable[[], bool],
        resume_policy: str = "hold",
        horizon: float = math.inf,
        **_ignored: Any,
    ) -> None:
        BkSysCoLogicalProcess.__init__(self, lp_id)
        self._init_blocking_station(
            station_id,
            c,
            K,
            service_sampler,
            hook,
            on_db_call,
            on_exit,
            should_query_db,
            resume_policy,
            horizon,
        )

    async def coroutine_run(self) -> None:
        return


class WebServerSim:
    """Unified 3-station asynchronous web server simulation on BkiTevSim.

    All rates are in ``req/s`` and all durations/timestamps are in ``seconds``.
    """

    def __init__(
        self,
        mode: str = "non-blocking",
        lam_per_sec: float = 90.0,
        mu_per_sec: Tuple[float, float, float] = (500.0, 50.0, 20.0),
        capacities: Tuple[int, int, int] = (1, 4, 8),
        k2_max: Optional[Union[int, float]] = 50,
        p_db: float = 0.4,
        cv_a: float = 1.0,
        cv_s: float = 1.0,
        seed: int = 42,
        warmup_sec: float = 0.0,
        duration_sec: float = 100.0,
        resume_policy: str = "hold",
        backend: str = "sequential",
        track_requests: bool = True,
    ) -> None:
        if mode not in ("non-blocking", "blocking"):
            raise ValueError(f"mode must be 'non-blocking' or 'blocking', got {mode!r}")
        if backend not in BACKENDS:
            raise ValueError(f"backend must be one of {BACKENDS}, got {backend!r}")
        if not (0.0 <= p_db < 1.0):
            raise ValueError(f"p_db must be in [0.0, 1.0), got {p_db!r}")
        if lam_per_sec <= 0.0 or any(m <= 0.0 for m in mu_per_sec):
            raise ValueError("arrival and service rates must be strictly positive")
        if not (0.0 <= warmup_sec < duration_sec):
            raise ValueError(f"need 0 <= warmup_sec < duration_sec (got {warmup_sec}, {duration_sec})")

        self.mode = mode
        self.lam_per_sec = float(lam_per_sec)
        self.mu_per_sec = tuple(float(m) for m in mu_per_sec)
        self.capacities = tuple(int(c) for c in capacities)
        self.k2_max: float = INF if k2_max is None or k2_max == INF else int(k2_max)
        self.p_db = float(p_db)
        self.cv_a = float(cv_a)
        self.cv_s = float(cv_s)
        self.seed = int(seed)
        self.warmup_sec = float(warmup_sec)
        self.duration_sec = float(duration_sec)
        self.resume_policy = resume_policy
        self.backend = backend
        self.track_requests = track_requests

        self.workload = WorkloadGenerator(master_seed=self.seed)

        c1, c2, c3 = self.capacities
        self.collector = MetricsCollector(
            warmup=self.warmup_sec,
            end_time=self.duration_sec,
            station_capacities={"Q1": c1, "Q2": c2, "Q3": c3},
        )

        # Request lifecycle tracking (used by conservation & trace verification)
        self.total_generated: int = 0
        self.active_requests: Dict[int, Request] = {}
        self.completed_requests: List[Request] = []
        self.q1_station: Optional[QueueStation] = None
        self.q2_station: Optional[QueueStation] = None
        self.q3_station: Optional[QueueStation] = None
        self.metrics_report: Optional[MetricsReport] = None
        self.dispatcher_stats: Dict[str, Any] = {}
        self.wall_time_sec: float = 0.0

    def _on_generate(self, req: Request) -> None:
        self.total_generated += 1
        if self.track_requests:
            self.active_requests[req.request_id] = req

    def _finish_request(self, req: Request, t: float, outcome: str) -> None:
        req.outcome = outcome
        req.finished_at = t
        req.current_station = "EXIT_200" if outcome == "COMPLETED" else "EXIT_503"
        if self.track_requests:
            self.active_requests.pop(req.request_id, None)
            self.completed_requests.append(req)

    def _hook(
        self,
        etype: EventType,
        req: Any,
        sid: str,
        t: float,
        payload: Dict[str, Any],
    ) -> None:
        if req is not None:
            if etype is EventType.QUEUE_ENTER:
                enter_t = t - float(payload.get("held_wait", 0.0))
                req.record_arrival(sid, enter_t)
            elif etype is EventType.SERVICE_START:
                rec = req.current_visit(sid)
                if rec is not None:
                    rec.start_svc = t
            elif etype is EventType.SERVICE_END:
                rec = req.current_visit(sid)
                if rec is not None and rec.finish_svc is None:
                    rec.finish_svc = t
            elif etype is EventType.REQUEST_REJECT:
                self._finish_request(req, t, "REJECTED")

        self.collector.record(etype, req, sid, t, payload)

    def run(self) -> MetricsReport:
        """Execute the BkiTevSim simulation until ``duration_sec`` and return MetricsReport."""
        c1, c2, c3 = self.capacities
        mu1, mu2, mu3 = self.mu_per_sec
        end_time = self.duration_sec

        # LadderQueue has 1024 buckets without epoch counter; keep bucket_width > end_time / 1000
        options = SimulationOptions(
            end_time=end_time,
            dispatcher="sequential",
            bucket_width=max(end_time / 900.0, 1e-9),
        )

        use_sync = self.backend == "sequential"
        src_cls = WorkloadSourceLP if use_sync else CoWorkloadSourceLP
        st_cls = QueueStationLP if use_sync else CoQueueStationLP
        blk_cls = BlockingWorkerStationLP if use_sync else CoBlockingWorkerStationLP

        sim = Simulation(
            options,
            models={"source": src_cls, "station": st_cls, "blocking_station": blk_cls},
        )

        # LP IDs: 1 = Source, 2 = Q1, 3 = Q2, 4 = Q3
        src_lp = sim.create_lp(
            1,
            "source",
            station_lp_id=2,
            lam=self.lam_per_sec,
            cv_a=self.cv_a,
            workload=self.workload,
            stop_time=end_time,
            on_generate=self._on_generate,
        )
        q1_lp = sim.create_lp(
            2,
            "station",
            station_id="Q1",
            c=c1,
            K=INF,
            service_sampler=lambda _r: self.workload.next_service_time(mu1, cv_s=self.cv_s),
            hook=self._hook,
            horizon=end_time,
        )

        if self.mode == "non-blocking":
            q2_lp = sim.create_lp(
                3,
                "station",
                station_id="Q2",
                c=c2,
                K=self.k2_max,
                service_sampler=lambda _r: self.workload.next_service_time(mu2, cv_s=self.cv_s),
                hook=self._hook,
                resume_policy=self.resume_policy,
                horizon=end_time,
            )
        else:
            q2_lp = sim.create_lp(
                3,
                "blocking_station",
                station_id="Q2",
                c=c2,
                K=self.k2_max,
                service_sampler=lambda _r: self.workload.next_service_time(mu2, cv_s=self.cv_s),
                hook=self._hook,
                on_db_call=lambda req, t: q2_lp.send_within_horizon(
                    Event(t, q2_lp.lp_id, q3_lp.lp_id, ARRIVE, payload={"req": req, "is_resume": False})
                ),
                on_exit=lambda req, t: self._emit_exit(req, t),
                should_query_db=lambda: self.workload.should_query_database(self.p_db),
                resume_policy=self.resume_policy,
                horizon=end_time,
            )

        q3_lp = sim.create_lp(
            4,
            "station",
            station_id="Q3",
            c=c3,
            K=INF,
            service_sampler=lambda _r: self.workload.next_service_time(mu3, cv_s=self.cv_s),
            hook=self._hook,
            horizon=end_time,
        )

        # Wire station routing
        q1_lp.on_complete = lambda req, t: q1_lp.send_within_horizon(
            Event(t, q1_lp.lp_id, q2_lp.lp_id, ARRIVE, payload={"req": req, "is_resume": False})
        )

        if self.mode == "non-blocking":
            def on_q2_done(req: Request, t: float) -> None:
                if self.workload.should_query_database(self.p_db):
                    q2_lp.send_within_horizon(
                        Event(t, q2_lp.lp_id, q3_lp.lp_id, ARRIVE, payload={"req": req, "is_resume": False})
                    )
                else:
                    self._emit_exit(req, t)

            q2_lp.on_complete = on_q2_done
            q3_lp.on_complete = lambda req, t: q3_lp.send_within_horizon(
                Event(t, q3_lp.lp_id, q2_lp.lp_id, ARRIVE, payload={"req": req, "is_resume": True})
            )
        else:
            q3_lp.on_complete = lambda req, t: q3_lp.send_within_horizon(
                Event(t, q3_lp.lp_id, q2_lp.lp_id, BLOCKING_DB_RESUME, payload=req)
            )

        self.q1_station = q1_lp.station
        self.q2_station = q2_lp.station
        self.q3_station = q3_lp.station

        wall_start = time.perf_counter()
        self.dispatcher_stats = dict(sim.run() or {})
        self.wall_time_sec = time.perf_counter() - wall_start

        for lp in (src_lp, q1_lp, q2_lp, q3_lp):
            if lp.failure is not None:
                raise RuntimeError(f"LP {lp.lp_id} failed inside the event loop") from lp.failure

        self.metrics_report = self.collector.finalize()
        return self.metrics_report

    def _emit_exit(self, req: Request, t: float) -> None:
        self._finish_request(req, t, "COMPLETED")
        self.collector.record(EventType.REQUEST_EXIT, req, "Q2", t, {"born_at": req.born_at})
