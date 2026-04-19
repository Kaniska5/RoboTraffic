/**
 * components/MetricsPanel.jsx
 * Displays real-time aggregated simulation metrics.
 *
 * Shows:
 *  - Deadlocks resolved (total count)
 *  - Average wait ticks across all active robots
 *  - Current bottleneck lane IDs
 *  - Active robot state distribution
 */

export default function MetricsPanel({ metrics, robots }) {
  if (!metrics) return null

  const { deadlocks_resolved, avg_wait_ticks, bottleneck_lanes } = metrics

  // Count robot states for distribution display
  const stateCounts = { moving: 0, waiting: 0, rerouting: 0, stopped: 0, failed: 0 }
  robots?.forEach(r => { stateCounts[r.state] = (stateCounts[r.state] || 0) + 1 })

  return (
    <div className="panel-section">
      <div className="panel-section-header">
        <span className="panel-section-icon">📊</span>
        Metrics
      </div>
      <div className="panel-section-body">
        <div className="metrics-grid">
          <div className="metric-card">
            <div className="metric-label">Deadlocks</div>
            <div className={`metric-value ${deadlocks_resolved > 0 ? 'accent-red' : 'accent-green'}`}>
              {deadlocks_resolved}
            </div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Avg Wait</div>
            <div className={`metric-value ${avg_wait_ticks > 3 ? 'accent-yellow' : 'accent-cyan'}`}>
              {avg_wait_ticks.toFixed(1)}
            </div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Moving</div>
            <div className="metric-value accent-green">{stateCounts.moving}</div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Waiting</div>
            <div className={`metric-value ${stateCounts.waiting > 0 ? 'accent-yellow' : ''}`}>
              {stateCounts.waiting}
            </div>
          </div>
          {/* Feature 1: System average efficiency */}
          <div className="metric-card">
            <div className="metric-label">Avg Efficiency</div>
            <div className={`metric-value ${
              (metrics.avg_efficiency ?? 1) >= 0.8 ? 'accent-green'
                : (metrics.avg_efficiency ?? 1) >= 0.6 ? 'accent-yellow'
                : 'accent-red'
            }`}>
              {((metrics.avg_efficiency ?? 1) * 100).toFixed(0)}%
            </div>
          </div>
        </div>

        {/* Bottleneck lanes */}
        <div className="bottleneck-lanes" style={{ marginTop: 10 }}>
          <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5, color: 'var(--text-muted)' }}>
            Bottleneck Lanes
          </div>
          {bottleneck_lanes?.length === 0 ? (
            <span style={{ color: 'var(--accent-green)', fontSize: 12 }}>✓ None detected</span>
          ) : (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 2 }}>
              {bottleneck_lanes?.map(id => (
                <span key={id} className="bottleneck-id">L{id}</span>
              ))}
            </div>
          )}
        </div>

        {/* Robot state distribution bar */}
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 5, color: 'var(--text-muted)' }}>
            Fleet State
          </div>
          <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
            {Object.entries(stateCounts).map(([state, count]) => count > 0 && (
              <span key={state} className={`robot-state-badge state-${state}`}>
                {count} {state}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
