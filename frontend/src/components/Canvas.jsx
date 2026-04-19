/**
 * components/Canvas.jsx
 * HTML5 Canvas renderer for the warehouse simulation.
 *
 * Renders each frame when simState changes (driven by WebSocket updates).
 * Uses requestAnimationFrame for smooth redraws.
 *
 * Drawing order (back-to-front):
 *   1. Grid background dots
 *   2. Lane lines (colored by congestion, width by capacity)
 *   3. Directional arrows on unidirectional lanes
 *   4. Nodes (circles, red if blocked)
 *   5. Selected robot's planned path (dashed line)
 *   6. Robot circles (interpolated position, colored by priority/state)
 *   7. Robot ID labels
 */

import { useEffect, useRef, useCallback } from 'react'
import { interpolateRobotPosition } from '../utils/interpolate.js'

// Canvas dimensions — must match the backend grid (5×4, spacing 150px, offset 75px)
const CANVAS_W = 5 * 150      // 750
const CANVAS_H = 4 * 150      // 600
const SCALE    = 1            // set to 1.5 for HiDPI screens if needed
const API      = 'http://localhost:8000'   // Feature 2: for lane close POST

// Congestion → colour mapping
function laneColor(score) {
  if (score < 0.3)  return '#22c55e'   // green
  if (score < 0.7)  return '#eab308'   // yellow
  return '#ef4444'                      // red
}

// Robot colour by state/priority
function robotColor(robot) {
  if (robot.state === 'failed')  return '#374151'
  if (robot.priority === 'high') return '#f97316'
  return '#3b82f6'
}

// Draw a small triangle arrow at the midpoint of a lane (for uni-directional)
function drawArrow(ctx, x1, y1, x2, y2, color) {
  const mx = (x1 + x2) / 2
  const my = (y1 + y2) / 2
  const angle = Math.atan2(y2 - y1, x2 - x1)
  const size = 7
  ctx.save()
  ctx.translate(mx, my)
  ctx.rotate(angle)
  ctx.fillStyle = color
  ctx.beginPath()
  ctx.moveTo(size, 0)
  ctx.lineTo(-size * 0.6, -size * 0.5)
  ctx.lineTo(-size * 0.6,  size * 0.5)
  ctx.closePath()
  ctx.fill()
  ctx.restore()
}

