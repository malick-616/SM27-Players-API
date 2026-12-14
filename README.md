# SM27 Players API

API backend for the SM27 football manager game.

## Data import

At each Render build, `import_players.py` downloads the latest OpenFootballBase public data release and imports the selected season (default: `2026/27`) into `data/players.json`. It also exports the source's club-season register to `data/club_seasons.json` when that table is present.

The import includes player names, club, competition, position, nationality, shirt number and, when present in the source release, the source's player-card rating and estimated market value. The source does not provide an EA Sports rating or a potential field. Missing values remain null; they are not invented.

Source: [OpenFootballBase-Data](https://github.com/florentfougeres/OpenFootballBase-Data).
Squad data is derived from Wikipedia (CC BY-SA 4.0); identity and birth data from Wikidata (CC0). See the source project's data dictionary and licence notes. Club logos are only exposed when a Commons/free-logo URL is supplied.

## Run locally

```bash
python -m pip install -r requirements.txt
python import_players.py
uvicorn main:app --reload
```

## Endpoints

- `GET /` API status
- `GET /api/health` status, player count, club-season count and season
- `GET /api/meta` source and data caveats
- `GET /api/players?offset=0&limit=50` paginated player list (maximum 200)
- `GET /api/players?search=Mbappe` search by player name
- `GET /api/players?league=Ligue 1` filter by competition
- `GET /api/players?club=Arsenal` filter by club
- `GET /api/players?position=FW` filter by position (GK, DF, MF, FW)
- `GET /api/leagues` leagues represented in imported squads
- `GET /api/clubs` clubs represented in imported squads
- `GET /api/competitions` national and continental competition catalogue
- `GET /api/countries` countries, league divisions and domestic cups
- `GET /api/continental-competitions` continental competition groups
- `GET /api/coverage` player entries, clubs listed by the source, clubs with/without a squad, and club-squad coverage where the source provides the club-season register. League statuses distinguish `available`, `clubs_listed_only` and `not_confirmed`. Automatic country/tier matching requires at least five source club-season records and rejects generic labels such as "other divisions", to avoid assigning a catch-all competition to one specific division. The response also exposes a `clubs_without_squad` array with the source metadata for each club-season lacking a supplied squad.

## Notes

The source's club-squad coverage percentage measures the share of listed club-seasons for which a squad is supplied; it does not measure whether every player is present in each squad. Some countries have only club lists or continental-cup participants in the source, not complete domestic-league squads. The imported list is a season snapshot, not a live transfer feed. A player may appear for more than one club if the source records a mid-season move. Estimated market value is not a transfer fee. The rating is the source's calculated player card, not an official EA Sports rating. Potential is not supplied by this source.

Coverage semantics: for a catalogue league without a reliable source mapping, league-level counts such as `player_entries`, `clubs_count`, and club-squad metrics are `null` (unknown/not verified), not `0`. A numeric zero is used only after the source league has been identified and queried. The summary exposes `club_season_records_with_squad` and `club_season_records_without_squad` to clarify that these totals count club-season records, not unique clubs across multiple seasons.
