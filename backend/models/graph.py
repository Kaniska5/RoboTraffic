"""
models/graph.py
Warehouse graph: 20 nodes on a 5×4 grid, connected by directed lanes.

Grid layout (row × col):
  Row 0:  0  1  2  3  4
  Row 1:  5  6  7  8  9
  Row 2: 10 11 12 13 14
  Row 3: 15 16 17 18 19

Node pixel positions: x = col*150+75, y = row*150+75
(Used by the A* heuristic and the frontend Canvas renderer.)

Lane types assigned to create traffic variety:
  - Several "intersection" lanes at grid crossings (capacity 1)
  - A few "narrow" and "human_zone" lanes to stress-test routing
  - 5+ unidirectional ("uni") lanes to demonstrate one-way constraints
"""

import math
from typing import Dict, List, Optional, Tuple
from models.lane import Lane


# ── Node positions ─────────────────────────────────────────────────────────────
def _node_pos(node_id: int) -> Tuple[float, float]:
    """Return (x, y) canvas coordinates for a node on the 5×4 grid."""
    row, col = divmod(node_id, 5)
    return col * 150 + 75, row * 150 + 75


NODES: Dict[int, Tuple[float, float]] = {i: _node_pos(i) for i in range(20)}


def _euclidean(a: int, b: int) -> float:
    """Euclidean distance between two nodes — used as lane.length and A* heuristic."""
    ax, ay = NODES[a]
    bx, by = NODES[b]
    return math.sqrt((bx - ax) ** 2 + (by - ay) ** 2)


# ── Blocked nodes (temporarily set by fault simulation) ───────────────────────
# Maps node_id → remaining blocked ticks
BLOCKED_NODES: Dict[int, int] = {}

# ── Closed lanes (Feature 2: dynamic lane closures) ───────────────────────────
# Maps lane_id → remaining closed ticks
CLOSED_LANES: Dict[int, int] = {}

# ── Lane definitions ──────────────────────────────────────────────────────────
# Each tuple:
#   (from, to, direction, lane_type, speed_limit)
# Direction "bi" means we also create the reverse lane automatically.
# Direction "uni" means only the stated direction exists.
#
# One-way lanes are placed intentionally to force interesting routing choices:
#   1.  6→1   (upward column 1, no return — forces robots to go around)
#   2.  3→8   (downward col 3, one-way)
#   3. 10→11  (row 2 left→right entry only)
#   4. 14→9   (upward right-side, return blocked to create loop)
#   5. 18→13  (upward interior, one-way)
#   6. 12→17  (downward centre, one-way)

_LANE_SPECS = [
    # ── Row 0  (0-1-2-3-4) ─────────────────────────────────────────────────
    (0, 1,  "bi",  "normal",       1.0),
    (1, 2,  "bi",  "normal",       1.0),
    (2, 3,  "bi",  "normal",       1.0),
    (3, 4,  "bi",  "narrow",       0.7),   # narrow exit corridor

    # ── Row 1  (5-6-7-8-9) ─────────────────────────────────────────────────
    (5, 6,  "bi",  "normal",       1.0),
    (6, 7,  "bi",  "intersection", 0.8),   # mid-grid crossroads
    (7, 8,  "bi",  "intersection", 0.8),
    (8, 9,  "bi",  "normal",       1.0),

    # ── Row 2  (10-11-12-13-14) ─────────────────────────────────────────────
    (10, 11, "uni", "normal",      1.0),   # ★ one-way: only →
    (11, 12, "bi",  "normal",      1.0),
    (12, 13, "bi",  "human_zone",  0.5),   # slow human crossing
    (13, 14, "bi",  "normal",      1.0),

    # ── Row 3  (15-16-17-18-19) ─────────────────────────────────────────────
    (15, 16, "bi",  "normal",      1.0),
    (16, 17, "bi",  "normal",      1.0),
    (17, 18, "bi",  "narrow",      0.7),
    (18, 19, "bi",  "normal",      1.0),

    # ── Col 0  (0-5-10-15) ──────────────────────────────────────────────────
    (0,  5,  "bi",  "normal",      1.0),
    (5,  10, "bi",  "normal",      1.0),
    (10, 15, "bi",  "normal",      1.0),

    # ── Col 1  (1-6-11-16) ──────────────────────────────────────────────────
    (1,  6,  "bi",  "normal",      1.0),
    (6,  11, "bi",  "intersection", 0.8),
    (11, 16, "bi",  "normal",      1.0),

    # ── Col 2  (2-7-12-17) ──────────────────────────────────────────────────
    (2,  7,  "bi",  "normal",      1.0),
    (7,  12, "bi",  "intersection", 0.8),
    (12, 17, "uni", "normal",      1.0),   # ★ one-way downward
    (17, 12, "uni", "normal",      1.0),   # ★ one-way upward (forced loop)

    # ── Col 3  (3-8-13-18) ──────────────────────────────────────────────────
    (3,  8,  "uni", "normal",      1.0),   # ★ one-way downward
    (8,  3,  "uni", "normal",      1.0),   # ★ one-way upward (paired loop)
    (8,  13, "bi",  "intersection", 0.8),
    (13, 18, "bi",  "normal",      1.0),
    (18, 13, "uni", "normal",      1.0),   # ★ one-way upward

    # ── Col 4  (4-9-14-19) ──────────────────────────────────────────────────
    (4,  9,  "bi",  "normal",      1.0),
    (9,  14, "bi",  "normal",      1.0),
    (14, 9,  "uni", "normal",      1.0),   # ★ one-way upward loop
    (14, 19, "bi",  "normal",      1.0),
]


