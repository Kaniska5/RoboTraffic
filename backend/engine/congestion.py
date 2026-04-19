"""
engine/congestion.py
Congestion scoring and bottleneck detection for all warehouse lanes.

SCORING FORMULA (per tick)
  congestion_score = (current_occupancy / capacity) * 0.6
                   + (usage_count / max_usage_across_all_lanes) * 0.4

  The first term captures *immediate* busyness (0.6 weight) — how full the
  lane is RIGHT NOW.  The second term captures *historical* throughput load
  (0.4 weight) — lanes that have been used many times before are likely to
  remain busy.

BOTTLENECK DETECTION
  A bottleneck is a persistent capacity constraint, not just a momentary spike.
  We therefore require 5 *consecutive* ticks above the 0.7 threshold before
  declaring a bottleneck.  This filters transient peaks due to simultaneous
  robot passages.

  Once flagged:
    - +1.5 is added to the lane's routing cost (bottleneck_penalty).
    - The penalty persists until the congestion_score drops below 0.4 for one tick.
    - This creates hysteresis: lanes can't rapidly flip in/out of bottleneck mode.
"""

from typing import List
from models.lane import Lane

BOTTLENECK_THRESHOLD = 0.7   # score above this triggers the consecutive-tick counter
BOTTLENECK_TICKS     = 5     # consecutive ticks required to declare bottleneck
CLEAR_THRESHOLD      = 0.4   # score below this clears the bottleneck flag
BOTTLENECK_PENALTY   = 1.5   # added to A* edge cost for bottleneck lanes


class CongestionTracker:
    def update_all(self, lanes: List[Lane]) -> None:
        """
        Recompute congestion_score for every lane and update the bottleneck state.

        Called once per simulation tick BEFORE robots are processed.
        """
        # Find the maximum usage_count across all lanes (for normalisation)
        max_usage = max((l.usage_count for l in lanes), default=1)
        max_usage = max(max_usage, 1)  # guard against division by zero

        for lane in lanes:
            # ── Live occupancy term (instantaneous busyness) ──────────────────
            occupancy_ratio = lane.current_occupancy / max(lane.capacity, 1)

            # ── Historical usage term (long-run load indicator) ───────────────
            usage_ratio = lane.usage_count / max_usage

            lane.congestion_score = occupancy_ratio * 0.6 + usage_ratio * 0.4

            # ── Bottleneck detection ──────────────────────────────────────────
            if lane.congestion_score > BOTTLENECK_THRESHOLD:
                lane.consecutive_high_ticks += 1
            else:
                # Score dropped — reset the consecutive counter
                lane.consecutive_high_ticks = 0

            if not lane.is_bottleneck:
                # Promote to bottleneck after sustained high congestion
                if lane.consecutive_high_ticks >= BOTTLENECK_TICKS:
                    lane.is_bottleneck = True
                    lane.bottleneck_penalty = BOTTLENECK_PENALTY
            else:
                # Bottleneck is already active — clear if score has recovered
                if lane.congestion_score < CLEAR_THRESHOLD:
                    lane.is_bottleneck = False
                    lane.bottleneck_penalty = 0.0
                    lane.consecutive_high_ticks = 0

    def should_replan_due_to_congestion(
        self,
        path: List[int],
        lanes_by_edge,
    ) -> bool:
        """
        Return True if any lane in a robot's current path has congestion > 0.8.

        *lanes_by_edge* is a callable: (from_node, to_node) → Lane | None.
        This triggers dynamic replanning (Part 3 trigger condition 1).
        """
        for i in range(len(path) - 1):
            lane = lanes_by_edge(path[i], path[i + 1])
            if lane and lane.congestion_score > 0.8:
                return True
        return False
