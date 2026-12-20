"""Energy model and the reserve rule at every reachable point (plan v2, Eq. 10 and Proposition 2).

Before a segment starts, the harness checks that at every point x along it the energy left will cover the rest of the
segment, a bounded wait and a contingency from x (return to launch, scaled by RESERVE_FACTOR). Checking only at the start
is not enough: a leg that leaves 40 units at its end can pass a start check of 100 >= 60 + 20 and still strand the drone
if the return from its end needs 50.
"""
from __future__ import annotations

import math
from typing import Callable, Tuple

import config


def flight_energy(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    horiz = math.hypot(b[0] - a[0], b[1] - a[1])
    climb = max(0.0, b[2] - a[2])
    return config.ENERGY_PER_M * horiz + config.ENERGY_PER_M_CLIMB * climb


def return_energy(x: Tuple[float, float, float], launch: Tuple[float, float]) -> float:
    up = (x[0], x[1], max(x[2], config.SAFE_TRANSIT_ALT_M + 5.0))
    return flight_energy(x, up) + flight_energy(up, (launch[0], launch[1], up[2]))


def contingency_energy(x: Tuple[float, float, float], launch: Tuple[float, float]) -> float:
    return config.RESERVE_FACTOR * return_energy(x, launch)


def reserve_ok_along(energy_left_at_start: float, segment_cost_to: Callable[[float], float],
                     segment_total: float, contingency_at: Callable[[float], float],
                     wait_energy: float = config.WAIT_MAX_S * config.ENERGY_PER_S_HOVER, n_points: int = 21) -> bool:
    """segment_cost_to(u) is the energy used from the start to fraction u of the segment (u in [0, 1]);
    contingency_at(u) is the contingency energy from that point. Checks every sampled point including both ends."""
    for i in range(n_points):
        u = i / (n_points - 1)
        left = energy_left_at_start - segment_cost_to(u)
        need = (segment_total - segment_cost_to(u)) + wait_energy + contingency_at(u)
        if left < need - 1e-9:
            return False
    return True


def reserve_ok_at_start_only(energy_left_at_start: float, segment_total: float, contingency_at_start: float) -> bool:
    """The v1 rule, kept only to show in the tests why it is not enough."""
    return energy_left_at_start >= segment_total + contingency_at_start
