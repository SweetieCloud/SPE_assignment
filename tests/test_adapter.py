"""Checks the BkiTevSim adapter against the framework-free runner.

Skipped when bkitevsim is not importable. Both framework back ends must give the same
counts and statistics as the standalone loop. The last two CASES have service times
that are long compared with end_time: without the horizon guard the real LadderQueue
wraps those completion events to an early bucket and the run stops silently.
"""
import pytest

pytest.importorskip("bkitevsim.core")

from websim.bkitevsim_adapter import BACKENDS, run_single_queue_bkitevsim  # noqa: E402
from websim.single_queue_runner import SingleQueueConfig, run_single_queue   # noqa: E402

CASES = [
    dict(model="M/M/1", rho=0.5),
    dict(model="M/M/c/K", c=4, K=10, rho=1.2),
    dict(model="M/M/n/n", c=3, a=2.0, mu=1.0),
    dict(model="M/M/inf", a=4.0, mu=1.0),
    dict(model="M/M/inf", a=3.0, mu=0.05),            # mean service 20 s vs T = 30 s
    dict(model="M/M/c", c=2, rho=0.6, mu=0.2),        # mean service 5 s vs T = 30 s
]


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("case", CASES)
def test_adapter_matches_standalone_runner(case, backend):
    cfg = SingleQueueConfig(seed=11, end_time=30.0, warmup=3.0, **case)
    a = run_single_queue(cfg)
    b = run_single_queue_bkitevsim(cfg, backend=backend)
    assert a.counts == b.counts
    for k, v in a.stats.items():
        assert b.stats[k] == pytest.approx(v, rel=1e-9, nan_ok=True), k
    assert b.run_metadata["scheduler"] == f"bkitevsim {backend}"
    assert b.run_metadata["dispatcher_stats"].get("events_processed", 1) > 0


def test_horizon_guard_drops_events_after_end():
    cfg = SingleQueueConfig("M/M/inf", a=3.0, mu=0.05, seed=4, end_time=30.0, warmup=3.0)
    r = run_single_queue_bkitevsim(cfg, backend="sequential")
    assert r.run_metadata["events_dropped_beyond_end"] > 0


@pytest.mark.parametrize("backend", BACKENDS)
def test_adapter_end_state_consistent(backend):
    r = run_single_queue_bkitevsim(
        SingleQueueConfig("M/M/c", c=2, rho=0.7, end_time=20.0, trace_limit=50), backend=backend)
    s = r.final_snapshot
    assert s.n_in_system == s.n_waiting + s.n_busy and s.n_busy <= 2
    assert r.counts["arrivals"] == r.counts["accepted"] + r.counts["rejected"]
    assert r.trace and r.trace[0][1] == "REQUEST_ARRIVE"
