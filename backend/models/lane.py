"""
models/lane.py
Lane dataclass representing a directed edge in the warehouse graph.

Each lane is a physical corridor a robot traverses between two waypoints.
State machine: free ↔ reserved → occupied → free
               free → closed → free  (Feature 2: dynamic lane closures)
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Lane:
    # ── identity ──────────────────────────────────────────────────────────────
    id: int
    from_node: int
    to_node: int

    # ── physical properties ──────────────────────────────────────────────────
    length: float                        # metres (Euclidean between nodes)
    speed_limit: float                   # m/tick

    # ── capacity & type ───────────────────────────────────────────────────────
    capacity: int = 2                    # max simultaneous occupants
    direction: str = "bi"               # "uni" | "bi"
    type: str = "normal"                # "normal"|"narrow"|"intersection"|"human_zone"

    # ── live state (mutated every tick) ───────────────────────────────────────
    current_occupancy: int = 0
    usage_count: int = 0
    congestion_score: float = 0.0       # 0.0 – 1.0
    state: str = "free"                 # "free" | "reserved" | "occupied"
    reserved_by: Optional[str] = None   # robot_id string or None

    # ── bottleneck tracking ──────────────────────────────────────────────────
    consecutive_high_ticks: int = 0     # ticks where score > 0.7
    is_bottleneck: bool = False          # flagged after 5 consecutive high ticks
    bottleneck_penalty: float = 0.0     # added to A* edge cost when bottlenecked

    # ── intersection queue (FIFO list of waiting robot IDs) ──────────────────
    waiting_queue: list = field(default_factory=list)

    def safety_penalty(self) -> float:
        """
        Return a static safety penalty based on lane type.
        Used by the A* cost function (γ term) to penalise risky corridors.
        """
        return {
            "normal": 0.0,
            "narrow": 1.0,
            "intersection": 2.0,
            "human_zone": 5.0,
        }.get(self.type, 0.0)

    def to_dict(self) -> dict:
        """Serialise to JSON-friendly dict for WebSocket broadcast."""
        return {
            "id": self.id,
            "from_node": self.from_node,
            "to_node": self.to_node,
            "length": self.length,
            "speed_limit": self.speed_limit,
            "capacity": self.capacity,
            "direction": self.direction,
            "type": self.type,
            "current_occupancy": self.current_occupancy,
            "usage_count": self.usage_count,
            "congestion_score": round(self.congestion_score, 4),
            "state": self.state,
            "reserved_by": self.reserved_by,
            "is_bottleneck": self.is_bottleneck,
        }
