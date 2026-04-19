/**
 * components/RobotPanel.jsx
 * Scrollable list of robot cards: click to select, fail button per robot.
 */

const API = 'http://localhost:8000'

function post(path, body = {}) {
  return fetch(`${API}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

function batteryColor(pct) {
  if (pct > 60) return 'var(--accent-green)'
  if (pct > 25) return 'var(--accent-yellow)'
  return 'var(--accent-red)'
}

function RobotCard({ robot, selected, onSelect }) {
  const isFailed = robot.state === 'failed'

  return (
    <div
      id={`robot-card-${robot.id}`}
      className={`robot-card
        ${selected ? 'selected' : ''}
        ${robot.priority === 'high' ? 'high-priority' : ''}
        ${isFailed ? 'failed-card' : ''}
      `}
      onClick={() => onSelect(selected ? null : robot.id)}
    >
      <div className="robot-card-top">
        <span className="robot-id">{robot.id}</span>
        <span className={`robot-state-badge state-${robot.state}`}>{robot.state}</span>
        <span className={`priority-badge priority-${robot.priority}`}>{robot.priority}</span>
      </div>

      <div className="robot-card-route">
        <span style={{ color: 'var(--text-secondary)' }}>@{robot.current_node}</span>
        <span className="route-arrow">→</span>
        <span style={{ color: 'var(--accent-cyan)' }}>{robot.destination}</span>
        {robot.path?.length > 0 && (
          <span style={{ color: 'var(--text-muted)', marginLeft: 6 }}>
            ({robot.path.length} steps)
          </span>
        )}
      </div>

      {/* Battery bar */}
      <div className="robot-battery">
        <span style={{ fontSize: 9, color: 'var(--text-muted)' }}>⚡</span>
        <div className="battery-track">
          <div
            className="battery-fill"
            style={{
              width: `${robot.battery}%`,
              background: batteryColor(robot.battery),
            }}
          />
        </div>
        <span className="battery-text">{robot.battery.toFixed(0)}%</span>
      </div>

      {/* Feature 1: Efficiency display */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginTop: 4 }}>
        <span style={{ fontSize: 9, color: 'var(--text-muted)' }}>⚙</span>
        <span style={{
          fontSize: 11,
          fontFamily: 'var(--font-mono)',
          fontWeight: 600,
          color: (robot.efficiency ?? 1) >= 0.8
            ? 'var(--accent-green)'
            : (robot.efficiency ?? 1) >= 0.6
              ? 'var(--accent-yellow)'
              : 'var(--accent-red)',
        }}>
          {((robot.efficiency ?? 1) * 100).toFixed(0)}% eff
        </span>
      </div>

      <div className="robot-card-bottom">
        <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
          wait:{robot.wait_ticks} dist:{robot.total_distance.toFixed(0)}m
        </span>
        <button
          id={`btn-fail-${robot.id}`}
          className="btn-fail"
          disabled={isFailed}
          onClick={e => {
            e.stopPropagation()
            post(`/api/robot/${robot.id}/fail`)
          }}
        >
          ✕ Fail
        </button>
      </div>
    </div>
  )
}

export default function RobotPanel({ robots, selectedRobotId, onRobotSelect }) {
  if (!robots) return null

  // Sort: high priority first, then by ID
  const sorted = [...robots].sort((a, b) => {
    if (a.priority !== b.priority)
      return a.priority === 'high' ? -1 : 1
    return parseInt(a.id.slice(1)) - parseInt(b.id.slice(1))
  })

  return (
    <div className="panel-section robots-section" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      <div className="panel-section-header">
        <span className="panel-section-icon">🤖</span>
        Fleet ({robots.length} robots)
      </div>
      <div className="panel-section-body" style={{ overflowY: 'auto', flex: 1 }}>
        <div className="robot-list">
          {sorted.map(robot => (
            <RobotCard
              key={robot.id}
              robot={robot}
              selected={robot.id === selectedRobotId}
              onSelect={onRobotSelect}
            />
          ))}
        </div>
      </div>
    </div>
  )
}
