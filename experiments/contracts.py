"""
Simulation Contracts and Data Schemas for BkSys WebSim (SPE-L01 Phase 2).

This module defines typed data structures governing input configurations and
output results between the simulation core (Dev 2) and the experimentation
pipeline (Dev 4).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Union


class SimulationMode(str, Enum):
    """Execution modes for worker database awaiting."""
    NON_BLOCKING = "non-blocking"
    BLOCKING = "blocking"


@dataclass(frozen=True)
class SimulationRates:
    """Service and arrival rates in requests per second (req/s)."""
    lambda_rate: float            # Arrival rate to Front-end (Station 1)
    mu1: float                    # Front-end service rate
    mu2: float                    # Worker pool service rate
    mu3: float                    # Database engine service rate


@dataclass(frozen=True)
class SimulationCapacities:
    """Server and queue capacities across network stations."""
    c1: int = 1                   # Front-end servers (M/M/1)
    c2: int = 4                   # Worker pool threads/processes (M/M/c2/K)
    c3: int = 8                   # Database connection pool (M/M/c3)
    K: Optional[int] = 50         # Worker queue limit (None or float('inf') for infinite)


@dataclass(frozen=True)
class WorkloadVariance:
    """Coefficients of variation for inter-arrival and service distributions."""
    cv_a: float = 1.0             # 1.0 = Poisson/Exponential, 2.0 = Bursty
    cv_s: float = 1.0             # 0.0 = Constant, 0.5 = Erlang-4, 1.0 = Exp, 2.0 = HyperExp


@dataclass
class SimulationConfig:
    """Full scenario configuration contract."""
    scenario_id: str
    rates: SimulationRates
    capacities: SimulationCapacities
    routing_p: float = 0.4
    variance: WorkloadVariance = field(default_factory=WorkloadVariance)
    mode: SimulationMode = SimulationMode.NON_BLOCKING
    warmup_time: float = 100.0    # Seconds
    simulation_time: float = 1000.0 # Seconds
    seeds: List[int] = field(default_factory=lambda: [42, 101, 2024, 303, 777])
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        data = asdict(self)
        data["mode"] = self.mode.value if isinstance(self.mode, SimulationMode) else str(self.mode)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SimulationConfig:
        """Construct configuration from dictionary."""
        rates_data = data["rates"]
        rates = SimulationRates(
            lambda_rate=float(rates_data["lambda_rate"]),
            mu1=float(rates_data["mu1"]),
            mu2=float(rates_data["mu2"]),
            mu3=float(rates_data["mu3"]),
        )

        cap_data = data["capacities"]
        raw_k = cap_data.get("K")
        k_val = int(raw_k) if raw_k not in (None, "inf", float("inf")) else None
        capacities = SimulationCapacities(
            c1=int(cap_data.get("c1", 1)),
            c2=int(cap_data.get("c2", 4)),
            c3=int(cap_data.get("c3", 8)),
            K=k_val,
        )

        var_data = data.get("variance", {})
        variance = WorkloadVariance(
            cv_a=float(var_data.get("cv_a", 1.0)),
            cv_s=float(var_data.get("cv_s", 1.0)),
        )

        mode_str = data.get("mode", "non-blocking")
        mode = SimulationMode(mode_str)

        return cls(
            scenario_id=str(data["scenario_id"]),
            rates=rates,
            capacities=capacities,
            routing_p=float(data.get("routing_p", 0.4)),
            variance=variance,
            mode=mode,
            warmup_time=float(data.get("warmup_time", 100.0)),
            simulation_time=float(data.get("simulation_time", 1000.0)),
            seeds=[int(s) for s in data.get("seeds", [42, 101, 2024, 303, 777])],
            metadata=dict(data.get("metadata", {})),
        )

    @classmethod
    def from_json_file(cls, file_path: Union[str, Path]) -> SimulationConfig:
        """Load configuration from a JSON file."""
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)

    def save_json(self, file_path: Union[str, Path]) -> None:
        """Save configuration to a JSON file."""
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)


@dataclass
class StationResult:
    """Individual station performance statistics."""
    station_id: int
    station_name: str
    throughput: float             # req/s
    utilization: float            # rho (0.0 to 1.0)
    avg_queue_length: float       # Lq
    avg_system_length: float      # L
    avg_waiting_time: float       # Wq in seconds
    avg_response_time: float      # W in seconds


@dataclass
class SimulationResult:
    """Single replication result contract produced by live or mock runner."""
    scenario_id: str
    seed: int
    mode: str
    response_time_mean: float     # Overall W (seconds)
    response_time_p95: float      # Overall R95 (seconds)
    waiting_time_mean: float      # Overall Wq (seconds)
    throughput: float             # Overall throughput X (req/s)
    blocking_prob: float          # P_block (0.0 to 1.0)
    queue_length_mean: float      # Overall L (requests)
    waiting_queue_mean: float     # Overall Lq (requests)
    stations: List[StationResult] = field(default_factory=list)
    littles_law_error: float = 0.0 # |L - X * W| / L
    flow_balance_error: float = 0.0 # |X - lambda * (1 - P_block)| / X
    duration_simulated: float = 0.0
    wall_clock_time: float = 0.0
    completed_requests: int = 0
    blocked_requests: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SimulationResult:
        """Construct result from dictionary."""
        stations = [
            StationResult(**st) for st in data.get("stations", [])
        ]
        res_data = dict(data)
        res_data["stations"] = stations
        return cls(**res_data)
