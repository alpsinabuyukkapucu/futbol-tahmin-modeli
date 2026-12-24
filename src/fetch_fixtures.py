"""2026/27 güncel gelecek maç fikstürlerini oladeeayo/open-matchday deposundan
indirip SQLite veritabanındaki `fixtures` tablosuna kaydeder.

Kullanım:
    python -u -m src.fetch_fixtures
"""

from __future__ import annotations

import datetime as dt
import io
from pathlib import Path
import sys
from typing import Optional

import pandas as pd
import requests

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DB_PATH, RAW_DIR
from src.database import get_connection, init_db
from src.fetch_recent_2627 import (
    OM_BASE,
    OM_LEAGUE_MAP,
    OM_UEFA_MAP,
    _load_domestic_teams_and_max_dates,
    _load_intl_team_map,
    _resolve_domestic_team,
    _resolve_uefa_team,
    _to_int,
)

FIXTURE_SOURCE = "open-matchday/2627-fixtures"
DEFAULT_MIN_DATE = dt.date.today().isoformat()


def init_fixtures_table(db_path: Path = DB_PATH) -> None:
    """`fixtures` tablosunu ve gerekli indeksleri oluşturur."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS fixtures (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                league_code TEXT NOT NULL,
                season TEXT NOT NULL,
                match_date TEXT NOT NULL,
                match_time TEXT,
                gameweek INTEGER,
                home_team TEXT NOT NULL,
                away_team TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'scheduled',
                source TEXT NOT NULL,
                UNIQUE(league_code, match_date, home_team, away_team)
            );

            CREATE INDEX IF NOT EXISTS idx_fixtures_league_date
                ON fixtures(league_code, match_date);
            CREATE INDEX IF NOT EXISTS idx_fixtures_home_team
                ON fixtures(home_team);
            CREATE INDEX IF NOT EXISTS idx_fixtures_away_team
                ON fixtures(away_team);
            """
        )
        conn.commit()


