"""Request entity and per-station visit history for BkSys WebSim."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class VisitRecord:
    """Trace of a single visit to one station (Q1, Q2, or Q3). Timestamps in seconds."""
    station: str
    visit_no: int
    enter_q: float                      # Queue arrival time (s)
    start_svc: Optional[float] = None   # Service start time (s)
    finish_svc: Optional[float] = None  # Service completion time (s)


@dataclass
class Request:
    """Represents one HTTP request traversing the 3-station server network."""
    request_id: int
    born_at: float                      # Arrival time at server in seconds (s)
    current_station: str = "Q1"
    visit_counters: Dict[str, int] = field(
        default_factory=lambda: {"Q1": 0, "Q2": 0, "Q3": 0}
    )
    history: List[VisitRecord] = field(default_factory=list)
    outcome: Optional[str] = None       # "COMPLETED" (HTTP 200) | "REJECTED" (HTTP 503)
    finished_at: Optional[float] = None

    def record_arrival(self, station: str, now: float) -> VisitRecord:
        """Record request entering a station at timestamp ``now`` (seconds)."""
        self.current_station = station
        self.visit_counters[station] = self.visit_counters.get(station, 0) + 1
        rec = VisitRecord(
            station=station,
            visit_no=self.visit_counters[station],
            enter_q=now,
        )
        self.history.append(rec)
        return rec

    def current_visit(self, station: Optional[str] = None) -> Optional[VisitRecord]:
        """Return the latest VisitRecord (optionally matching ``station``)."""
        if not self.history:
            return None
        if station is None:
            return self.history[-1]
        for rec in reversed(self.history):
            if rec.station == station:
                return rec
        return None

    @property
    def total_latency_s(self) -> Optional[float]:
        """End-to-end latency in seconds, or None if still in-flight."""
        if self.finished_at is None:
            return None
        return self.finished_at - self.born_at

    @property
    def total_latency_ms(self) -> Optional[float]:
        """End-to-end latency in milliseconds, or None if still in-flight."""
        if self.finished_at is None:
            return None
        return (self.finished_at - self.born_at) * 1000.0
