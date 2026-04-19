"""
engine/reservation.py
ReservationManager: lane-level mutual-exclusion with priority preemption.

DESIGN
  Each lane has a soft capacity (default 2).  A robot must "acquire" a lane
  before entering it and "release" it after exiting.  This prevents collisions
  by ensuring no lane is over-occupied.

PREEMPTION
  High-priority robots can evict a reservation held by a normal-priority robot.
  This models emergency or high-value cargo robots that must not be blocked.

INTERSECTION LANES
  Intersection lanes have capacity=1 and maintain a FIFO waiting queue.
  Only the robot at the head of the queue may acquire the lane; others wait in
  order, preventing priority inversion at busy crossroads.
"""

from typing import Dict, List, Optional
from models.lane import Lane
from models.graph import LANES


class ReservationManager:
    def __init__(self, lanes: List[Lane]):
        # Canonical lane list — same objects shared with the simulation engine
        self._lanes: Dict[int, Lane] = {l.id: l for l in lanes}

    # ──────────────────────────────────────────────────────────────────────────
    # Public interface
    # ──────────────────────────────────────────────────────────────────────────

    def acquire(self, robot_id: str, lane_id: int, priority: str) -> bool:
        """
        Attempt to reserve *lane_id* for *robot_id*.

        Returns True (reservation granted) or False (blocked).

        Decision tree:
          A) Lane is free and below capacity → grant immediately.
          B) Lane is reserved/occupied by a lower-priority robot AND requester
             is high-priority → preempt the holder, grant to requester.
          C) Lane is an intersection and the robot is not at the head of the
             FIFO queue → refuse (queue is ordered, no jumping ahead).
          D) Otherwise → refuse.
        """
        lane = self._lanes.get(lane_id)
        if lane is None:
            return False

        # ── Intersection FIFO guard ────────────────────────────────────────────
        # Enqueue robot if not already queued; only the head of the queue may proceed.
        if lane.type == "intersection":
            if robot_id not in lane.waiting_queue:
                lane.waiting_queue.append(robot_id)
            if lane.waiting_queue[0] != robot_id:
                # Not at the front of the queue yet — must wait
                return False

        # ── Case A: Lane is available ──────────────────────────────────────────
        if lane.state == "free" and lane.current_occupancy < lane.capacity:
            lane.state = "reserved"
            lane.reserved_by = robot_id
            lane.current_occupancy += 1
            return True

        # ── Case B: High-priority preemption ──────────────────────────────────
        # Preempt only if the current holder is lower priority and lane is merely
        # "reserved" (not yet physically occupied — that would cause a collision).
        if (
            priority == "high"
            and lane.state == "reserved"
            and lane.reserved_by is not None
            and lane.reserved_by != robot_id
        ):
            # Look up priority of the current holder
            # (We carry priority as a string; high > normal)
            holder_priority = self._get_robot_priority(lane.reserved_by)
            if holder_priority == "normal":
                # Preempt: evict the holder
                evicted_id = lane.reserved_by
                self._notify_preempted(evicted_id, lane)
                # Grant to new requester
                lane.reserved_by = robot_id
                # current_occupancy stays the same (still 1 reservation)
                return True

        return False

    def release(self, robot_id: str, lane_id: int) -> None:
        """
        Release a reservation held by *robot_id* on *lane_id*.
        Called when a robot abandons a reservation (waiting, rerouting, failed).
        """
        lane = self._lanes.get(lane_id)
        if lane is None:
            return
        if lane.reserved_by == robot_id:
            lane.reserved_by = None
            lane.current_occupancy = max(0, lane.current_occupancy - 1)
            if lane.current_occupancy == 0:
                lane.state = "free"
            # Remove from intersection queue if present
            if robot_id in lane.waiting_queue:
                lane.waiting_queue.remove(robot_id)

    def on_enter(self, robot_id: str, lane_id: int) -> None:
        """
        Called when a robot physically enters a lane it has reserved.
        Transitions state from "reserved" → "occupied".
        """
        lane = self._lanes.get(lane_id)
        if lane is None:
            return
        lane.state = "occupied"
        lane.usage_count += 1
        # Remove from intersection queue now that the robot is inside
        if robot_id in lane.waiting_queue:
            lane.waiting_queue.remove(robot_id)

    def on_exit(self, robot_id: str, lane_id: int) -> None:
        """
        Called when a robot physically exits a lane.
        Decrements occupancy; if empty → free the lane.
        """
        lane = self._lanes.get(lane_id)
        if lane is None:
            return
        if lane.reserved_by == robot_id:
            lane.reserved_by = None
        lane.current_occupancy = max(0, lane.current_occupancy - 1)
        if lane.current_occupancy == 0:
            lane.state = "free"

    def release_all(self, robot_id: str) -> None:
        """
        Release ALL reservations held by *robot_id*.
        Called on robot failure or deadlock resolution.
        """
        for lane in self._lanes.values():
            if lane.reserved_by == robot_id:
                self.release(robot_id, lane.id)
            if robot_id in lane.waiting_queue:
                lane.waiting_queue.remove(robot_id)

    # ──────────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    # Robot priority registry — populated by the SimulationEngine at init time
    _robot_priorities: Dict[str, str] = {}

    @classmethod
    def register_priorities(cls, robots) -> None:
        """Register robot priorities so the manager can evaluate preemption."""
        cls._robot_priorities = {r.id: r.priority for r in robots}

    def _get_robot_priority(self, robot_id: str) -> str:
        return self._robot_priorities.get(robot_id, "normal")

    def _notify_preempted(self, robot_id: str, lane: Lane) -> None:
        """
        Mark the evicted robot as 'waiting' so it re-attempts acquisition
        on the next tick.  We update the priority registry indirectly via
        SimulationEngine — here we only adjust the lane.
        """
        # The SimulationEngine will detect that reserved_by changed and
        # set the displaced robot back to 'waiting' on the next tick.
        pass  # SimulationEngine handles robot state; reservation is cleared above
