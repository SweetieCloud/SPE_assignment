import pytest
from websim.network_runner import run_experiment


@pytest.mark.parametrize("mode", ["non-blocking", "blocking"])
def test_conservation_and_integrity(mode):
    sim, metrics = run_experiment(mode=mode, duration_sec=50.0, seed=123)

    # 1. Conservation check: Tổng sinh ra = Completed + Rejected + Đang chạy trong hệ thống
    assert sim.total_generated == (
        metrics.completed_200 + metrics.rejected_503 + metrics.in_flight
    )

    # 2. Không trùng lặp & mỗi request exit đúng 1 lần
    exited_ids = [r.request_id for r in sim.completed_requests]
    assert len(exited_ids) == len(set(exited_ids))
    assert set(exited_ids).isdisjoint(sim.active_requests.keys())

    # 3. Kiểm tra Occupancy không bao giờ vượt K=50 và không âm
    assert 0 <= sim.q2_occupancy <= sim.k2_max

    for req in sim.completed_requests:
        assert req.outcome in ("COMPLETED", "REJECTED")
        assert req.finished_at is not None

        # 4. Causal timestamps & Zero-transfer time giữa các trạm
        prev_time = req.born_at
        for visit in req.history:
            assert abs(visit.enter_q - prev_time) < 1e-9, "Vi phạm zero-transfer time!"
            assert visit.start_svc is not None and visit.finish_svc is not None
            assert visit.enter_q <= visit.start_svc <= visit.finish_svc, "Vi phạm causal timestamp!"
            prev_time = visit.finish_svc

        assert abs(req.finished_at - prev_time) < 1e-9

        # 5. Kiểm tra luật 503 & số lần ghé trạm
        if req.outcome == "REJECTED":
            assert req.visit_counters == {"Q1": 1, "Q2": 0, "Q3": 0}
        else:
            assert req.visit_counters["Q1"] == 1
            assert req.visit_counters["Q2"] == req.visit_counters["Q3"] + 1


def test_blocking_vs_non_blocking_behavior():
    """Chứng minh blocking giữ worker gây nghẽn, làm tỷ lệ 503 cao hơn hẳn non-blocking."""
    _, m_non_block = run_experiment(mode="non-blocking", duration_sec=100.0, seed=42)
    _, m_block = run_experiment(mode="blocking", duration_sec=100.0, seed=42)

    assert m_block.rejected_503 > m_non_block.rejected_503
    assert m_non_block.completed_200 > m_block.completed_200
