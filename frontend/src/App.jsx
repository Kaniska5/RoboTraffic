/**
 * App.jsx
 * Root component: wires WebSocket state to Canvas + side panels.
 * Layout: [canvas (left)] [side panel (right)]
 */

import { useState, useCallback } from 'react'
import { useWebSocket } from './hooks/useWebSocket.js'
import Canvas       from './components/Canvas.jsx'
import RobotPanel   from './components/RobotPanel.jsx'
import MetricsPanel from './components/MetricsPanel.jsx'
import Controls     from './components/Controls.jsx'

export default function App() {
  const { simState, connected } = useWebSocket()
  const [selectedRobotId, setSelectedRobotId] = useState(null)

  const handleRobotClick = useCallback((id) => {
    setSelectedRobotId(prev => prev === id ? null : id)
  }, [])

  const tick  = simState?.tick ?? 0
  const running = simState?.running ?? false

  return (
    <div className="app-root">
      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <header className="app-header">
        <div className="app-logo">
          <div className="app-logo-icon">🏭</div>
          <div>
            <h1>RoboTraffic</h1>
            <div className="subtitle">Lane-Aware Multi-Robot Traffic Control</div>
          </div>
        </div>

        <span className="header-tick">Tick #{tick.toLocaleString()}</span>

        <div className="header-status">
          <div className={`status-dot ${running ? '' : 'paused'}`} />
          {connected
            ? (running ? 'Simulation Running' : 'Paused')
            : 'Connecting…'
          }
        </div>
      </header>

      {/* ── Body ───────────────────────────────────────────────────────────── */}
      <div className="app-body">
        {/* Canvas */}
        <main className="canvas-area">
          {!connected && (
            <div className="connection-banner">⚠ Connecting to backend…</div>
          )}
          <Canvas
            simState={simState}
            selectedRobotId={selectedRobotId}
            onRobotClick={handleRobotClick}
          />
          <div className="canvas-legend">
            <div className="legend-item">
              <div className="legend-line" style={{ background: '#22c55e' }} />
              <span>Free (0–0.3)</span>
            </div>
            <div className="legend-item">
              <div className="legend-line" style={{ background: '#eab308' }} />
              <span>Moderate (0.3–0.7)</span>
            </div>
            <div className="legend-item">
              <div className="legend-line" style={{ background: '#ef4444' }} />
              <span>Congested (0.7–1.0)</span>
            </div>
            <div className="legend-item">
              <div className="legend-dot" style={{ background: '#3b82f6' }} />
              <span>Normal</span>
            </div>
            <div className="legend-item">
              <div className="legend-dot" style={{ background: '#f97316' }} />
              <span>High Priority</span>
            </div>
            <div className="legend-item">
              <div className="legend-dot" style={{ background: '#374151' }} />
              <span>Failed</span>
            </div>
          </div>
        </main>

        {/* Side panel */}
        <aside className="side-panel">
          <Controls running={running} />
          <MetricsPanel
            metrics={simState?.metrics}
            robots={simState?.robots}
          />
          <RobotPanel
            robots={simState?.robots}
            selectedRobotId={selectedRobotId}
            onRobotSelect={handleRobotClick}
          />
        </aside>
      </div>
    </div>
  )
}
