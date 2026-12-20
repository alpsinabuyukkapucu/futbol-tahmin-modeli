"""UEFA Şampiyonlar Ligi, Avrupa Ligi, Konferans Ligi ve FIFA Dünya Kulüpler Kupası
verilerini openfootball depolarından indirip SQLite veritabanına ekler.

Kullanım:
    python -m src.fetch_international
    python -m src.fetch_international --refresh
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Optional

import requests

from src.config import COUNTRY_TO_LEAGUE_CODE, DOMESTIC_LEAGUE_CODES, RAW_DIR
from src.database import get_connection, get_db_summary, init_db, upsert_matches
from src.team_matcher import match_team_name

CL_BASE_RAW = "https://raw.githubusercontent.com/openfootball/champions-league/master"
CL_TREE_API = "https://api.github.com/repos/openfootball/champions-league/git/trees/master?recursive=1"
CWC_BASE_RAW = "https://raw.githubusercontent.com/openfootball/club-worldcup/master"
CWC_TREE_API = "https://api.github.com/repos/openfootball/club-worldcup/git/trees/master?recursive=1"

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Tarih satırı: "  Tue Sep 17 2024" veya "  Wed Sep 18"
DATE_RE = re.compile(
    r"^\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Za-z]{3})\s+(\d{1,2})(?:\s+(\d{4}))?\s*$"
)
# Maç satırı: "[18:45] Team A (ENG)  v  Team B (ESP)   2-1 (1-0)" veya "4-3 pen. 1-1 a.e.t. (1-1, 0-1)"
MATCH_RE = re.compile(
    r"^\s*(?:\d{1,2}:\d{2}\s+)?(.+?)\s+v\s+(.+?)\s{2,}(.+?)\s*$"
)
TEAM_COUNTRY_RE = re.compile(r"^(.+?)\s*\(([A-Z]{3})\)\s*$")
SCORE_PAIR_RE = re.compile(r"(\d+)-(\d+)")


def _download_text(url: str, dest: Path, refresh: bool = False) -> Optional[str]:
    if dest.exists() and not refresh and dest.stat().st_size > 50:
        return dest.read_text(encoding="utf-8", errors="replace")
    try:
        resp = requests.get(url, timeout=20)
        if resp.status_code == 200 and len(resp.text) > 20:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(resp.text, encoding="utf-8")
            return resp.text
    except requests.RequestException:
        pass
    return None


def _parse_score(score_text: str) -> tuple[Optional[int], Optional[int], Optional[int], Optional[int]]:
    """Skor metninden (home_goals, away_goals, ht_home, ht_away) döndürür.

    Penaltı atışlarıyla biten maçlarda (ör. '4-3 pen. 1-1 a.e.t. (1-1, 0-1)')
    Elo standardı gereği beraberlik skoru (1-1) alınır.
    """
    st = score_text.strip()
    if not st or st.startswith("-") or "awarded" in st.lower():
        return None, None, None, None

    # Penaltı varsa penaltıdan sonraki asıl maç skorunu kullan
    pen_split = re.search(r"pen\.\s+(\d+)-(\d+)", st, flags=re.IGNORECASE)
    if pen_split:
        hg, ag = int(pen_split.group(1)), int(pen_split.group(2))
    else:
        first_pair = SCORE_PAIR_RE.match(st)
        if not first_pair:
            return None, None, None, None
        hg, ag = int(first_pair.group(1)), int(first_pair.group(2))

    ht_h = ht_a = None
    paren = re.search(r"\(([^)]+)\)", st)
    if paren:
        inner = paren.group(1)
        # a.e.t. durumunda parantez içi "(90dk, devre)" biçimindedir
        parts = [p.strip() for p in inner.split(",")]
        ht_candidate = parts[-1]
        hm = SCORE_PAIR_RE.search(ht_candidate)
        if hm:
            ht_h, ht_a = int(hm.group(1)), int(hm.group(2))

    return hg, ag, ht_h, ht_a


def _split_team_country(raw: str) -> tuple[str, str]:
    m = TEAM_COUNTRY_RE.match(raw.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return raw.strip(), ""


def _load_domestic_teams() -> dict[str, list[str]]:
    by_league: dict[str, set[str]] = {}
    placeholders = ",".join("?" for _ in DOMESTIC_LEAGUE_CODES)
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT DISTINCT league_code, home_team FROM matches WHERE league_code IN ({placeholders})
            UNION
            SELECT DISTINCT league_code, away_team FROM matches WHERE league_code IN ({placeholders})
            """,
            list(DOMESTIC_LEAGUE_CODES) + list(DOMESTIC_LEAGUE_CODES),
        ).fetchall()
    for lg, tm in rows:
        by_league.setdefault(lg, set()).add(tm)
    return {lg: sorted(tms) for lg, tms in by_league.items()}


