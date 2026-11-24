"""D1.5 unit tests for QueueStation and the single-queue runner."""
import math
from dataclasses import dataclass

import pytest

from websim.events import EventType
from websim.queue_station import INF, QueueStation
from websim.single_queue_runner import (
    SingleQueueConfig, UnstableModelError, resolve_c_K, run_single_queue)


@dataclass
class Req:
    request_id: int


class Harness:
    """Drives a station by hand: service times come from a list, completions are manual."""
    def __init__(self, c, K, service_times=None, default=1.0, resume_policy="hold"):
        self.pending = {}                       # request_id -> finish time
        self.events = []
        self.done = []
        self._times = list(service_times or [])
        self._default = default
        self.station = QueueStation(
            "T", c, K, self._sample, self._sched,
            on_complete=lambda r, t: self.done.append((r.request_id, t)),
            hook=lambda et, r, sid, t, p: self.events.append((et, getattr(r, "request_id", None), t, p)),
            resume_policy=resume_policy)

    def _sample(self, req):
        return self._times.pop(0) if self._times else self._default

    def _sched(self, station, req, t_fin):
        self.pending[req.request_id] = t_fin

    def arrive(self, rid, t, resume=False):
        return self.station.arrive(Req(rid), t, is_resume=resume)

    def finish(self, rid, t=None):
        t = self.pending.pop(rid) if t is None else t
        self.pending.pop(rid, None)
        self.station.on_service_done(Req(rid), t)

    def started_order(self):
        return [rid for et, rid, _, _ in self.events if et is EventType.SERVICE_START]


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize("c,K", [(0, 5), (-1, 5), (2.5, 5), (3, 2), (INF, 10), (2, 0), (2, 3.5)])
def test_invalid_parameters_rejected(c, K):
    with pytest.raises(ValueError):
        Harness(c, K)


@pytest.mark.parametrize("c,K", [(1, INF), (1, 1), (4, 4), (4, 50), (INF, INF), (3, INF)])
def test_valid_parameters_accepted(c, K):
    Harness(c, K)


# ---------------------------------------------------------------- FCFS
def test_fcfs_order_single_server():
    h = Harness(1, INF)
    for i in range(5):
        h.arrive(i, 0.0)
    assert h.station.snapshot().waiting_ids == (1, 2, 3, 4)
    for i in range(5):
        h.finish(i, float(i + 1))
    assert h.started_order() == [0, 1, 2, 3, 4]
    assert [rid for rid, _ in h.done] == [0, 1, 2, 3, 4]


def test_fcfs_with_out_of_order_completions_multi_server():
    h = Harness(2, INF, service_times=[5.0, 1.0, 1.0, 1.0])
    for i in range(4):
        h.arrive(i, 0.0)               # 0,1 in service; 2,3 waiting
    h.finish(1)                        # req 1 ends first (t=1) -> req 2 must start next
    assert h.started_order() == [0, 1, 2]
    h.finish(2)                        # t=2 -> req 3
    assert h.started_order() == [0, 1, 2, 3]


# ---------------------------------------------------------------- server limit
def test_never_more_busy_than_c():
    h = Harness(3, INF)
    for i in range(10):
        h.arrive(i, 0.1 * i)
        assert h.station.n_busy <= 3
    assert h.station.n_busy == 3 and h.station.n_waiting == 7
    for et, _, _, p in h.events:
        if et is EventType.STATE_CHANGE:
            assert p["n_busy"] <= 3


# ---------------------------------------------------------------- capacity K
def test_k_counts_waiting_and_in_service():
    h = Harness(2, 5)
    assert all(h.arrive(i, 0.0) for i in range(5))      # 2 in service + 3 waiting = K
    assert h.station.n_in_system == 5
    assert h.arrive(5, 0.0) is False                    # rejected
    assert h.station.get_counts()["rejected"] == 1
    h.finish(0, 1.0)                                    # one leaves -> room again
    assert h.arrive(6, 1.0) is True
    assert h.arrive(7, 1.0) is False


def test_reject_emits_hook_and_keeps_state():
    h = Harness(1, 1)
    h.arrive(0, 0.0)
    before = h.station.snapshot()
    assert not h.arrive(1, 0.0)
    after = h.station.snapshot()
    assert (before.n_in_system, before.waiting_ids) == (after.n_in_system, after.waiting_ids)
    assert any(et is EventType.REQUEST_REJECT and rid == 1 for et, rid, _, _ in h.events)


