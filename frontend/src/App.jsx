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

const API = 'http://localhost:8000'

export default function App() {
  const { simState, connected } = useWebSocket()
  const [selectedRobotId, setSelectedRobotId] = useState(null)

  // Feature 3: Replay mode state
  const [isReplaying, setIsReplaying]     = useState(false)
  const [replayIndex, setReplayIndex]     = useState(0)
  const [replayLength, setReplayLength]   = useState(0)
  const [replayState, setReplayState]     = useState(null)

  const handleRobotClick = useCallback((id) => {
    setSelectedRobotId(prev => prev === id ? null : id)
  }, [])

  // Feature 3: Enter replay mode
  const enterReplay = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/replay/length`)
      const data = await res.json()
      if (data.length === 0) return
      setReplayLength(data.length)
      setReplayIndex(0)
      // Fetch first frame
      const frameRes = await fetch(`${API}/api/replay/frame/0`)
      const frameData = await frameRes.json()
      setReplayState(frameData)
      setIsReplaying(true)
    } catch (e) {
      console.error('Failed to enter replay mode:', e)
    }
  }, [])

  // Feature 3: Exit replay mode
  const exitReplay = useCallback(() => {
    setIsReplaying(false)
    setReplayState(null)
    setReplayIndex(0)
    setReplayLength(0)
  }, [])

  // Feature 3: Scrub replay
  const scrubReplay = useCallback(async (index) => {
    setReplayIndex(index)
    try {
      const res = await fetch(`${API}/api/replay/frame/${index}`)
      const data = await res.json()
      setReplayState(data)
    } catch (e) {
      console.error('Failed to fetch replay frame:', e)
    }
  }, [])

  // Determine which state to display
  const displayState = isReplaying ? replayState : simState
  const tick  = displayState?.tick ?? 0
  const running = displayState?.running ?? false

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

        <span className="header-tick">
          {isReplaying ? `REPLAY — Tick #${tick.toLocaleString()}` : `Tick #${tick.toLocaleString()}`}
        </span>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {!isReplaying ? (
            <button
              className="btn btn-replay"
              onClick={enterReplay}
              style={{
                padding: '5px 14px', fontSize: 12, fontWeight: 600,
                background: 'linear-gradient(135deg, #4c1d95, #a855f7)',
                color: 'white', border: 'none', borderRadius: 6, cursor: 'pointer',
                boxShadow: '0 2px 8px rgba(168,85,247,0.3)',
              }}
            >
              ⏮ Replay
            </button>
          ) : (
            <button
              className="btn btn-exit-replay"
              onClick={exitReplay}
              style={{
                padding: '5px 14px', fontSize: 12, fontWeight: 600,
                background: 'linear-gradient(135deg, #92400e, #f97316)',
                color: 'white', border: 'none', borderRadius: 6, cursor: 'pointer',
                boxShadow: '0 2px 8px rgba(249,115,22,0.3)',
              }}
            >
              ✕ Exit Replay
            </button>
          )}

          <div className="header-status">
            <div className={`status-dot ${running ? '' : 'paused'}`} />
            {isReplaying
              ? 'Replay Mode'
              : connected
                ? (running ? 'Simulation Running' : 'Paused')
                : 'Connecting…'
            }
          </div>
        </div>
      </header>

      {/* Feature 3: Replay scrub bar */}
      {isReplaying && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: 12,
          padding: '6px 20px',
          background: 'rgba(168, 85, 247, 0.08)',
          borderBottom: '1px solid rgba(168, 85, 247, 0.2)',
          flexShrink: 0,
        }}>
          <span style={{ fontSize: 11, color: '#a855f7', fontFamily: 'var(--font-mono)', minWidth: 60 }}>
            {replayIndex} / {replayLength - 1}
          </span>
          <input
            type="range"
            min="0"
            max={Math.max(0, replayLength - 1)}
            value={replayIndex}
            onChange={e => scrubReplay(parseInt(e.target.value))}
            style={{ flex: 1, accentColor: '#a855f7' }}
          />
        </div>
      )}

      {/* ── Body ───────────────────────────────────────────────────────────── */}
      <div className="app-body">
        {/* Canvas */}
        <main className="canvas-area">
          {!connected && !isReplaying && (
            <div className="connection-banner">⚠ Connecting to backend…</div>
          )}
          <Canvas
            simState={displayState}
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
              <div className="legend-line" style={{ background: '#374151' }} />
              <span>Closed</span>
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
            metrics={displayState?.metrics}
            robots={displayState?.robots}
          />
          <RobotPanel
            robots={displayState?.robots}
            selectedRobotId={selectedRobotId}
            onRobotSelect={handleRobotClick}
          />
        </aside>
      </div>
    </div>
  )
}
