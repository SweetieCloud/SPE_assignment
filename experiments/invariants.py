"""
Theoretical Invariant Validation for BkSys WebSim Experiments.

Validates Little's Law (L = X * W) and Conservation of Flow (X = lambda * (1 - P_block))
across individual simulation replication runs.
"""
from typing import Tuple
from experiments.contracts import SimulationResult


def check_littles_law(
    queue_length: float,
    throughput: float,
    time_in_system: float,
    tolerance: float = 0.05,
) -> Tuple[bool, float, str]:
    """
    Validate Little's Law: L = X * W.
    
    Args:
        queue_length: Mean count of entities in system or queue (L or Lq).
        throughput: Effective throughput rate (X).
        time_in_system: Mean time spent in system or queue (W or Wq in seconds).
        tolerance: Maximum allowable relative error (default 5%).
        
    Returns:
        Tuple of (passed: bool, relative_error: float, description: str).
    """
    expected_l = throughput * time_in_system
    denominator = max(abs(queue_length), abs(expected_l), 1e-6)
    rel_error = abs(queue_length - expected_l) / denominator
    passed = rel_error <= tolerance
    msg = f"Little's Law: observed L={queue_length:.4f}, expected X*W={expected_l:.4f}, rel_err={rel_error:.2%}"
    return passed, rel_error, msg


def check_flow_balance(
    throughput: float,
    arrival_rate: float,
    blocking_prob: float,
    tolerance: float = 0.05,
) -> Tuple[bool, float, str]:
    """
    Validate Flow Conservation: X = lambda * (1 - P_block).
    
    Args:
        throughput: Measured system throughput (X in req/s).
        arrival_rate: Nominal arrival rate (lambda in req/s).
        blocking_prob: Measured blocking probability (P_block between 0 and 1).
        tolerance: Maximum allowable relative error (default 5%).
        
    Returns:
        Tuple of (passed: bool, relative_error: float, description: str).
    """
    expected_x = arrival_rate * (1.0 - blocking_prob)
    denominator = max(abs(throughput), abs(expected_x), 1e-6)
    rel_error = abs(throughput - expected_x) / denominator
    passed = rel_error <= tolerance
    msg = f"Flow Balance: observed X={throughput:.4f}, expected lambda*(1-P_block)={expected_x:.4f}, rel_err={rel_error:.2%}"
    return passed, rel_error, msg


def validate_simulation_result(
    result: SimulationResult,
    arrival_rate: float,
    tolerance: float = 0.05,
) -> Tuple[bool, float, float]:
    """
    Validate both invariants on a SimulationResult object and populate error fields.
    
    Returns:
        Tuple of (all_passed: bool, littles_law_error: float, flow_balance_error: float).
    """
    ll_passed, ll_err, _ = check_littles_law(
        queue_length=result.queue_length_mean,
        throughput=result.throughput,
        time_in_system=result.response_time_mean,
        tolerance=tolerance,
    )
    fb_passed, fb_err, _ = check_flow_balance(
        throughput=result.throughput,
        arrival_rate=arrival_rate,
        blocking_prob=result.blocking_prob,
        tolerance=tolerance,
    )
    result.littles_law_error = ll_err
    result.flow_balance_error = fb_err
    return (ll_passed and fb_passed), ll_err, fb_err
