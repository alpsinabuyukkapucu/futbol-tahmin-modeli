"""2010'dan bugüne Avrupa futbol maç verilerini açık GitHub veri setinden indirip SQLite'a kaydeder.

Birincil kaynak (geçerli HTTPS, temizlenmiş ve standartlaştırılmış CSV):
    https://github.com/xgabora/Club-Football-Match-Data (data/Matches.csv)

Kullanım:
    python -m src.fetch_data
    python -m src.fetch_data --refresh
    python -m src.fetch_data --include-extra
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

from src.config import (
    EXTRA_EUROPEAN_LEAGUES,
    RAW_DIR,
    START_SEASON_YEAR,
    UEFA_TOP_15_LEAGUES,
)
from src.database import get_db_summary, init_db, upsert_matches

MATCHES_CSV_URL = (
    "https://raw.githubusercontent.com/xgabora/Club-Football-Match-Data/main/data/Matches.csv"
)

# football-data / Club-Football-Match-Data Division kod eşleştirmeleri
DIVISION_ALIASES = {
    "DEN": "DNK",
    "SUI": "SWZ",
    "SC": "SC0",
}


def _to_int(value) -> Optional[int]:
    if value is None or pd.isna(value):
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return None


def _to_float(value) -> Optional[float]:
    if value is None or pd.isna(value):
        return None
    try:
        v = float(value)
        return v if v > 0 else None
    except (ValueError, TypeError):
        return None


def _infer_season(match_date: str, league_code: str) -> str:
    year = int(match_date[:4])
    month = int(match_date[5:7])
    # Norveç takvim yılı ligidir (ilkbahar-sonbahar)
    if league_code == "NOR":
        return str(year)
    start_year = year if month >= 7 else year - 1
    return f"{start_year}-{start_year + 1}"


def download_matches_csv(dest: Path, refresh: bool = False) -> Path:
    """Matches.csv dosyasını indirir (varsa önbellekten okur)."""
    if dest.exists() and not refresh and dest.stat().st_size > 1_000_000:
        print(f"Önbellekteki dosya kullanılıyor: {dest} ({dest.stat().st_size / 1e6:.1f} MB)", flush=True)
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"İndiriliyor: {MATCHES_CSV_URL}", flush=True)
    with requests.get(MATCHES_CSV_URL, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("Content-Length", 0))
        downloaded = 0
        tmp_path = dest.with_suffix(".csv.tmp")
        last_pct = -1
        with open(tmp_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = int(downloaded * 100 / total)
                    if pct >= last_pct + 20 or pct == 100:
                        print(f"  İlerleme: %{pct} ({downloaded / 1e6:.1f} / {total / 1e6:.1f} MB)", flush=True)
                        last_pct = pct
        tmp_path.replace(dest)
    print(f"İndirme tamamlandı: {dest} ({dest.stat().st_size / 1e6:.1f} MB)", flush=True)
    return dest


def import_from_csv(csv_path: Path, target_leagues: list[dict]) -> None:
    print("CSV okunuyor ve 2010+ maçlar filtreleniyor...", flush=True)
    df = pd.read_csv(csv_path, low_memory=False)

    available_divs = sorted(str(d) for d in df["Division"].dropna().unique())
    print(f"Kaynakta bulunan toplam lig/bölüm sayısı: {len(available_divs)}", flush=True)

    target_codes = {lg["code"] for lg in target_leagues}
    min_date = f"{START_SEASON_YEAR}-01-01"

    df["norm_div"] = df["Division"].astype(str).str.strip().replace(DIVISION_ALIASES)
    df["MatchDate"] = df["MatchDate"].astype(str).str.strip()

    filtered = df[
        (df["norm_div"].isin(target_codes))
        & (df["MatchDate"] >= min_date)
        & (df["FTHome"].notna())
        & (df["FTAway"].notna())
    ].copy()

    print(f"Seçili liglerde 2010+ toplam satır: {len(filtered):,}", flush=True)

    records: list[dict] = []
    for row in filtered.to_dict(orient="records"):
        lg_code = str(row["norm_div"])
        match_date = str(row["MatchDate"])[:10]
        hg = _to_int(row.get("FTHome"))
        ag = _to_int(row.get("FTAway"))
        if hg is None or ag is None:
            continue

        res = str(row.get("FTResult", "")).strip().upper()
        if res not in ("H", "D", "A"):
            res = "H" if hg > ag else ("A" if ag > hg else "D")

        records.append(
            {
                "league_code": lg_code,
                "season": _infer_season(match_date, lg_code),
                "match_date": match_date,
                "home_team": str(row["HomeTeam"]).strip(),
                "away_team": str(row["AwayTeam"]).strip(),
                "home_goals": hg,
                "away_goals": ag,
                "result": res,
                "ht_home_goals": _to_int(row.get("HTHome")),
                "ht_away_goals": _to_int(row.get("HTAway")),
                "home_shots": _to_int(row.get("HomeShots")),
                "away_shots": _to_int(row.get("AwayShots")),
                "home_shots_target": _to_int(row.get("HomeTarget")),
                "away_shots_target": _to_int(row.get("AwayTarget")),
                "home_odds": _to_float(row.get("OddHome")),
                "draw_odds": _to_float(row.get("OddDraw")),
                "away_odds": _to_float(row.get("OddAway")),
                "home_elo": _to_float(row.get("HomeElo")),
                "away_elo": _to_float(row.get("AwayElo")),
                "source": "xgabora/Club-Football-Match-Data",
            }
        )

    print("SQLite veritabanına yazılıyor...", flush=True)
    saved = upsert_matches(records)
    print(f"Toplam işlenen kayıt: {saved:,}\n", flush=True)

    missing_codes = sorted(target_codes - set(filtered["norm_div"].unique()))
    if missing_codes:
        print(f"Not: Bu kaynakta verisi olmayan hedef lig kodları: {missing_codes}", flush=True)
        print(f"Kaynakta mevcut tüm kodlar: {available_divs}\n", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Futbol maç verilerini indir ve SQLite'a kaydet.")
    parser.add_argument("--refresh", action="store_true", help="CSV dosyasını yeniden indir.")
    parser.add_argument(
        "--include-extra",
        action="store_true",
        help="16-18. sıra yedek ligleri de dahil et (SWZ, AUT, SC0).",
    )
    args = parser.parse_args()

    init_db()
    target_leagues = list(UEFA_TOP_15_LEAGUES)
    if args.include_extra:
        target_leagues.extend(EXTRA_EUROPEAN_LEAGUES)

    csv_path = download_matches_csv(RAW_DIR / "Matches.csv", refresh=args.refresh)
    import_from_csv(csv_path, target_leagues)

    print("--- Veritabanı Özeti ---", flush=True)
    print(get_db_summary().to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
