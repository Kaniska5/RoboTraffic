"""
engine/simulation.py
SimulationEngine: central orchestrator of the multi-robot warehouse simulation.

TICK ORDERING (every 200 ms):
  1. Advance blocked-node timers (fault recovery).
  2. Update congestion scores for all lanes.
  3. Run deadlock detection every 10 ticks.
  4. Process each robot in priority order (high-priority first, then by ID).
     a. moving   → advance progress; on completion pick next step.
     b. waiting  → increment wait_ticks; trigger replan after 5.
     c. rerouting → run A* and assign new path; switch to moving.
     d. stopped  → count down stopped_ticks; revert to rerouting when done.
     e. failed   → skip.
  5. Check destination arrival → assign new random destination.
  6. Broadcast state via WebSocket (handled by main.py caller).
"""

import asyncio
import random
from typing import Callable, Dict, List, Optional, Set

from models.graph import (
    ADJACENCY, BLOCKED_NODES, LANES, NODES, get_lane, reset_graph
)
from models.lane import Lane
from models.robot import Robot
from algorithms.astar import astar
from algorithms.deadlock import DeadlockDetector
from engine.reservation import ReservationManager
from engine.congestion import CongestionTracker


# ── Demo scenario constants ────────────────────────────────────────────────────
INITIAL_NODES  = [0, 1, 2, 3, 4, 15, 16, 17, 18, 19]
INITIAL_DESTS  = [19, 18, 17, 16, 15, 4, 3, 2, 1, 0]
HIGH_PRIORITY  = {"R0", "R1"}
NODE_BLOCK_TICKS = 30   # ticks a node stays blocked after robot failure
STOPPED_TICKS    = 10   # ticks a robot waits in "stopped" before retrying


