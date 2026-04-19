/**
 * utils/interpolate.js
 * Linear position interpolation for robot rendering.
 *
 * A robot transitions from current_node to next_node over multiple ticks.
 * The `progress` value (0.0–1.0) from the backend tells us how far along
 * the robot is.  We linearly interpolate between the two node pixel positions
 * to place the robot circle on the canvas.
 *
 * If next_node is null (robot is at a waypoint, not traversing), we return
 * the current_node position directly.
 */

/**
 * @param {object} robot    - Robot data from backend
 * @param {object} nodeMap  - Map of node_id → {x, y}
 * @returns {{ x: number, y: number }}
 */
export function interpolateRobotPosition(robot, nodeMap) {
  const cur = nodeMap[robot.current_node]
  if (!cur) return { x: 0, y: 0 }

  if (robot.next_node == null || robot.progress == null) {
    return { x: cur.x, y: cur.y }
  }

  const nxt = nodeMap[robot.next_node]
  if (!nxt) return { x: cur.x, y: cur.y }

  const t = Math.max(0, Math.min(1, robot.progress))
  return {
    x: cur.x + (nxt.x - cur.x) * t,
    y: cur.y + (nxt.y - cur.y) * t,
  }
}
