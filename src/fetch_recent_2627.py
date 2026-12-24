"""2026/27 güncel sezon maç sonuçlarını (Aralık 2026'ya kadar) oladeeayo/open-matchday
deposundan indirip SQLite veritabanına ekler.

Kullanım:
    python -m src.fetch_recent_2627
"""

from __future__ import annotations

import io
from pathlib import Path
import sys
from typing import Optional

import pandas as pd
import requests

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DOMESTIC_LEAGUE_CODES, RAW_DIR
from src.database import get_connection, get_db_summary, init_db, upsert_matches
from src.team_matcher import match_team_name, normalize_name, strip_tokens

OM_BASE = "https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data"

# open-matchday klasör adı -> bizim league_code eşleşmemiz
OM_LEAGUE_MAP: list[tuple[str, str, str]] = [
    ("ENG_1_premier-league", "E0", "ENG"),
    ("ITA_1_serie-a", "I1", "ITA"),
    ("ESP_1_la-liga", "SP1", "ESP"),
    ("GER_1_bundesliga", "D1", "GER"),
    ("FRA_1_ligue-1", "F1", "FRA"),
    ("POR_1_primeira-liga", "P1", "POR"),
    ("BEL_1_pro-league", "B1", "BEL"),
    ("NED_1_eredivisie", "N1", "NED"),
    ("TUR_1_super-lig", "T1", "TUR"),
    ("GRE_1_super-league", "G1", "GRE"),
    ("CZE_1_chance-liga", "CZE", "CZE"),
    ("DEN_1_superliga", "DNK", "DEN"),
    ("POL_1_ekstraklasa", "POL", "POL"),
    ("NOR_1_eliteserien", "NOR", "NOR"),
    ("ISR_1_premier-league", "ISR", "ISR"),
    ("SUI_1_super-league", "SWZ", "SUI"),
    ("AUT_1_bundesliga", "AUT", "AUT"),
    ("SCO_1_premiership", "SC0", "SCO"),
]

OM_UEFA_MAP: list[tuple[str, str]] = [
    ("UEFA_1_champions-league", "CL"),
    ("UEFA_1_europa-league", "EL"),
    ("UEFA_1_conference-league", "CONF"),
]

