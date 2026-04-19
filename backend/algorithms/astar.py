"""
algorithms/astar.py
A* path planner for warehouse robots.

WHY A*?
  A* is complete and optimal when the heuristic is admissible (never over-estimates).
  Euclidean distance is admissible here because it lower-bounds the true path length
  on any metric graph — robots can't teleport, so actual travel is always ≥ straight-line.

COST FUNCTION
  The cost of traversing an edge is NOT just physical length.  We model congestion,
  robot urgency, and safety so that routing naturally avoids crowded/dangerous lanes.

  g(edge) = edge.length
           + α * congestion_score        (penalise busy lanes)
           + β * robot.wait_ticks        (urgent robots prefer shorter paths)
           + γ * safety_penalty(edge)    (avoid risky lane types)

  The α, β, γ parameters are tunable at runtime via POST /api/params.

ENERGY-AWARE ROUTING
  When a robot's battery drops below 20 %, its physical travel cost is multiplied by 1.5.
  This makes it prefer shorter geometric paths, conserving the remaining charge.

PREDICTIVE CONGESTION
  Before planning, we survey all other robots' next-3-step plans and add
  0.3 * predicted_count to the cost of any lane that will soon be contested.
  This reduces head-on conflicts before they require deadlock resolution.

TIE-BREAKING
  Equal f-value nodes are broken by the number of hops already taken (g_hops).
  Fewer hops = preferred, so A* returns shorter paths when costs are equal.
"""

import heapq
import math
from typing import Dict, List, Optional, Tuple

from models.graph import ADJACENCY, BLOCKED_NODES, CLOSED_LANES, NODES, get_lane
from models.lane import Lane
from models.robot import Robot


# ── Tunable parameters (modified via POST /api/params) ────────────────────────
PARAMS = {"alpha": 2.0, "beta": 0.5, "gamma": 3.0}


def heuristic(node: int, goal: int) -> float:
    """
    Euclidean distance heuristic.

    WHY EUCLIDEAN?
      It is admissible on any 2-D metric graph: the straight-line distance
      can never exceed the shortest path along edges.  This guarantees A* finds
      the optimal-cost path (given our cost function).
    """
    nx, ny = NODES[node]
    gx, gy = NODES[goal]
    return math.sqrt((gx - nx) ** 2 + (gy - ny) ** 2)


def _edge_cost(
    lane: Lane,
    robot: Robot,
    predicted_extra: float = 0.0,
) -> float:
    """
    Compute the traversal cost for a single lane.

    Parameters
    ----------
    lane          : Lane to traverse.
    robot         : The robot doing the planning (for battery & wait context).
    predicted_extra : Additional cost from predictive congestion analysis.

    Formula
    -------
    base  = lane.length  (scaled by 1.5 if battery < 20 % — energy-aware)
    cost  = base
          + α * lane.congestion_score
          + β * robot.wait_ticks
          + γ * lane.safety_penalty()
          + lane.bottleneck_penalty    (added when lane is a persistent bottleneck)
          + predicted_extra
    """
    α = PARAMS["alpha"]
    β = PARAMS["beta"]
    γ = PARAMS["gamma"]

    # Energy-aware: deplete-warning robots favour shorter physical routes
    base = lane.length * (1.5 if robot.battery < 20.0 else 1.0)

    cost = (
        base
        + α * lane.congestion_score
        + β * robot.wait_ticks
        + γ * lane.safety_penalty()
        + lane.bottleneck_penalty   # persistent bottleneck surcharge
        + predicted_extra
    )
    return cost


def _predict_lane_contention(
    lane: Lane,
    all_robots: List[Robot],
    planning_robot_id: str,
) -> float:
    """
    Predictive congestion: check how many OTHER robots plan to use *this lane*
    within their next 3 path steps.  Return 0.3 * count as extra cost.

    WHY 3 STEPS?
      A robot's immediate 3-step window is short enough to be reliable (paths
      beyond that may be replanned) but long enough to catch near-future clashes.
    """
    count = 0
    for robot in all_robots:
        if robot.id == planning_robot_id or robot.state == "failed":
            continue
        # Look at the first 3 edges in the robot's remaining path
        path_nodes = robot.path[:4]  # 4 nodes → 3 edges
        for i in range(len(path_nodes) - 1):
            candidate = get_lane(path_nodes[i], path_nodes[i + 1])
            if candidate and candidate.id == lane.id:
                count += 1
                break  # count each robot once
    return 0.3 * count


def astar(
    start: int,
    goal: int,
    robot: Robot,
    all_robots: List[Robot],
) -> Optional[List[int]]:
    """
    A* search from *start* to *goal* for the given *robot*.

    Returns an ordered list of node IDs (inclusive of start and goal),
    or None if no path exists (graph disconnected or goal blocked).

    Algorithm
    ---------
    Open set is a min-heap keyed by (f = g + h, g_hops) for tie-breaking.
    We track best-known g-cost to each node and reconstruct the path via
    parent pointers when the goal is popped.
    """
    if start == goal:
        return [start]

    # Don't plan into a permanently blocked node
    if goal in BLOCKED_NODES:
        return None

    # ── Open set: (f_cost, g_cost, g_hops, node_id) ──────────────────────────────────
    # g_hops is used as a tie-breaker: fewer hops wins when f costs are equal.
    open_heap: List[Tuple[float, float, int, int]] = []
    heapq.heappush(open_heap, (heuristic(start, goal), 0.0, 0, start))

    # Best known g-cost to reach each node
    g_cost: Dict[int, float] = {start: 0.0}
    g_hops: Dict[int, int] = {start: 0}

    # Parent pointer for path reconstruction
    came_from: Dict[int, int] = {}

    while open_heap:
        f, g_popped, hops, current = heapq.heappop(open_heap)

        # ── Goal reached — reconstruct path ───────────────────────────────────
        if current == goal:
            path = []
            node = goal
            while node in came_from:
                path.append(node)
                node = came_from[node]
            path.append(start)
            path.reverse()
            return path

        # Skip stale heap entries (a better path to `current` was already found)
        if g_popped > g_cost.get(current, math.inf):
            continue

        # ── Expand neighbours ─────────────────────────────────────────────────
        for lane in ADJACENCY.get(current, []):
            neighbour = lane.to_node

            # Skip nodes that are temporarily blocked by fault simulation
            if neighbour in BLOCKED_NODES:
                continue

            # Feature 2: Skip lanes that are temporarily closed
            if lane.id in CLOSED_LANES:
                continue

            # Pre-compute predictive congestion surcharge for this lane
            pred_extra = _predict_lane_contention(lane, all_robots, robot.id)

            # Compute true cost to reach neighbour via this lane
            new_g = g_cost[current] + _edge_cost(lane, robot, pred_extra)
            new_hops = g_hops[current] + 1

            if new_g < g_cost.get(neighbour, math.inf):
                # Better path found — update bookkeeping and push to heap
                g_cost[neighbour] = new_g
                g_hops[neighbour] = new_hops
                came_from[neighbour] = current

                f_new = new_g + heuristic(neighbour, goal)
                # TIE-BREAKING: store hops so equal-f nodes prefer fewer hops
                heapq.heappush(open_heap, (f_new, new_g, new_hops, neighbour))

    # No path found
    return None
