import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "data" / "players.json"
COMPETITIONS_FILE = BASE_DIR / "data" / "competitions.json"
LOAD_ERROR = None

app = FastAPI(title="SM27 Players API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

@lru_cache(maxsize=1)
def load_players():
    global LOAD_ERROR
    if not DATA_FILE.exists():
        LOAD_ERROR = f"Fichier absent : {DATA_FILE}"
        print(f"ERREUR DONNEES : {LOAD_ERROR}")
        return []
    try:
        with DATA_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            LOAD_ERROR = f"Format JSON inattendu : {type(data).__name__}"
            print(f"ERREUR DONNEES : {LOAD_ERROR}")
            return []
        LOAD_ERROR = None
        print(f"Donnees chargees : {len(data)} entrees depuis {DATA_FILE} ({DATA_FILE.stat().st_size} octets)")
        return data
    except (OSError, json.JSONDecodeError) as exc:
        LOAD_ERROR = f"{type(exc).__name__}: {exc}"
        print(f"ERREUR DONNEES : {LOAD_ERROR}")
        return []

@lru_cache(maxsize=1)
def load_competitions():
    if not COMPETITIONS_FILE.exists():
        return {"countries": [], "continental_competitions": []}
    try:
        with COMPETITIONS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {"countries": [], "continental_competitions": []}
    except (OSError, json.JSONDecodeError):
        return {"countries": [], "continental_competitions": []}

@app.get("/")
def root():
    return {"name": "SM27 Players API", "status": "online", "docs": "/docs"}

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "players_loaded": len(load_players()),
        "season": "2026/27",
        "data_file_exists": DATA_FILE.exists(),
        "data_file_size_bytes": DATA_FILE.stat().st_size if DATA_FILE.exists() else 0,
        "data_load_error": LOAD_ERROR,
    }

@app.get("/api/meta")
def metadata():
    return {
        "season": "2026/27",
        "players_loaded": len(load_players()),
        "player_data_source": "OpenFootballBase",
        "player_data_license": "CC BY-SA 4.0",
        "player_data_source_url": "https://github.com/florentfougeres/OpenFootballBase-Data",
        "ratings_note": "La note est une carte calculée par la source, pas une note officielle EA Sports.",
        "potential_note": "Le potentiel n'est pas fourni par cette source.",
        "market_value_note": "La valeur marchande est une estimation, pas un prix de transfert garanti.",
    }

@app.get("/api/players")
def get_players(
    search: Optional[str] = None,
    league: Optional[str] = None,
    club: Optional[str] = None,
    position: Optional[str] = None,
    nationality: Optional[str] = None,
    min_age: Optional[int] = Query(None, ge=15, le=60),
    max_age: Optional[int] = Query(None, ge=15, le=60),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    players = load_players()
    if search:
        term = search.casefold()
        players = [p for p in players if term in str(p.get("name", "")).casefold()]
    if league:
        term = league.casefold()
        players = [p for p in players if term in str(p.get("league", "")).casefold()]
    if club:
        term = club.casefold()
        players = [p for p in players if term in str(p.get("club", "")).casefold()]
    if position:
        term = position.casefold()
        players = [p for p in players if term == str(p.get("position", "")).casefold()]
    if nationality:
        term = nationality.casefold()
        players = [p for p in players if term in str(p.get("nationality", "")).casefold()]
    if min_age is not None:
        players = [p for p in players if isinstance(p.get("age"), int) and p["age"] >= min_age]
    if max_age is not None:
        players = [p for p in players if isinstance(p.get("age"), int) and p["age"] <= max_age]
    total = len(players)
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "players": players[offset:offset + limit],
    }

@app.get("/api/leagues")
def get_leagues():
    players = load_players()
    return {"leagues": sorted({p.get("league") for p in players if p.get("league")})}

@app.get("/api/clubs")
def get_clubs(league: Optional[str] = None):
    players = load_players()
    if league:
        players = [p for p in players if str(p.get("league", "")).casefold() == league.casefold()]
    clubs = {}
    for p in players:
        if p.get("club"):
            clubs[p["club"]] = {
                "name": p["club"],
                "logo": p.get("club_logo"),
                "league": p.get("league"),
            }
    return {"clubs": list(clubs.values())}

@app.get("/api/competitions")
def get_competitions():
    return load_competitions()

@app.get("/api/countries")
def get_countries():
    return {"countries": load_competitions().get("countries", [])}

@app.get("/api/continental-competitions")
def get_continental_competitions():
    return {"competitions": load_competitions().get("continental_competitions", [])}
