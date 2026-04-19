/**
 * components/Controls.jsx
 * Start / Pause / Reset buttons and α / β / γ sliders.
 * Slider changes are debounced before POSTing to /api/params.
 */

import { useState, useEffect, useRef } from 'react'

const API = 'http://localhost:8000'

function post(path, body = {}) {
  return fetch(`${API}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export default function Controls({ running }) {
  const [alpha, setAlpha] = useState(2.0)
  const [beta,  setBeta]  = useState(0.5)
  const [gamma, setGamma] = useState(3.0)
  const debounceRef = useRef(null)

  const sendParams = (a, b, g) => {
    clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => {
      post('/api/params', { alpha: a, beta: b, gamma: g }).catch(() => {})
    }, 250)
  }

  const handleAlpha = (v) => { setAlpha(v); sendParams(v, beta, gamma) }
  const handleBeta  = (v) => { setBeta(v);  sendParams(alpha, v, gamma) }
  const handleGamma = (v) => { setGamma(v); sendParams(alpha, beta, v) }

  return (
    <div className="panel-section">
      <div className="panel-section-header">
        <span className="panel-section-icon">⚙️</span>
        Controls
      </div>
      <div className="panel-section-body">
        {/* Simulation control buttons */}
        <div className="control-buttons">
          <button
            id="btn-start"
            className="btn btn-start"
            onClick={() => post('/api/start')}
          >
            ▶ Start
          </button>
          <button
            id="btn-pause"
            className="btn btn-pause"
            onClick={() => post('/api/pause')}
          >
            ⏸ Pause
          </button>
          <button
            id="btn-reset"
            className="btn btn-reset"
            onClick={() => post('/api/reset')}
          >
            ↺ Reset
          </button>
        </div>

        {/* A* parameter sliders */}
        <div style={{ marginBottom: 6 }}>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 8 }}>
            A* Cost Parameters
          </div>
          <div className="slider-group">
            <div className="slider-row">
              <span className="slider-label">α</span>
              <input
                id="slider-alpha"
                type="range" min="0" max="5" step="0.1"
                value={alpha}
                onChange={e => handleAlpha(parseFloat(e.target.value))}
              />
              <span className="slider-value">{alpha.toFixed(1)}</span>
            </div>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: -4, marginBottom: 4, paddingLeft: 30 }}>
              Congestion weight
            </div>

            <div className="slider-row">
              <span className="slider-label">β</span>
              <input
                id="slider-beta"
                type="range" min="0" max="5" step="0.1"
                value={beta}
                onChange={e => handleBeta(parseFloat(e.target.value))}
              />
              <span className="slider-value">{beta.toFixed(1)}</span>
            </div>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: -4, marginBottom: 4, paddingLeft: 30 }}>
              Wait time weight
            </div>

            <div className="slider-row">
              <span className="slider-label">γ</span>
              <input
                id="slider-gamma"
                type="range" min="0" max="5" step="0.1"
                value={gamma}
                onChange={e => handleGamma(parseFloat(e.target.value))}
              />
              <span className="slider-value">{gamma.toFixed(1)}</span>
            </div>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: -4, paddingLeft: 30 }}>
              Safety penalty weight
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