def test_resume_overflow_policy_accepts_beyond_k():
    h = Harness(1, 2, resume_policy="overflow")
    h.arrive(0, 0.0); h.arrive(1, 0.0)                  # full
    assert h.arrive(2, 0.0) is False                    # new request refused
    assert h.arrive(3, 0.0, resume=True) is True        # resume accepted beyond K
    assert h.arrive(4, 0.0, resume=True) is True
    s = h.station.snapshot()
    assert s.n_in_system == 4 and s.n_overflow == 2
    c = h.station.get_counts()
    assert c["overflow_accepted"] == 2 and c["resume_accepted"] == 2 and c["rejected"] == 1
    assert h.arrive(5, 0.0) is False                    # new still refused while >= K


def test_resume_below_k_is_not_overflow_or_held():
    for pol in ("hold", "overflow"):
        h = Harness(2, 4, resume_policy=pol)
        h.arrive(0, 0.0, resume=True)
        c = h.station.get_counts()
        assert c["overflow_accepted"] == 0 and c["resume_held"] == 0
        assert h.station.n_in_system == 1


# ---------------------------------------------------------------- resume policy "hold" (default)
def test_resume_hold_never_exceeds_k_and_is_not_dropped():
    h = Harness(1, 2)
    h.arrive(0, 0.0); h.arrive(1, 0.0)                  # full
    assert h.arrive(2, 0.0) is False                    # new -> 503
    assert h.arrive(3, 0.0, resume=True) is True        # resume -> held, not dropped
    assert h.arrive(4, 0.0, resume=True) is True
    s = h.station.snapshot()
    assert s.n_in_system == 2 and s.n_overflow == 0
    assert s.held_ids == (3, 4) and s.n_held == 2        # FIFO, not counted in N2
    assert any(et is EventType.RESUME_HOLD and rid == 3 for et, rid, _, _ in h.events)


def test_held_resume_is_promoted_fifo_and_beats_new_arrival():
    h = Harness(1, 2, service_times=[1.0, 1.0, 1.0, 1.0])
    h.arrive(0, 0.0); h.arrive(1, 0.0)
    h.arrive(3, 0.1, resume=True); h.arrive(4, 0.2, resume=True)
    h.finish(0, 1.0)                                    # slot frees -> resume 3 enters at once
    s = h.station.snapshot()
    assert s.n_in_system == 2 and s.held_ids == (4,) and s.waiting_ids == (3,)
    assert h.arrive(9, 1.0) is False                    # a new request cannot steal the slot
    h.finish(1, 2.0)                                    # -> resume 4
    assert h.station.snapshot().held_ids == () and h.station.n_in_system == 2
    assert h.started_order() == [0, 1, 3]                # 3 started right after 1 finished
    held_wait = [p["held_wait"] for et, rid, _, p in h.events
                 if et is EventType.QUEUE_ENTER and rid == 3 and "held_wait" in p][0]
    assert held_wait == pytest.approx(0.9)


def test_hold_with_infinite_k_never_holds():
    h = Harness(2, INF)
    for i in range(50):
        h.arrive(i, 0.0, resume=True)
    assert h.station.n_held == 0 and h.station.n_in_system == 50


def test_hold_drains_completely_and_counts_balance():
    h = Harness(2, 3)
    for i in range(3):
        h.arrive(i, 0.0)
    for i in range(10, 14):
        h.arrive(i, 0.0, resume=True)                   # 4 held
    while h.pending:
        rid = min(h.pending, key=h.pending.get)
        h.finish(rid)
        assert h.station.n_in_system <= 3
    s = h.station.snapshot()
    assert (s.n_in_system, s.n_held) == (0, 0)
    c = h.station.get_counts()
    assert c["completed"] == 7 and c["resume_held"] == 4 and c["max_held"] == 4
    assert sorted(r for r, _ in h.done) == [0, 1, 2, 10, 11, 12, 13]    # nobody lost


def test_duplicate_id_detected_while_held():
    h = Harness(1, 1)
    h.arrive(0, 0.0); h.arrive(1, 0.0, resume=True)
    with pytest.raises(ValueError):
        h.arrive(1, 0.0, resume=True)


def test_invalid_resume_policy_rejected():
    with pytest.raises(ValueError):
        Harness(1, 1, resume_policy="drop")