def _build_lanes() -> List[Lane]:
    """
    Expand _LANE_SPECS into Lane objects.
    Deduplicate by (from_node, to_node) pair — explicit uni specs override
    the auto-reverse of a bi lane if they appear later.
    """
    seen: Dict[Tuple[int, int], Lane] = {}
    lane_id = 0

    for (src, dst, direction, ltype, speed) in _LANE_SPECS:
        length = _euclidean(src, dst)
        # Intersection lanes get capacity 1 to enforce single-occupancy
        cap = 1 if ltype == "intersection" else 2

        # Forward lane
        key_fwd = (src, dst)
        if key_fwd not in seen:
            seen[key_fwd] = Lane(
                id=lane_id,
                from_node=src,
                to_node=dst,
                length=length,
                speed_limit=speed,
                capacity=cap,
                direction=direction,
                type=ltype,
            )
            lane_id += 1

        # Reverse lane for bidirectional edges
        if direction == "bi":
            key_rev = (dst, src)
            if key_rev not in seen:
                seen[key_rev] = Lane(
                    id=lane_id,
                    from_node=dst,
                    to_node=src,
                    length=length,
                    speed_limit=speed,
                    capacity=cap,
                    direction="bi",
                    type=ltype,
                )
                lane_id += 1

    return list(seen.values())


# Build once at import time; the SimulationEngine holds a reference.
LANES: List[Lane] = _build_lanes()

# ── Adjacency index ───────────────────────────────────────────────────────────
# Maps (from_node, to_node) → Lane object — O(1) lookup during A* and reservations
LANE_INDEX: Dict[Tuple[int, int], Lane] = {
    (l.from_node, l.to_node): l for l in LANES
}

# Maps node_id → list of outgoing Lane objects — used by A* neighbour expansion
ADJACENCY: Dict[int, List[Lane]] = {i: [] for i in range(20)}
for _lane in LANES:
    ADJACENCY[_lane.from_node].append(_lane)


def get_lane(from_node: int, to_node: int) -> Optional[Lane]:
    """Return the Lane between two nodes, or None if no direct edge exists."""
    return LANE_INDEX.get((from_node, to_node))


def reset_graph() -> None:
    """
    Reset all lane dynamic state back to initial conditions.
    Called by POST /api/reset.
    """
    for lane in LANES:
        lane.current_occupancy = 0
        lane.usage_count = 0
        lane.congestion_score = 0.0
        lane.state = "free"
        lane.reserved_by = None
        lane.consecutive_high_ticks = 0
        lane.is_bottleneck = False
        lane.bottleneck_penalty = 0.0
        lane.waiting_queue.clear()

    BLOCKED_NODES.clear()
    CLOSED_LANES.clear()
