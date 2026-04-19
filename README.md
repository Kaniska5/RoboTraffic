# RoboTraffic — Lane-Aware Multi-Robot Traffic Control System

A real-time warehouse robot traffic management system built with a FastAPI backend and a React + Canvas frontend, communicating over WebSocket. The system handles 10 robots simultaneously navigating a structured graph environment with full collision avoidance, deadlock resolution, and dynamic replanning.

---

## Features

- **A\* path planning** with a multi-factor cost function (congestion, urgency, safety, energy)
- **Predictive congestion** — robots scan other robots' near-future plans before routing
- **Lane reservation system** with priority preemption and intersection FIFO queuing
- **Deadlock detection & resolution** via Wait-For Graph and DFS cycle detection
- **Dynamic replanning** triggered by congestion, reservation failure, blocked nodes, and lane closures
- **Bottleneck detection** with hysteresis — persistent high-congestion lanes are penalised in routing
- **Energy-aware routing** — low-battery robots prefer shorter geometric paths
- **Dynamic lane closure** — lanes can be closed for a configurable duration via API
- **Simulation replay** — scrub through the last 300 ticks of simulation history
- **Per-robot efficiency tracking** — ratio of optimal path distance to actual distance travelled
- **Real-time WebSocket broadcast** — full state pushed to all clients every 200 ms

---

## Project Structure

```
backend/
  main.py                  # FastAPI app, WebSocket server, REST endpoints
  models/
    robot.py               # Robot dataclass + state machine
    lane.py                # Lane dataclass + safety penalty
    graph.py               # 20-node 5×4 grid, lane definitions, adjacency index
  algorithms/
    astar.py               # A* with custom cost function + predictive congestion
    deadlock.py            # Wait-For Graph + DFS cycle detection + resolution
  engine/
    simulation.py          # SimulationEngine tick loop, FSM, fault simulation
    reservation.py         # ReservationManager (acquire/release/preempt/FIFO)
    congestion.py          # Congestion scoring + bottleneck detection
  requirements.txt

frontend/
  src/
    App.jsx                # Root component — WebSocket state, replay mode
    index.css
    main.jsx
    components/
      Canvas.jsx           # HTML5 Canvas renderer (lanes, robots, heatmap)
      RobotPanel.jsx       # Robot cards with state, battery, efficiency, Fail button
      MetricsPanel.jsx     # Deadlocks, avg wait, bottleneck lanes, fleet state bar
      Controls.jsx         # Start/Pause/Reset + live α/β/γ sliders + lane close
    hooks/
      useWebSocket.js      # WebSocket connection with auto-reconnect
    utils/
      interpolate.js       # Smooth robot position interpolation between ticks
  package.json
  vite.config.js
  index.html
```

---

## Running the Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Backend available at: **http://localhost:8000**

- Interactive API docs: http://localhost:8000/docs
- WebSocket endpoint: ws://localhost:8000/ws

---

## Running the Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend available at: **http://localhost:5173**

> The Vite dev server proxies `/api` and `/ws` to `localhost:8000` automatically.

---

## Demo Scenario

The simulation starts automatically on backend launch — no manual trigger needed. Ten robots are placed at opposite ends of the grid and sent toward each other, immediately causing reservation conflicts, congestion, and potential deadlocks at the centre nodes.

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

After reaching their destination, each robot is automatically assigned a new random reachable destination and continues navigating.

---

## Interacting with the UI

| Action | How |
|--------|-----|
| Select a robot | Click its circle on the canvas, or click a card in the Fleet panel |
| View planned path | Select a robot — a dashed purple line shows its remaining path |
| Trigger robot failure | Click **✕ Fail** on a robot card |
| Tune A* routing weights | Slide **α / β / γ** in the Controls panel (changes apply live) |
| Enter replay mode | Click **⏮ Replay** in the header |
| Scrub replay history | Drag the scrub bar that appears below the header |
| Exit replay mode | Click **✕ Exit Replay** |
| Close a lane via API | `POST /api/lane/{lane_id}/close` with `{"duration": 50}` |

---

## REST API Reference

| Method | Path | Description |
|--------|------|-------------|
| GET  | `/api/state` | Full simulation state snapshot |
| POST | `/api/start` | Start simulation |
| POST | `/api/pause` | Pause simulation |
| POST | `/api/reset` | Reset to initial state |
| POST | `/api/robot/{id}/fail` | Trigger robot failure, block its node for 30 ticks |
| POST | `/api/robot/{id}/set_destination` | `{"destination": int}` — manual destination override |
| POST | `/api/params` | `{"alpha": f, "beta": f, "gamma": f}` — update A* weights |
| GET  | `/api/metrics` | Deadlock count, avg wait, bottleneck lanes, avg efficiency |
| POST | `/api/lane/{id}/close` | `{"duration": int}` — close a lane for N ticks |
| GET  | `/api/replay/length` | Number of frames in the replay buffer |
| GET  | `/api/replay/frame/{index}` | State snapshot at a specific replay index |
| WS   | `/ws` | Real-time state broadcast every 200 ms |

---

## A\* Cost Function

The traversal cost for each lane is not just its physical length — it accounts for congestion, robot urgency, lane safety, bottleneck status, and predictive contention from other robots' near-future plans.

