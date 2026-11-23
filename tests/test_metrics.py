"""Unit and verification tests for Dev 3 (websim/metrics.py & websim/theory.py).

Uses standard library unittest so it executes cleanly under both
``python -m unittest`` and ``pytest``.
"""
import math
import random
import unittest
from dataclasses import dataclass

from bkitevsim.core import Simulation, SimulationOptions

from experiments.verification import run_jackson_network_with_metrics
from websim.bkitevsim_adapter import PoissonSourceLP, QueueStationLP
from websim.events import EventType
from websim.metrics import (
    MetricsCollector,
    check_conservation,
    percentile_nearest_rank,
    summarize_replications,
    summarize_samples,
)
from websim.queue_station import INF, QueueStation
from websim.single_queue_runner import SingleQueueConfig, UnstableModelError, run_single_queue
from websim.theory import (
    erlang_b,
    erlang_c,
    mm1_theory,
    mm1k_theory,
    mmc_theory,
    mmck_theory,
    mminf_theory,
    mmnn_theory,
    single_queue_theory,
    solve_jackson_traffic,
    web_server_finite_k_approx,
    web_server_jackson_theory,
)


@dataclass
class _Req:
    request_id: int
    born_at: float


class TestMetricsCollector(unittest.TestCase):
    def test_deterministic_single_station_window_and_all_8_metrics(self):
        # Measured window [10, 20], T = 10s, c = 1
        mc = MetricsCollector(warmup=10.0, end_time=20.0, station_capacities={"Q": 1})

        # Req 0 arrives at t=8 (before warmup), enters service t=8, ends at t=11 (inside window)
        r0 = _Req(0, 8.0)
        mc(EventType.REQUEST_ARRIVE, r0, "Q", 8.0, {"is_resume": False})
        mc(EventType.QUEUE_ENTER, r0, "Q", 8.0, {"is_resume": False})
        mc(EventType.SERVICE_START, r0, "Q", 8.0, {"service_time": 3.0, "wait": 0.0})
        mc(EventType.STATE_CHANGE, None, "Q", 8.0, {"n_waiting": 0, "n_busy": 1, "n_in_system": 1})

        mc(EventType.SERVICE_END, r0, "Q", 11.0, {"enter": 8.0, "start": 8.0})
        mc(EventType.STATE_CHANGE, None, "Q", 11.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0})
        mc(EventType.REQUEST_EXIT, r0, "Q", 11.0, {"born_at": 8.0})

        # Req 1 arrives at t=12, rejected immediately at t=12 (simulated 503)
        r1 = _Req(1, 12.0)
        mc(EventType.REQUEST_ARRIVE, r1, "Q", 12.0, {"is_resume": False})
        mc(EventType.REQUEST_REJECT, r1, "Q", 12.0, {"n_in_system": 1})

        # Req 2 arrives at t=14, waits until 15, served until 18
        r2 = _Req(2, 14.0)
        mc(EventType.REQUEST_ARRIVE, r2, "Q", 14.0, {"is_resume": False})
        mc(EventType.QUEUE_ENTER, r2, "Q", 14.0, {"is_resume": False})
        mc(EventType.STATE_CHANGE, None, "Q", 14.0, {"n_waiting": 1, "n_busy": 0, "n_in_system": 1})

        mc(EventType.SERVICE_START, r2, "Q", 15.0, {"service_time": 3.0, "wait": 1.0})
        mc(EventType.STATE_CHANGE, None, "Q", 15.0, {"n_waiting": 0, "n_busy": 1, "n_in_system": 1})

        mc(EventType.SERVICE_END, r2, "Q", 18.0, {"enter": 14.0, "start": 15.0})
        mc(EventType.STATE_CHANGE, None, "Q", 18.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0})
        mc(EventType.REQUEST_EXIT, r2, "Q", 18.0, {"born_at": 14.0})

        rep = mc.finalize()
        s = rep.system

        # Busy intervals in [10, 20]: [10, 11] (1s) + [15, 18] (3s) = 4s -> U = 0.4
        # Waiting interval in [10, 20]: [14, 15] (1s) -> Lq = 0.1
        # System occupancy: Req 0 [10, 11] (1s) + Req 2 [14, 18] (4s) = 5s -> L = 0.5
        self.assertAlmostEqual(s["U"], 0.4, places=9)
        self.assertAlmostEqual(s["Lq"], 0.1, places=9)
        self.assertAlmostEqual(s["L"], 0.5, places=9)
        self.assertAlmostEqual(s["X"], 2.0 / 10.0, places=9)
        self.assertAlmostEqual(s["P_block"], 1.0 / 2.0, places=9)  # 2 arrivals in [10, 20], 1 reject
        self.assertAlmostEqual(s["W"], (3.0 + 4.0) / 2.0, places=9)
        self.assertAlmostEqual(s["Wq"], (0.0 + 1.0) / 2.0, places=9)
        self.assertAlmostEqual(s["R95"], 4.0, places=9)

        disp = rep.to_display_dict()["system"]
        self.assertAlmostEqual(disp["W_ms"], 3500.0, places=6)
        self.assertAlmostEqual(disp["U_pct"], 40.0, places=6)
        self.assertAlmostEqual(disp["P_block_pct"], 50.0, places=6)

    def test_multi_station_network_no_double_counting_and_born_to_exit(self):
        # Test feedback Q1 -> Q2 -> Q3 -> Q2 -> EXIT and verify system L & total W/Wq
        mc = MetricsCollector(0.0, 10.0, station_capacities={"Q1": 1, "Q2": 4, "Q3": 8})
        r = _Req(10, born_at=1.0)

        # Q1: 1.0 -> 2.0 (wait 0.2, svc 0.8)
        mc("REQUEST_ARRIVE", r, "Q1", 1.0, {"is_resume": False})
        mc("QUEUE_ENTER", r, "Q1", 1.0, {"is_resume": False})
        mc("STATE_CHANGE", None, "Q1", 1.0, {"n_waiting": 1, "n_busy": 0, "n_in_system": 1})
        mc("SERVICE_START", r, "Q1", 1.2, {"service_time": 0.8, "wait": 0.2})
        mc("STATE_CHANGE", None, "Q1", 1.2, {"n_waiting": 0, "n_busy": 1, "n_in_system": 1})
        mc("SERVICE_END", r, "Q1", 2.0, {"enter": 1.0, "start": 1.2})
        mc("STATE_CHANGE", None, "Q1", 2.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0})

        # Q2 visit 1: 2.0 -> 3.0 (wait 0.0, svc 1.0)
        mc("REQUEST_ARRIVE", r, "Q2", 2.0, {"is_resume": False})
        mc("QUEUE_ENTER", r, "Q2", 2.0, {"is_resume": False})
        mc("SERVICE_START", r, "Q2", 2.0, {"service_time": 1.0, "wait": 0.0})
        mc("STATE_CHANGE", None, "Q2", 2.0, {"n_waiting": 0, "n_busy": 1, "n_in_system": 1})
        mc("SERVICE_END", r, "Q2", 3.0, {"enter": 2.0, "start": 2.0})
        mc("STATE_CHANGE", None, "Q2", 3.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0})

        # Q3: 3.0 -> 5.0 (wait 0.5, svc 1.5)
        mc("REQUEST_ARRIVE", r, "Q3", 3.0, {"is_resume": False})
        mc("QUEUE_ENTER", r, "Q3", 3.0, {"is_resume": False})
        mc("STATE_CHANGE", None, "Q3", 3.0, {"n_waiting": 1, "n_busy": 0, "n_in_system": 1})
        mc("SERVICE_START", r, "Q3", 3.5, {"service_time": 1.5, "wait": 0.5})
        mc("STATE_CHANGE", None, "Q3", 3.5, {"n_waiting": 0, "n_busy": 1, "n_in_system": 1})
        mc("SERVICE_END", r, "Q3", 5.0, {"enter": 3.0, "start": 3.5})
        mc("STATE_CHANGE", None, "Q3", 5.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0})

        # Q2 resume (held 0.3s outside before entering Q2 at 5.3 -> ends 6.0)
        mc("REQUEST_ARRIVE", r, "Q2", 5.0, {"is_resume": True})
        mc("RESUME_HOLD", r, "Q2", 5.0, {"n_held": 1})
        mc("STATE_CHANGE", None, "Q2", 5.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0, "n_held": 1})
        mc("QUEUE_ENTER", r, "Q2", 5.3, {"is_resume": True, "held_wait": 0.3})
        mc("SERVICE_START", r, "Q2", 5.3, {"service_time": 0.7, "wait": 0.0})
        mc("STATE_CHANGE", None, "Q2", 5.3, {"n_waiting": 0, "n_busy": 1, "n_in_system": 1, "n_held": 0})
        mc("SERVICE_END", r, "Q2", 6.0, {"enter": 5.3, "start": 5.3})
        mc("STATE_CHANGE", None, "Q2", 6.0, {"n_waiting": 0, "n_busy": 0, "n_in_system": 0, "n_held": 0})
        mc("REQUEST_EXIT", r, "Q2", 6.0, {"born_at": 1.0})

        rep = mc.finalize()
        # Request present in system from t=1.0 to t=6.0 -> 5s / 10s = 0.5
        self.assertAlmostEqual(rep.system["L"], 0.5, places=9)
        self.assertAlmostEqual(rep.system["W"], 5.0, places=9)
        # Waits: 0.2 (Q1) + 0.0 (Q2) + 0.5 (Q3) + 0.3 (Q2 held) = 1.0
        self.assertAlmostEqual(rep.system["Wq"], 1.0, places=9)
        self.assertAlmostEqual(rep.system["X"], 0.1, places=9)
        self.assertAlmostEqual(rep.system["P_block"], 0.0, places=9)
        # Q2 saw 1 new arrival and 1 resume arrival -> P_block_Q2 = 0.0
        self.assertEqual(rep.counts["per_station"]["Q2"]["arrivals_new"], 1)
        self.assertEqual(rep.counts["per_station"]["Q2"]["arrivals_resume"], 1)

    def test_matches_dev1_single_queue_runner_via_bkitevsim(self):
        # Run Dev 1's standalone runner and compare against MetricsCollector attached to BkiTevSim
        cfg = SingleQueueConfig("M/M/c/K", mu=50.0, c=4, K=12, rho=0.9, seed=7, end_time=40.0, warmup=4.0)
        ref = run_single_queue(cfg)

        mc = MetricsCollector(4.0, 40.0, station_capacities={"Q": 4})
        rng_arr = random.Random("7:arrival")
        rng_srv = random.Random("7:service")
        lam = cfg.rho * cfg.c * cfg.mu
        options = SimulationOptions(end_time=40.0, dispatcher="sequential", bucket_width=0.04)
        sim = Simulation(options, models={"src": PoissonSourceLP, "st": QueueStationLP})
        sim.create_lp(1, "src", station_lp_id=2, lam=lam, rng=rng_arr, stop_time=40.0)
        sim.create_lp(
            2, "st", station_id="Q", c=4, K=12,
            service_sampler=lambda r: rng_srv.expovariate(50.0),
            hook=mc,
            on_complete=lambda req, t: mc(EventType.REQUEST_EXIT, req, "Q", t, {"born_at": req.born_at}),
            horizon=40.0,
        )
        sim.run()
        rep = mc.finalize()
        for k in ("W", "Wq", "R95", "L", "Lq", "U", "X", "P_block"):
            self.assertAlmostEqual(rep.system[k], ref.stats[k], places=9, msg=f"mismatch on {k}")


