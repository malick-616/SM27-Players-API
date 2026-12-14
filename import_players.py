"""
Importe les effectifs 2026/27 de la dernière release OpenFootballBase.
Les données sont téléchargées pendant le build Render et converties en JSON compact.
"""
import json
import os
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

import duckdb
import requests

ROOT_DIR = Path(__file__).resolve().parent
REPO_API = "https://api.github.com/repos/florentfougeres/OpenFootballBase-Data/releases/latest"
SOURCE_URL = "https://github.com/florentfougeres/OpenFootballBase-Data"
SEASON = os.getenv("SM27_DATA_SEASON", "2026/27")
OUT = ROOT_DIR / "data" / "players.json"


def get_release_asset(work: Path) -> Path:
    response = requests.get(REPO_API, headers={"Accept": "application/vnd.github+json"}, timeout=45)
    response.raise_for_status()
    release = response.json()
    asset = next((a for a in release.get("assets", []) if a.get("name", "").endswith("-data.tar.gz")), None)
    if not asset:
        raise RuntimeError("Aucune archive de données trouvée dans la dernière release OpenFootballBase.")
    archive = work / asset["name"]
    print(f"Source {release.get('tag_name')} : téléchargement de {asset['name']} ({asset.get('size', 0) // 1_000_000} Mo)")
    with requests.get(asset["browser_download_url"], stream=True, timeout=(30, 300)) as response:
        response.raise_for_status()
        with archive.open("wb") as target:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    target.write(chunk)
    return archive


