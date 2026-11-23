import time
from dataclasses import dataclass
import simpy

from websim.web_server import WebServerSim


@dataclass
class SimulationMetrics:
    mode: str
    virtual_time_ms: float
    wall_time_ms: float
    total_generated: int
    completed_200: int
    rejected_503: int
    in_flight: int
    rejection_rate_pct: float
    throughput_req_per_sec: float
    mean_latency_200_ms: float


def run_experiment(
    mode: str,
    duration_sec: float = 100.0,
    lam_per_sec: float = 90.0,
    mu_per_sec: tuple = (500.0, 50.0, 20.0),
    capacities: tuple = (1, 4, 8),
    k2_max: int = 50,
    p_db: float = 0.4,
    seed: int = 42,
) -> tuple[WebServerSim, SimulationMetrics]:
    """Chạy mô phỏng 1 kịch bản và thu thập các chỉ số hiệu năng."""
    duration_ms = duration_sec * 1000.0

    wall_start = time.perf_counter()
    env = simpy.Environment()
    sim = WebServerSim(
        env=env,
        mode=mode,
        lam_per_sec=lam_per_sec,
        mu_per_sec=mu_per_sec,
        capacities=capacities,
        k2_max=k2_max,
        p_db=p_db,
        seed=seed,
    )
    env.process(sim.arrival_process())
    env.run(until=duration_ms)
    wall_time_ms = (time.perf_counter() - wall_start) * 1000.0

    completed = [r for r in sim.completed_requests if r.outcome == "COMPLETED"]
    rejected = [r for r in sim.completed_requests if r.outcome == "REJECTED"]
    total_exited = len(completed) + len(rejected)

    mean_lat = (
        sum(r.total_latency_ms for r in completed) / len(completed)
        if completed else 0.0
    )

    metrics = SimulationMetrics(
        mode=mode,
        virtual_time_ms=env.now,
        wall_time_ms=wall_time_ms,
        total_generated=sim.total_generated,
        completed_200=len(completed),
        rejected_503=len(rejected),
        in_flight=len(sim.active_requests),
        rejection_rate_pct=(len(rejected) / max(1, total_exited)) * 100.0,
        throughput_req_per_sec=len(completed) / duration_sec,
        mean_latency_200_ms=mean_lat,
    )
    return sim, metrics


def main():
    print("=== KẾT QUẢ NGHIỆM THU MÔ HÌNH Q1(M/M/1) -> Q2(M/M/4/50) <-> Q3(M/M/8) ===")
    print("Cấu hình: lambda=90/s, mu=(500, 50, 20)/s, c=(1, 4, 8), K=50, p=0.4\n")

    for mode in ("non-blocking", "blocking"):
        _, m = run_experiment(mode=mode, duration_sec=100.0, seed=42)
        print(f"[{m.mode.upper()}]")
        print(f"  - Virtual Time : {m.virtual_time_ms:,.1f} ms | Wall Time: {m.wall_time_ms:.2f} ms")
        print(f"  - Generated    : {m.total_generated} | In-flight: {m.in_flight}")
        print(f"  - Completed 200: {m.completed_200} ({m.throughput_req_per_sec:.2f} req/s)")
        print(f"  - Rejected 503 : {m.rejected_503} ({m.rejection_rate_pct:.2f}%)")
        print(f"  - Mean Latency : {m.mean_latency_200_ms:.2f} ms\n")


if __name__ == "__main__":
    main()