# open-matchday kısa takım adları -> DB kanonik adları
OM_EXTRA_ALIASES: dict[str, str] = {
    "atleti": "Ath Madrid",
    "atletico": "Ath Madrid",
    "atletico madrid": "Ath Madrid",
    "athletic club": "Ath Bilbao",
    "bilbao": "Ath Bilbao",
    "real betis": "Betis",
    "real sociedad": "Sociedad",
    "celta vigo": "Celta",
    "espanyol": "Espanol",
    "rayo": "Vallecano",
    "rayo vallecano": "Vallecano",
    "deportivo alaves": "Alaves",
    "manchester utd": "Man United",
    "man utd": "Man United",
    "man city": "Man City",
    "manchester city": "Man City",
    "nott'm forest": "Nott'm Forest",
    "nottingham": "Nott'm Forest",
    "nottingham forest": "Nott'm Forest",
    "wolves": "Wolves",
    "wolverhampton": "Wolves",
    "spurs": "Tottenham",
    "tottenham": "Tottenham",
    "newcastle": "Newcastle",
    "newcastle utd": "Newcastle",
    "west ham": "West Ham",
    "crystal palace": "Crystal Palace",
    "brighton": "Brighton",
    "psg": "Paris SG",
    "paris saint germain": "Paris SG",
    "bayern": "Bayern Munich",
    "bayern munchen": "Bayern Munich",
    "bayer leverkusen": "Leverkusen",
    "borussia dortmund": "Dortmund",
    "dortmund": "Dortmund",
    "gladbach": "M'gladbach",
    "m'gladbach": "M'gladbach",
    "monchengladbach": "M'gladbach",
    "eintracht frankfurt": "Ein Frankfurt",
    "frankfurt": "Ein Frankfurt",
    "st. pauli": "St Pauli",
    "fc koln": "FC Koln",
    "koln": "FC Koln",
    "inter milan": "Inter",
    "ac milan": "Milan",
    "hellas verona": "Verona",
    "sporting": "Sp Lisbon",
    "sporting cp": "Sp Lisbon",
    "sporting lisbon": "Sp Lisbon",
    "braga": "Sp Braga",
    "sc braga": "Sp Braga",
    "vitoria sc": "Guimaraes",
    "vitoria guimaraes": "Guimaraes",
    "famalicao": "Famalicao",
    "union sg": "St. Gilloise",
    "union st gilloise": "St. Gilloise",
    "union saint gilloise": "St. Gilloise",
    "saint gilloise": "St. Gilloise",
    "sint truidense": "St Truiden",
    "standard liege": "Standard",
    "oh leuven": "Oud-Heverlee Leuven",
    "psv": "PSV Eindhoven",
    "az": "AZ Alkmaar",
    "n e c": "Nijmegen",
    "nec": "Nijmegen",
    "b dortmund": "Dortmund",
    "leipzig": "RB Leipzig",
    "havre athletic club": "Le Havre",
    "hamarkameratene": "Ham-Kam",
    "austria lustenau": "Lustenau",
    "f c kobenhavn": "FC Copenhagen",
    "fc kobenhavn": "FC Copenhagen",
    "s bratislava": "Slovan Bratislava (SVK)",
    "shakhtar": "Shakhtar Donetsk (UKR)",
    "ferencvaros": "Ferencvárosi TC (HUN)",
    "gnk dinamo": "Dinamo Zagreb (CRO)",
    "red star belgrade": "Crvena Zvezda (SRB)",
    "omonia": "Omonia Nicosia (CYP)",
    "slavia prague": "Slavia Praha (CZE)",
    "sparta prague": "AC Sparta Praha (CZE)",
    "plzen": "Viktoria Plzeň (CZE)",
    "maccabi tel aviv": "Maccabi Tel Aviv (ISR)",
    "maccabi haifa": "Maccabi Haifa (ISR)",
    "h beer sheva": "Hapoel Be'er Sheva (ISR)",
    "mjallby aif": "Mjällby",
    "qarabag": "Qarabağ FK (AZE)",
    "kairat almaty": "Kairat Almaty (KAZ)",
    "fenerbahce": "Fenerbahce",
    "besiktas": "Besiktas",
    "galatasaray": "Galatasaray",
    "trabzonspor": "Trabzonspor",
    "istanbul basaksehir": "Buyuksehyr",
    "basaksehir": "Buyuksehyr",
    "goztepe": "Goztep",
    "caykur rizespor": "Rizespor",
    "fatih karagumruk": "Karagumruk",
    "karagumruk": "Karagumruk",
    "eyupspor": "Eyupspor",
    "gaziantep": "Gaziantep",
    "kocaelispor": "Kocaelispor",
    "olympiacos": "Olympiakos",
    "aek athens": "AEK",
    "aris": "Aris",
    "fc copenhagen": "FC Copenhagen",
    "kobenhavn": "FC Copenhagen",
    "copenhagen": "FC Copenhagen",
    "agf": "Aarhus",
    "legia warsaw": "Legia",
    "rakow": "Rakow",
    "jagiellonia": "Jagiellonia",
    "lech poznan": "Lech Poznan",
    "bodo glimt": "Bodo/Glimt",
    "red bull salzburg": "Salzburg",
    "rb salzburg": "Salzburg",
    "rapid vienna": "SK Rapid",
    "sturm graz": "Sturm Graz",
    "austria vienna": "Austria Vienna",
    "bsc young boys": "Young Boys",
    "fc basel": "Basel",
    "fc zurich": "Zurich",
    "hearts": "Hearts",
    "celtic": "Celtic",
    "rangers": "Rangers",
    "st. mirren": "St Mirren",
}


def _to_int(val) -> Optional[int]:
    if val is None or pd.isna(val):
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


def _load_domestic_teams_and_max_dates() -> tuple[dict[str, list[str]], dict[str, str], dict[str, str]]:
    by_league: dict[str, set[str]] = {}
    all_global_map: dict[str, str] = {}
    max_dates: dict[str, str] = {}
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
            all_global_map[normalize_name(tm)] = tm
            all_global_map[strip_tokens(tm)] = tm

        drows = conn.execute(
            f"SELECT league_code, MAX(match_date) FROM matches "
            f"WHERE league_code IN ({placeholders}) AND source != 'open-matchday/2627' "
            f"GROUP BY league_code",
            list(DOMESTIC_LEAGUE_CODES),
        ).fetchall()
        for lg, md in drows:
            if md:
                max_dates[lg] = md

    return {lg: sorted(tms) for lg, tms in by_league.items()}, all_global_map, max_dates


