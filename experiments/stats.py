"""
Statistical Aggregation Utilities for Simulation Experiments.

Computes sample means, standard deviations, and 95% confidence intervals using
Student's t-distribution for small sample sizes (replications N >= 2).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

# Pre-computed two-tailed Student's t critical values at alpha = 0.05 (95% CI)
# t_critical for degrees of freedom df = N - 1
_STUDENT_T_CRITICAL_95: Dict[int, float] = {
    1: 12.706,
    2: 4.303,
    3: 3.182,
    4: 2.776,
    5: 2.571,
    6: 2.447,
    7: 2.365,
    8: 2.306,
    9: 2.262,
    10: 2.228,
    15: 2.131,
    20: 2.086,
    25: 2.060,
    30: 2.042,
}


def get_t_critical(df: int) -> float:
    """Return the Student's t critical value for df = N - 1 at 95% confidence level."""
    if df <= 0:
        return 0.0
    if df in _STUDENT_T_CRITICAL_95:
        return _STUDENT_T_CRITICAL_95[df]
    if df > 30:
        return 1.960  # Standard normal approximation
    # Linear interpolation for unmapped small df
    lower_df = max(k for k in _STUDENT_T_CRITICAL_95.keys() if k < df)
    upper_df = min(k for k in _STUDENT_T_CRITICAL_95.keys() if k > df)
    weight = (df - lower_df) / (upper_df - lower_df)
    return (1.0 - weight) * _STUDENT_T_CRITICAL_95[lower_df] + weight * _STUDENT_T_CRITICAL_95[upper_df]


def aggregate_metric(values: List[float], scale: float = 1.0) -> Dict[str, float]:
    """
    Compute sample mean, standard deviation, and 95% confidence interval.
    
    Args:
        values: Sequence of numeric replication results.
        scale: Multiplier applied to values (e.g. 1000.0 to convert seconds to ms).
        
    Returns:
        Dictionary containing statistical summary keys.
    """
    if not values:
        return {
            "mean": 0.0,
            "std_dev": 0.0,
            "ci95_half_width": 0.0,
            "ci95_lower": 0.0,
            "ci95_upper": 0.0,
            "min": 0.0,
            "max": 0.0,
            "count": 0,
        }

    scaled = [v * scale for v in values]
    n = len(scaled)
    mean_val = sum(scaled) / n

    if n > 1:
        variance_val = sum((x - mean_val) ** 2 for x in scaled) / (n - 1)
        std_dev = math.sqrt(variance_val)
        t_crit = get_t_critical(n - 1)
        ci_half = t_crit * (std_dev / math.sqrt(n))
    else:
        std_dev = 0.0
        ci_half = 0.0

    return {
        "mean": mean_val,
        "std_dev": std_dev,
        "ci95_half_width": ci_half,
        "ci95_lower": mean_val - ci_half,
        "ci95_upper": mean_val + ci_half,
        "min": min(scaled),
        "max": max(scaled),
        "count": n,
    }