# ---------------------------------------------------------------- no-queue (Erlang loss)
def test_mmnn_has_no_waiting_room():
    h = Harness(3, 3)
    assert all(h.arrive(i, 0.0) for i in range(3))
    assert h.station.n_waiting == 0 and h.station.n_busy == 3
    assert h.arrive(3, 0.0) is False
    waits = [p["wait"] for et, _, _, p in h.events if et is EventType.SERVICE_START]
    assert waits == [0.0, 0.0, 0.0]


# ---------------------------------------------------------------- c = infinity
def test_infinite_servers_never_wait_or_reject():
    h = Harness(INF, INF)
    for i in range(1000):
        assert h.arrive(i, 0.001 * i)
    assert h.station.n_busy == 1000 and h.station.n_waiting == 0
    assert h.station.get_counts()["rejected"] == 0


# ---------------------------------------------------------------- draining / bookkeeping
def test_drains_to_empty_and_counts_balance():
    h = Harness(2, 4)
    for i in range(6):
        h.arrive(i, 0.0)                                # 4 accepted, 2 rejected
    while h.pending:
        rid = min(h.pending, key=h.pending.get)
        h.finish(rid)
    s = h.station.snapshot()
    assert (s.n_in_system, s.n_busy, s.n_waiting) == (0, 0, 0)
    c = h.station.get_counts()
    assert c["arrivals"] == c["accepted"] + c["rejected"] == 6
    assert c["accepted"] == c["started"] == c["completed"] == 4


def test_completion_callback_fires_once_per_request():
    h = Harness(1, INF)
    for i in range(3):
        h.arrive(i, 0.0)
    while h.pending:
        h.finish(next(iter(h.pending)))
    assert sorted(r for r, _ in h.done) == [0, 1, 2]


def test_service_start_gets_correct_wait():
    h = Harness(1, INF, service_times=[2.0, 1.0])
    h.arrive(0, 0.0); h.arrive(1, 0.5)
    h.finish(0, 2.0)
    wait = [p["wait"] for et, rid, _, p in h.events if et is EventType.SERVICE_START and rid == 1][0]
    assert wait == pytest.approx(1.5)


# ---------------------------------------------------------------- misuse
def test_duplicate_and_unknown_requests_raise():
    h = Harness(1, INF)
    h.arrive(0, 0.0)
    with pytest.raises(ValueError):
        h.arrive(0, 0.0)                                # already inside
    with pytest.raises(ValueError):
        h.station.on_service_done(Req(99), 1.0)          # never admitted
    h.finish(0, 1.0)
    with pytest.raises(ValueError):
        h.station.on_service_done(Req(0), 1.0)           # completed twice


def test_time_must_not_go_backwards():
    h = Harness(1, INF)
    h.arrive(0, 5.0)
    with pytest.raises(ValueError):
        h.arrive(1, 4.0)


def test_bad_sampler_value_raises():
    st = QueueStation("T", 1, INF, lambda r: -1.0, lambda s, r, t: None)
    with pytest.raises(ValueError):
        st.arrive(Req(0), 0.0)


# ---------------------------------------------------------------- model resolution
def test_model_resolution():
    assert resolve_c_K("M/M/1", None, None) == (1, INF)
    assert resolve_c_K("M/M/1/K", None, 7) == (1, 7)
    assert resolve_c_K("M/M/∞", None, None) == (INF, INF)
    assert resolve_c_K("M/M/n/n", 5, None) == (5, 5)
    assert resolve_c_K("M/M/c", 4, None) == (4, INF)
    assert resolve_c_K("M/M/c/K", 4, 50) == (4, 50)
    with pytest.raises(ValueError):
        resolve_c_K("M/M/n/n", 5, 9)
    with pytest.raises(ValueError):
        resolve_c_K("M/M/c/K", 4, None)


def test_unstable_infinite_models_refused():
    for model, kw in [("M/M/1", {}), ("M/M/c", {"c": 4})]:
        with pytest.raises(UnstableModelError):
            run_single_queue(SingleQueueConfig(model, rho=1.2, **kw))
        with pytest.raises(UnstableModelError):
            run_single_queue(SingleQueueConfig(model, rho=1.0, **kw))


def test_rho_not_allowed_for_infinite_servers():
    with pytest.raises(ValueError):
        run_single_queue(SingleQueueConfig("M/M/inf", rho=0.5))


