"""
algorithms/deadlock.py
Wait-For Graph (WFG) construction and cycle detection for deadlock resolution.

WHAT IS A DEADLOCK HERE?
  Robot A waits for a lane reserved by Robot B, which in turn waits for a lane
  reserved by Robot A (or a longer cycle A→B→C→A).  No robot can make progress.

WHY A WAIT-FOR GRAPH?
  The WFG is a directed graph where an edge A→B means "A is blocked waiting for
  a resource (lane) that B currently holds."  A cycle in the WFG is *exactly*
  the definition of deadlock.  DFS cycle detection is O(V+E), which is cheap
  for 10 robots.

RESOLUTION STRATEGY (applied in priority order):
  1. Lowest-priority robot in the cycle → force-reroute it.
  2. Tie (all same priority) → force-reroute the robot with highest wait_ticks.
  3. If reroute fails (no alternate path) → set state="stopped" for 10 ticks,
     the robot will retry automatically when it wakes up.
"""

from typing import Dict, List, Optional, Set, Tuple
from models.robot import Robot


class DeadlockDetector:
    def __init__(self):
        # WFG adjacency: robot_id → set of robot_ids it is waiting for
        self._wfg: Dict[str, Set[str]] = {}
        self.deadlocks_resolved: int = 0

    # ──────────────────────────────────────────────────────────────────────────
    # WFG Construction
    # ──────────────────────────────────────────────────────────────────────────

    def update_wfg(self, robots: List[Robot], lanes) -> None:
        """
        Rebuild the Wait-For Graph from current robot states.

        WHY REBUILD EVERY TIME?
          Reservation states change every tick; stale WFG edges would create phantom
          deadlocks.  A full rebuild is cheap for 10 robots / ~50 lanes.

        An edge A→B is added when:
          - Robot A is in state "waiting"
          - A's next_node is not None (it wants to enter a lane)
          - The lane from A.current_node → A.next_node is reserved by B
        """
        self._wfg = {r.id: set() for r in robots}

        # Build a quick lookup: lane_id → robot_id that holds the reservation
        holder: Dict[int, str] = {}
        for lane in lanes:
            if lane.reserved_by is not None:
                holder[lane.id] = lane.reserved_by

        # Import here to avoid circular import at module level
        from models.graph import get_lane

        for robot in robots:
            if robot.state != "waiting" or robot.next_node is None:
                continue
            lane = get_lane(robot.current_node, robot.next_node)
            if lane is None:
                continue
            blocking_robot = holder.get(lane.id)
            if blocking_robot and blocking_robot != robot.id:
                # Robot is waiting for a resource held by blocking_robot
                self._wfg[robot.id].add(blocking_robot)

    # ──────────────────────────────────────────────────────────────────────────
    # Cycle Detection (DFS)
    # ──────────────────────────────────────────────────────────────────────────

    def detect_cycles(self) -> List[List[str]]:
        """
        Find all simple cycles in the WFG using iterative DFS.

        WHY DFS FOR CYCLE DETECTION?
          For small graphs (≤10 nodes) DFS is optimal.  We track the current
          recursion stack; when we revisit a node already in the stack, we've
          found a cycle.  We then extract only the cycle segment (not the full
          path from the start).

        Returns a list of cycles, where each cycle is an ordered list of robot IDs.
        """
        visited: Set[str] = set()
        cycles: List[List[str]] = []

        def dfs(node: str, stack: List[str], on_stack: Set[str]) -> None:
            visited.add(node)
            on_stack.add(node)
            stack.append(node)

            for neighbour in self._wfg.get(node, set()):
                if neighbour not in visited:
                    dfs(neighbour, stack, on_stack)
                elif neighbour in on_stack:
                    # Found a back-edge → extract the cycle
                    cycle_start = stack.index(neighbour)
                    cycle = stack[cycle_start:]
                    # Avoid duplicating the same cycle found from different starts
                    canonical = tuple(sorted(cycle))
                    if canonical not in {tuple(sorted(c)) for c in cycles}:
                        cycles.append(list(cycle))

            stack.pop()
            on_stack.remove(node)

        for node in list(self._wfg.keys()):
            if node not in visited:
                dfs(node, [], set())

        return cycles

    # ──────────────────────────────────────────────────────────────────────────
    # Resolution
    # ──────────────────────────────────────────────────────────────────────────

    def resolve(
        self,
        cycles: List[List[str]],
        robots: List[Robot],
        all_robots: List[Robot],
        reservation_manager,
    ) -> List[str]:
        """
        Attempt to break each detected cycle.

        Returns the list of robot IDs that were rerouted or stopped.

        Resolution logic per cycle:
          1. Select the victim robot (lowest priority, then highest wait_ticks).
          2. Release all of the victim's current reservations.
          3. Mark victim as "rerouting" so the simulation engine replans it next tick.
          4. If reroute is impossible (handled by SimulationEngine), victim is "stopped".
        """
        robot_map = {r.id: r for r in robots}
        resolved_ids = []

        for cycle in cycles:
            if not cycle:
                continue

            # ── Step 1: Select victim ──────────────────────────────────────────
            # Priority ordering: "normal" < "high"
            # Among same-priority robots, pick the one that has waited longest.
            cycle_robots = [robot_map[rid] for rid in cycle if rid in robot_map]
            if not cycle_robots:
                continue

            # Prefer to evict normal-priority robots
            normal_robots = [r for r in cycle_robots if r.priority == "normal"]
            candidate_pool = normal_robots if normal_robots else cycle_robots

            # Among candidates, evict the one that has been waiting the longest
            # (most "stuck" robot — evicting it is least likely to re-deadlock)
            victim = max(candidate_pool, key=lambda r: r.wait_ticks)

            # ── Step 2: Release victim's reservations ──────────────────────────
            reservation_manager.release_all(victim.id)

            # ── Step 3: Mark for rerouting ─────────────────────────────────────
            victim.state = "rerouting"
            victim.wait_ticks = 0
            victim.next_node = None
            victim.progress = 0.0

            resolved_ids.append(victim.id)
            self.deadlocks_resolved += 1

        return resolved_ids

    def reset(self) -> None:
        self._wfg.clear()
        self.deadlocks_resolved = 0