def _load_intl_team_map() -> dict[str, str]:
    """Mevcut uluslararası maçlardaki takım isimlerini (örn. 'Slavia Praha (CZE)') eşleştirir."""
    intl_map: dict[str, str] = {}
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT home_team FROM matches WHERE league_code IN ('CL', 'EL', 'CONF', 'CWC')
            UNION
            SELECT DISTINCT away_team FROM matches WHERE league_code IN ('CL', 'EL', 'CONF', 'CWC')
            """
        ).fetchall()
    for (tm,) in rows:
        base = tm.split(" (")[0]
        intl_map[normalize_name(base)] = tm
        intl_map[strip_tokens(base)] = tm
        intl_map[normalize_name(tm)] = tm
    return intl_map


def _resolve_domestic_team(
    raw: str,
    lg_code: str,
    ctry_code: str,
    domestic_teams: dict[str, list[str]],
    intl_map: dict[str, str],
) -> str:
    norm = normalize_name(raw)
    if norm in OM_EXTRA_ALIASES:
        cand = OM_EXTRA_ALIASES[norm]
        if cand in domestic_teams.get(lg_code, []):
            return cand
        # CZE / ISR gibi yeni liglerde önceki Avrupa kupası adını koru ki geçmiş maçlar bağlansın
        if lg_code in ("CZE", "ISR") and cand.endswith((" (CZE)", " (ISR)")):
            return cand
    matched, ok = match_team_name(raw, ctry_code, lg_code, domestic_teams)
    if ok:
        return matched
    if lg_code in ("CZE", "ISR") and norm in intl_map:
        return intl_map[norm]
    # Yerel ligde daha önce görülmemiş yeni çıkmış takım (ör. Eyüpspor, Kocaelispor)
    return str(raw).strip()


def _resolve_uefa_team(
    raw: str,
    domestic_teams: dict[str, list[str]],
    global_dom_map: dict[str, str],
    intl_map: dict[str, str],
) -> str:
    norm = normalize_name(raw)
    stripped = strip_tokens(raw)
    # 1) Bilinen alias
    if norm in OM_EXTRA_ALIASES:
        return OM_EXTRA_ALIASES[norm]
    if stripped in OM_EXTRA_ALIASES:
        return OM_EXTRA_ALIASES[stripped]
    # 2) Doğrudan yerel lig takımları
    if norm in global_dom_map:
        return global_dom_map[norm]
    if stripped in global_dom_map:
        return global_dom_map[stripped]
    # 3) Önceki uluslararası maçlarda görülen takımlar (örn. 'Shakhtar Donetsk (UKR)')
    if norm in intl_map:
        return intl_map[norm]
    if stripped in intl_map:
        return intl_map[stripped]
    # 4) CZE / ISR / genel ülke eşleşmesi
    return str(raw).strip()


def _download_csv(folder: str, dest: Path) -> Optional[pd.DataFrame]:
    url = f"{OM_BASE}/{folder}/results_2627.csv"
    try:
        r = requests.get(url, timeout=20)
        if r.status_code != 200 or len(r.text) < 40:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(r.text, encoding="utf-8")
        return pd.read_csv(io.StringIO(r.text), low_memory=False)
    except Exception:
        return None


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    init_db()
    domestic_teams, global_dom_map, max_dates = _load_domestic_teams_and_max_dates()
    intl_map = _load_intl_team_map()

    print("2026/27 güncel maç sonuçları indiriliyor (oladeeayo/open-matchday)...\n", flush=True)
    total_added = 0
    any_downloaded = False

    # 1) Yerel ligler
    for folder, lg_code, ctry in OM_LEAGUE_MAP:
        df = _download_csv(folder, RAW_DIR / "open_matchday" / f"{lg_code}_2627.csv")
        if df is None or df.empty:
            print(f"  {lg_code:4s} | veri alınamadı (mevcut kayıtlar korundu)")
            continue
        any_downloaded = True

        cutoff = max_dates.get(lg_code, "2010-01-01")
        # xgabora Ağustos 2026 sonunda bittiği için o tarihten sonraki maçları al (tekrar önle)
        records = []
        for row in df.to_dict(orient="records"):
            d_str = str(row.get("date", "")).strip()[:10]
            if not d_str or d_str == "nan" or d_str <= cutoff:
                continue
            hg = _to_int(row.get("ft_home"))
            ag = _to_int(row.get("ft_away"))
            if hg is None or ag is None:
                continue
            home = _resolve_domestic_team(str(row.get("home", "")), lg_code, ctry, domestic_teams, intl_map)
            away = _resolve_domestic_team(str(row.get("away", "")), lg_code, ctry, domestic_teams, intl_map)
            res = str(row.get("ft_result", "")).strip().upper()
            if res not in ("H", "D", "A"):
                res = "H" if hg > ag else ("A" if ag > hg else "D")

            records.append(
                {
                    "league_code": lg_code,
                    "season": "2026-2027",
                    "match_date": d_str,
                    "home_team": home,
                    "away_team": away,
                    "home_goals": hg,
                    "away_goals": ag,
                    "result": res,
                    "ht_home_goals": _to_int(row.get("ht_home")),
                    "ht_away_goals": _to_int(row.get("ht_away")),
                    "home_shots": _to_int(row.get("home_shots")),
                    "away_shots": _to_int(row.get("away_shots")),
                    "home_shots_target": _to_int(row.get("home_target")),
                    "away_shots_target": _to_int(row.get("away_target")),
                    "home_odds": None,
                    "draw_odds": None,
                    "away_odds": None,
                    "home_elo": None,
                    "away_elo": None,
                    "source": "open-matchday/2627",
                }
            )
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM matches WHERE source = 'open-matchday/2627' AND league_code = ?",
                (lg_code,),
            )
            conn.commit()
        added = upsert_matches(records)
        total_added += added
        latest = max((r["match_date"] for r in records), default="-")
        print(f"  {lg_code:4s} | {added:4d} güncel maç (taban son: {cutoff} -> yeni son: {latest})", flush=True)

    # 2) UEFA Avrupa Kupaları 2026/27
    print("\nUEFA 2026/27 güncel Avrupa kupası maçları ekleniyor...", flush=True)
    # Güncel domestic listeyi (yeni eklenen CZE / ISR takımları dahil) tekrar yükle
    domestic_teams, global_dom_map, _ = _load_domestic_teams_and_max_dates()
    for folder, comp_code in OM_UEFA_MAP:
        df = _download_csv(folder, RAW_DIR / "open_matchday" / f"{comp_code}_2627.csv")
        if df is None or df.empty:
            print(f"  {comp_code:4s} | veri alınamadı (mevcut kayıtlar korundu)")
            continue
        any_downloaded = True
        records = []
        for row in df.to_dict(orient="records"):
            d_str = str(row.get("date", "")).strip()[:10]
            if not d_str or d_str == "nan":
                continue
            hg = _to_int(row.get("ft_home"))
            ag = _to_int(row.get("ft_away"))
            if hg is None or ag is None:
                continue
            home = _resolve_uefa_team(str(row.get("home", "")), domestic_teams, global_dom_map, intl_map)
            away = _resolve_uefa_team(str(row.get("away", "")), domestic_teams, global_dom_map, intl_map)
            res = str(row.get("ft_result", "")).strip().upper()
            if res not in ("H", "D", "A"):
                res = "H" if hg > ag else ("A" if ag > hg else "D")

            records.append(
                {
                    "league_code": comp_code,
                    "season": "2026-27",
                    "match_date": d_str,
                    "home_team": home,
                    "away_team": away,
                    "home_goals": hg,
                    "away_goals": ag,
                    "result": res,
                    "ht_home_goals": _to_int(row.get("ht_home")),
                    "ht_away_goals": _to_int(row.get("ht_away")),
                    "home_shots": _to_int(row.get("home_shots")),
                    "away_shots": _to_int(row.get("away_shots")),
                    "home_shots_target": _to_int(row.get("home_target")),
                    "away_shots_target": _to_int(row.get("away_target")),
                    "home_odds": None,
                    "draw_odds": None,
                    "away_odds": None,
                    "home_elo": None,
                    "away_elo": None,
                    "source": "open-matchday/2627",
                }
            )
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM matches WHERE source = 'open-matchday/2627' AND league_code = ?",
                (comp_code,),
            )
            conn.commit()
        added = upsert_matches(records)
        total_added += added
        latest = max((r["match_date"] for r in records), default="-")
        print(f"  {comp_code:4s} | {added:4d} güncel maç (son: {latest})", flush=True)

    if not any_downloaded:
        raise SystemExit("Hata: Ağ bağlantısı kurulamadığı için hiçbir güncel maç indirilemedi.")

    print(f"\nToplam eklenen 2026/27 güncel maç: {total_added:,}\n", flush=True)
    print("--- Güncel Veritabanı Özeti ---")
    print(get_db_summary().to_string(index=False))


if __name__ == "__main__":
    main()
