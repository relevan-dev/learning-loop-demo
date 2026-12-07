"""The demo web app: a search page and the learning loop panel."""

import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from loop import configs, learning_loop, ship
from loop.paths import ROOT
from loop.search import live_search, record_click

app = FastAPI()
WEB_CLIENT = "web-demo"


@app.get("/")
def index():
    return FileResponse(ROOT / "web/index.html")


@app.get("/api/search")
def search(q: str, session_id: str | None = None):
    return live_search(q, session_id or str(uuid.uuid4()), WEB_CLIENT, "web")


class Click(BaseModel):
    query_id: str
    card_id: str
    position: int
    session_id: str
    config_version: str


@app.post("/api/click")
def click(body: Click):
    record_click(body.query_id, body.card_id, body.position, body.session_id, WEB_CLIENT, body.config_version, "web")
    return {"ok": True}


@app.get("/api/status")
def status():
    return {"live_version": configs.load("live").version, "ledger": ship.ledger()[-5:]}


@app.post("/api/loop")
def run_loop():
    return learning_loop.run()


@app.post("/api/ship")
def ship_candidate():
    try:
        return ship.ship("shipped from the demo page")
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error))
