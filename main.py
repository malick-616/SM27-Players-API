import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "data" / "players.json"
COMPETITIONS_FILE = BASE_DIR / "data" / "competitions.json"
CLUB_SEASONS_FILE = BASE_DIR / "data" / "club_seasons.json"
LOAD_ERROR = None
SEASON = "2026/27"

app = FastAPI(title="SM27 Players API", version="1.5.0")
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


@lru_cache(maxsize=1)
def load_club_seasons():
    if not CLUB_SEASONS_FILE.exists():
        return []
    try:
        with CLUB_SEASONS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERREUR COUVERTURE CLUBS : {exc}")
        return []


def build_coverage():
    """Mesure les joueurs et les clubs recensés, sans prétendre mesurer les effectifs complets."""
    players = load_players()
    competitions = load_competitions()
    club_seasons = load_club_seasons()
    club_coverage_available = bool(club_seasons)

    by_league = defaultdict(list)
    clubs_by_league = defaultdict(list)
    for player in players:
        league = player.get("league")
        if league:
            by_league[str(league)].append(player)
    for club_season in club_seasons:
        league = club_season.get("league")
        if league:
            clubs_by_league[str(league)].append(club_season)

    countries = []
    mapped_names = set()

    country_code_aliases = {
        "GER": {"GER", "DEU"},
        "POR": {"POR", "PRT"},
        "NED": {"NED", "NLD"},
        "SUI": {"SUI", "CHE"},
        "KSA": {"KSA", "SAU"},
    }

    for country in competitions.get("countries", []):
        league_results = []
        source_country_codes = country_code_aliases.get(
            country.get("code"), {country.get("code")}
        )
        for league in country.get("leagues", []):
            source_name = league.get("player_data_name")
            mapping_method = "catalogue_exact" if source_name else None
            if not source_name and club_coverage_available:
                candidate_rows = [
                    club for club in club_seasons
                    if club.get("country_code") in source_country_codes
                    and club.get("competition_level") == league.get("tier")
                    and club.get("league")
                ]
                candidates = {str(club.get("league")) for club in candidate_rows}
                # Les libelles generiques regroupant plusieurs divisions ne sont
                # jamais affectes automatiquement a une division precise.
                generic_labels = ("autres divisions", "other divisions", "lower divisions")
                if (
                    len(candidates) == 1
                    and len(candidate_rows) >= 5
                    and not any(label in next(iter(candidates)).casefold() for label in generic_labels)
                ):
                    source_name = next(iter(candidates))
                    mapping_method = "source_country_and_tier";

            if source_name:
                mapped_names.add(source_name)

            mapping_confirmed = bool(source_name)
            rows = by_league.get(source_name, []) if mapping_confirmed else []
            club_rows = clubs_by_league.get(source_name, []) if mapping_confirmed else []
            clubs_with_squad = sum(
                1 for club in club_rows
                if (club.get("listed_player_count") or 0) > 0
            )
            clubs_without_squad = sum(
                1 for club in club_rows
                if (club.get("listed_player_count") or 0) <= 0
            )
            expected_clubs = len(club_rows) if mapping_confirmed and club_coverage_available else None
            club_squad_coverage = (
                round(clubs_with_squad / expected_clubs * 100, 1)
                if expected_clubs else None
            )
            club_names = {p.get("club") for p in rows if p.get("club")}
            clubs_listed_only = mapping_confirmed and bool(club_rows) and clubs_with_squad == 0
            is_available = mapping_confirmed and (
                clubs_with_squad > 0 or (bool(rows) and not club_rows)
            )

            league_results.append({
                "name": league.get("name"),
                "tier": league.get("tier"),
                "player_data_name": source_name,
                "mapping_method": mapping_method,
                "status": (
                    "available" if is_available else
                    "clubs_listed_only" if clubs_listed_only else
                    "not_confirmed"
                ),
                "player_entries": len(rows) if mapping_confirmed else None,
                "clubs_count": (
                    len(club_names) if rows else expected_clubs
                ) if mapping_confirmed else None,
                "clubs_listed_in_source": expected_clubs,
                "clubs_with_squad": clubs_with_squad if mapping_confirmed and club_coverage_available else None,
                "clubs_without_squad": clubs_without_squad if mapping_confirmed and club_coverage_available else None,
                "club_squad_coverage_percent": club_squad_coverage,
                "squad_completeness": "not_measured",
                "note": (
                    "Aucune correspondance fiable avec les donnees source : les valeurs nulles signifient « non verifie », pas zero."
                    if not mapping_confirmed else
                    "La couverture indique la part des clubs-saisons recenses pour lesquels la source fournit un effectif. "
                    "Elle ne garantit pas que chaque effectif soit complet."
                    if club_coverage_available and expected_clubs else
                    "Des entrees joueur/club sont presentes, mais le nombre total de clubs-saisons attendus n'est pas disponible."
                    if is_available else
                    "La source recense les clubs de cette division, mais ne fournit pas leurs effectifs."
                    if clubs_listed_only else
                    "Aucune entree joueur ou club-saison n'a ete trouvee pour cette ligue pourtant identifiee."
                ),
            })

        countries.append({
            "country": country.get("country"),
            "code": country.get("code"),
            "flag": country.get("flag"),
            "leagues": league_results,
        })

    other_leagues = []
    all_league_names = set(by_league) | set(clubs_by_league)
    for league_name in sorted(all_league_names):
        if league_name in mapped_names:
            continue
        rows = by_league.get(league_name, [])
        club_rows = clubs_by_league.get(league_name, [])
        clubs_with_squad = sum(
            1 for club in club_rows
            if (club.get("listed_player_count") or 0) > 0
        )
        other_leagues.append({
            "name": league_name,
            "status": "available",
            "player_entries": len(rows),
            "clubs_count": len({p.get("club") for p in rows if p.get("club")}) or len(club_rows),
            "clubs_listed_in_source": len(club_rows) if club_coverage_available else None,
            "clubs_with_squad": clubs_with_squad if club_coverage_available else None,
            "clubs_without_squad": len(club_rows) - clubs_with_squad if club_coverage_available else None,
            "club_squad_coverage_percent": (
                round(clubs_with_squad / len(club_rows) * 100, 1)
                if club_rows else None
            ),
            "squad_completeness": "not_measured",
        })

    total_club_seasons = len(club_seasons)
    total_clubs_with_squad = sum(
        1 for club in club_seasons if (club.get("listed_player_count") or 0) > 0
    )
    clubs_without_squad_details = [
        {
            "club": club.get("club") or club.get("club_source_name"),
            "league": club.get("league"),
            "competition_code": club.get("competition_code"),
            "country_code": club.get("country_code"),
            "competition_level": club.get("competition_level"),
            "listed_player_count": club.get("listed_player_count") or 0,
            "known_gap_reason": club.get("known_gap_reason"),
            "source_title": club.get("source_title"),
        }
        for club in club_seasons
        if (club.get("listed_player_count") or 0) <= 0
    ]
    return {
        "season": SEASON,
        "source": "OpenFootballBase",
        "club_coverage_available": club_coverage_available,
        "summary": {
            "player_club_entries": len(players),
            "leagues_with_player_data": len(by_league),
            "clubs_with_player_data": len({p.get("club") for p in players if p.get("club")}),
            "club_season_records": total_club_seasons,
            "clubs_with_squad_in_source": total_clubs_with_squad if club_coverage_available else None,
            "clubs_without_squad_in_source": total_club_seasons - total_clubs_with_squad if club_coverage_available else None,
            "club_season_records_with_squad": total_clubs_with_squad if club_coverage_available else None,
            "club_season_records_without_squad": total_club_seasons - total_clubs_with_squad if club_coverage_available else None,
            "catalogued_countries": len(countries),
            "catalogued_leagues": sum(len(c.get("leagues", [])) for c in countries),
            "catalogued_leagues_available": sum(
                1 for country in countries for league in country["leagues"] if league["status"] == "available"
            ),
            "catalogued_leagues_clubs_listed_only": sum(
                1 for country in countries for league in country["leagues"] if league["status"] == "clubs_listed_only"
            ),
            "catalogued_leagues_not_confirmed": sum(
                1 for country in countries for league in country["leagues"] if league["status"] == "not_confirmed"
            ),
        },
        "completeness_policy": (
            "La couverture des clubs mesure les clubs-saisons recensés par la source qui possèdent un effectif. "
            "Elle ne mesure pas le nombre de joueurs manquants dans chaque effectif."
            if club_coverage_available else
            "Le fichier club_seasons.json n'est pas encore disponible. La couverture des effectifs par club sera calculée après le prochain import."
        ),
        "countries": countries,
        "other_leagues_in_player_data": other_leagues,
        "clubs_without_squad": clubs_without_squad_details,
    }


