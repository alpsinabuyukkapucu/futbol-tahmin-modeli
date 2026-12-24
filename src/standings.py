"""Puan durumu, son maç sonuçları ve gelecek fikstür sorgulama yardımcıları."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from src.config import DB_PATH, INTERNATIONAL_CODES
from src.database import get_connection

STANDINGS_COLUMNS = [
    "Sıra",
    "Takım",
    "O",
    "G",
    "B",
    "M",
    "AG",
    "YG",
    "AV",
    "P",
    "Son 5",
    "İç Saha (G-B-M)",
    "Dış Saha (G-B-M)",
]

RECENT_RESULTS_COLUMNS = [
    "match_date",
    "league_code",
    "season",
    "home_team",
    "score",
    "away_team",
    "ht_score",
    "result",
]

UPCOMING_FIXTURES_COLUMNS = [
    "league_code",
    "season",
    "match_date",
    "match_time",
    "gameweek",
    "home_team",
    "away_team",
    "status",
    "source",
]


def _season_sort_key(season: str) -> tuple[int, str]:
    """'2026-2027', '2026-27' ve '2025' gibi sezon stringlerini kronolojik sıralar."""
    s = str(season).strip()
    year_part = s.split("-")[0]
    try:
        return (int(year_part), s)
    except ValueError:
        return (0, s)


def get_available_seasons(matches_df: pd.DataFrame, league_code: str) -> list[str]:
    """Verilen lig için mevcut sezonları en yeniden eskiye döndürür."""
    if matches_df is None or matches_df.empty or not league_code:
        return []
    sub = matches_df.loc[matches_df["league_code"] == league_code, "season"].dropna().astype(str)
    seasons = sorted(sub.unique().tolist(), key=_season_sort_key, reverse=True)
    return seasons


def compute_standings(
    matches_df: pd.DataFrame,
    league_code: str,
    season: Optional[str] = None,
) -> pd.DataFrame:
    """Seçilen lig ve sezon için maç sonuçlarından tam puan durumu tablosu üretir.

    Uluslararası turnuvalarda (`CL`, `EL`, `CONF`, `CWC`) da mevcut sezonun oynanan
    maçlarından birleşik lig/grup puan tablosu oluşturur.
    """
    if matches_df is None or matches_df.empty or not league_code:
        return pd.DataFrame(columns=STANDINGS_COLUMNS)

    available = get_available_seasons(matches_df, league_code)
    if not available:
        return pd.DataFrame(columns=STANDINGS_COLUMNS)

    target_season = season if season is not None else available[0]
    df = matches_df[
        (matches_df["league_code"] == league_code)
        & (matches_df["season"].astype(str) == str(target_season))
        & (matches_df["home_goals"].notna())
        & (matches_df["away_goals"].notna())
    ].copy()

    if df.empty:
        return pd.DataFrame(columns=STANDINGS_COLUMNS)

    # Kronolojik sırala (Son 5 form hesabı için)
    df = df.sort_values(["match_date", "home_team", "away_team"], ascending=True)

    # Uluslararası turnuvalarda takım adı eşleşme tutarlılığı korunarak birleşik tablo
    stats: dict[str, dict] = {}

    def _ensure_team(name: str) -> dict:
        if name not in stats:
            stats[name] = {
                "team": name,
                "played": 0,
                "w": 0,
                "d": 0,
                "l": 0,
                "gf": 0,
                "ga": 0,
                "pts": 0,
                "hw": 0,
                "hd": 0,
                "hl": 0,
                "aw": 0,
                "ad": 0,
                "al": 0,
                "form": [],
            }
        return stats[name]

    for row in df.itertuples(index=False):
        home = str(row.home_team)
        away = str(row.away_team)
        hg = int(row.home_goals)
        ag = int(row.away_goals)

        hs = _ensure_team(home)
        as_ = _ensure_team(away)

        hs["played"] += 1
        as_["played"] += 1
        hs["gf"] += hg
        hs["ga"] += ag
        as_["gf"] += ag
        as_["ga"] += hg

        if hg > ag:
            hs["w"] += 1
            hs["hw"] += 1
            hs["pts"] += 3
            hs["form"].append("G")

            as_["l"] += 1
            as_["al"] += 1
            as_["form"].append("M")
        elif hg < ag:
            as_["w"] += 1
            as_["aw"] += 1
            as_["pts"] += 3
            as_["form"].append("G")

            hs["l"] += 1
            hs["hl"] += 1
            hs["form"].append("M")
        else:
            hs["d"] += 1
            hs["hd"] += 1
            hs["pts"] += 1
            hs["form"].append("B")

            as_["d"] += 1
            as_["ad"] += 1
            as_["pts"] += 1
            as_["form"].append("B")

    rows = []
    for st in stats.values():
        gd = st["gf"] - st["ga"]
        # Son 5 maç: eskiden yeniye (en sağdaki en son oynanan maç)
        last_5 = " ".join(st["form"][-5:])
        rows.append(
            {
                "Takım": st["team"],
                "O": st["played"],
                "G": st["w"],
                "B": st["d"],
                "M": st["l"],
                "AG": st["gf"],
                "YG": st["ga"],
                "AV": gd,
                "P": st["pts"],
                "Son 5": last_5,
                "İç Saha (G-B-M)": f"{st['hw']}-{st['hd']}-{st['hl']}",
                "Dış Saha (G-B-M)": f"{st['aw']}-{st['ad']}-{st['al']}",
            }
        )

    out = pd.DataFrame(rows)
    out = out.sort_values(
        by=["P", "AV", "AG", "Takım"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    out.insert(0, "Sıra", range(1, len(out) + 1))

    # Not: INTERNATIONAL_CODES için de aynı temiz tablo formatı döndürülür
    _ = league_code in INTERNATIONAL_CODES
    return out[STANDINGS_COLUMNS]


def _format_score(home_g, away_g) -> str:
    if pd.isna(home_g) or pd.isna(away_g):
        return "-"
    return f"{int(home_g)} - {int(away_g)}"


def get_recent_results(
    matches_df: pd.DataFrame,
    league_code: Optional[str] = None,
    season: Optional[str] = None,
    team_name: Optional[str] = None,
    limit: int = 30,
) -> pd.DataFrame:
    """En güncel maç sonuçlarını döndürür."""
    if matches_df is None or matches_df.empty:
        return pd.DataFrame(columns=RECENT_RESULTS_COLUMNS)

    df = matches_df[
        matches_df["home_goals"].notna() & matches_df["away_goals"].notna()
    ].copy()

    if league_code:
        df = df[df["league_code"] == league_code]
    if season:
        df = df[df["season"].astype(str) == str(season)]
    if team_name:
        df = df[(df["home_team"] == team_name) | (df["away_team"] == team_name)]

    if df.empty:
        return pd.DataFrame(columns=RECENT_RESULTS_COLUMNS)

    df = df.sort_values(
        by=["match_date", "home_team", "away_team"],
        ascending=[False, True, True],
    ).head(max(int(limit), 0))

    has_ht = "ht_home_goals" in df.columns and "ht_away_goals" in df.columns
    ht_scores = (
        [_format_score(h, a) for h, a in zip(df["ht_home_goals"], df["ht_away_goals"])]
        if has_ht
        else ["-"] * len(df)
    )

    scores = [_format_score(h, a) for h, a in zip(df["home_goals"], df["away_goals"])]

    if "result" in df.columns:
        results = [
            str(r).strip().upper() if pd.notna(r) and str(r).strip() else ("H" if int(h) > int(a) else ("A" if int(a) > int(h) else "D"))
            for r, h, a in zip(df["result"], df["home_goals"], df["away_goals"])
        ]
    else:
        results = [
            "H" if int(h) > int(a) else ("A" if int(a) > int(h) else "D")
            for h, a in zip(df["home_goals"], df["away_goals"])
        ]

    out = pd.DataFrame(
        {
            "match_date": df["match_date"].astype(str).values,
            "league_code": df["league_code"].astype(str).values,
            "season": df["season"].astype(str).values,
            "home_team": df["home_team"].astype(str).values,
            "score": scores,
            "away_team": df["away_team"].astype(str).values,
            "ht_score": ht_scores,
            "result": results,
        }
    )
    return out[RECENT_RESULTS_COLUMNS]


def get_upcoming_fixtures(
    league_code: Optional[str] = None,
    team_name: Optional[str] = None,
    limit: int = 50,
    min_date: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> pd.DataFrame:
    """`fixtures` tablosundan gelecek maç fikstürünü döndürür."""
    if not Path(db_path).exists():
        return pd.DataFrame(columns=UPCOMING_FIXTURES_COLUMNS)

    with get_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fixtures'"
        ).fetchone()
        if not exists:
            return pd.DataFrame(columns=UPCOMING_FIXTURES_COLUMNS)

        clauses: list[str] = []
        params: list = []

        if league_code:
            clauses.append("league_code = ?")
            params.append(league_code)
        if team_name:
            clauses.append("(home_team = ? OR away_team = ?)")
            params.extend([team_name, team_name])
        if min_date:
            clauses.append("match_date >= ?")
            params.append(min_date)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT
                league_code,
                season,
                match_date,
                match_time,
                gameweek,
                home_team,
                away_team,
                status,
                source
            FROM fixtures
            {where_sql}
            ORDER BY match_date ASC, COALESCE(match_time, '99:99') ASC, COALESCE(gameweek, 999) ASC, home_team ASC
            LIMIT ?
        """
        params.append(max(int(limit), 0))
        df = pd.read_sql_query(query, conn, params=params)

    if df.empty:
        return pd.DataFrame(columns=UPCOMING_FIXTURES_COLUMNS)
    return df[UPCOMING_FIXTURES_COLUMNS]
