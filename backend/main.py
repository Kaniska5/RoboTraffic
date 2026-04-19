"""
main.py
FastAPI application — REST API + WebSocket server for the multi-robot simulation.

Endpoints:
  GET  /api/state
  POST /api/start
  POST /api/pause
  POST /api/reset
  POST /api/robot/{id}/fail
  POST /api/robot/{id}/set_destination
  POST /api/params
  GET  /api/metrics
  WS   /ws

The simulation loop runs as an asyncio background task, calling engine.tick()
every 200 ms and broadcasting the state snapshot to all connected WebSocket clients.
"""

import asyncio
import json
from typing import Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from algorithms.astar import PARAMS as ASTAR_PARAMS
from engine.simulation import SimulationEngine

# ── App setup ─────────────────────────────────────────────────────────────────
app = FastAPI(title="Multi-Robot Traffic Control API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Singleton simulation engine ───────────────────────────────────────────────
engine = SimulationEngine()

# ── WebSocket connection pool ─────────────────────────────────────────────────
connected_clients: Set[WebSocket] = set()


# ── Background simulation loop ────────────────────────────────────────────────
async def simulation_loop() -> None:
    """
    Run engine.tick() every 200 ms while engine.running is True.
    Broadcasts full state to all WebSocket clients after each tick.
    """
    while True:
        if engine.running:
            engine.tick()
            state = engine.get_state()
            message = json.dumps(state)
            dead_clients: Set[WebSocket] = set()
            for ws in list(connected_clients):
                try:
                    await ws.send_text(message)
                except Exception:
                    dead_clients.add(ws)
            connected_clients.difference_update(dead_clients)
        await asyncio.sleep(0.2)  # 200 ms tick interval


@app.on_event("startup")
async def startup_event() -> None:
    """Start the simulation loop and auto-start the engine for the demo scenario."""
    asyncio.create_task(simulation_loop())
    engine.running = True   # auto-start per demo scenario requirements


# ──────────────────────────────────────────────────────────────────────────────
# REST Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/api/state")
async def get_state():
    """Full simulation state snapshot."""
    return engine.get_state()


@app.post("/api/start")
async def start():
    engine.running = True
    return {"status": "started"}


@app.post("/api/pause")
async def pause():
    engine.running = False
    return {"status": "paused"}


@app.post("/api/reset")
async def reset():
    engine.reset()
    return {"status": "reset"}


@app.post("/api/robot/{robot_id}/fail")
async def fail_robot(robot_id: str):
    success = engine.fail_robot(robot_id)
    if success:
        return {"status": "failed", "robot_id": robot_id}
    return {"status": "error", "detail": f"Robot {robot_id} not found or already failed"}


class DestinationBody(BaseModel):
    destination: int


@app.post("/api/robot/{robot_id}/set_destination")
async def set_destination(robot_id: str, body: DestinationBody):
    success = engine.set_destination(robot_id, body.destination)
    if success:
        return {"status": "ok", "robot_id": robot_id, "destination": body.destination}
    return {"status": "error", "detail": f"Robot {robot_id} not found or failed"}


class ParamsBody(BaseModel):
    alpha: float | None = None
    beta:  float | None = None
    gamma: float | None = None


@app.post("/api/params")
async def set_params(body: ParamsBody):
    """Update A* cost-function tuning parameters."""
    if body.alpha is not None:
        ASTAR_PARAMS["alpha"] = max(0.0, body.alpha)
    if body.beta is not None:
        ASTAR_PARAMS["beta"] = max(0.0, body.beta)
    if body.gamma is not None:
        ASTAR_PARAMS["gamma"] = max(0.0, body.gamma)
    return {"status": "ok", "params": ASTAR_PARAMS}


@app.get("/api/metrics")
async def get_metrics():
    state = engine.get_state()
    return state["metrics"]


# Feature 2: Dynamic lane closure
class LaneCloseBody(BaseModel):
    duration: int = 50


@app.post("/api/lane/{lane_id}/close")
async def close_lane(lane_id: int, body: LaneCloseBody = LaneCloseBody()):
    success = engine.close_lane(lane_id, body.duration)
    if success:
        return {"status": "closed", "lane_id": lane_id, "duration": body.duration}
    return {"status": "error", "detail": f"Lane {lane_id} not found"}


# Feature 3: Replay endpoints
@app.get("/api/replay/length")
async def replay_length():
    return {"length": engine.get_replay_length()}


@app.get("/api/replay/frame/{index}")
async def replay_frame(index: int):
    return engine.get_replay_frame(index)


# ──────────────────────────────────────────────────────────────────────────────
# WebSocket
# ──────────────────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.add(websocket)
    # Send current state immediately on connect
    try:
        await websocket.send_text(json.dumps(engine.get_state()))
        while True:
            # Keep alive — we push; client just needs to stay connected
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        connected_clients.discard(websocket)
