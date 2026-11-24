import random
from typing import Dict, List, Optional, Tuple, Union
import simpy

from websim.request import Request
from websim.workloads import WorkloadGenerator


class WebServerSim:
    """Discrete-event web server simulator (Q1 Receiver -> Q2 Workers <-> Q3 DB).

    When ``workload_generator`` is provided, arrival intervals, station service
    times, and DB routing decisions are drawn from three isolated random streams
    supporting arbitrary arrival/service coefficients of variation (CV_a, CV_s).
    When omitted (``None``), falls back to the legacy single-RNG exponential path.
    """

    def __init__(
        self,
        env: simpy.Environment,
        mode: str = "non-blocking",
        lam_per_sec: float = 90.0,
        mu_per_sec: tuple = (500.0, 50.0, 20.0),
        capacities: tuple = (1, 4, 8),
        k2_max: int = 50,
        p_db: float = 0.4,
        seed: int = 42,
        workload_generator: Optional[WorkloadGenerator] = None,
        cv_a: float = 1.0,
        cv_s: Union[float, Tuple[float, float, float]] = (1.0, 1.0, 1.0),
    ) -> None:
        if mode not in ("non-blocking", "blocking"):
            raise ValueError("mode must be 'non-blocking' or 'blocking'")

        self.env = env
        self.mode = mode
        self.rng = random.Random(seed)

        # Convert rates from req/s to req/ms (internal simulation clock is in ms)
        self.lam_per_sec = lam_per_sec
        self.mu_per_sec = mu_per_sec
        self.lam_per_ms = lam_per_sec / 1000.0
        self.mu_per_ms = tuple(mu / 1000.0 for mu in mu_per_sec)
        self.mean_service_ms = tuple(1000.0 / mu for mu in mu_per_sec)
        self.k2_max = k2_max
        self.p_db = p_db

        # Optional isolated-stream stochastic workload generator
        self.wg = workload_generator
        self.cv_a = float(cv_a)
        if isinstance(cv_s, (int, float)):
            self.cv_s: Tuple[float, float, float] = (float(cv_s), float(cv_s), float(cv_s))
        else:
            self.cv_s = (float(cv_s[0]), float(cv_s[1]), float(cv_s[2]))

        # Initialize 3 service stations with capacities c = (c1, c2, c3)
        c1, c2, c3 = capacities
        self.q1_receiver = simpy.Resource(env, capacity=c1)
        self.q2_workers = simpy.Resource(env, capacity=c2)
        self.q3_db = simpy.Resource(env, capacity=c3)

        # D2.3: Active reservations inside Q2 <-> Q3 zone (bounded by K)
        self.q2_occupancy = 0

        # Request audit tracking (D2.6)
        self.total_generated = 0
        self.active_requests: Dict[int, Request] = {}
        self.completed_requests: List[Request] = []

    def _exp_time(self, mean_ms: float) -> float:
        return self.rng.expovariate(1.0 / mean_ms)

    def _sample_interarrival_ms(self) -> float:
        """Sample next inter-arrival interval (ms) from isolated arrival stream."""
        if self.wg is not None:
            return self.wg.next_interarrival(self.lam_per_ms, cv_a=self.cv_a)
        return self._exp_time(1.0 / self.lam_per_ms)

    def _sample_service_ms(self, station_idx: int) -> float:
        """Sample station service duration (ms) from isolated service stream."""
        if self.wg is not None:
            return self.wg.next_service_time(
                self.mu_per_ms[station_idx], cv_s=self.cv_s[station_idx]
            )
        return self._exp_time(self.mean_service_ms[station_idx])

    def _should_query_db(self) -> bool:
        """Sample Bernoulli DB routing decision from isolated routing stream."""
        if self.wg is not None:
            return self.wg.should_query_database(self.p_db)
        return self.rng.random() < self.p_db

    def arrival_process(self):
        """Client arrival process generating incoming HTTP requests."""
        while True:
            inter_arrival = self._sample_interarrival_ms()
            yield self.env.timeout(inter_arrival)

            self.total_generated += 1
            req = Request(request_id=self.total_generated, born_at=self.env.now)
            self.active_requests[req.request_id] = req
            self.env.process(self.process_request(req))

    def process_request(self, req: Request):
        # --- Station 1: Q1 Front-end Receiver ---
        rec1 = req.record_arrival("Q1", self.env.now)
        with self.q1_receiver.request() as token1:
            yield token1
            rec1.start_svc = self.env.now
            yield self.env.timeout(self._sample_service_ms(0))
            rec1.finish_svc = self.env.now

        # --- Q2 Admission Control (D2.3: HTTP 503 applies only to new admissions) ---
        if self.q2_occupancy >= self.k2_max:
            req.current_station = "EXIT_503"
            req.outcome = "REJECTED"
            req.finished_at = self.env.now
            self._finish_request(req)
            return

        # Reserve one slot in Q2 <-> Q3 zone until request exits with HTTP 200
        self.q2_occupancy += 1
        try:
            if self.mode == "non-blocking":
                yield from self._handle_non_blocking(req)
            else:
                yield from self._handle_blocking(req)
        finally:
            self.q2_occupancy -= 1

    def _handle_non_blocking(self, req: Request):
        """D2.4 Non-blocking: release Q2 worker immediately upon yielding to Q3 DB."""
        while True:
            rec2 = req.record_arrival("Q2", self.env.now)
            with self.q2_workers.request() as worker_token:
                yield worker_token
                rec2.start_svc = self.env.now
                yield self.env.timeout(self._sample_service_ms(1))
                rec2.finish_svc = self.env.now

            if self._should_query_db():
                rec3 = req.record_arrival("Q3", self.env.now)
                with self.q3_db.request() as db_token:
                    yield db_token
                    rec3.start_svc = self.env.now
                    yield self.env.timeout(self._sample_service_ms(2))
                    rec3.finish_svc = self.env.now
            else:
                req.current_station = "EXIT_200"
                req.outcome = "COMPLETED"
                req.finished_at = self.env.now
                self._finish_request(req)
                return

    def _handle_blocking(self, req: Request):
        """D2.4 Blocking: hold Q2 worker throughout Q3 DB waiting and query."""
        with self.q2_workers.request() as worker_token:
            rec2 = req.record_arrival("Q2", self.env.now)
            yield worker_token
            rec2.start_svc = self.env.now
            yield self.env.timeout(self._sample_service_ms(1))
            rec2.finish_svc = self.env.now

            while self._should_query_db():
                rec3 = req.record_arrival("Q3", self.env.now)
                with self.q3_db.request() as db_token:
                    yield db_token
                    rec3.start_svc = self.env.now
                    yield self.env.timeout(self._sample_service_ms(2))
                    rec3.finish_svc = self.env.now

                rec2_resume = req.record_arrival("Q2", self.env.now)
                rec2_resume.start_svc = self.env.now
                yield self.env.timeout(self._sample_service_ms(1))
                rec2_resume.finish_svc = self.env.now

            req.current_station = "EXIT_200"
            req.outcome = "COMPLETED"
            req.finished_at = self.env.now
            self._finish_request(req)

    def _finish_request(self, req: Request):
        del self.active_requests[req.request_id]
        self.completed_requests.append(req)