def upsert_fixtures(rows: list[dict], db_path: Path = DB_PATH) -> int:
    """Fikstür kayıtlarını çakışma olmadan ekler / günceller."""
    if not rows:
        return 0
    with get_connection(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO fixtures (
                league_code, season, match_date, match_time, gameweek,
                home_team, away_team, status, source
            )
            VALUES (
                :league_code, :season, :match_date, :match_time, :gameweek,
                :home_team, :away_team, :status, :source
            )
            ON CONFLICT(league_code, match_date, home_team, away_team) DO UPDATE SET
                season = excluded.season,
                match_time = COALESCE(excluded.match_time, fixtures.match_time),
                gameweek = COALESCE(excluded.gameweek, fixtures.gameweek),
                status = excluded.status,
                source = excluded.source;
            """,
            rows,
        )
        conn.commit()
    return len(rows)


def _download_fixtures_csv(folder: str, dest: Path) -> Optional[pd.DataFrame]:
    url = f"{OM_BASE}/{folder}/fixtures_2627.csv"
    try:
        r = requests.get(url, timeout=20)
        if r.status_code != 200 or len(r.text.strip()) < 20:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(r.text, encoding="utf-8")
        return pd.read_csv(io.StringIO(r.text), low_memory=False)
    except Exception:
        return None


def _clean_time(val) -> Optional[str]:
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return None
    return s[:5] if len(s) >= 5 and ":" in s else s


def fetch_and_store_fixtures(
    min_date: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> dict[str, int]:
    """Tüm yerel ligler ve UEFA kupaları için gelecek fikstürleri indirir ve kaydeder."""
    if not min_date:
        min_date = dt.date.today().isoformat()

    init_db(db_path)
    init_fixtures_table(db_path)

    domestic_teams, global_dom_map, _ = _load_domestic_teams_and_max_dates()
    intl_map = _load_intl_team_map()

    # Halihazırda oynanmış maçları yükle (aynı gün oynanıp biten maçlar fikstürde mükerrer kalmasın)
    with get_connection(db_path) as conn:
        played_keys = {
            (str(r[0]), str(r[1]), str(r[2]), str(r[3]))
            for r in conn.execute(
                """
                SELECT league_code, match_date, home_team, away_team
                FROM matches
                WHERE match_date >= ? AND home_goals IS NOT NULL AND away_goals IS NOT NULL
                """,
                (min_date,),
            ).fetchall()
        }
        # Geçmişte kalmış eski fikstür satırlarını temizle
        conn.execute(
            "DELETE FROM fixtures WHERE source = ? AND match_date < ?",
            (FIXTURE_SOURCE, min_date),
        )
        conn.commit()

    counts: dict[str, int] = {}
    any_downloaded = False
    print(f"2026/27 gelecek fikstürler indiriliyor (>= {min_date})...\n", flush=True)

    # 1) Yerel ligler (18 lig)
    for folder, lg_code, ctry in OM_LEAGUE_MAP:
        df = _download_fixtures_csv(
            folder,
            RAW_DIR / "open_matchday" / f"{lg_code}_fixtures_2627.csv",
        )
        if df is None or df.empty:
            counts[lg_code] = 0
            print(f"  {lg_code:4s} | fikstür alınamadı (mevcut kayıtlar korundu)", flush=True)
            continue
        any_downloaded = True

        records: list[dict] = []
        for row in df.to_dict(orient="records"):
            d_str = str(row.get("date", "")).strip()[:10]
            if not d_str or d_str.lower() == "nan" or d_str < min_date:
                continue
            raw_home = str(row.get("home", "")).strip()
            raw_away = str(row.get("away", "")).strip()
            if not raw_home or not raw_away or raw_home.lower() == "nan" or raw_away.lower() == "nan":
                continue

            home = _resolve_domestic_team(raw_home, lg_code, ctry, domestic_teams, intl_map)
            away = _resolve_domestic_team(raw_away, lg_code, ctry, domestic_teams, intl_map)
            if (lg_code, d_str, home, away) in played_keys:
                continue

            records.append(
                {
                    "league_code": lg_code,
                    "season": "2026-2027",
                    "match_date": d_str,
                    "match_time": _clean_time(row.get("time")),
                    "gameweek": _to_int(row.get("gw")),
                    "home_team": home,
                    "away_team": away,
                    "status": "scheduled",
                    "source": FIXTURE_SOURCE,
                }
            )

        with get_connection(db_path) as conn:
            conn.execute(
                "DELETE FROM fixtures WHERE source = ? AND league_code = ?",
                (FIXTURE_SOURCE, lg_code),
            )
            conn.commit()
        added = upsert_fixtures(records, db_path=db_path)
        counts[lg_code] = added
        first_d = min((r["match_date"] for r in records), default="-")
        last_d = max((r["match_date"] for r in records), default="-")
        print(f"  {lg_code:4s} | {added:4d} fikstür ({first_d} .. {last_d})", flush=True)

    # 2) UEFA Avrupa Kupaları (CL, EL, CONF)
    print("\nUEFA 2026/27 gelecek fikstürler indiriliyor...\n", flush=True)
    for folder, comp_code in OM_UEFA_MAP:
        df = _download_fixtures_csv(
            folder,
            RAW_DIR / "open_matchday" / f"{comp_code}_fixtures_2627.csv",
        )
        if df is None or df.empty:
            counts[comp_code] = 0
            print(f"  {comp_code:4s} | fikstür alınamadı (mevcut kayıtlar korundu)", flush=True)
            continue
        any_downloaded = True

        records = []
        for row in df.to_dict(orient="records"):
            d_str = str(row.get("date", "")).strip()[:10]
            if not d_str or d_str.lower() == "nan" or d_str < min_date:
                continue
            raw_home = str(row.get("home", "")).strip()
            raw_away = str(row.get("away", "")).strip()
            if not raw_home or not raw_away or raw_home.lower() == "nan" or raw_away.lower() == "nan":
                continue

            home = _resolve_uefa_team(raw_home, domestic_teams, global_dom_map, intl_map)
            away = _resolve_uefa_team(raw_away, domestic_teams, global_dom_map, intl_map)
            if (comp_code, d_str, home, away) in played_keys:
                continue

            records.append(
                {
                    "league_code": comp_code,
                    "season": "2026-27",
                    "match_date": d_str,
                    "match_time": _clean_time(row.get("time")),
                    "gameweek": _to_int(row.get("gw")),
                    "home_team": home,
                    "away_team": away,
                    "status": "scheduled",
                    "source": FIXTURE_SOURCE,
                }
            )

        with get_connection(db_path) as conn:
            conn.execute(
                "DELETE FROM fixtures WHERE source = ? AND league_code = ?",
                (FIXTURE_SOURCE, comp_code),
            )
            conn.commit()
        added = upsert_fixtures(records, db_path=db_path)
        counts[comp_code] = added
        first_d = min((r["match_date"] for r in records), default="-")
        last_d = max((r["match_date"] for r in records), default="-")
        print(f"  {comp_code:4s} | {added:4d} fikstür ({first_d} .. {last_d})", flush=True)

    if not any_downloaded:
        raise SystemExit("Hata: Ağ bağlantısı kurulamadığı için hiçbir fikstür indirilemedi.")

    with get_connection(db_path) as conn:
        total_db = conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0]
    print(f"\nToplam kaydedilen fikstür (işlenen): {sum(counts.values()):,}")
    print(f"Veritabanındaki toplam `fixtures` satır sayısı: {total_db:,}")
    return counts


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    fetch_and_store_fixtures(min_date=DEFAULT_MIN_DATE)


if __name__ == "__main__":
    main()