export default function Canvas({ simState, selectedRobotId, onRobotClick }) {
  const canvasRef = useRef(null)
  const rafRef    = useRef(null)

  const draw = useCallback(() => {
    const canvas = canvasRef.current
    if (!canvas || !simState) return
    const ctx = canvas.getContext('2d')
    ctx.clearRect(0, 0, CANVAS_W, CANVAS_H)

    const { nodes, lanes, robots } = simState

    // Build fast lookup maps
    const nodeMap  = {}
    nodes.forEach(n => { nodeMap[n.id] = n })
    const laneMap  = {}
    lanes.forEach(l => { laneMap[l.id] = l })

    // ── 1. Subtle grid dots ───────────────────────────────────────────────────
    ctx.fillStyle = 'rgba(99,157,255,0.05)'
    for (let r = 0; r < 4; r++) {
      for (let c = 0; c < 5; c++) {
        ctx.beginPath()
        ctx.arc(c * 150 + 75, r * 150 + 75, 2, 0, Math.PI * 2)
        ctx.fill()
      }
    }

    // ── 2. Lane lines ──────────────────────────────────────────────────────────
    lanes.forEach(lane => {
      const from = nodeMap[lane.from_node]
      const to   = nodeMap[lane.to_node]
      if (!from || !to) return

      // Feature 2: closed lanes rendered in dark gray
      const isClosed = lane.closed === true
      const color = isClosed ? '#374151' : laneColor(lane.congestion_score)
      const width = lane.capacity === 1 ? 2 : 4

      // Offset bi-directional lanes slightly to separate the two directions
      // (detect if there's a reverse lane by checking direction field)
      let dx = 0, dy = 0
      if (lane.direction === 'bi') {
        const perpLen = Math.sqrt((to.x - from.x) ** 2 + (to.y - from.y) ** 2)
        if (perpLen > 0) {
          dx = -(to.y - from.y) / perpLen * 3
          dy =  (to.x - from.x) / perpLen * 3
        }
      }

      ctx.save()
      ctx.strokeStyle = color
      ctx.lineWidth   = width
      ctx.globalAlpha = isClosed ? 0.5 : (lane.is_bottleneck ? 1.0 : 0.75)
      ctx.shadowColor = color
      ctx.shadowBlur  = lane.is_bottleneck ? 8 : 2
      ctx.lineCap = 'round'

      if (isClosed) {
        ctx.setLineDash([4, 4])
      }

      ctx.beginPath()
      ctx.moveTo(from.x + dx, from.y + dy)
      ctx.lineTo(to.x + dx, to.y + dy)
      ctx.stroke()
      ctx.restore()

      // Feature 2: Draw X marker on closed lanes
      if (isClosed) {
        const mx = (from.x + dx + to.x + dx) / 2
        const my = (from.y + dy + to.y + dy) / 2
        ctx.save()
        ctx.strokeStyle = '#ef4444'
        ctx.lineWidth = 2
        ctx.globalAlpha = 0.9
        ctx.beginPath()
        ctx.moveTo(mx - 5, my - 5)
        ctx.lineTo(mx + 5, my + 5)
        ctx.moveTo(mx + 5, my - 5)
        ctx.lineTo(mx - 5, my + 5)
        ctx.stroke()
        ctx.restore()
      }

      // ── 3. Directional arrows for uni lanes ─────────────────────────────────
      if (lane.direction === 'uni') {
        drawArrow(ctx, from.x + dx, from.y + dy, to.x + dx, to.y + dy, color)
      }
    })

    // ── 4. Nodes ───────────────────────────────────────────────────────────────
    nodes.forEach(node => {
      ctx.save()
      const isBlocked = node.blocked
      const baseColor = isBlocked ? '#ef4444' : '#1e3a5f'
      const ringColor = isBlocked ? '#ef4444' : 'rgba(59,130,246,0.5)'

      // Glow ring
      ctx.beginPath()
      ctx.arc(node.x, node.y, 16, 0, Math.PI * 2)
      ctx.fillStyle = ringColor
      ctx.globalAlpha = 0.25
      ctx.fill()

      // Main circle
      ctx.globalAlpha = 1
      ctx.beginPath()
      ctx.arc(node.x, node.y, 12, 0, Math.PI * 2)
      ctx.fillStyle = baseColor
      ctx.strokeStyle = isBlocked ? '#ef4444' : 'rgba(59,130,246,0.8)'
      ctx.lineWidth = 1.5
      ctx.fill()
      ctx.stroke()

      // Node label
      ctx.fillStyle = isBlocked ? '#fff' : 'rgba(148,186,255,0.9)'
      ctx.font = 'bold 10px JetBrains Mono, monospace'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText(String(node.id), node.x, node.y)
      ctx.restore()
    })

    // ── 5. Selected robot path (dashed line) ───────────────────────────────────
    if (selectedRobotId) {
      const sel = robots.find(r => r.id === selectedRobotId)
      if (sel && sel.path && sel.path.length > 0) {
        const pathNodes = [sel.current_node, ...sel.path]
        ctx.save()
        ctx.strokeStyle = 'rgba(168, 85, 247, 0.9)'
        ctx.lineWidth   = 2
        ctx.setLineDash([6, 4])
        ctx.shadowColor = '#a855f7'
        ctx.shadowBlur  = 6
        ctx.beginPath()
        pathNodes.forEach((nid, i) => {
          const n = nodeMap[nid]
          if (!n) return
          if (i === 0) ctx.moveTo(n.x, n.y)
          else         ctx.lineTo(n.x, n.y)
        })
        ctx.stroke()
        ctx.restore()
      }
    }

    // ── 6. Robot circles ───────────────────────────────────────────────────────
    robots.forEach(robot => {
      const pos = interpolateRobotPosition(robot, nodeMap)
      const color = robotColor(robot)
      const isSelected = robot.id === selectedRobotId

      ctx.save()

      // Selection ring
      if (isSelected) {
        ctx.beginPath()
        ctx.arc(pos.x, pos.y, 14, 0, Math.PI * 2)
        ctx.strokeStyle = '#a855f7'
        ctx.lineWidth = 2
        ctx.globalAlpha = 0.6
        ctx.stroke()
        ctx.globalAlpha = 1
      }

      // Glow
      ctx.beginPath()
      ctx.arc(pos.x, pos.y, 8, 0, Math.PI * 2)
      ctx.shadowColor = color
      ctx.shadowBlur  = robot.state === 'failed' ? 0 : 10
      ctx.fillStyle   = color
      ctx.fill()

      // Inner highlight
      ctx.globalAlpha = 0.4
      ctx.beginPath()
      ctx.arc(pos.x - 2, pos.y - 2, 3, 0, Math.PI * 2)
      ctx.fillStyle = '#fff'
      ctx.fill()

      ctx.restore()

      // ── 7. Robot ID label ────────────────────────────────────────────────────
      ctx.save()
      ctx.font = 'bold 9px JetBrains Mono, monospace'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'top'
      ctx.fillStyle = 'rgba(232,240,254,0.85)'
      ctx.fillText(robot.id, pos.x, pos.y + 10)
      ctx.restore()
    })
  }, [simState, selectedRobotId])

  // Redraw whenever state changes
  useEffect(() => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current)
    rafRef.current = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(rafRef.current)
  }, [draw])

  // Hit-test: which robot was clicked?
  const handleClick = useCallback((e) => {
    if (!simState) return
    const canvas = canvasRef.current
    const rect   = canvas.getBoundingClientRect()
    const mx     = (e.clientX - rect.left) * (CANVAS_W / rect.width)
    const my     = (e.clientY - rect.top)  * (CANVAS_H / rect.height)

    const nodeMap = {}
    simState.nodes.forEach(n => { nodeMap[n.id] = n })

    let hit = null
    for (const robot of simState.robots) {
      const pos = interpolateRobotPosition(robot, nodeMap)
      const dx  = mx - pos.x
      const dy  = my - pos.y
      if (Math.sqrt(dx * dx + dy * dy) <= 12) {
        hit = robot.id
        break
      }
    }

    if (hit) {
      onRobotClick(hit)
      return
    }

    // Feature 2: If no robot was hit, check for lane click
    let hitLane = null
    for (const lane of simState.lanes) {
      const from = nodeMap[lane.from_node]
      const to   = nodeMap[lane.to_node]
      if (!from || !to) continue
      // Point-to-segment distance
      const lx = to.x - from.x
      const ly = to.y - from.y
      const len2 = lx * lx + ly * ly
      if (len2 === 0) continue
      let t = ((mx - from.x) * lx + (my - from.y) * ly) / len2
      t = Math.max(0, Math.min(1, t))
      const projX = from.x + t * lx
      const projY = from.y + t * ly
      const dist = Math.sqrt((mx - projX) ** 2 + (my - projY) ** 2)
      if (dist <= 8) {
        hitLane = lane.id
        break
      }
    }

    if (hitLane !== null) {
      fetch(`${API}/api/lane/${hitLane}/close`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ duration: 50 }),
      }).catch(() => {})
    } else {
      onRobotClick(null)   // null clears selection
    }
  }, [simState, onRobotClick])

  return (
    <div className="canvas-wrapper">
      <canvas
        ref={canvasRef}
        width={CANVAS_W}
        height={CANVAS_H}
        style={{ width: CANVAS_W, height: CANVAS_H, cursor: 'crosshair' }}
        onClick={handleClick}
      />
      {/* Feature 2: Lane click tooltip */}
      <div style={{
        position: 'absolute', bottom: 6, right: 10,
        fontSize: 10, color: 'rgba(148,186,255,0.5)',
        fontFamily: 'var(--font-mono)', pointerEvents: 'none',
      }}>
        Click a lane to close it
      </div>
    </div>
  )
}
