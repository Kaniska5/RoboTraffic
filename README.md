# 🏭 RoboTraffic — Lane-Aware Multi-Robot Traffic Control System

A real-time warehouse robot traffic management system implementing:
- **A\* path planning** with congestion-aware, energy-aware cost functions
- **Lane reservation system** with priority preemption
- **Deadlock detection & resolution** via Wait-For Graph
- **Dynamic replanning** on congestion, reservation failure, and faults
- **React + Canvas** real-time visualization over WebSocket

---

## 🗂 Project Structure

```
backend/
  main.py                 # FastAPI app, WebSocket, REST endpoints
  models/
    robot.py              # Robot dataclass
    lane.py               # Lane dataclass
    graph.py              # 20-node 5×4 grid graph
  algorithms/
    astar.py              # A* with custom cost function
    deadlock.py           # Wait-For Graph + DFS cycle detection
  engine/
    simulation.py         # SimulationEngine tick loop
    reservation.py        # ReservationManager (acquire/release/preempt)
    congestion.py         # Congestion scoring + bottleneck detection
  requirements.txt

frontend/
  src/
    App.jsx
    index.css
    main.jsx
    components/
      Canvas.jsx           # HTML5 Canvas renderer
      RobotPanel.jsx       # Robot list + Fail buttons
      MetricsPanel.jsx     # Deadlocks, avg wait, bottlenecks
      Controls.jsx         # Start/Pause/Reset + α/β/γ sliders
    hooks/
      useWebSocket.js      # WS connection + auto-reconnect
    utils/
      interpolate.js       # Robot position interpolation
  package.json
  vite.config.js
  index.html
```

---

## 🚀 Running the Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Backend will be available at: **http://localhost:8000**

- REST API docs: http://localhost:8000/docs
- WebSocket: ws://localhost:8000/ws

---

## 🖥 Running the Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend will be available at: **http://localhost:5173**

> The Vite dev server proxies `/api` and `/ws` requests to `localhost:8000`.

---

## 🤖 Demo Scenario

On startup (no manual trigger required):

| Robot | Start | Destination | Priority |
|-------|-------|-------------|----------|
| R0    | 0     | 19          | **High** |
| R1    | 1     | 18          | **High** |
| R2    | 2     | 17          | Normal   |
| R3    | 3     | 16          | Normal   |
| R4    | 4     | 15          | Normal   |
| R5    | 15    | 4           | Normal   |
| R6    | 16    | 3           | Normal   |
| R7    | 17    | 2           | Normal   |
| R8    | 18    | 1           | Normal   |
| R9    | 19    | 0           | Normal   |

Robots converge toward the grid centre immediately, causing **reservation conflicts**, **congestion**, and **potential deadlocks** within seconds.

---

## 🎮 Interacting with the UI

| Action | How |
|--------|-----|
| Select robot | Click robot circle on canvas OR click a card in the Fleet panel |
| View planned path | Select a robot → dashed purple line appears |
| Trigger robot failure | Click **✕ Fail** on a robot card |
| Tune routing | Slide **α / β / γ** in Controls panel |
| Set destination | POST `/api/robot/R0/set_destination` with `{"destination": 10}` |

---

## 📡 REST API Reference

| Method | Path | Description |
|--------|------|-------------|
| GET  | `/api/state` | Full simulation state snapshot |
| POST | `/api/start` | Start simulation |
| POST | `/api/pause` | Pause simulation |
| POST | `/api/reset` | Reset to initial state |
| POST | `/api/robot/{id}/fail` | Trigger robot failure |
| POST | `/api/robot/{id}/set_destination` | `{"destination": int}` |
| POST | `/api/params` | `{"alpha": f, "beta": f, "gamma": f}` |
| GET  | `/api/metrics` | Bottlenecks, avg wait, deadlock count |
| WS   | `/ws` | Real-time broadcast every 200 ms |

---

## ⚙️ A\* Cost Function

```
g(edge) = edge.length
        + α × congestion_score        (default α = 2.0)
        + β × robot.wait_ticks        (default β = 0.5)
        + γ × safety_penalty(edge)    (default γ = 3.0)

safety_penalty: normal=0, narrow=1, intersection=2, human_zone=5
Energy-aware:   if battery < 20%, multiply edge.length × 1.5
```

---

## 🔒 Lane Types

| Type | Capacity | Safety Penalty |
|------|----------|----------------|
| normal | 2 | 0 |
| narrow | 2 | 1 |
| intersection | **1** | 2 |
| human_zone | 2 | 5 |

---

## 🔴 Deadlock Resolution

1. **Identify** cycle in the Wait-For Graph (DFS every 10 ticks)
2. **Select victim**: lowest priority robot in cycle; tie → highest wait_ticks
3. **Evict**: release reservations, set state="rerouting"
4. **Fallback**: if no alternate path → state="stopped" for 10 ticks, then retry
