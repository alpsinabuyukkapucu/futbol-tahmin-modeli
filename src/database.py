"""SQLite veritabanı yönetimi."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

from src.config import ALL_LEAGUES, DATA_DIR, DB_PATH


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Tabloları oluşturur ve lig tanımlarını günceller."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS leagues (
                code TEXT PRIMARY KEY,
                country TEXT NOT NULL,
                name TEXT NOT NULL,
                uefa_rank INTEGER,
                source_type TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                league_code TEXT NOT NULL,
                season TEXT NOT NULL,
                match_date TEXT NOT NULL,
                home_team TEXT NOT NULL,
                away_team TEXT NOT NULL,
                home_goals INTEGER,
                away_goals INTEGER,
                result TEXT,
                ht_home_goals INTEGER,
                ht_away_goals INTEGER,
                home_shots INTEGER,
                away_shots INTEGER,
                home_shots_target INTEGER,
                away_shots_target INTEGER,
                home_odds REAL,
                draw_odds REAL,
                away_odds REAL,
                home_elo REAL,
                away_elo REAL,
                source TEXT NOT NULL,
                UNIQUE(league_code, match_date, home_team, away_team),
                FOREIGN KEY(league_code) REFERENCES leagues(code)
            );

            CREATE INDEX IF NOT EXISTS idx_matches_league_date
                ON matches(league_code, match_date);
            CREATE INDEX IF NOT EXISTS idx_matches_home_team
                ON matches(home_team);
            CREATE INDEX IF NOT EXISTS idx_matches_away_team
                ON matches(away_team);

            CREATE TABLE IF NOT EXISTS team_ratings (
                team_name TEXT NOT NULL,
                league_code TEXT NOT NULL,
                model_name TEXT NOT NULL,
                rating REAL NOT NULL,
                matches_played INTEGER NOT NULL,
                wins INTEGER NOT NULL,
                draws INTEGER NOT NULL,
                losses INTEGER NOT NULL,
                goals_for INTEGER NOT NULL,
                goals_against INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY(team_name, league_code, model_name)
            );
            """
        )

        conn.executemany(
            """
            INSERT INTO leagues (code, country, name, uefa_rank, source_type)
            VALUES (:code, :country, :name, :uefa_rank, :source_type)
            ON CONFLICT(code) DO UPDATE SET
                country = excluded.country,
                name = excluded.name,
                uefa_rank = excluded.uefa_rank,
                source_type = excluded.source_type;
            """,
            ALL_LEAGUES,
        )
        conn.commit()