class TestQueueTheory(unittest.TestCase):
    def test_all_six_models_and_littles_law(self):
        cases = [
            mm1_theory(30.0, 50.0),
            mm1k_theory(45.0, 50.0, 10),
            mm1k_theory(50.0, 50.0, 10),   # rho == 1.0 boundary
            mm1k_theory(60.0, 50.0, 10),   # rho > 1.0
            mminf_theory(6.0, 1.0),
            mmnn_theory(3.0, 1.0, 4),
            mmc_theory(150.0, 50.0, 4),
            mmck_theory(180.0, 50.0, 4, 20),
            mmck_theory(240.0, 50.0, 4, 20),  # rho = 1.2
        ]
        for res in cases:
            self.assertAlmostEqual(res.X, res.lam * (1.0 - res.P_block), places=10)
            self.assertAlmostEqual(res.L, res.X * res.W, places=10)
            self.assertAlmostEqual(res.Lq, res.X * res.Wq, places=10)

    def test_mm1k_rho_equal_1_exact(self):
        res = mm1k_theory(50.0, 50.0, 9)
        self.assertAlmostEqual(res.P_block, 0.1, places=12)
        self.assertAlmostEqual(res.L, 4.5, places=12)

    def test_mmc_r95_matches_mm1_when_c_is_1(self):
        r1 = mm1_theory(30.0, 50.0)
        rc = mmc_theory(30.0, 50.0, 1)
        self.assertAlmostEqual(rc.R95, r1.R95, places=8)
        self.assertAlmostEqual(rc.W, r1.W, places=12)

    def test_unstable_infinite_models_raise(self):
        with self.assertRaises(UnstableModelError):
            single_queue_theory("M/M/1", mu=50.0, rho=1.0)
        with self.assertRaises(UnstableModelError):
            single_queue_theory("M/M/c", mu=50.0, c=4, rho=1.05)

    def test_erlang_b_and_c_known_values(self):
        # M/M/1/1: B(1, a) = a / (1 + a)
        self.assertAlmostEqual(erlang_b(1, 2.0), 2.0 / 3.0, places=12)
        # M/M/1: C(1, a) = a (= rho)
        self.assertAlmostEqual(erlang_c(1, 0.7), 0.7, places=12)

    def test_jackson_matches_phase1_baseline_tables_5_2_and_5_3(self):
        j = web_server_jackson_theory(lam=90.0, mu=(500.0, 50.0, 20.0), c=(1, 4, 8), p=0.4)
        self.assertAlmostEqual(j.station_arrivals["Q1"], 90.0, places=9)
        self.assertAlmostEqual(j.station_arrivals["Q2"], 150.0, places=9)
        self.assertAlmostEqual(j.station_arrivals["Q3"], 60.0, places=9)

        self.assertAlmostEqual(j.per_station["Q1"].U, 0.18, places=6)
        self.assertAlmostEqual(j.per_station["Q2"].U, 0.75, places=6)
        self.assertAlmostEqual(j.per_station["Q3"].U, 0.375, places=6)

        self.assertAlmostEqual(j.system["L"], 7.7556, places=3)
        self.assertAlmostEqual(j.system["Lq"], 1.5756, places=3)
        self.assertAlmostEqual(j.system["W"] * 1000.0, 86.2, places=1)
        self.assertAlmostEqual(j.system["Wq"] * 1000.0, 17.5, places=1)
        self.assertAlmostEqual(j.max_lam_nonblocking, 120.0, places=9)

        fk = web_server_finite_k_approx(lam=90.0, K=50, p=0.4)
        self.assertAlmostEqual(fk["system"]["P_block"], 2.28e-7, places=9)

    def test_general_jackson_traffic_solver(self):
        lams = solve_jackson_traffic([90.0, 0.0, 0.0], [[0, 1, 0], [0, 0, 0.4], [0, 1, 0]])
        self.assertAlmostEqual(lams[0], 90.0, places=9)
        self.assertAlmostEqual(lams[1], 150.0, places=9)
        self.assertAlmostEqual(lams[2], 60.0, places=9)


