/**
 * hooks/useWebSocket.js
 * Manages the WebSocket connection to the backend simulation server.
 *
 * Features:
 *  - Auto-reconnect on disconnect (1-second back-off)
 *  - Parses JSON state updates and exposes via simState
 *  - Exposes connected flag for UI status indicator
 */

import { useState, useEffect, useRef, useCallback } from 'react'

const WS_URL = `ws://${window.location.hostname}:8000/ws`
const RECONNECT_DELAY_MS = 1500

export function useWebSocket() {
  const [simState, setSimState]     = useState(null)
  const [connected, setConnected]   = useState(false)
  const wsRef                       = useRef(null)
  const reconnectTimer              = useRef(null)

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return

    const ws = new WebSocket(WS_URL)
    wsRef.current = ws

    ws.onopen = () => {
      setConnected(true)
      clearTimeout(reconnectTimer.current)
    }

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        setSimState(data)
      } catch (e) {
        console.warn('Failed to parse WS message', e)
      }
    }

    ws.onclose = () => {
      setConnected(false)
      // Attempt reconnect after delay
      reconnectTimer.current = setTimeout(connect, RECONNECT_DELAY_MS)
    }

    ws.onerror = () => {
      ws.close()
    }
  }, [])

  useEffect(() => {
    connect()
    return () => {
      clearTimeout(reconnectTimer.current)
      wsRef.current?.close()
    }
  }, [connect])

  return { simState, connected }
}