def parse_openfootball_txt(
    text: str,
    comp_code: str,
    season_label: str,
    default_year: int,
    domestic_teams: dict[str, list[str]],
    unmatched_tracked: set[tuple[str, str]],
) -> list[dict]:
    records: list[dict] = []
    cur_year = default_year
    cur_month = None
    cur_date: Optional[str] = None

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.lstrip().startswith(("#", "=", "▪")):
            continue

        dm = DATE_RE.match(line)
        if dm:
            mon_str = dm.group(1).lower()
            day = int(dm.group(2))
            yr_str = dm.group(3)
            mon = MONTHS.get(mon_str)
            if mon is None:
                continue
            if yr_str:
                cur_year = int(yr_str)
            elif "-" in season_label and cur_month is not None and cur_month >= 7 and mon <= 6:
                cur_year += 1
            cur_month = mon
            cur_date = f"{cur_year:04d}-{mon:02d}-{day:02d}"
            continue

        if not cur_date:
            continue

        mm = MATCH_RE.match(line)
        if not mm:
            continue

        home_raw, away_raw, score_raw = mm.group(1), mm.group(2), mm.group(3)
        hg, ag, ht_h, ht_a = _parse_score(score_raw)
        if hg is None or ag is None:
            continue

        h_name, h_ctry = _split_team_country(home_raw)
        a_name, a_ctry = _split_team_country(away_raw)

        h_lg = COUNTRY_TO_LEAGUE_CODE.get(h_ctry)
        a_lg = COUNTRY_TO_LEAGUE_CODE.get(a_ctry)

        h_final, h_matched = match_team_name(h_name, h_ctry, h_lg, domestic_teams)
        a_final, a_matched = match_team_name(a_name, a_ctry, a_lg, domestic_teams)

        if h_lg and h_lg in domestic_teams and not h_matched:
            unmatched_tracked.add((h_lg, f"{h_name} ({h_ctry})"))
        if a_lg and a_lg in domestic_teams and not a_matched:
            unmatched_tracked.add((a_lg, f"{a_name} ({a_ctry})"))

        res = "H" if hg > ag else ("A" if ag > hg else "D")

        records.append(
            {
                "league_code": comp_code,
                "season": season_label,
                "match_date": cur_date,
                "home_team": h_final,
                "away_team": a_final,
                "home_goals": hg,
                "away_goals": ag,
                "result": res,
                "ht_home_goals": ht_h,
                "ht_away_goals": ht_a,
                "home_shots": None,
                "away_shots": None,
                "home_shots_target": None,
                "away_shots_target": None,
                "home_odds": None,
                "draw_odds": None,
                "away_odds": None,
                "home_elo": None,
                "away_elo": None,
                "source": "openfootball",
            }
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="UEFA ve FIFA Kulüpler Kupası verilerini indir.")
    parser.add_argument("--refresh", action="store_true", help="Tüm dosyaları yeniden indir.")
    args = parser.parse_args()

    init_db()
    domestic_teams = _load_domestic_teams()
    if not domestic_teams:
        print("Uyarı: Önce yerel lig verilerini `python -m src.fetch_data` ile indirin.")
        return

    # Temiz yeniden aktarım (eski tarih/isim kayıtları kalmasın)
    with get_connection() as conn:
        conn.execute("DELETE FROM matches WHERE source = 'openfootball'")
        conn.commit()

    unmatched_tracked: set[tuple[str, str]] = set()
    totals = {"CL": 0, "EL": 0, "CONF": 0, "CWC": 0}

    # 1) UEFA Şampiyonlar Ligi / Avrupa Ligi / Konferans Ligi
    print("UEFA turnuva dosya listesi alınıyor...", flush=True)
    cl_tree = requests.get(CL_TREE_API, timeout=20).json()
    cl_paths = [x["path"] for x in cl_tree.get("tree", []) if x["path"].endswith(".txt")]

    for rel_path in sorted(cl_paths):
        parts = rel_path.split("/")
        if len(parts) != 2:
            continue
        season_folder, fname = parts
        if fname.startswith("cl"):
            comp = "CL"
        elif fname.startswith("el"):
            comp = "EL"
        elif fname.startswith("conf"):
            comp = "CONF"
        else:
            continue

        yr_match = re.match(r"(\d{4})", season_folder)
        if not yr_match:
            continue
        default_yr = int(yr_match.group(1))
        if default_yr < 2010:
            continue

        text = _download_text(f"{CL_BASE_RAW}/{rel_path}", RAW_DIR / "uefa" / rel_path, refresh=args.refresh)
        if not text:
            continue
        recs = parse_openfootball_txt(text, comp, season_folder, default_yr, domestic_teams, unmatched_tracked)
        totals[comp] += upsert_matches(recs)
        print(f"  {comp:4s} | {rel_path:22s} -> {len(recs):4d} maç", flush=True)

    # 2) FIFA Dünya Kulüpler Kupası (2010+)
    print("\nFIFA Dünya Kulüpler Kupası dosya listesi alınıyor...", flush=True)
    cwc_tree = requests.get(CWC_TREE_API, timeout=20).json()
    cwc_paths = [
        x["path"] for x in cwc_tree.get("tree", [])
        if x["path"].endswith("clubworldcup.txt") and not x["path"].startswith("more/")
    ]

    for rel_path in sorted(cwc_paths):
        yr_str = rel_path.split("/")[0]
        if not yr_str.isdigit() or int(yr_str) < 2010:
            continue
        yr = int(yr_str)
        text = _download_text(f"{CWC_BASE_RAW}/{rel_path}", RAW_DIR / "cwc" / rel_path, refresh=args.refresh)
        if not text:
            continue
        recs = parse_openfootball_txt(text, "CWC", yr_str, yr, domestic_teams, unmatched_tracked)
        totals["CWC"] += upsert_matches(recs)
        print(f"  CWC  | {rel_path:22s} -> {len(recs):4d} maç", flush=True)

    print("\n--- Eklenen Uluslararası Turnuva Maçları ---")
    for k, v in totals.items():
        print(f"  {k:4s}: {v:,} maç")

    if unmatched_tracked:
        print(f"\nEşleşmeyen (incelenebilir) yerel lig takımı sayısı: {len(unmatched_tracked)}")
        for lg, name in sorted(unmatched_tracked)[:30]:
            print(f"  [{lg}] {name}")

    print("\n--- Güncel Veritabanı Özeti ---")
    print(get_db_summary().to_string(index=False))


if __name__ == "__main__":
    main()