@app.get("/")
def root():
    return {"name": "SM27 Players API", "status": "online", "docs": "/docs"}


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "players_loaded": len(load_players()),
        "club_seasons_loaded": len(load_club_seasons()),
        "club_seasons_file_exists": CLUB_SEASONS_FILE.exists(),
        "season": SEASON,
        "data_file_exists": DATA_FILE.exists(),
        "data_file_size_bytes": DATA_FILE.stat().st_size if DATA_FILE.exists() else 0,
        "data_load_error": LOAD_ERROR,
    }


@app.get("/api/meta")
def metadata():
    return {
        "season": SEASON,
        "players_loaded": len(load_players()),
        "club_seasons_loaded": len(load_club_seasons()),
        "coverage_endpoint": "/api/coverage",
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
    league_exact: Optional[str] = None,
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
    if league_exact:
        term = league_exact.strip().casefold()
        players = [p for p in players if str(p.get("league", "")).strip().casefold() == term]
    elif league:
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


@app.get("/api/coverage")
def get_coverage():
    return build_coverage()


@app.get("/api/competitions")
def get_competitions():
    return load_competitions()


@app.get("/api/countries")
def get_countries():
    return {"countries": load_competitions().get("countries", [])}


@app.get("/api/continental-competitions")
def get_continental_competitions():
    return {"competitions": load_competitions().get("continental_competitions", [])}