class SimulationEngine:
    def __init__(self):
        self.tick_count: int = 0
        self.running: bool = False

        # Core components
        self.reservation = ReservationManager(LANES)
        self.congestion   = CongestionTracker()
        self.deadlock_det = DeadlockDetector()

        # Mutable state
        self.robots: List[Robot] = []
        self.lanes:  List[Lane]  = LANES  # shared references

        # WebSocket broadcast callback — set by main.py
        self.broadcast_callback: Optional[Callable] = None

        self._initialise_robots()

    # ──────────────────────────────────────────────────────────────────────────
    # Initialisation
    # ──────────────────────────────────────────────────────────────────────────

    def _initialise_robots(self) -> None:
        """
        Create 10 robots at their demo starting nodes with opposite destinations.
        R0 and R1 are high-priority.
        """
        self.robots = []
        for i in range(10):
            rid = f"R{i}"
            robot = Robot(
                id=rid,
                current_node=INITIAL_NODES[i],
                destination=INITIAL_DESTS[i],
                priority="high" if rid in HIGH_PRIORITY else "normal",
                speed=0.12,          # fast enough to make movement visible
                battery=100.0,
            )
            # Plan initial path
            path = astar(robot.current_node, robot.destination, robot, self.robots)
            if path:
                robot.path = path[1:]  # exclude current node (already there)
                robot.state = "moving"
            else:
                robot.state = "waiting"
            self.robots.append(robot)

        ReservationManager.register_priorities(self.robots)

    # ──────────────────────────────────────────────────────────────────────────
    # Main Tick
    # ──────────────────────────────────────────────────────────────────────────

    def tick(self) -> None:
        self.tick_count += 1

        # Step 1: Decrement blocked-node timers
        self._advance_blocked_nodes()

        # Step 2: Update congestion scores
        self.congestion.update_all(self.lanes)

        # Step 3: Deadlock detection every 10 ticks
        if self.tick_count % 10 == 0:
            self.deadlock_det.update_wfg(self.robots, self.lanes)
            cycles = self.deadlock_det.detect_cycles()
            if cycles:
                self.deadlock_det.resolve(
                    cycles, self.robots, self.robots, self.reservation
                )

        # Step 4: Process robots — high priority first, then by ID number
        sorted_robots = sorted(
            self.robots,
            key=lambda r: (0 if r.priority == "high" else 1, int(r.id[1:]))
        )
        for robot in sorted_robots:
            self._process_robot(robot)

        # Step 5: Destination arrival → assign new destination
        for robot in self.robots:
            if robot.state not in ("failed",) and robot.current_node == robot.destination:
                self._assign_new_destination(robot)

    def _process_robot(self, robot: Robot) -> None:
        """FSM dispatcher for a single robot."""
        if robot.state == "failed":
            return
        elif robot.state == "moving":
            self._tick_moving(robot)
        elif robot.state == "waiting":
            self._tick_waiting(robot)
        elif robot.state == "rerouting":
            self._tick_rerouting(robot)
        elif robot.state == "stopped":
            self._tick_stopped(robot)

    # ──────────────────────────────────────────────────────────────────────────
    # Per-state handlers
    # ──────────────────────────────────────────────────────────────────────────

    def _tick_moving(self, robot: Robot) -> None:
        """
        Advance a moving robot along its current lane.
        On completion (progress ≥ 1.0): exit lane, move to next_node, pick next step.
        """
        if robot.next_node is None:
            # Robot is at a node with no next step — try to pick one
            self._try_advance(robot)
            return

        lane = get_lane(robot.current_node, robot.next_node)
        if lane is None:
            # Lane no longer exists (shouldn't happen) — replan
            robot.state = "rerouting"
            return

        # Check if a higher-priority robot has preempted our lane
        if lane.reserved_by and lane.reserved_by != robot.id:
            holder_priority = ReservationManager._robot_priorities.get(lane.reserved_by, "normal")
            if holder_priority == "high" and robot.priority == "normal":
                # We were preempted — back off
                robot.state = "waiting"
                robot.next_node = None
                robot.progress = 0.0
                return

        # Check if next_node became blocked (fault simulation)
        if robot.next_node in BLOCKED_NODES:
            robot.state = "rerouting"
            return

        # Check dynamic replanning triggers: congestion on planned path
        if self.congestion.should_replan_due_to_congestion(
            [robot.current_node] + robot.path, get_lane
        ):
            robot.state = "rerouting"
            return

        # Advance position along lane
        effective_speed = min(robot.speed, lane.speed_limit)
        advance = effective_speed / max(lane.length, 0.1)
        robot.progress = min(robot.progress + advance, 1.0)

        # Battery drain (proportional to distance covered)
        dist_covered = advance * lane.length
        robot.total_distance += dist_covered
        robot.battery = max(0.0, robot.battery - dist_covered * 0.05)

        if robot.progress >= 1.0:
            # ── Completed traversal ───────────────────────────────────────────
            self.reservation.on_exit(robot.id, lane.id)
            robot.current_node = robot.next_node
            robot.next_node = None
            robot.progress = 0.0
            robot.current_lane_id = None
            robot.wait_ticks = 0  # successful move resets wait counter

            # Pick the next step
            self._try_advance(robot)

    def _try_advance(self, robot: Robot) -> None:
        """
        Attempt to move a robot to the next node in its path.
        If reservation fails, switch to "waiting".
        If path is empty and not at destination, replan.
        """
        if not robot.path:
            if robot.current_node != robot.destination:
                robot.state = "rerouting"
            return

        # Peek at the next waypoint
        next_node = robot.path[0]

        # Ensure next node is not blocked
        if next_node in BLOCKED_NODES:
            robot.state = "rerouting"
            return

        lane = get_lane(robot.current_node, next_node)
        if lane is None:
            # No direct lane — replan
            robot.state = "rerouting"
            return

        # Attempt reservation
        acquired = self.reservation.acquire(robot.id, lane.id, robot.priority)
        if acquired:
            self.reservation.on_enter(robot.id, lane.id)
            robot.path.pop(0)
            robot.next_node = next_node
            robot.progress = 0.0
            robot.current_lane_id = lane.id
            robot.state = "moving"
            robot.wait_ticks = 0
        else:
            # Reservation failed — wait
            robot.state = "waiting"
            robot.next_node = next_node   # remember where we want to go

    def _tick_waiting(self, robot: Robot) -> None:
        """
        Count wait ticks; after 5 consecutive ticks, trigger replanning.
        Also retry reservation in case the lane freed up this tick.
        """
        robot.wait_ticks += 1

        if robot.wait_ticks > 5:
            robot.state = "rerouting"
            robot.wait_ticks = 0
            robot.next_node = None
            return

        # Retry acquisition optimistically
        if robot.next_node is not None:
            lane = get_lane(robot.current_node, robot.next_node)
            if lane:
                acquired = self.reservation.acquire(robot.id, lane.id, robot.priority)
                if acquired:
                    self.reservation.on_enter(robot.id, lane.id)
                    robot.path.pop(0) if robot.path and robot.path[0] == robot.next_node else None
                    robot.progress = 0.0
                    robot.current_lane_id = lane.id
                    robot.state = "moving"
                    robot.wait_ticks = 0

    def _tick_rerouting(self, robot: Robot) -> None:
        """
        Run A* to find a new path.  On success → moving.  On failure → stopped.
        """
        # Release any stale reservations before replanning
        self.reservation.release_all(robot.id)
        robot.next_node = None
        robot.progress = 0.0

        new_path = astar(
            robot.current_node, robot.destination, robot, self.robots
        )
        if new_path and len(new_path) > 1:
            robot.path = new_path[1:]  # skip current node
            robot.state = "moving"
            self._try_advance(robot)
        else:
            # No path available — stop and retry later
            robot.state = "stopped"
            robot.stopped_ticks = STOPPED_TICKS
            robot.path = []

    def _tick_stopped(self, robot: Robot) -> None:
        """
        Countdown stopped state; when done, try rerouting again.
        """
        robot.stopped_ticks -= 1
        if robot.stopped_ticks <= 0:
            robot.state = "rerouting"

    # ──────────────────────────────────────────────────────────────────────────
    # Fault Simulation
    # ──────────────────────────────────────────────────────────────────────────

    def fail_robot(self, robot_id: str) -> bool:
        """
        Trigger a robot failure:
          1. Release all lane reservations.
          2. Block current_node for NODE_BLOCK_TICKS ticks.
          3. Force replanning for all robots whose path includes the blocked node.
        """
        robot = self._get_robot(robot_id)
        if robot is None or robot.state == "failed":
            return False

        self.reservation.release_all(robot_id)
        robot.state = "failed"

        # Block the node the robot occupies
        blocked_node = robot.current_node
        BLOCKED_NODES[blocked_node] = NODE_BLOCK_TICKS

        # Trigger replanning for all others whose path involves blocked_node
        for other in self.robots:
            if other.id != robot_id and other.state not in ("failed",):
                if blocked_node in other.path or other.next_node == blocked_node:
                    other.state = "rerouting"

        return True

    def _advance_blocked_nodes(self) -> None:
        """Decrement blocked-node timers; remove when they reach zero."""
        to_remove = []
        for node, remaining in BLOCKED_NODES.items():
            if remaining <= 1:
                to_remove.append(node)
            else:
                BLOCKED_NODES[node] = remaining - 1

        for node in to_remove:
            del BLOCKED_NODES[node]
            # Wake up any robot that failed at this node
            for robot in self.robots:
                if robot.state == "failed" and robot.current_node == node:
                    robot.state = "rerouting"

    # ──────────────────────────────────────────────────────────────────────────
    # Destination Management
    # ──────────────────────────────────────────────────────────────────────────

    def _assign_new_destination(self, robot: Robot) -> None:
        """Assign a random new destination when a robot completes its journey."""
        reachable = [n for n in range(20) if n != robot.current_node]
        robot.destination = random.choice(reachable)
        robot.path = []
        robot.state = "rerouting"

    def set_destination(self, robot_id: str, destination: int) -> bool:
        """API: manually set a robot's destination and trigger replanning."""
        robot = self._get_robot(robot_id)
        if robot is None or robot.state == "failed":
            return False
        robot.destination = destination
        robot.state = "rerouting"
        robot.path = []
        return True

    # ──────────────────────────────────────────────────────────────────────────
    # Reset
    # ──────────────────────────────────────────────────────────────────────────

    def reset(self) -> None:
        """Full reset: clear graph state, re-initialise robots."""
        self.tick_count = 0
        self.running = False
        reset_graph()
        self.reservation = ReservationManager(LANES)
        self.congestion   = CongestionTracker()
        self.deadlock_det = DeadlockDetector()
        self._initialise_robots()

    # ──────────────────────────────────────────────────────────────────────────
    # State snapshot for API / WebSocket
    # ──────────────────────────────────────────────────────────────────────────

    def get_state(self) -> dict:
        avg_wait = (
            sum(r.wait_ticks for r in self.robots) / len(self.robots)
            if self.robots else 0.0
        )
        bottleneck_ids = [l.id for l in self.lanes if l.is_bottleneck]

        return {
            "tick": self.tick_count,
            "running": self.running,
            "robots": [r.to_dict() for r in self.robots],
            "lanes": [l.to_dict() for l in self.lanes],
            "nodes": [
                {
                    "id": nid,
                    "x": NODES[nid][0],
                    "y": NODES[nid][1],
                    "blocked": nid in BLOCKED_NODES,
                }
                for nid in range(20)
            ],
            "metrics": {
                "deadlocks_resolved": self.deadlock_det.deadlocks_resolved,
                "avg_wait_ticks": round(avg_wait, 2),
                "bottleneck_lanes": bottleneck_ids,
            },
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _get_robot(self, robot_id: str) -> Optional[Robot]:
        for r in self.robots:
            if r.id == robot_id:
                return r
        return None
