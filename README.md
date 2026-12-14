# SM27 Players API

API backend for the SM27 football manager game.

## Run locally

```bash
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Open `/docs` for interactive API documentation.

## Endpoints

- `GET /` API status
- `GET /api/health` health and loaded-player count
- `GET /api/players?offset=0&limit=50` paginated player list
- `GET /api/players?search=Mbappe` search by player name
- `GET /api/players?league=Premier League` filter by league
- `GET /api/players?club=Arsenal` filter by club
- `GET /api/leagues` leagues present in the player dataset
- `GET /api/clubs?league=Premier League` clubs present in a league
- `GET /api/competitions` full national and continental competition catalogue
- `GET /api/countries` countries and their league divisions and domestic cups
- `GET /api/continental-competitions` continental competition groups

## Data files

- `data/players.json`: player records. It currently starts empty; a competition catalogue does not imply player records are already available.
- `data/competitions.json`: national league divisions, domestic cups and continental competitions for the countries included in the catalogue.

Player records can include fields such as `name`, `league`, `club`, `position`, `age`, `nationality`, `overall`, `potential` and `market_value`. Ratings and potential must be identified as estimates unless taken from a licensed, explicitly sourced dataset.

## Deployment

The repository includes a Render configuration in `render.yaml`. When automatic deploys are enabled, new commits to `main` trigger a deployment.