def safe_extract_selected(archive: Path, work: Path):
    with tarfile.open(archive, "r:gz") as tar:
        manifest_member = next((m for m in tar.getmembers() if PurePosixPath(m.name).name == "manifest.json"), None)
        if manifest_member is None:
            raise RuntimeError("manifest.json absent de l'archive de données.")
        manifest_file = tar.extractfile(manifest_member)
        manifest = json.load(manifest_file)

        season_info = manifest.get("seasons", {}).get(SEASON)
        if not season_info:
            available = ", ".join(manifest.get("seasons", {}).keys())
            raise RuntimeError(f"Saison {SEASON} absente. Saisons disponibles : {available}")

        selected = {"squad": season_info["files"]["squad"]["path"]}
        if season_info.get("files", {}).get("club_season", {}).get("path"):
            selected["club_season"] = season_info["files"]["club_season"]["path"]
        tables = manifest.get("tables", {})
        for table in ("club", "competition", "player_rating", "player_value"):
            if table in tables:
                selected[table] = tables[table]["path"]

        extracted = {}
        members = tar.getmembers()
        for table_name, relative in selected.items():
            wanted = PurePosixPath(relative)
            member = next((m for m in members if PurePosixPath(m.name) == wanted or PurePosixPath(m.name).as_posix().endswith("/" + wanted.as_posix())), None)
            if member is None or not member.isfile():
                if table_name == "squad":
                    raise RuntimeError(f"Fichier d'effectifs absent : {relative}")
                print(f"Table optionnelle absente : {relative}")
                continue
            if wanted.is_absolute() or ".." in wanted.parts:
                raise RuntimeError(f"Chemin de fichier non sûr : {relative}")
            target = work.joinpath(*wanted.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            with target.open("wb") as destination:
                shutil.copyfileobj(source, destination)
            extracted[table_name] = target

    return extracted, season_info


def sql_path(path: Path) -> str:
    return "'" + str(path.resolve()).replace("\\", "/").replace("'", "''") + "'"


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    print(f"Fichier de sortie : {OUT}")
    with tempfile.TemporaryDirectory(prefix="sm27-import-") as temp:
        work = Path(temp)
        archive = get_release_asset(work)
        files, season_info = safe_extract_selected(archive, work)

        squad_path = files["squad"]
        con = duckdb.connect(database=":memory:")
        squad_sql = sql_path(squad_path)

        joins = []
        select_extra = [
            "NULL::VARCHAR AS club",
            "NULL::VARCHAR AS club_logo",
            "NULL::VARCHAR AS league",
            "NULL::INTEGER AS overall",
            "NULL::VARCHAR AS rating_tier",
            "NULL::INTEGER AS age",
            "NULL::DOUBLE AS market_value_eur",
            "NULL::DOUBLE AS market_value_millions",
            "NULL::INTEGER AS value_index",
        ]

        if "club" in files:
            p = sql_path(files["club"])
            joins.append(f"LEFT JOIN read_parquet({p}) c ON c.wikipedia_title = s.club")
            select_extra[0] = "coalesce(nullif(c.name_fr, ''), nullif(c.name_en, ''), s.club) AS club"
            select_extra[1] = "c.logo_commons_url AS club_logo"
        if "competition" in files:
            p = sql_path(files["competition"])
            joins.append(f"LEFT JOIN read_parquet({p}) cp ON cp.code = s.competition")
            select_extra[2] = "coalesce(nullif(cp.name_fr, ''), nullif(cp.name_en, ''), s.competition) AS league"

        player_key = "coalesce(s.player_qid, 'name:' || s.player)"
        if "player_rating" in files:
            p = sql_path(files["player_rating"])
            joins.append(f"LEFT JOIN read_parquet({p}) r ON {player_key} = coalesce(r.player_qid, 'name:' || r.player)")
            select_extra[3] = "r.rating AS overall"
            select_extra[4] = "r.tier AS rating_tier"
        if "player_value" in files:
            p = sql_path(files["player_value"])
            joins.append(f"LEFT JOIN read_parquet({p}) v ON {player_key} = coalesce(v.player_qid, 'name:' || v.player) AND v.season = '{SEASON}'")
            select_extra[5] = "try_cast(v.age AS INTEGER) AS age"
            select_extra[6] = "try_cast(v.value_eur AS DOUBLE) AS market_value_eur"
            select_extra[7] = "round(try_cast(v.value_eur AS DOUBLE) / 1000000, 2) AS market_value_millions"
            select_extra[8] = "try_cast(v.value_index AS INTEGER) AS value_index"

        query = f"""
        SELECT
            s.player AS name,
            s.player_qid,
            s.club AS club_source_name,
            {select_extra[0]},
            {select_extra[1]},
            {select_extra[2]},
            s.competition AS competition_code,
            s.position,
            s.nationality,
            s.nat_flag AS nationality_flag,
            try_cast(s.shirt_number AS INTEGER) AS shirt_number,
            {select_extra[3]},
            {select_extra[4]},
            {select_extra[5]},
            {select_extra[6]},
            {select_extra[7]},
            {select_extra[8]},
            s.stint,
            s.confidence,
            '{SEASON}' AS season,
            'OpenFootballBase' AS data_source,
            'CC BY-SA 4.0' AS data_license,
            '{SOURCE_URL}' AS source_url
        FROM read_parquet({squad_sql}) s
        {' '.join(joins)}
        WHERE s.player IS NOT NULL AND trim(s.player) <> ''
        ORDER BY s.player, s.club
        """
        rows = con.execute(query).fetchall()
        columns = [d[0] for d in con.description]
        players = [dict(zip(columns, row)) for row in rows]
        if not players:
            raise RuntimeError("L'import a renvoyé zéro joueur : le fichier JSON vide ne sera pas publié.")
        with OUT.open("w", encoding="utf-8") as f:
            json.dump(players, f, ensure_ascii=False, separators=(",", ":"), default=str)
        size = OUT.stat().st_size
        print(f"Import terminé : {len(players)} entrées joueur/club pour {SEASON}.")
        print(f"Fichier écrit : {OUT} ({size} octets).")
        if size <= 3:
            raise RuntimeError(f"Le fichier généré est anormalement petit : {size} octets.")
        if "club_season" in files:
            club_season_sql = sql_path(files["club_season"])
            club_joins = []
            club_select = [
                "cs.competition AS competition_code",
                "cs.club AS club_source_name",
                "try_cast(cs.players AS INTEGER) AS listed_player_count",
                "cs.known_gap_reason",
                "cs.source_title",
                "cs.source_revid",
                "cs.source_lang",
                "NULL::VARCHAR AS club",
                "NULL::VARCHAR AS club_logo",
                "NULL::VARCHAR AS league",
                "NULL::VARCHAR AS country_code",
                "NULL::INTEGER AS competition_level",
            ]
            if "club" in files:
                p = sql_path(files["club"])
                club_joins.append(f"LEFT JOIN read_parquet({p}) c ON c.wikipedia_title = cs.club")
                club_select[7] = "coalesce(nullif(c.name_fr, ''), nullif(c.name_en, ''), cs.club) AS club"
                club_select[8] = "c.logo_commons_url AS club_logo"
            if "competition" in files:
                p = sql_path(files["competition"])
                club_joins.append(f"LEFT JOIN read_parquet({p}) cp ON cp.code = cs.competition")
                club_select[9] = "coalesce(nullif(cp.name_fr, ''), nullif(cp.name_en, ''), cs.competition) AS league"
                club_select[10] = "cp.country_code AS country_code"
                club_select[11] = "try_cast(cp.level AS INTEGER) AS competition_level"
            club_query = f"""
            SELECT {", ".join(club_select)}
            FROM read_parquet({club_season_sql}) cs
            {" ".join(club_joins)}
            ORDER BY league, club
            """
            club_rows = con.execute(club_query).fetchall()
            club_columns = [d[0] for d in con.description]
            club_seasons = [dict(zip(club_columns, row)) for row in club_rows]
            club_out = ROOT_DIR / "data" / "club_seasons.json"
            with club_out.open("w", encoding="utf-8") as f:
                json.dump(club_seasons, f, ensure_ascii=False, separators=(",", ":"), default=str)
            print(f"Couverture clubs : {len(club_seasons)} clubs-saisons écrits dans {club_out} ({club_out.stat().st_size} octets).")
        else:
            print("ATTENTION : table club_season absente ; les indicateurs de couverture des clubs ne seront pas disponibles.")

        print("Attribution des données : OpenFootballBase, Wikipedia CC BY-SA 4.0 et Wikidata CC0.")
        con.close()


if __name__ == "__main__":
    main()