# ---------------------------------------------------------------- runner behaviour
def test_runner_reproducible_by_seed():
    cfg = dict(model="M/M/c/K", c=4, K=10, rho=0.9, end_time=20.0, warmup=2.0)
    a = run_single_queue(SingleQueueConfig(seed=7, **cfg))
    b = run_single_queue(SingleQueueConfig(seed=7, **cfg))
    c = run_single_queue(SingleQueueConfig(seed=8, **cfg))
    assert a.stats == b.stats and a.counts == b.counts
    assert a.stats != c.stats


def test_runner_all_six_models_all_rho_levels_run():
    rhos = [0.3, 0.5, 0.7, 0.8, 0.9, 0.95]
    cases = [("M/M/1", {}), ("M/M/1/K", {"K": 10}), ("M/M/n/n", {"c": 4}),
             ("M/M/c", {"c": 4}), ("M/M/c/K", {"c": 4, "K": 20})]
    for model, kw in cases:
        for rho in rhos:
            r = run_single_queue(SingleQueueConfig(model, rho=rho, end_time=30.0, **kw))
            assert r.stats["X"] > 0
    for model, kw in [("M/M/1/K", {"K": 10}), ("M/M/n/n", {"c": 4}), ("M/M/c/K", {"c": 4, "K": 20})]:
        r = run_single_queue(SingleQueueConfig(model, rho=1.2, end_time=30.0, **kw))
        assert r.stats["P_block"] > 0
    r = run_single_queue(SingleQueueConfig("M/M/inf", a=5.0, end_time=30.0))
    assert r.stats["Wq"] == 0.0 and r.stats["P_block"] == 0.0


def test_trace_contains_full_request_lifecycle():
    r = run_single_queue(SingleQueueConfig("M/M/1", rho=0.5, end_time=2.0, warmup=0.0, trace_limit=500))
    kinds = {t[1] for t in r.trace}
    assert {"REQUEST_ARRIVE", "QUEUE_ENTER", "SERVICE_START", "SERVICE_END", "REQUEST_EXIT"} <= kinds
    rid0 = [t[1] for t in r.trace if t[2] == 0]
    assert rid0 == ["REQUEST_ARRIVE", "QUEUE_ENTER", "SERVICE_START", "SERVICE_END", "REQUEST_EXIT"]


# ---------------------------------------------------------------- statistical sanity vs closed forms
def _erlang_b(n, a):
    terms = [a ** k / math.factorial(k) for k in range(n + 1)]
    return terms[-1] / sum(terms)


def test_mm1_matches_theory():
    mu, rho = 50.0, 0.5
    r = run_single_queue(SingleQueueConfig("M/M/1", mu=mu, rho=rho, seed=3, end_time=1500.0))
    lam = rho * mu
    assert r.stats["W"] == pytest.approx(1 / (mu - lam), rel=0.06)
    assert r.stats["L"] == pytest.approx(rho / (1 - rho), rel=0.06)
    assert r.stats["U"] == pytest.approx(rho, rel=0.03)
    assert r.stats["X"] == pytest.approx(lam, rel=0.03)


def test_erlang_b_matches_theory():
    r = run_single_queue(SingleQueueConfig("M/M/n/n", mu=1.0, c=4, a=3.0, seed=5, end_time=30000.0))
    assert r.stats["P_block"] == pytest.approx(_erlang_b(4, 3.0), abs=0.01)
    assert r.stats["Wq"] == 0.0


def test_mminf_matches_theory():
    r = run_single_queue(SingleQueueConfig("M/M/inf", mu=1.0, a=6.0, seed=2, end_time=4000.0))
    assert r.stats["L"] == pytest.approx(6.0, rel=0.05)
    assert r.stats["W"] == pytest.approx(1.0, rel=0.05)


def test_littles_law_and_throughput_balance_mmck():
    r = run_single_queue(SingleQueueConfig("M/M/c/K", mu=50.0, c=4, K=12, rho=0.95, seed=9, end_time=300.0))
    lam_eff = r.lam * (1 - r.stats["P_block"])
    assert r.stats["X"] == pytest.approx(lam_eff, rel=0.04)
    assert r.stats["L"] == pytest.approx(lam_eff * r.stats["W"], rel=0.05)
    assert r.stats["Lq"] == pytest.approx(lam_eff * r.stats["Wq"], rel=0.08)