```
g(edge) = base_length
        + α × congestion_score          (default α = 2.0)
        + β × robot.wait_ticks          (default β = 0.5)
        + γ × safety_penalty(edge)      (default γ = 3.0)
        + bottleneck_penalty            (1.5 if lane is a persistent bottleneck)
        + predictive_contention         (0.3 × number of robots planning this lane in next 3 steps)

Energy-aware:  if battery < 20%, base_length is multiplied by 1.5
Heuristic:     Euclidean distance (admissible — guarantees optimal cost path)
Tie-breaking:  equal f-cost nodes prefer fewer hops
```

α, β, and γ are tunable live via `POST /api/params` or the UI sliders.

---

## Lane Types

| Type | Speed Limit | Capacity | Safety Penalty | Notes |
|------|-------------|----------|----------------|-------|
| normal | 1.0 | 2 | 0 | Standard corridor |
| narrow | 0.7 | 2 | 1 | Tight corridor, reduced speed |
| intersection | 0.8 | **1** | 2 | Single-occupancy, FIFO queue enforced |
| human_zone | 0.5 | 2 | 5 | Heavily penalised, slowest speed |

The graph also includes one-way (unidirectional) lanes at several edges to force non-trivial routing decisions and demonstrate the system's handling of directed graphs.

---

## Congestion Scoring & Bottleneck Detection

Congestion is computed every tick as a weighted blend of real-time occupancy and historical usage:

```
congestion_score = (current_occupancy / capacity) × 0.6
                 + (usage_count / max_usage_across_all_lanes) × 0.4
```

A lane is promoted to **bottleneck** status only after 5 consecutive ticks above a score of 0.7 — single-tick spikes are ignored. Once active, a +1.5 routing penalty is applied to that lane's A\* cost, organically redistributing traffic. The bottleneck clears when the score drops below 0.4 (hysteresis prevents rapid toggling).

---

## Lane Reservation System

Before entering any lane, a robot must acquire a reservation. The system enforces:

- **Capacity limits** — 2 robots per normal lane, 1 per intersection
- **Priority preemption** — high-priority robots (R0, R1) can evict a reservation held by a normal-priority robot, provided the robot has not yet physically entered the lane
- **Intersection FIFO queuing** — robots queue in arrival order at intersections; even high-priority robots cannot jump the queue, preventing crossroads starvation
- **Automatic release** — reservations are released on robot failure, deadlock resolution, or replanning

---

## Deadlock Detection & Resolution

The system uses a **Wait-For Graph (WFG)** to detect and resolve deadlocks every 10 ticks.

**Detection:**
1. Build a directed graph where edge A→B means "Robot A is waiting for a lane currently held by Robot B"
2. Run iterative DFS to find all cycles — a cycle is a deadlock by definition

**Resolution (per cycle):**
1. Select the **victim**: lowest-priority robot in the cycle; tie → robot with highest `wait_ticks`
2. Release all of the victim's lane reservations
3. Set victim state to `rerouting` — A\* replanning runs next tick
4. If no alternate path exists → state becomes `stopped` for 10 ticks, then retries automatically

Resolution runs twice per detection pass to catch cascading cycles. Total deadlocks resolved is tracked in metrics.

---

## Robot State Machine

```
           ┌─────────────────────────────────────────┐
           │                                         │
        moving ──reservation fails──► waiting ──5 ticks──► rerouting
           ▲                                              │
           │                    ◄──── path found ─────────┤
           │                                              │
           └──────────────────────────── no path ──► stopped ──10 ticks──► rerouting
           
        any state ──API command──► failed
```

| State | Description |
|-------|-------------|
| `moving` | Actively traversing a lane |
| `waiting` | Reservation denied — retrying each tick, replans after 5 ticks |
| `rerouting` | Running A\* to find a new path |
| `stopped` | No path available — waiting 10 ticks before retrying |
| `failed` | Permanently failed via API; node blocked for 30 ticks |

---

## Additional Features

### Predictive Congestion
Before planning, each robot checks how many other robots intend to use each lane within their next 3 path steps, adding `0.3 × count` to that lane's cost. This reduces head-on conflicts before they require deadlock resolution.

### Energy-Aware Routing
Each robot's battery depletes proportionally to distance travelled (`0.05` per unit). When battery drops below 20%, the physical path cost in A\* is multiplied by 1.5, pushing the robot toward shorter geometric routes to conserve charge.

### Dynamic Lane Closure
Any lane can be closed for a configurable number of ticks via `POST /api/lane/{id}/close`. Robots currently on the lane (if past 50% progress) are allowed to complete; others are rerouted. All robots whose planned paths include the closed lane immediately replan. The lane reopens automatically when the timer expires.

### Simulation Replay
The engine maintains a rolling buffer of the last 300 simulation ticks. Clicking **⏮ Replay** in the UI pauses the live view and enables a scrub bar to step through any historical frame. Useful for reviewing deadlock events or congestion buildup after they've occurred.

### Per-Robot Efficiency
Each robot tracks `optimal_distance` (the shortest path distance computed at initial planning) versus `total_distance` (actual cumulative distance travelled). The efficiency ratio `min(1.0, optimal / actual)` is displayed per robot and averaged across the fleet in the Metrics panel.

---

## Metrics Panel

| Metric | Description |
|--------|-------------|
| Deadlocks | Total deadlock cycles resolved since start |
| Avg Wait | Mean wait ticks across all active robots |
| Moving / Waiting | Real-time count of robots in each state |
| Avg Efficiency | Fleet-wide average of optimal vs actual path ratio |
| Bottleneck Lanes | Lane IDs currently flagged as persistent bottlenecks |
| Fleet State | State distribution bar across all robots |