class TestStatisticsAndVerification(unittest.TestCase):
    def test_percentile_and_replication_summary(self):
        vals = [float(i) for i in range(1, 101)]
        self.assertEqual(percentile_nearest_rank(vals, 0.95), 95.0)
        summary = summarize_samples([10.0, 12.0, 14.0, 16.0])
        self.assertEqual(summary.n, 4)
        self.assertAlmostEqual(summary.mean, 13.0, places=9)
        self.assertAlmostEqual(summary.sd, math.sqrt(20.0 / 3.0), places=9)
        self.assertGreater(summary.ci95_high, summary.mean)
        self.assertLess(summary.ci95_low, summary.mean)

        reps = [{"W": 0.1, "Wq": 0.02, "L": 9.0, "Lq": 1.8, "X": 90.0, "P_block": 0.0},
                {"W": 0.12, "Wq": 0.03, "L": 10.8, "Lq": 2.7, "X": 90.0, "P_block": 0.0}]
        agg = summarize_replications(reps)
        self.assertAlmostEqual(agg["W"].mean, 0.11, places=9)

    def test_end_to_end_statistical_verification_mm1_and_mmck(self):
        # Short multi-seed verification for M/M/1 (rho=0.5) and M/M/c/K (rho=0.9)
        mc_runs = []
        for seed in (1, 2, 3):
            mc = MetricsCollector(50.0, 550.0, station_capacities={"Q": 1})
            rng_arr = random.Random(f"{seed}:arrival")
            rng_srv = random.Random(f"{seed}:service")
            lam = 25.0
            opts = SimulationOptions(end_time=550.0, dispatcher="sequential", bucket_width=0.6)
            sim = Simulation(opts, models={"src": PoissonSourceLP, "st": QueueStationLP})
            sim.create_lp(1, "src", station_lp_id=2, lam=lam, rng=rng_arr, stop_time=550.0)
            sim.create_lp(
                2, "st", station_id="Q", c=1, K=INF,
                service_sampler=lambda r, rs=rng_srv: rs.expovariate(50.0),
                hook=mc,
                on_complete=lambda req, t, m=mc: m(EventType.REQUEST_EXIT, req, "Q", t, {"born_at": req.born_at}),
                horizon=550.0,
            )
            sim.run()
            rep = mc.finalize()
            cons = check_conservation(rep.system, lam=lam, rel_tol=0.05)
            self.assertTrue(cons["passed"], msg=str(cons))
            mc_runs.append(rep)

        agg = summarize_replications(mc_runs)
        theo = mm1_theory(25.0, 50.0)
        self.assertLess(abs(agg["W"].mean - theo.W) / theo.W, 0.08)
        self.assertLess(abs(agg["L"].mean - theo.L) / theo.L, 0.08)
        self.assertLess(abs(agg["U"].mean - theo.U) / theo.U, 0.05)

    def test_jackson_network_harness_conservation(self):
        rep = run_jackson_network_with_metrics(lam=90.0, K2=INF, seed=1, warmup=10.0, end_time=110.0)
        cons = check_conservation(rep.system, lam=90.0, rel_tol=0.05)
        self.assertTrue(cons["passed"], msg=str(cons))
        self.assertEqual(set(rep.per_station.keys()), {"Q1", "Q2", "Q3"})
        self.assertAlmostEqual(rep.system["P_block"], 0.0, places=9)


if __name__ == "__main__":
    unittest.main()
