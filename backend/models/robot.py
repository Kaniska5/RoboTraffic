"""
models/robot.py
Robot dataclass — represents one autonomous mobile robot in the warehouse.

State machine:
  moving → waiting  (reservation fails)
  waiting → rerouting (wait_ticks > 5)
  rerouting → moving  (new path found)
  any → failed        (API command)
  failed → moving     (after 30-tick blocked node clears)
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Robot:
    # ── identity ──────────────────────────────────────────────────────────────
    id: str                             # "R0" – "R9"
    current_node: int
    destination: int

    # ── navigation ────────────────────────────────────────────────────────────
    next_node: Optional[int] = None
    path: list = field(default_factory=list)   # ordered list of node IDs remaining
    progress: float = 0.0                      # 0.0 = at current_node, 1.0 = at next_node
    current_lane_id: Optional[int] = None      # lane currently traversed

    # ── kinematics ────────────────────────────────────────────────────────────
    speed: float = 0.05                        # fraction of lane.length per tick

    # ── lifecycle state ───────────────────────────────────────────────────────
    state: str = "moving"              # "moving"|"waiting"|"stopped"|"rerouting"|"failed"
    priority: str = "normal"           # "normal" | "high"

    # ── resources ─────────────────────────────────────────────────────────────
    battery: float = 100.0             # depletes with movement
    wait_ticks: int = 0                # consecutive ticks spent waiting
    total_distance: float = 0.0        # cumulative distance travelled

    # ── efficiency tracking ───────────────────────────────────────────────────
    optimal_distance: float = 0.0      # shortest-path distance at initial planning
    efficiency: float = 1.0            # min(1.0, optimal_distance / total_distance)

    # ── failure / stop bookkeeping ────────────────────────────────────────────
    stopped_ticks: int = 0             # ticks remaining in "stopped" state
    failed_permanently: bool = False   # Bug 7: Do not auto-recover if True

    def to_dict(self) -> dict:
        """Serialise to JSON-friendly dict for WebSocket broadcast."""
        return {
            "id": self.id,
            "current_node": self.current_node,
            "next_node": self.next_node,
            "destination": self.destination,
            "path": self.path,
            "progress": round(self.progress, 4),
            "state": self.state,
            "priority": self.priority,
            "battery": round(self.battery, 2),
            "wait_ticks": self.wait_ticks,
            "total_distance": round(self.total_distance, 2),
            "current_lane_id": self.current_lane_id,
            "optimal_distance": round(self.optimal_distance, 2),
            "efficiency": round(self.efficiency, 4),
            "failed_permanently": self.failed_permanently,
        }
