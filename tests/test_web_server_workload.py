import pytest
from experiments.live_runner import LiveRunner
from experiments.contracts import (
    SimulationConfig,
    SimulationCapacities,
    SimulationMode,
    SimulationRates,
    WorkloadVariance,
)

def test_workload_generator_integration():
    cfg = SimulationConfig(
        scenario_id="test_wg",
        simulation_time=5.0,
        warmup_time=0.0,
        rates=SimulationRates(lambda_rate=90.0, mu1=500.0, mu2=50.0, mu3=20.0),
        capacities=SimulationCapacities(c1=1, c2=4, c3=8, K=50),
        routing_p=0.4,
        mode=SimulationMode.NON_BLOCKING,
        variance=WorkloadVariance(cv_a=2.0, cv_s=2.0),
    )
    result = LiveRunner.run(cfg, seed=123)
    # Basic sanity checks
    assert result.throughput > 0
    assert result.response_time_mean > 0
    # Bursty arrivals (CV_a=2) ⇒ P95 ≥ mean
    assert result.response_time_p95 >= result.response_time_mean