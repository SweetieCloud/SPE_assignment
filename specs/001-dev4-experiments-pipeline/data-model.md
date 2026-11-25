# Data Models: Simulation Contracts and Experiment Pipeline

**Feature**: `001-dev4-experiments-pipeline`  
**Date**: 2026-11-24  
**Author**: Dev 4 (SPE-L01)

---

## 1. Core Domain Models

```python
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum

class SimulationMode(str, Enum):
    NON_BLOCKING = "non-blocking"
    BLOCKING = "blocking"

@dataclass(frozen=True)
class SimulationRates:
    lambda_rate: float            # Arrival rate (req/s), e.g. 90.0
    mu1: float                    # Front-end service rate (req/s), e.g. 500.0
    mu2: float                    # Worker service rate (req/s), e.g. 50.0
    mu3: float                    # DB service rate (req/s), e.g. 20.0

@dataclass(frozen=True)
class SimulationCapacities:
    c1: int = 1                   # Front-end servers, e.g. 1
    c2: int = 4                   # Worker pool threads/processes, e.g. 4
    c3: int = 8                   # DB connections, e.g. 8
    K: int = 50                   # Worker queue capacity, e.g. 50 (or float('inf'))

@dataclass(frozen=True)
class WorkloadVariance:
    cv_a: float = 1.0             # Inter-arrival CV (1.0 = Poisson, 2.0 = Bursty)
    cv_s: float = 1.0             # Service CV (0.0 = Const, 0.5 = Erlang-4, 1.0 = Exp, 2.0 = HyperExp)

@dataclass
class SimulationConfig:
    """Full scenario configuration contract between Dev 2 and Dev 4."""
    scenario_id: str
    rates: SimulationRates
    capacities: SimulationCapacities
    routing_p: float = 0.4        # DB query probability
    variance: WorkloadVariance = field(default_factory=WorkloadVariance)
    mode: SimulationMode = SimulationMode.NON_BLOCKING
    warmup_time: float = 100.0    # Seconds
    simulation_time: float = 1000.0 # Seconds
    seeds: List[int] = field(default_factory=lambda: [42, 101, 2024, 303, 777])
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class StationResult:
    """Per-station metrics for a single simulation run."""
    station_id: int
    station_name: str
    throughput: float             # req/s
    utilization: float            # rho
    avg_queue_length: float       # Lq
    avg_system_length: float      # L
    avg_waiting_time: float       # Wq in seconds
    avg_response_time: float      # W in seconds

@dataclass
class SimulationResult:
    """Single replication result contract produced by runner."""
    scenario_id: str
    seed: int
    mode: str
    # End-to-end performance metrics (seconds for times, req/s for rates)
    response_time_mean: float     # W (s)
    response_time_p95: float      # R95 (s)
    waiting_time_mean: float      # Wq (s)
    throughput: float             # X (req/s)
    blocking_prob: float          # P_block
    queue_length_mean: float      # L (reqs)
    waiting_queue_mean: float     # Lq (reqs)
    # Station-specific metrics
    stations: List[StationResult] = field(default_factory=list)
    # Theoretical Invariant Validation
    littles_law_error: float = 0.0 # |L - X * W| / L
    flow_balance_error: float = 0.0 # |X - lambda * (1 - P_block)| / X
    # Execution Provenance
    duration_simulated: float = 0.0
    wall_clock_time: float = 0.0
    completed_requests: int = 0
    blocked_requests: int = 0
```

---

## 2. Statistical Aggregation Models

```python
@dataclass
class MetricSummary:
    """Summary statistics for a single metric across multiple seeds."""
    mean: float
    std_dev: float
    ci95_lower: float
    ci95_upper: float
    ci95_half_width: float
    min_val: float
    max_val: float
    sample_count: int

@dataclass
class ExperimentSummary:
    """Consolidated summary for an entire experiment configuration."""
    scenario_id: str
    config: Dict[str, Any]
    seeds: List[int]
    # Millisecond converted metrics for reporting
    response_time_ms: MetricSummary
    response_time_p95_ms: MetricSummary
    waiting_time_ms: MetricSummary
    throughput_req_s: MetricSummary
    blocking_probability: MetricSummary
    queue_length: MetricSummary
    invariants_passed: bool
    raw_results_file: str
```
