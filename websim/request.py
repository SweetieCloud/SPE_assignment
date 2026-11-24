from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class VisitRecord:
    """Lưu dấu vết 1 lần ghé qua một trạm (Q1, Q2 hoặc Q3)."""
    station: str
    visit_no: int
    enter_q: float                      # Thời điểm bắt đầu xếp hàng
    start_svc: Optional[float] = None   # Thời điểm được nhân viên phục vụ
    finish_svc: Optional[float] = None  # Thời điểm phục vụ xong


@dataclass
class Request:
    """Đối tượng đại diện cho 1 HTTP Request đi xuyên suốt hệ thống."""
    request_id: int
    born_at: float
    current_station: str = "Q1"
    visit_counters: Dict[str, int] = field(
        default_factory=lambda: {"Q1": 0, "Q2": 0, "Q3": 0}
    )
    history: List[VisitRecord] = field(default_factory=list)
    outcome: Optional[str] = None       # "COMPLETED" (HTTP 200) | "REJECTED" (HTTP 503)
    finished_at: Optional[float] = None

    def record_arrival(self, station: str, now: float) -> VisitRecord:
        """Ghi nhận request vừa đặt chân vào hàng đợi của một trạm."""
        self.current_station = station
        self.visit_counters[station] += 1
        rec = VisitRecord(
            station=station,
            visit_no=self.visit_counters[station],
            enter_q=now,
        )
        self.history.append(rec)
        return rec

    @property
    def total_latency_ms(self) -> Optional[float]:
        if self.finished_at is None:
            return None
        return self.finished_at - self.born_at