def upsert_matches(rows: Iterable[dict], db_path: Path = DB_PATH) -> int:
    """Maç kayıtlarını çakışma olmadan ekler / günceller."""
    rows_list = list(rows)
    if not rows_list:
        return 0

    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO matches (
                league_code, season, match_date, home_team, away_team,
                home_goals, away_goals, result,
                ht_home_goals, ht_away_goals,
                home_shots, away_shots, home_shots_target, away_shots_target,
                home_odds, draw_odds, away_odds, home_elo, away_elo, source
            )
            VALUES (
                :league_code, :season, :match_date, :home_team, :away_team,
                :home_goals, :away_goals, :result,
                :ht_home_goals, :ht_away_goals,
                :home_shots, :away_shots, :home_shots_target, :away_shots_target,
                :home_odds, :draw_odds, :away_odds, :home_elo, :away_elo, :source
            )
            ON CONFLICT(league_code, match_date, home_team, away_team) DO UPDATE SET
                season = excluded.season,
                home_goals = excluded.home_goals,
                away_goals = excluded.away_goals,
                result = excluded.result,
                ht_home_goals = COALESCE(excluded.ht_home_goals, matches.ht_home_goals),
                ht_away_goals = COALESCE(excluded.ht_away_goals, matches.ht_away_goals),
                home_shots = COALESCE(excluded.home_shots, matches.home_shots),
                away_shots = COALESCE(excluded.away_shots, matches.away_shots),
                home_shots_target = COALESCE(excluded.home_shots_target, matches.home_shots_target),
                away_shots_target = COALESCE(excluded.away_shots_target, matches.away_shots_target),
                home_odds = COALESCE(excluded.home_odds, matches.home_odds),
                draw_odds = COALESCE(excluded.draw_odds, matches.draw_odds),
                away_odds = COALESCE(excluded.away_odds, matches.away_odds),
                home_elo = COALESCE(excluded.home_elo, matches.home_elo),
                away_elo = COALESCE(excluded.away_elo, matches.away_elo),
                source = excluded.source;
            """,
            rows_list,
        )
        conn.commit()
    return len(rows_list)


def load_matches_df(
    league_codes: list[str] | None = None,
    min_date: str | None = None,
    db_path: Path = DB_PATH,
) -> pd.DataFrame:
    """Maçları tarih sırasıyla DataFrame olarak döndürür."""
    query = """
        SELECT
            m.league_code,
            l.country,
            l.name AS league_name,
            m.season,
            m.match_date,
            m.home_team,
            m.away_team,
            m.home_goals,
            m.away_goals,
            m.result,
            m.ht_home_goals,
            m.ht_away_goals,
            m.home_shots,
            m.away_shots,
            m.home_shots_target,
            m.away_shots_target,
            m.home_odds,
            m.draw_odds,
            m.away_odds,
            m.home_elo,
            m.away_elo
        FROM matches m
        JOIN leagues l ON l.code = m.league_code
        WHERE m.home_goals IS NOT NULL AND m.away_goals IS NOT NULL
    """
    params: list = []
    if league_codes:
        placeholders = ",".join("?" for _ in league_codes)
        query += f" AND m.league_code IN ({placeholders})"
        params.extend(league_codes)
    if min_date:
        query += " AND m.match_date >= ?"
        params.append(min_date)

    query += " ORDER BY m.match_date ASC, m.id ASC"

    with get_connection(db_path) as conn:
        df = pd.read_sql_query(query, conn, params=params)
    return df


def get_db_summary(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Her lig için maç sayısı ve tarih aralığı özeti döndürür."""
    query = """
        SELECT
            l.uefa_rank AS "UEFA Sıra",
            l.country AS "Ülke",
            l.name AS "Lig",
            l.code AS "Kod",
            COUNT(m.id) AS "Maç Sayısı",
            MIN(m.match_date) AS "İlk Maç",
            MAX(m.match_date) AS "Son Maç"
        FROM leagues l
        LEFT JOIN matches m ON m.league_code = l.code
        GROUP BY l.code
        ORDER BY l.uefa_rank ASC;
    """
    with get_connection(db_path) as conn:
        return pd.read_sql_query(query, conn)


def save_ratings(ratings_df: pd.DataFrame, model_name: str, db_path: Path = DB_PATH) -> None:
    """Hesaplanan takım güçlerini veritabanına kaydeder."""
    if ratings_df.empty:
        return
    now_iso = pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    records = []
    for row in ratings_df.to_dict(orient="records"):
        records.append(
            {
                "team_name": row["team_name"],
                "league_code": row["league_code"],
                "model_name": model_name,
                "rating": float(row["rating"]),
                "matches_played": int(row["matches_played"]),
                "wins": int(row["wins"]),
                "draws": int(row["draws"]),
                "losses": int(row["losses"]),
                "goals_for": int(row["goals_for"]),
                "goals_against": int(row["goals_against"]),
                "updated_at": now_iso,
            }
        )

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM team_ratings WHERE model_name = ?", (model_name,))
        conn.executemany(
            """
            INSERT INTO team_ratings (
                team_name, league_code, model_name, rating,
                matches_played, wins, draws, losses,
                goals_for, goals_against, updated_at
            )
            VALUES (
                :team_name, :league_code, :model_name, :rating,
                :matches_played, :wins, :draws, :losses,
                :goals_for, :goals_against, :updated_at
            );
            """,
            records,
        )
        conn.commit()
