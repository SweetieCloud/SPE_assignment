"""BkiTevSim adapter for QueueStation (D1.2: "use the framework for events").

QueueStation stays framework-free; this is the only file that knows bkitevsim.
Two flavours of the same LPs are provided; pick one per Simulation (they cannot be
mixed: Simulation switches to BkSysCoEventLoop as soon as ONE LP is a coroutine LP,
and BkSysCoEventLoop.register_lp needs ``lp.coroutine_run``):

    QueueStationLP / PoissonSourceLP          BkSysLogicalProcess  -> SequentialEventDispatcher
    CoQueueStationLP / CoPoissonSourceLP      BkSysCoLogicalProcess -> BkSysCoEventLoop

Event types carried by bkitevsim.core.Event.event_type (strings, see events.py):
    REQUEST_ARRIVE  payload {"req": request, "is_resume": bool}   -> station LP
    SERVICE_END     payload request   (station sends it to ITSELF at the completion time)
    GENERATE        payload None      (source LP self-event that creates the next arrival)

Framework facts this file is built on (read from the real sources)
  * LadderQueue bucket index = int(t / bucket_width) % 1024 with NO epoch counter.
    An event later than ~1024 * bucket_width WRAPS to a low bucket and is popped too
    early. Both dispatchers then see ``timestamp > end_time`` and stop: the run ends
    silently at a tiny simulated time. => never schedule an event after end_time.
    Every LP here sends through ``send_within_horizon`` which drops such events (they
    could never be delivered anyway). With bucket_width >= end_time/1000 (spec 5.3)
    every event <= end_time stays below bucket 1024.
  * Equal timestamps are served FIFO (LadderQueue tie-breaks on an entry counter).
  * SequentialEventDispatcher replaces ``lp.send_event`` with its own scheduler at
    register time, calls initialize() once, and RE-RAISES handle_event errors.
  * BkSysCoEventLoop only LOGS exceptions raised in handle_event, and spins forever
    while any LP coroutine is READY. So our Co LPs schedule their first event in
    coroutine_run() and return, and store exceptions in ``self.failure``; the run
    function re-raises them.
  * The Co loop prints "No events or timers left ... stranded LPs: {}" at the end of
    every normal run; harmless (its check is inverted).
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Optional

from bkitevsim.core import BkSysLogicalProcess, Event
from bkitevsim.core.logical_coProcess import BkSysCoLogicalProcess

from .events import EventType
from .queue_station import QueueStation
from .single_queue_runner import (
    INF, SimpleRequest, SingleQueueConfig, SingleQueueResult, UnstableModelError,
    _Collector, _Exponential, canonical_model, resolve_c_K, resolve_lambda)

ARRIVE = EventType.REQUEST_ARRIVE.value
SERVICE_END = EventType.SERVICE_END.value
GENERATE = "GENERATE"


class _Horizon:
    """send_within_horizon() + failure bookkeeping shared by all LPs."""
    horizon: float = math.inf
    failure: Optional[BaseException] = None
    n_dropped_beyond_horizon: int = 0

    def send_within_horizon(self, event: Event) -> bool:
        if event.timestamp > self.horizon:
            self.n_dropped_beyond_horizon += 1
            return False
        self.send_event(event)
        return True

    def _guarded(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except BaseException as exc:             # Co loop would only log it
            self.failure = self.failure or exc
            raise


class _StationMixin(_Horizon):
    """Behaviour shared by the sync and coroutine station LPs.

    Interface for Dev 2: send the LP an Event of type REQUEST_ARRIVE with payload
    {"req": req, "is_resume": False|True}; set ``on_complete`` to route requests that
    finish service (Q2 -> Q3 / exit, ...).
    """

    def _init_station(self, station_id, c, K, service_sampler, hook, on_complete,
                      resume_policy, horizon) -> None:
        self.horizon = horizon
        self.on_complete = on_complete
        self.station = QueueStation(
            station_id, c, K, service_sampler,
            schedule_completion=self._schedule_completion,
            on_complete=self._complete, hook=hook, resume_policy=resume_policy)

    def _schedule_completion(self, station: QueueStation, req: Any, t_fin: float) -> None:
        self.send_within_horizon(Event(t_fin, self.lp_id, self.lp_id, SERVICE_END, payload=req))

    def _complete(self, req: Any, t: float) -> None:
        if self.on_complete is not None:
            self.on_complete(req, t)

    def handle_event(self, event: Event) -> None:
        def work() -> None:
            if event.event_type == ARRIVE:
                p = event.payload
                self.station.arrive(p["req"], event.timestamp, is_resume=p.get("is_resume", False))
            elif event.event_type == SERVICE_END:
                self.station.on_service_done(event.payload, event.timestamp)
            else:
                raise ValueError(f"station LP {self.lp_id}: unexpected event {event.event_type!r}")
        self._guarded(work)


class _SourceMixin(_Horizon):
    def _init_source(self, station_lp_id, lam, rng, stop_time) -> None:
        self.station_lp_id, self.lam, self.rng = station_lp_id, lam, rng
        self.horizon = stop_time
        self._next_id = 0

    def _schedule_next(self, now: float) -> None:
        self.send_within_horizon(
            Event(now + self.rng.expovariate(self.lam), self.lp_id, self.lp_id, GENERATE))

    def handle_event(self, event: Event) -> None:
        def work() -> None:
            if event.event_type != GENERATE:
                raise ValueError(f"source LP: unexpected event {event.event_type!r}")
            t = event.timestamp
            req = SimpleRequest(self._next_id, t)
            self._next_id += 1
            self.send_within_horizon(Event(t, self.lp_id, self.station_lp_id, ARRIVE,
                                           payload={"req": req, "is_resume": False}))
            self._schedule_next(t)
        self._guarded(work)


# ------------------------------------------------------------- synchronous flavour
class QueueStationLP(_StationMixin, BkSysLogicalProcess):
    def __init__(self, lp_id: int, station_id: str, c: float, K: float,
                 service_sampler: Callable[[Any], float], hook: Optional[Callable] = None,
                 on_complete: Optional[Callable[[Any, float], None]] = None,
                 resume_policy: str = "hold", horizon: float = math.inf, **_ignored: Any) -> None:
        BkSysLogicalProcess.__init__(self, lp_id)
        self._init_station(station_id, c, K, service_sampler, hook, on_complete,
                           resume_policy, horizon)

    def initialize(self) -> None:
        pass


class PoissonSourceLP(_SourceMixin, BkSysLogicalProcess):
    def __init__(self, lp_id: int, station_lp_id: int, lam: float, rng: random.Random,
                 stop_time: float, **_ignored: Any) -> None:
        BkSysLogicalProcess.__init__(self, lp_id)
        self._init_source(station_lp_id, lam, rng, stop_time)

    def initialize(self) -> None:
        self._schedule_next(0.0)


# ------------------------------------------------------------- coroutine flavour
class CoQueueStationLP(_StationMixin, BkSysCoLogicalProcess):
    def __init__(self, lp_id: int, station_id: str, c: float, K: float,
                 service_sampler: Callable[[Any], float], hook: Optional[Callable] = None,
                 on_complete: Optional[Callable[[Any, float], None]] = None,
                 resume_policy: str = "hold", horizon: float = math.inf, **_ignored: Any) -> None:
        BkSysCoLogicalProcess.__init__(self, lp_id)
        self._init_station(station_id, c, K, service_sampler, hook, on_complete,
                           resume_policy, horizon)

    async def coroutine_run(self) -> None:
        return                                   # purely event driven (see module docstring)


class CoPoissonSourceLP(_SourceMixin, BkSysCoLogicalProcess):
    def __init__(self, lp_id: int, station_lp_id: int, lam: float, rng: random.Random,
                 stop_time: float, **_ignored: Any) -> None:
        BkSysCoLogicalProcess.__init__(self, lp_id)
        self._init_source(station_lp_id, lam, rng, stop_time)

    async def coroutine_run(self) -> None:
        self._schedule_next(0.0)


# ------------------------------------------------------------- runner
BACKENDS = ("sequential", "coroutine")


def run_single_queue_bkitevsim(cfg: SingleQueueConfig, backend: str = "sequential") -> SingleQueueResult:
    """Same experiment as run_single_queue(), driven by the BkiTevSim dispatcher."""
    from bkitevsim.core import Simulation, SimulationOptions

    if backend not in BACKENDS:
        raise ValueError(f"backend must be one of {BACKENDS}")
    model = canonical_model(cfg.model)
    c, K = resolve_c_K(model, cfg.c, cfg.K)
    lam = resolve_lambda(cfg, c)
    rho = None if c == INF else lam / (c * cfg.mu)
    if K == INF and rho is not None and rho >= 1.0:
        raise UnstableModelError(f"{model} with rho={rho:.3f} >= 1 and K=inf is unstable")
    end = cfg.end_time if cfg.end_time is not None else 400.0
    warm = cfg.warmup if cfg.warmup is not None else min(40.0, 0.1 * end)
    if not (0 <= warm < end):
        raise ValueError("need 0 <= warmup < end_time")

    rng_arr = random.Random(f"{cfg.seed}:arrival")
    rng_srv = random.Random(f"{cfg.seed}:service")
    collector = _Collector(warm, end, c)
    trace = []

    def hook(etype, req, sid, t, payload):
        collector(etype, req, sid, t, payload)
        if len(trace) < cfg.trace_limit and etype is not EventType.STATE_CHANGE:
            trace.append((t, etype.value, getattr(req, "request_id", None), sid, dict(payload)))

    def on_complete(req, t):
        hook(EventType.REQUEST_EXIT, req, "Q", t, {"born_at": req.born_at})

    source_cls, station_cls = ((PoissonSourceLP, QueueStationLP) if backend == "sequential"
                               else (CoPoissonSourceLP, CoQueueStationLP))
    # spec 5.3: bucket_width >= T/1000 (LadderQueue wraps after 1024 buckets, see docstring)
    options = SimulationOptions(end_time=end, dispatcher="sequential",
                                bucket_width=max(end / 1000.0, 1e-9))
    sim = Simulation(options, models={"source": source_cls, "station": station_cls})
    source_lp = sim.create_lp(1, "source", station_lp_id=2, lam=lam, rng=rng_arr, stop_time=end)
    station_lp = sim.create_lp(2, "station", station_id="Q", c=c, K=K,
                               service_sampler=_Exponential(cfg.mu, rng_srv),
                               hook=hook, on_complete=on_complete, horizon=end)
    loop_stats = sim.run()

    for lp in (source_lp, station_lp):
        if lp.failure is not None:
            raise RuntimeError(f"LP {lp.lp_id} failed inside the event loop") from lp.failure

    st = station_lp.station
    return SingleQueueResult(
        model=model, c=c, K=K, lam=lam, mu=cfg.mu, rho=rho,
        stats=collector.finalize(), counts=st.get_counts(),
        run_metadata={"seed": cfg.seed, "warmup": warm, "end_time": end, "time_unit": "s",
                      "scheduler": f"bkitevsim {backend}", "bucket_width": options.bucket_width,
                      "events_dropped_beyond_end": station_lp.n_dropped_beyond_horizon,
                      "dispatcher_stats": dict(loop_stats or {})},
        trace=trace, final_snapshot=st.snapshot())
