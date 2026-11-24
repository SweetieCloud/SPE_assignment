import random
from typing import Dict, List, Optional, Tuple
import simpy

from websim.request import Request
from websim.workloads import WorkloadGenerator


class WebServerSim:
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
        cv_s: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> None:
        
        if mode not in ("non-blocking", "blocking"):
            raise ValueError("mode phải là 'non-blocking' hoặc 'blocking'")

        self.env = env
        self.mode = mode
        self.rng = random.Random(seed)

        # Quy đổi tốc độ sang đơn vị milliseconds (ms)
        self.lam_per_sec = lam_per_sec
        self.mu_per_sec = mu_per_sec
        self.lam_per_ms = lam_per_sec / 1000.0
        self.mean_service_ms = tuple(1000.0 / mu for mu in mu_per_sec)  # (2.0, 20.0, 50.0) ms
        self.k2_max = k2_max
        self.p_db = p_db

        # Khởi tạo 3 cụm server theo c = (1, 4, 8)
        c1, c2, c3 = capacities
        self.q1_receiver = simpy.Resource(env, capacity=c1)
        self.q2_workers = simpy.Resource(env, capacity=c2)
        self.q3_db = simpy.Resource(env, capacity=c3)

        # D2.3: Số slot đang chiếm giữ trong vùng Q2 <-> Q3 (không bao giờ vượt quá K=50)
        self.q2_occupancy = 0

        # Danh sách theo dõi phục vụ kiểm toán D2.6
        self.total_generated = 0
        self.active_requests: Dict[int, Request] = {}
        self.completed_requests: List[Request] = []
        
        self.wg = workload_generator
        self.cv_a = cv_a
        
        # Convert rates to per-ms for the generator API
        self.lam_per_ms = self.lam_per_sec / 1000.0
        self.mu_per_ms = tuple(mu / 1000.0 for mu in mu_per_sec)
        self.mean_service_ms = tuple(1000.0 / mu for mu in mu_per_sec)

    def _exp_time(self, mean_ms: float) -> float:
        return self.rng.expovariate(1.0 / mean_ms)

    def arrival_process(self):
        """Tiến trình sinh request từ Client theo phân phối Poisson (lambda = 90/s)."""
        while True:
            inter_arrival = self.wg.arrival_stream.sample_interarrival_time(self.lam_per_ms, cv_a=self.cv_a) if self.wg else self._exp_time(1.0 / self.lam_per_ms)
            yield self.env.timeout(inter_arrival)

            self.total_generated += 1
            req = Request(request_id=self.total_generated, born_at=self.env.now)
            self.active_requests[req.request_id] = req
            self.env.process(self.process_request(req))

    def process_request(self, req: Request):
        # --- TRẠM 1: Q1 Receiver M/M/1 ---
        rec1 = req.record_arrival("Q1", self.env.now)
        with self.q1_receiver.request() as token1:
            yield token1
            rec1.start_svc = self.env.now
            yield self.env.timeout(self._exp_time(self.mean_service_ms[0]))
            rec1.finish_svc = self.env.now

        # --- CỬA KIỂM SOÁT Q2 (D2.3: Policy 503 chỉ áp dụng cho New Admission) ---
        if self.q2_occupancy >= self.k2_max:
            req.current_station = "EXIT_503"
            req.outcome = "REJECTED"
            req.finished_at = self.env.now
            self._finish_request(req)
            return

        # Cấp 1 thẻ giữ chỗ (reservation) trong K=50 cho đến khi request rời Q2 -> HTTP 200
        self.q2_occupancy += 1
        try:
            if self.mode == "non-blocking":
                yield from self._handle_non_blocking(req)
            else:
                yield from self._handle_blocking(req)
        finally:
            self.q2_occupancy -= 1

    def _handle_non_blocking(self, req: Request):
        """D2.4 Non-blocking: Nhả worker Q2 ngay khi chuyển sang Q3 DB."""
        while True:
            rec2 = req.record_arrival("Q2", self.env.now)
            with self.q2_workers.request() as worker_token:
                yield worker_token
                rec2.start_svc = self.env.now
                yield self.env.timeout(self._exp_time(self.mean_service_ms[1]))
                rec2.finish_svc = self.env.now
            # Worker được nhả ra tại đây!

            if self.rng.random() < self.p_db:
                # Nhánh p: xuống Q3 DB lấy dữ liệu
                rec3 = req.record_arrival("Q3", self.env.now)
                with self.q3_db.request() as db_token:
                    yield db_token
                    rec3.start_svc = self.env.now
                    yield self.env.timeout(self._exp_time(self.mean_service_ms[2]))
                    rec3.finish_svc = self.env.now
                # Quay lại vòng lặp -> vào lại Q2 (resume) mà không bị check 503
            else:
                # Nhánh (1 - p): hoàn tất trả HTTP 200
                req.current_station = "EXIT_200"
                req.outcome = "COMPLETED"
                req.finished_at = self.env.now
                self._finish_request(req)
                return

    def _handle_blocking(self, req: Request):
        """D2.4 Blocking: Giữ chặt worker Q2 trong suốt thời gian chờ/truy vấn Q3 DB."""
        with self.q2_workers.request() as worker_token:
            rec2 = req.record_arrival("Q2", self.env.now)
            yield worker_token
            rec2.start_svc = self.env.now
            yield self.env.timeout(self._exp_time(self.mean_service_ms[1]))
            rec2.finish_svc = self.env.now

            while self.rng.random() < self.p_db:
                # Vẫn giữ worker_token trong lúc sang Q3 DB
                rec3 = req.record_arrival("Q3", self.env.now)
                with self.q3_db.request() as db_token:
                    yield db_token
                    rec3.start_svc = self.env.now
                    yield self.env.timeout(self._exp_time(self.mean_service_ms[2]))
                    rec3.finish_svc = self.env.now

                # Quay lại xử lý nốt trên Q2 bằng chính worker đang giữ (không cần xếp hàng)
                rec2_resume = req.record_arrival("Q2", self.env.now)
                rec2_resume.start_svc = self.env.now
                yield self.env.timeout(self._exp_time(self.mean_service_ms[1]))
                rec2_resume.finish_svc = self.env.now

            req.current_station = "EXIT_200"
            req.outcome = "COMPLETED"
            req.finished_at = self.env.now
            self._finish_request(req)

    def _finish_request(self, req: Request):
        del self.active_requests[req.request_id]
        self.completed_requests.append(req)
