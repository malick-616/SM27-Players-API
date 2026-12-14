import json
import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

DATA_FILE = Path(__file__).parent / "data" / "players.json"
COMPETITIONS_FILE = Path(__file__).parent / "data" / "competitions.json"

app = FastAPI(title="SM27 Players API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

def load_competitions():
    if not COMPETITIONS_FILE.exists():
        return {"countries": [], "continental_competitions": []}
    try:
        with COMPETITIONS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {"countries": [], "continental_competitions": []}
    except (OSError, json.JSONDecodeError):
        return {"countries": [], "continental_competitions": []}

def load_players():
    if not DATA_FILE.exists():
        return []
    try:
        with DATA_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []

@app.get("/")
def root():
    return {"name": "SM27 Players API", "status": "online", "docs": "/docs"}

@app.get("/api/health")
def health():
    players = load_players()
    return {"status": "ok", "players_loaded": len(players)}

@app.get("/api/players")
def get_players(
    search: Optional[str] = None,
    league: Optional[str] = None,
    club: Optional[str] = None,
    position: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    players = load_players()
    if search:
        term = search.casefold()
        players = [p for p in players if term in str(p.get("name", "")).casefold()]
    if league:
        players = [p for p in players if str(p.get("league", "")).casefold() == league.casefold()]
    if club:
        players = [p for p in players if str(p.get("club", "")).casefold() == club.casefold()]
    if position:
        players = [p for p in players if str(p.get("position", "")).casefold() == position.casefold()]
    total = len(players)
    return {"total": total, "offset": offset, "limit": limit, "players": players[offset:offset + limit]}

@app.get("/api/leagues")
def get_leagues():
    players = load_players()
    return {"leagues": sorted({p.get("league") for p in players if p.get("league")})}

@app.get("/api/clubs")
def get_clubs(league: Optional[str] = None):
    players = load_players()
    if league:
        players = [p for p in players if str(p.get("league", "")).casefold() == league.casefold()]
    return {"clubs": sorted({p.get("club") for p in players if p.get("club")})}


@app.get("/api/competitions")
def get_competitions():
    return load_competitions()

@app.get("/api/countries")
def get_countries():
    return {"countries": load_competitions().get("countries", [])}

@app.get("/api/continental-competitions")
def get_continental_competitions():
    return {"competitions": load_competitions().get("continental_competitions", [])}
