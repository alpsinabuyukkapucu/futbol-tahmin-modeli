"""Veritabanı eksik veri analizi, şüpheli tarih tespiti ve manuel maç içe aktarma modülü.

Kullanım (CLI):
    python -m src.data_gaps --report
    python -m src.data_gaps --import
    python -m src.data_gaps --init-csv
"""

from __future__ import annotations

import argparse
from contextlib import closing
import datetime as dt
import io
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import (
    ALL_LEAGUES,
    DATA_DIR,
    DB_PATH,
    DOMESTIC_LEAGUE_CODES,
    END_SEASON_YEAR,
    LEAGUE_BY_CODE,
    START_SEASON_YEAR,
)
from src.database import init_db, upsert_matches

MANUAL_CSV_PATH: Path = DATA_DIR / "manual_matches.csv"
MANUAL_EXAMPLE_CSV_PATH: Path = DATA_DIR / "manual_matches_example.csv"

REQUIRED_MANUAL_COLUMNS: list[str] = [
    "league_code",
    "season",
    "match_date",
    "home_team",
    "away_team",
    "home_goals",
    "away_goals",
]

OPTIONAL_MANUAL_COLUMNS: list[str] = [
    "ht_home_goals",
    "ht_away_goals",
    "home_shots",
    "away_shots",
    "home_shots_target",
    "away_shots_target",
    "home_odds",
    "draw_odds",
    "away_odds",
]

MANUAL_COLUMNS: list[str] = REQUIRED_MANUAL_COLUMNS + OPTIONAL_MANUAL_COLUMNS

CANONICAL_SEASONS: list[str] = [
    f"{year}-{year + 1}" for year in range(START_SEASON_YEAR, END_SEASON_YEAR + 1)
]

# Her yerel lig için tam bir sezonda beklenen yaklaşık minimum maç eşiği
# (erken tespit / kısmi sezon ayrımı için; 2019-2020 COVID ve devam eden 2026-2027 hariç tutulur)
_EXPECTED_MIN_SEASON_MATCHES: dict[str, int] = {
    "E0": 340,
    "I1": 340,
    "SP1": 340,
    "D1": 280,
    "F1": 280,
    "P1": 220,
    "B1": 220,
    "N1": 280,
    "T1": 280,
    "G1": 210,
    "CZE": 210,
    "DNK": 170,
    "POL": 220,
    "NOR": 220,
    "ISR": 200,
    "SWZ": 150,
    "AUT": 155,
    "SC0": 215,
    "CL": 110,
    "EL": 120,
    "CONF": 120,
    "CWC": 6,
}

# Lig takviminde normalde devre arası / sezon dışı olan aylar (gün/ay kayması kontrolü için)
_OFFSEASON_MONTHS_BY_LEAGUE: dict[str, tuple[int, ...]] = {
    "NOR": (1, 2),       # Eliteserien Mart-Kasım arası oynanır; Ocak-Şubat tamamen tatildir
    "DNK": (1, 6),       # Danimarka Ocak kış arası ve Haziran yaz arası
    "POL": (1, 6),       # Polonya Ocak kış arası ve Haziran yaz arası
    "SWZ": (1, 6),       # İsviçre Ocak kış arası ve Haziran yaz arası
    "AUT": (1, 6),       # Avusturya Ocak kış arası ve Haziran yaz arası
    "D1": (6, 7),
    "F1": (6, 7),
    "N1": (6, 7),
    "E0": (6,),
    "I1": (6,),
    "SP1": (6,),
    "P1": (6,),
    "B1": (6,),
    "T1": (6,),
    "G1": (6,),
    "SC0": (6,),
    "CZE": (1, 6),
    "ISR": (6, 7),
}

_STAT_COLUMN_LABELS: list[tuple[str, str]] = [
    ("ht_home_goals", "İlk Yarı Ev Sahibi Golü"),
    ("ht_away_goals", "İlk Yarı Deplasman Golü"),
    ("home_shots", "Ev Sahibi Toplam Şut"),
    ("away_shots", "Deplasman Toplam Şut"),
    ("home_shots_target", "Ev Sahibi İsabetli Şut"),
    ("away_shots_target", "Deplasman İsabetli Şut"),
    ("home_odds", "Ev Sahibi Kazanır Oranı (1)"),
    ("draw_odds", "Beraberlik Oranı (X)"),
    ("away_odds", "Deplasman Kazanır Oranı (2)"),
    ("home_elo", "Kaynak Ev Sahibi Elo"),
    ("away_elo", "Kaynak Deplasman Elo"),
]

_EXAMPLE_MANUAL_ROWS: list[dict[str, Any]] = [
    {
        "league_code": "G1",
        "season": "2023-2024",
        "match_date": "2023-10-22",
        "home_team": "Olympiakos",
        "away_team": "Panathinaikos",
        "home_goals": 1,
        "away_goals": 3,
        "ht_home_goals": 1,
        "ht_away_goals": 1,
        "home_shots": 12,
        "away_shots": 11,
        "home_shots_target": 4,
        "away_shots_target": 6,
        "home_odds": 2.15,
        "draw_odds": 3.25,
        "away_odds": 3.40,
    },
    {
        "league_code": "DNK",
        "season": "2025-2026",
        "match_date": "2025-08-10",
        "home_team": "FC Copenhagen",
        "away_team": "Brondby",
        "home_goals": 2,
        "away_goals": 1,
        "ht_home_goals": 1,
        "ht_away_goals": 0,
        "home_shots": "",
        "away_shots": "",
        "home_shots_target": "",
        "away_shots_target": "",
        "home_odds": 1.85,
        "draw_odds": 3.60,
        "away_odds": 4.10,
    },
]

_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_SEASON_FULL_RE = re.compile(r"^(\d{4})[-/](\d{4})$")
_SEASON_SHORT_RE = re.compile(r"^(\d{4})[-/](\d{2})$")
_SEASON_YEAR_RE = re.compile(r"^(\d{4})$")


def _open_readonly_conn(db_path: Path) -> sqlite3.Connection:
    """Mevcut SQLite veritabanını yazma kilidi almadan salt-okunur açar."""
    if str(db_path) == ":memory:":
        return sqlite3.connect(":memory:")
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    try:
        return sqlite3.connect(uri, uri=True)
    except sqlite3.OperationalError:
        return sqlite3.connect(str(db_path))


def _load_leagues_and_matches(db_path: Path = DB_PATH) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Analiz fonksiyonları için lig tanımlarını ve maç kayıtlarını güvenli biçimde okur."""
    default_leagues = pd.DataFrame(ALL_LEAGUES).sort_values("uefa_rank").reset_index(drop=True)
    empty_matches = pd.DataFrame(
        columns=[
            "id",
            "league_code",
            "season",
            "match_date",
            "home_team",
            "away_team",
            "home_goals",
            "away_goals",
            "result",
            "ht_home_goals",
            "ht_away_goals",
            "home_shots",
            "away_shots",
            "home_shots_target",
            "away_shots_target",
            "home_odds",
            "draw_odds",
            "away_odds",
            "home_elo",
            "away_elo",
            "source",
        ]
    )

    if str(db_path) != ":memory:" and not Path(db_path).exists():
        return default_leagues, empty_matches

    with closing(_open_readonly_conn(Path(db_path))) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "leagues" in tables:
            leagues_df = pd.read_sql_query(
                "SELECT code, country, name, uefa_rank, source_type FROM leagues ORDER BY uefa_rank ASC",
                conn,
            )
            if leagues_df.empty:
                leagues_df = default_leagues
        else:
            leagues_df = default_leagues

        if "matches" in tables:
            matches_df = pd.read_sql_query(
                """
                SELECT
                    id, league_code, season, match_date, home_team, away_team,
                    home_goals, away_goals, result,
                    ht_home_goals, ht_away_goals,
                    home_shots, away_shots, home_shots_target, away_shots_target,
                    home_odds, draw_odds, away_odds, home_elo, away_elo, source
                FROM matches
                WHERE home_goals IS NOT NULL AND away_goals IS NOT NULL
                """,
                conn,
            )
        else:
            matches_df = empty_matches

    return leagues_df, matches_df


def normalize_season_label(season: Any) -> str:
    """Farklı kaynaklardaki sezon etiketlerini ('2024-25', '2024', '2024/2025')
    ortak 'YYYY-YYYY' kanonik biçimine dönüştürür.

    Örnekler:
        '2024-2025' -> '2024-2025'
        '2024-25'   -> '2024-2025'
        '2024'      -> '2024-2025'  (Norveç / Dünya Kulüpler Kupası takvim yılı)
    """
    s = str(season or "").strip()
    m_full = _SEASON_FULL_RE.match(s)
    if m_full:
        return f"{m_full.group(1)}-{m_full.group(2)}"

    m_short = _SEASON_SHORT_RE.match(s)
    if m_short:
        y1 = int(m_short.group(1))
        return f"{y1}-{y1 + 1}"

    m_year = _SEASON_YEAR_RE.match(s)
    if m_year:
        y1 = int(m_year.group(1))
        return f"{y1}-{y1 + 1}"

    return s


def _compress_season_ranges(seasons: list[str]) -> str:
    """Ardışık eksik sezon listesini okunaklı aralığa sıkıştırır.

    Örnek: ['2010-2011', '2011-2012', '2012-2013', '2025-2026']
           -> '2010-2011..2012-2013 (3 sezon), 2025-2026'
    """
    if not seasons:
        return ""
    years = sorted(int(s[:4]) for s in seasons if len(s) >= 4 and s[:4].isdigit())
    if not years:
        return ", ".join(seasons)

    groups: list[tuple[int, int]] = []
    start = prev = years[0]
    for y in years[1:]:
        if y == prev + 1:
            prev = y
        else:
            groups.append((start, prev))
            start = prev = y
    groups.append((start, prev))

    parts: list[str] = []
    for a, b in groups:
        if a == b:
            parts.append(f"{a}-{a + 1}")
        elif b - a == 1:
            parts.append(f"{a}-{a + 1}, {b}-{b + 1}")
        else:
            count = b - a + 1
            parts.append(f"{a}-{a + 1}..{b}-{b + 1} ({count} sezon)")
    return ", ".join(parts)


def analyze_season_matrix(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Lig x Sezon (2010-2011 .. 2026-2027) bazında maç sayıları matrisini döndürür.

    Satır indeksi lig kodu ve ülke/turnuva adını ('E0 — İngiltere' gibi),
    sütunlar ise kanonik sezonları ('2010-2011' .. '2026-2027') içerir.
    """
    leagues_df, matches_df = _load_leagues_and_matches(db_path)

    row_labels: dict[str, str] = {}
    ordered_codes: list[str] = []
    for row in leagues_df.itertuples(index=False):
        ordered_codes.append(row.code)
        if row.country in ("UEFA", "FIFA"):
            row_labels[row.code] = f"{row.code} — {row.name}"
        else:
            row_labels[row.code] = f"{row.code} — {row.country}"

    if matches_df.empty:
        mat = pd.DataFrame(0, index=ordered_codes, columns=CANONICAL_SEASONS, dtype="int64")
    else:
        tmp = matches_df[["league_code", "season"]].copy()
        tmp["canon_season"] = tmp["season"].map(normalize_season_label)
        tmp = tmp[tmp["canon_season"].isin(CANONICAL_SEASONS)]
        piv = tmp.groupby(["league_code", "canon_season"]).size().unstack(fill_value=0)
        for s in CANONICAL_SEASONS:
            if s not in piv.columns:
                piv[s] = 0
        mat = piv[CANONICAL_SEASONS].reindex(ordered_codes, fill_value=0).astype("int64")

    mat.index = pd.Index([row_labels[c] for c in mat.index], name="Lig")
    mat.columns.name = "Sezon"
    return mat


def analyze_missing_stats(db_path: Path = DB_PATH) -> pd.DataFrame:
    """İsteğe bağlı istatistik ve oran sütunlarının doluluk oranlarını analiz eder.

    Başta `ht_home_goals`, `home_shots`, `home_shots_target`, `home_odds`, `home_elo`
    olmak üzere tüm detay istatistik kolonlarının doluluk/eksiklik yüzdelerini ve
    en çok eksik olan ligleri döndürür.
    """
    leagues_df, matches_df = _load_leagues_and_matches(db_path)
    total_matches = len(matches_df)
    ordered_codes = leagues_df["code"].tolist()

    rows: list[dict[str, Any]] = []
    for col, desc in _STAT_COLUMN_LABELS:
        if total_matches == 0 or col not in matches_df.columns:
            rows.append(
                {
                    "Kolon": col,
                    "Açıklama": desc,
                    "Toplam Maç": 0,
                    "Dolu Kayıt": 0,
                    "Eksik Kayıt": 0,
                    "Doluluk (%)": 0.0,
                    "Eksik (%)": 0.0,
                    "En Çok Eksik Ligler": "-",
                }
            )
            continue

        filled = int(matches_df[col].notna().sum())
        missing = total_matches - filled
        fill_pct = round(filled * 100.0 / total_matches, 2)
        miss_pct = round(100.0 - fill_pct, 2)

        # Lig bazında doluluk yüzdesi < %20 olan ligleri özetle
        low_leagues: list[str] = []
        by_lg = matches_df.groupby("league_code")[col].apply(
            lambda s: round(float(s.notna().mean()) * 100.0, 1)
        )
        for code in ordered_codes:
            if code in by_lg.index and by_lg[code] < 20.0:
                low_leagues.append(f"{code} (%{by_lg[code]:.0f})")

        low_summary = ", ".join(low_leagues[:8])
        if len(low_leagues) > 8:
            low_summary += f" +{len(low_leagues) - 8} lig"
        if not low_summary:
            low_summary = "Yok (tüm liglerde >=%20 dolu)"

        rows.append(
            {
                "Kolon": col,
                "Açıklama": desc,
                "Toplam Maç": total_matches,
                "Dolu Kayıt": filled,
                "Eksik Kayıt": missing,
                "Doluluk (%)": fill_pct,
                "Eksik (%)": miss_pct,
                "En Çok Eksik Ligler": low_summary,
            }
        )

    return pd.DataFrame(rows)


def detect_suspicious_dates(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Liglerdeki olası GG/AA <-> AA/GG gün/ay kaymalarını, geçersiz tarihleri
    ve anormal uzunluktaki veri boşluklarını tespit eder.
    """
    leagues_df, matches_df = _load_leagues_and_matches(db_path)
    columns = [
        "Kod",
        "Ülke",
        "Lig",
        "Anomali Türü",
        "Etkilenen Dönem",
        "Şüpheli Maç / Gün",
        "Detay Açıklama",
        "Önem Derecesi",
    ]
    if matches_df.empty:
        return pd.DataFrame(columns=columns)

    anomalies: list[dict[str, Any]] = []

    for lg in leagues_df.itertuples(index=False):
        code = lg.code
        sub = matches_df[matches_df["league_code"] == code].copy()
        if sub.empty:
            continue

        # 1) Geçersiz ISO tarih kontrolü
        parsed_dates = pd.to_datetime(sub["match_date"], format="%Y-%m-%d", errors="coerce")
        invalid_mask = parsed_dates.isna()
        if invalid_mask.any():
            bad_cnt = int(invalid_mask.sum())
            samples = ", ".join(sub.loc[invalid_mask, "match_date"].astype(str).head(3).tolist())
            anomalies.append(
                {
                    "Kod": code,
                    "Ülke": lg.country,
                    "Lig": lg.name,
                    "Anomali Türü": "Geçersiz Tarih Biçimi",
                    "Etkilenen Dönem": "Çeşitli",
                    "Şüpheli Maç / Gün": f"{bad_cnt} maç",
                    "Detay Açıklama": f"YYYY-MM-DD biçimine uymayan kayıtlar (ör: {samples})",
                    "Önem Derecesi": "Kritik",
                }
            )

        valid_sub = sub.loc[~invalid_mask].copy()
        if valid_sub.empty:
            continue

        valid_dates = parsed_dates.loc[~invalid_mask]
        valid_sub["_dt"] = valid_dates
        valid_sub["_year"] = valid_dates.dt.year
        valid_sub["_month"] = valid_dates.dt.month
        valid_sub["_day"] = valid_dates.dt.day

        # 2) Gün/Ay Kayması (DD/MM/YYYY -> MM/DD/YYYY olarak okunmuş veriler)
        # Normal bir ayda maçların ~%39.5'i ayın 1..12. günlerinde oynanır.
        # Kaynak CSV'de GG/AA tarihi AA/GG olarak okunduğunda devre arası / kış tatili
        # aylarında (ör. NOR Ocak-Şubat, DNK/POL/SWZ/AUT Ocak ve Haziran) neredeyse
        # yalnızca day <= 12 olan sahte kış/yaz maçları birikir.
        off_months = _OFFSEASON_MONTHS_BY_LEAGUE.get(code, ())
        if off_months:
            off_sub = valid_sub[valid_sub["_month"].isin(off_months)]
            off_total = len(off_sub)
            if off_total >= 40:
                off_le12 = int((off_sub["_day"] <= 12).sum())
                le12_ratio = off_le12 / off_total
                if le12_ratio >= 0.65:
                    swapped_years = sorted(off_sub.loc[off_sub["_day"] <= 12, "_year"].unique())
                    period_str = (
                        f"{swapped_years[0]}-{swapped_years[-1]}"
                        if swapped_years
                        else "-"
                    )
                    month_names = {1: "Ocak", 2: "Şubat", 6: "Haziran", 7: "Temmuz"}
                    m_label = "/".join(month_names.get(m, str(m)) for m in off_months)

                    # 2011-2012 sezonuna yanlış düşen 2012 sonbahar maçları kontrolü
                    s1112 = valid_sub[valid_sub["season"] == "2011-2012"]
                    extra_note = ""
                    if len(s1112) >= 10 and (s1112["_day"] <= 12).all():
                        extra_note = (
                            f" Ayrıca 2011-2012 görünümündeki {len(s1112)} maçın tamamı "
                            "gün<=12 olup 2012 sonbaharından kaymıştır."
                        )

                    anomalies.append(
                        {
                            "Kod": code,
                            "Ülke": lg.country,
                            "Lig": lg.name,
                            "Anomali Türü": "Olası Gün/Ay Kayması (GG/AA -> AA/GG)",
                            "Etkilenen Dönem": period_str,
                            "Şüpheli Maç / Gün": f"{off_le12}/{off_total} tatil ayı maçı (%{le12_ratio * 100:.0f})",
                            "Detay Açıklama": (
                                f"Normalde devre arası olan {m_label} aylarındaki {off_total} maçın "
                                f"{off_le12} tanesi (%{le12_ratio * 100:.1f}) ayın 1-12. günlerindedir "
                                f"(beklenen ~%39). Kaynak CSV'de GG/AA/YYYY tarihleri gün<=12 iken "
                                f"AA/GG/YYYY olarak ters okunmuştur.{extra_note}"
                            ),
                            "Önem Derecesi": "Yüksek",
                        }
                    )

        # 3) Anormal Tarih Boşlukları (CWC hariç; yerel liglerde >= 210 gün, UEFA kupalarında >= 370 gün)
        if code != "CWC":
            gap_threshold = 210 if code in DOMESTIC_LEAGUE_CODES else 370
            uniq_dates = valid_dates.drop_duplicates().sort_values().reset_index(drop=True)
            diffs = uniq_dates.diff().dt.days
            big_indices = diffs[diffs >= gap_threshold].index.tolist()
            for idx in big_indices:
                d_prev = uniq_dates.iloc[idx - 1].strftime("%Y-%m-%d")
                d_next = uniq_dates.iloc[idx].strftime("%Y-%m-%d")
                gap_days = int(diffs.iloc[idx])
                severity = "Kritik" if gap_days >= 550 else ("Yüksek" if gap_days >= 400 else "Orta")
                anomalies.append(
                    {
                        "Kod": code,
                        "Ülke": lg.country,
                        "Lig": lg.name,
                        "Anomali Türü": "Anormal Veri Boşluğu",
                        "Etkilenen Dönem": f"{d_prev} -> {d_next}",
                        "Şüpheli Maç / Gün": f"{gap_days} gün boşluk",
                        "Detay Açıklama": (
                            f"{d_prev} ile {d_next} arasında {gap_days} gün boyunca hiç maç kaydı yok "
                            "(eksik sezon veya eksik turnuva aşaması)."
                        ),
                        "Önem Derecesi": severity,
                    }
                )

    return pd.DataFrame(anomalies, columns=columns)


def analyze_league_gaps(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Her lig ve uluslararası turnuva için eksik sezonları, tarih kalitesini ve
    veri tamamlama önceliğini özetleyen net tabloyu döndürür.

    Sütunlar:
        `Kod`, `Ülke`, `Lig`, `Mevcut Maç`, `İlk Tarih`, `Son Tarih`,
        `Eksik Dönem / Sezon`, `Tarih Kalite Notu`, `Öncelik`
    """
    leagues_df, matches_df = _load_leagues_and_matches(db_path)
    suspicious_df = detect_suspicious_dates(db_path)

    # Lig bazlı şüpheli tarih özet haritası
    swap_by_code: dict[str, str] = {}
    gaps_by_code: dict[str, list[str]] = {}
    if not suspicious_df.empty:
        for row in suspicious_df.itertuples(index=False):
            if "Gün/Ay Kayması" in row._3:  # Anomali Türü
                swap_by_code[row.Kod] = f"Şüpheli GG/AA kayması ({row._4})"
            elif row._3 == "Anormal Veri Boşluğu":
                gaps_by_code.setdefault(row.Kod, []).append(row._5.replace(" boşluk", ""))

    # Sezon bazlı maç sayıları
    if not matches_df.empty:
        tmp = matches_df[["league_code", "season", "match_date"]].copy()
        tmp["canon_season"] = tmp["season"].map(normalize_season_label)
    else:
        tmp = pd.DataFrame(columns=["league_code", "season", "match_date", "canon_season"])

    completed_seasons = [s for s in CANONICAL_SEASONS if s != "2026-2027"]
    report_rows: list[dict[str, Any]] = []

    for lg in leagues_df.itertuples(index=False):
        code = lg.code
        sub = tmp[tmp["league_code"] == code]
        cnt = len(sub)
        min_date = str(sub["match_date"].min()) if cnt > 0 else "-"
        max_date = str(sub["match_date"].max()) if cnt > 0 else "-"

        if cnt == 0:
            report_rows.append(
                {
                    "Kod": code,
                    "Ülke": lg.country,
                    "Lig": lg.name,
                    "Mevcut Maç": 0,
                    "İlk Tarih": "-",
                    "Son Tarih": "-",
                    "Eksik Dönem / Sezon": "2010-2011..2026-2027 tamamı eksik (17 sezon)",
                    "Tarih Kalite Notu": "Veri yok",
                    "Öncelik": "Kritik",
                }
            )
            continue

        season_counts = sub.groupby("canon_season").size().to_dict()

        # Turnuva kuruluş yılı ve özel format kuralları
        if code == "CONF":
            # UEFA Konferans Ligi ilk kez 2021-2022 sezonunda oynandı
            relevant_completed = [s for s in completed_seasons if int(s[:4]) >= 2021]
        else:
            relevant_completed = completed_seasons

        zero_seasons: list[str] = []
        partial_notes: list[str] = []
        min_expected = _EXPECTED_MIN_SEASON_MATCHES.get(code, 180)

        if code == "CWC":
            # Dünya Kulüpler Kupası 2010-2023 arası yıllık (7-8 maç), 2025'te 32 takımlı (64 maç) oynandı
            for s in completed_seasons:
                yr = int(s[:4])
                sc = season_counts.get(s, 0)
                if yr <= 2023 and sc == 0:
                    zero_seasons.append(str(yr))
                elif yr == 2025 and sc == 0:
                    zero_seasons.append("2025")
            missing_desc = (
                f"Eksik yıl: {', '.join(zero_seasons)}"
                if zero_seasons
                else "Yok (2010-2023 yıllık + 2025 yeni format tam; 2024/2026 turnuva yok)"
            )
        else:
            for s in relevant_completed:
                sc = season_counts.get(s, 0)
                if sc == 0:
                    zero_seasons.append(s)
                elif s == "2019-2020" and code in DOMESTIC_LEAGUE_CODES and sc >= 150:
                    # COVID-19 erken biten veya Temmuz 2020'ye sarkan sezonlar doğal
                    continue
                elif sc < min_expected:
                    partial_notes.append(f"{s} ({sc} maç)")
                elif code in ("EL", "CONF"):
                    # Eleme maçları olup grup/eleme aşaması eksik olan sezon kontrolü (ör. 2025-26)
                    s_max = str(sub.loc[sub["canon_season"] == s, "match_date"].max())
                    start_yr = int(s[:4])
                    if s_max < f"{start_yr}-10-01":
                        partial_notes.append(f"{s} ana aşama eksik ({sc} eleme maçı)")

            # Devam eden 2026-2027 sezonu kontrolü
            s2627_cnt = season_counts.get("2026-2027", 0)
            if s2627_cnt == 0:
                zero_seasons.append("2026-2027")
            elif code == "POL":
                s2627_min = str(sub.loc[sub["canon_season"] == "2026-2027", "match_date"].min())
                if s2627_min > "2026-08-20":
                    partial_notes.append(f"2026-2027 Temmuz-Ağustos başı ({s2627_cnt} maç)")

            parts: list[str] = []
            if zero_seasons:
                parts.append(f"Tam eksik: {_compress_season_ranges(zero_seasons)}")
            if partial_notes:
                parts.append(f"Kısmi: {', '.join(partial_notes)}")
            if code == "CONF" and not parts:
                missing_desc = "Yok (turnuva 2021-22'de başladı)"
            elif not parts:
                missing_desc = "Yok (2010-2026 tam, 2026-27 güncel)"
            else:
                missing_desc = "; ".join(parts)

        # Tarih kalite notu
        quality_parts: list[str] = []
        if code in swap_by_code:
            quality_parts.append(swap_by_code[code])
        if code in gaps_by_code:
            quality_parts.append(f"Boşluk: {', '.join(gaps_by_code[code])}")
        if not quality_parts:
            if len(zero_seasons) >= 10:
                quality_parts.append("Mevcut 2026-27 tarihleri temiz; geçmiş arşiv eksik")
            else:
                quality_parts.append("Temiz (YYYY-MM-DD tutarlı)")
        quality_note = " | ".join(quality_parts)

        # Öncelik seviyesi
        if len(zero_seasons) >= 10:
            priority = "Kritik"
        elif (
            len(zero_seasons) >= 2
            or code in swap_by_code
            or (len(zero_seasons) >= 1 and len(partial_notes) >= 1)
        ):
            priority = "Yüksek"
        elif len(zero_seasons) == 1 or len(partial_notes) >= 1:
            # SC0 gibi yalnızca ~28 play-off maçı eksik olan ligler Düşük/Orta ayrımı
            if not zero_seasons and code == "SC0":
                priority = "Düşük"
            else:
                priority = "Orta"
        else:
            priority = "Düşük"

        report_rows.append(
            {
                "Kod": code,
                "Ülke": lg.country,
                "Lig": lg.name,
                "Mevcut Maç": int(cnt),
                "İlk Tarih": min_date,
                "Son Tarih": max_date,
                "Eksik Dönem / Sezon": missing_desc,
                "Tarih Kalite Notu": quality_note,
                "Öncelik": priority,
            }
        )

    return pd.DataFrame(report_rows)


def ensure_manual_csv(
    csv_path: Path = MANUAL_CSV_PATH,
    example_path: Path | None = MANUAL_EXAMPLE_CSV_PATH,
) -> Path:
    """Kullanıcının elle maç gireceği `data/manual_matches.csv` dosyasını (yoksa)
    yalnızca temiz başlık satırıyla oluşturur.

    Ayrıca `example_path` verilmişse (ve henüz yoksa) 2 örnek satır içeren
    `data/manual_matches_example.csv` dosyasını oluşturur (veritabanına eklemez).
    """
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists():
        header_line = ",".join(MANUAL_COLUMNS) + "\n"
        csv_path.write_text(header_line, encoding="utf-8")

    # Özel bir test csv_path verildiğinde varsayılan DATA_DIR örnek dosyasını yan etki olarak yazma
    should_create_example = example_path is not None and (
        csv_path == MANUAL_CSV_PATH or example_path != MANUAL_EXAMPLE_CSV_PATH
    )
    if should_create_example and example_path is not None:
        example_path = Path(example_path)
        if not example_path.exists():
            example_path.parent.mkdir(parents=True, exist_ok=True)
            ex_df = pd.DataFrame(_EXAMPLE_MANUAL_ROWS, columns=MANUAL_COLUMNS)
            ex_df.to_csv(example_path, index=False, encoding="utf-8")

    return csv_path


def _is_blank(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and pd.isna(val):
        return True
    try:
        if pd.isna(val):
            return True
    except (TypeError, ValueError):
        pass
    s = str(val).strip()
    return s == "" or s.lower() in ("nan", "none", "null", "<na>")


def _parse_non_neg_int(val: Any, col_name: str, row_no: int, required: bool) -> tuple[int | None, str | None]:
    if _is_blank(val):
        if required:
            return None, f"Satır {row_no}: Zorunlu '{col_name}' alanı boş bırakılamaz."
        return None, None

    if isinstance(val, bool):
        return None, f"Satır {row_no}: '{col_name}' negatif olmayan tam sayı olmalıdır (girilen: '{val}')."

    s = str(val).strip().replace(",", ".")
    try:
        num = float(s)
    except ValueError:
        return None, f"Satır {row_no}: '{col_name}' tam sayı olmalıdır (girilen: '{val}')."

    if not num.is_integer() or num < 0 or num > 99:
        return (
            None,
            f"Satır {row_no}: '{col_name}' 0 ile 99 arasında bir tam sayı olmalıdır (girilen: '{val}').",
        )
    return int(num), None


def _parse_odds_float(val: Any, col_name: str, row_no: int) -> tuple[float | None, str | None]:
    if _is_blank(val):
        return None, None
    if isinstance(val, bool):
        return None, f"Satır {row_no}: '{col_name}' geçerli bir oran olmalıdır (girilen: '{val}')."

    s = str(val).strip().replace(",", ".")
    try:
        num = float(s)
    except ValueError:
        return None, f"Satır {row_no}: '{col_name}' sayısal oran olmalıdır (girilen: '{val}')."

    if num <= 1.0 or num > 1000.0:
        return (
            None,
            f"Satır {row_no}: '{col_name}' 1.00'dan büyük geçerli bir bahis oranı olmalıdır (girilen: '{val}').",
        )
    return round(num, 3), None


def _validate_and_format_season(raw_season: Any, league_code: str, row_no: int) -> tuple[str | None, str | None]:
    if _is_blank(raw_season):
        return None, f"Satır {row_no}: Zorunlu 'season' (sezon) alanı boş bırakılamaz."

    # Excel bazen tek yılları '2025.0' olarak verebilir
    s = str(raw_season).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]

    m_full = _SEASON_FULL_RE.match(s)
    if m_full:
        y1, y2 = int(m_full.group(1)), int(m_full.group(2))
        if y2 != y1 + 1 or not (1990 <= y1 <= 2035):
            return (
                None,
                f"Satır {row_no}: Geçersiz sezon aralığı '{s}'. İkinci yıl ilk yılın bir fazlası olmalıdır (ör. '2025-2026').",
            )
        if league_code in ("CL", "EL", "CONF"):
            return f"{y1}-{str(y2)[-2:]}", None
        return f"{y1}-{y2}", None

    m_short = _SEASON_SHORT_RE.match(s)
    if m_short:
        y1 = int(m_short.group(1))
        y2_short = int(m_short.group(2))
        if y2_short != (y1 + 1) % 100 or not (1990 <= y1 <= 2035):
            return (
                None,
                f"Satır {row_no}: Geçersiz kısa sezon biçimi '{s}'. Örnek: '2025-2026' veya '2025-26'.",
            )
        if league_code in ("CL", "EL", "CONF"):
            return f"{y1}-{y2_short:02d}", None
        return f"{y1}-{y1 + 1}", None

    m_year = _SEASON_YEAR_RE.match(s)
    if m_year:
        y1 = int(m_year.group(1))
        if not (1990 <= y1 <= 2035):
            return None, f"Satır {row_no}: Sezon yılı 1990-2035 aralığında olmalıdır (girilen: '{s}')."
        if league_code in ("NOR", "CWC"):
            return str(y1), None
        return f"{y1}-{y1 + 1}", None

    return (
        None,
        f"Satır {row_no}: Geçersiz sezon biçimi '{s}'. 'YYYY-YYYY' (ör. '2025-2026') veya takvim yılı ('2025') kullanın.",
    )


def _validate_and_format_date(raw_date: Any, row_no: int) -> tuple[str | None, str | None]:
    if _is_blank(raw_date):
        return None, f"Satır {row_no}: Zorunlu 'match_date' (maç tarihi) alanı boş bırakılamaz."

    if isinstance(raw_date, pd.Timestamp):
        return raw_date.strftime("%Y-%m-%d"), None
    if isinstance(raw_date, (dt.datetime, dt.date)):
        return raw_date.strftime("%Y-%m-%d"), None

    s = str(raw_date).strip()
    # '2025-09-14 00:00:00' gibi zaman damgalı ISO dizgelerinde yalnızca tarih kısmını al
    if len(s) >= 19 and s[10] in (" ", "T") and _ISO_DATE_RE.match(s[:10]):
        s = s[:10]

    m = _ISO_DATE_RE.match(s)
    if not m:
        return (
            None,
            f"Satır {row_no}: Geçersiz tarih biçimi '{raw_date}'. Tarih kesinlikle 'YYYY-MM-DD' biçiminde olmalıdır (ör. '2025-09-14').",
        )

    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        parsed = dt.date(year, month, day)
    except ValueError:
        return (
            None,
            f"Satır {row_no}: Geçersiz takvim günü '{s}' (ay/gün sınırlarını kontrol edin).",
        )

    if not (1990 <= parsed.year <= 2035):
        return (
            None,
            f"Satır {row_no}: Maç tarihi yılı 1990-2035 aralığında olmalıdır (girilen: '{s}').",
        )
    return parsed.isoformat(), None


def _load_existing_team_casing(db_path: Path) -> dict[tuple[str, str], str]:
    """Aynı ligdeki büyük/küçük harf farklarını kanonik takım adına hizalamak için sözlük yükler."""
    casing_map: dict[tuple[str, str], str] = {}
    if str(db_path) != ":memory:" and not Path(db_path).exists():
        return casing_map
    try:
        with closing(_open_readonly_conn(Path(db_path))) as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT league_code, home_team FROM matches
                UNION
                SELECT DISTINCT league_code, away_team FROM matches
                """
            ).fetchall()
        for lg, tm in rows:
            if lg and tm:
                casing_map[(str(lg), str(tm).strip().lower())] = str(tm).strip()
    except sqlite3.Error:
        pass
    return casing_map


def import_manual_dataframe(
    df: pd.DataFrame,
    db_path: Path = DB_PATH,
    row_offset: int = 1,
) -> tuple[int, list[str]]:
    """Web arayüzünden (`st.data_editor` / CSV yükleme) gelen DataFrame'i doğrular
    ve geçerli satırları `source='manual'` olarak SQLite'a kaydeder.

    Parametreler:
        df: Doğrulanacak maç tablosu.
        db_path: Hedef SQLite veritabanı yolu (varsayılan `DB_PATH`).
        row_offset: Hata mesajlarındaki başlangıç satır numarası (DataFrame için 1, CSV için 2).

    Döndürür:
        `(eklenen_sayisi, hata_listesi)`
    """
    if df is None:
        return 0, ["Veri tablosu boş (None)."]

    work_df = df.copy()
    work_df.columns = [str(c).strip().lstrip("\ufeff") for c in work_df.columns]

    missing_cols = [c for c in REQUIRED_MANUAL_COLUMNS if c not in work_df.columns]
    if missing_cols:
        return (
            0,
            [
                f"Eksik zorunlu sütun(lar): {', '.join(missing_cols)}. "
                f"Zorunlu sütunlar: {', '.join(REQUIRED_MANUAL_COLUMNS)}."
            ],
        )

    if work_df.empty:
        return 0, []

    valid_codes = sorted(LEAGUE_BY_CODE.keys())
    valid_code_set = set(valid_codes)
    casing_map = _load_existing_team_casing(db_path)

    errors: list[str] = []
    valid_records: list[dict[str, Any]] = []

    for idx, row in enumerate(work_df.to_dict(orient="records")):
        row_no = idx + row_offset

        # Tamamen boş satırları sessizce atla (Excel veya st.data_editor boş satırı)
        check_cols = [c for c in MANUAL_COLUMNS if c in row]
        if all(_is_blank(row.get(c)) for c in check_cols):
            continue

        row_errors: list[str] = []

        # 1) league_code
        raw_lg = row.get("league_code")
        if _is_blank(raw_lg):
            lg_code = ""
            row_errors.append(f"Satır {row_no}: Zorunlu 'league_code' (lig kodu) alanı boş bırakılamaz.")
        else:
            lg_code = str(raw_lg).strip().upper()
            if lg_code not in valid_code_set:
                row_errors.append(
                    f"Satır {row_no}: Geçersiz lig kodu '{raw_lg}'. "
                    f"Geçerli kodlar: {', '.join(valid_codes)}."
                )

        # 2) season
        season_val, season_err = _validate_and_format_season(row.get("season"), lg_code, row_no)
        if season_err:
            row_errors.append(season_err)

        # 3) match_date
        date_val, date_err = _validate_and_format_date(row.get("match_date"), row_no)
        if date_err:
            row_errors.append(date_err)

        # 4) home_team & away_team
        raw_home = row.get("home_team")
        raw_away = row.get("away_team")
        home_team = "" if _is_blank(raw_home) else re.sub(r"\s+", " ", str(raw_home)).strip()
        away_team = "" if _is_blank(raw_away) else re.sub(r"\s+", " ", str(raw_away)).strip()

        if not home_team:
            row_errors.append(f"Satır {row_no}: Zorunlu 'home_team' (ev sahibi takım) alanı boş bırakılamaz.")
        if not away_team:
            row_errors.append(f"Satır {row_no}: Zorunlu 'away_team' (deplasman takımı) alanı boş bırakılamaz.")
        if home_team and away_team and home_team.lower() == away_team.lower():
            row_errors.append(
                f"Satır {row_no}: Ev sahibi ve deplasman takımı aynı olamaz ('{home_team}')."
            )

        if lg_code and home_team:
            home_team = casing_map.get((lg_code, home_team.lower()), home_team)
        if lg_code and away_team:
            away_team = casing_map.get((lg_code, away_team.lower()), away_team)

        # 5) Zorunlu goller
        hg, hg_err = _parse_non_neg_int(row.get("home_goals"), "home_goals", row_no, required=True)
        ag, ag_err = _parse_non_neg_int(row.get("away_goals"), "away_goals", row_no, required=True)
        if hg_err:
            row_errors.append(hg_err)
        if ag_err:
            row_errors.append(ag_err)

        # 6) İsteğe bağlı tam sayı istatistikleri
        ht_h, err = _parse_non_neg_int(row.get("ht_home_goals"), "ht_home_goals", row_no, required=False)
        if err:
            row_errors.append(err)
        ht_a, err = _parse_non_neg_int(row.get("ht_away_goals"), "ht_away_goals", row_no, required=False)
        if err:
            row_errors.append(err)
        hs, err = _parse_non_neg_int(row.get("home_shots"), "home_shots", row_no, required=False)
        if err:
            row_errors.append(err)
        as_, err = _parse_non_neg_int(row.get("away_shots"), "away_shots", row_no, required=False)
        if err:
            row_errors.append(err)
        hst, err = _parse_non_neg_int(row.get("home_shots_target"), "home_shots_target", row_no, required=False)
        if err:
            row_errors.append(err)
        ast, err = _parse_non_neg_int(row.get("away_shots_target"), "away_shots_target", row_no, required=False)
        if err:
            row_errors.append(err)

        # Mantıksal tutarlılık kontrolleri
        if hg is not None and ht_h is not None and ht_h > hg:
            row_errors.append(
                f"Satır {row_no}: İlk yarı ev sahibi golü ({ht_h}), maç sonu golünden ({hg}) büyük olamaz."
            )
        if ag is not None and ht_a is not None and ht_a > ag:
            row_errors.append(
                f"Satır {row_no}: İlk yarı deplasman golü ({ht_a}), maç sonu golünden ({ag}) büyük olamaz."
            )
        if (ht_h is None) != (ht_a is None):
            row_errors.append(
                f"Satır {row_no}: İlk yarı skoru girilirken 'ht_home_goals' ve 'ht_away_goals' birlikte doldurulmalıdır."
            )
        if hs is not None and hst is not None and hst > hs:
            row_errors.append(
                f"Satır {row_no}: Ev sahibi isabetli şut ({hst}), toplam şuttan ({hs}) büyük olamaz."
            )
        if as_ is not None and ast is not None and ast > as_:
            row_errors.append(
                f"Satır {row_no}: Deplasman isabetli şut ({ast}), toplam şuttan ({as_}) büyük olamaz."
            )

        # 7) İsteğe bağlı bahis oranları
        h_odds, err = _parse_odds_float(row.get("home_odds"), "home_odds", row_no)
        if err:
            row_errors.append(err)
        d_odds, err = _parse_odds_float(row.get("draw_odds"), "draw_odds", row_no)
        if err:
            row_errors.append(err)
        a_odds, err = _parse_odds_float(row.get("away_odds"), "away_odds", row_no)
        if err:
            row_errors.append(err)

        if row_errors:
            errors.extend(row_errors)
            continue

        assert hg is not None and ag is not None and season_val is not None and date_val is not None
        res = "H" if hg > ag else ("A" if ag > hg else "D")

        valid_records.append(
            {
                "league_code": lg_code,
                "season": season_val,
                "match_date": date_val,
                "home_team": home_team,
                "away_team": away_team,
                "home_goals": hg,
                "away_goals": ag,
                "result": res,
                "ht_home_goals": ht_h,
                "ht_away_goals": ht_a,
                "home_shots": hs,
                "away_shots": as_,
                "home_shots_target": hst,
                "away_shots_target": ast,
                "home_odds": h_odds,
                "draw_odds": d_odds,
                "away_odds": a_odds,
                "home_elo": None,
                "away_elo": None,
                "source": "manual",
            }
        )

    if not valid_records:
        return 0, errors

    init_db(db_path=db_path)
    saved_count = upsert_matches(valid_records, db_path=db_path)
    return saved_count, errors


def _read_csv_flexible(csv_path: Path) -> pd.DataFrame:
    """Virgül veya noktalı virgül ayırıcılı (Türkçe Excel uyumlu) CSV dosyasını okur."""
    raw_bytes = csv_path.read_bytes()
    if not raw_bytes.strip():
        return pd.DataFrame(columns=MANUAL_COLUMNS)

    text: str | None = None
    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw_bytes.decode("utf-8", errors="replace")

    first_line = text.splitlines()[0] if text.splitlines() else ""
    sep = ";" if first_line.count(";") > first_line.count(",") else ","
    return pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)


def import_manual_matches(
    csv_path: Path | str = MANUAL_CSV_PATH,
    db_path: Path = DB_PATH,
) -> tuple[int, list[str]]:
    """`data/manual_matches.csv` dosyasını doğrular, hatalı satırları Türkçe mesajlarla
    raporlar ve geçerli satırları `source='manual'` olarak SQLite'a kaydeder.

    Döndürür:
        `(eklenen_sayisi, hata_listesi)`
    """
    path = Path(csv_path)
    if not path.exists():
        if path == MANUAL_CSV_PATH:
            ensure_manual_csv(path)
            return 0, [f"'{path}' bulunamadığı için boş şablon oluşturuldu. Lütfen maç ekleyip tekrar deneyin."]
        return 0, [f"CSV dosyası bulunamadı: {path}"]

    try:
        df = _read_csv_flexible(path)
    except Exception as exc:
        return 0, [f"CSV dosyası okunamadı ({path}): {exc}"]

    # CSV'de 1. satır başlık olduğu için veri satırları 2'den başlar
    return import_manual_dataframe(df, db_path=db_path, row_offset=2)


def get_manual_matches_df(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Veritabanına `source='manual'` olarak eklenmiş maçları döndürür."""
    if str(db_path) != ":memory:" and not Path(db_path).exists():
        return pd.DataFrame(columns=MANUAL_COLUMNS + ["result", "source"])
    with closing(_open_readonly_conn(Path(db_path))) as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "matches" not in tables:
            return pd.DataFrame(columns=MANUAL_COLUMNS + ["result", "source"])
        return pd.read_sql_query(
            """
            SELECT
                league_code, season, match_date, home_team, away_team,
                home_goals, away_goals, result,
                ht_home_goals, ht_away_goals,
                home_shots, away_shots, home_shots_target, away_shots_target,
                home_odds, draw_odds, away_odds, source
            FROM matches
            WHERE source = 'manual'
            ORDER BY match_date DESC, id DESC
            """,
            conn,
        )


def format_gap_report(db_path: Path = DB_PATH) -> str:
    """Tüm eksik veri, sezon matrisi, istatistik doluluk ve şüpheli tarih analizlerini
    okunaklı tek bir Türkçe metin raporuna dönüştürür.
    """
    gaps_df = analyze_league_gaps(db_path)
    matrix_df = analyze_season_matrix(db_path)
    stats_df = analyze_missing_stats(db_path)
    susp_df = detect_suspicious_dates(db_path)
    manual_df = get_manual_matches_df(db_path)

    total_matches = int(gaps_df["Mevcut Maç"].sum()) if not gaps_df.empty else 0
    crit_cnt = int((gaps_df["Öncelik"] == "Kritik").sum()) if not gaps_df.empty else 0
    high_cnt = int((gaps_df["Öncelik"] == "Yüksek").sum()) if not gaps_df.empty else 0

    lines: list[str] = [
        "=" * 100,
        "FUTBOL TAHMİN MODELİ — VERİTABANI EKSİK VERİ VE TARİH KALİTE RAPORU",
        "=" * 100,
        f"Veritabanı Yolu : {db_path}",
        f"Toplam Maç      : {total_matches:,} (Manuel eklenen: {len(manual_df):,})",
        f"Toplam Lig/Kupa : {len(gaps_df)} (Kritik öncelik: {crit_cnt}, Yüksek öncelik: {high_cnt})",
        "",
        "1) LİG VE TURNUVA BAZLI EKSİK VERİ TABLOSU",
        "-" * 100,
        gaps_df.to_string(index=False) if not gaps_df.empty else "(Kayıt yok)",
        "",
        "2) LİG x SEZON MAÇ SAYISI MATRİSİ (2010-2011 .. 2026-2027)",
        "-" * 100,
        matrix_df.to_string() if not matrix_df.empty else "(Kayıt yok)",
        "",
        "3) İSTATİSTİK VE ORAN SÜTUNLARI DOLULUK ORANLARI",
        "-" * 100,
        stats_df.to_string(index=False) if not stats_df.empty else "(Kayıt yok)",
        "",
        "4) ŞÜPHELİ TARİHLER (GÜN/AY KAYMASI) VE ANORMAL VERİ BOŞLUKLARI",
        "-" * 100,
        susp_df.to_string(index=False) if not susp_df.empty else "(Şüpheli kayıt bulunmadı)",
        "=" * 100,
    ]
    return "\n".join(lines)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="Veritabanı eksik veri analizi ve manuel maç CSV içe aktarma aracı."
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="Mevcut veritabanındaki eksik sezon, istatistik ve şüpheli tarih raporunu yazdırır.",
    )
    parser.add_argument(
        "--import",
        dest="do_import",
        action="store_true",
        help="data/manual_matches.csv dosyasındaki maçları doğrulayıp SQLite'a aktarır.",
    )
    parser.add_argument(
        "--init-csv",
        action="store_true",
        help="data/manual_matches.csv ve data/manual_matches_example.csv şablonlarını oluşturur.",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=MANUAL_CSV_PATH,
        help=f"İçe aktarılacak CSV dosya yolu (varsayılan: {MANUAL_CSV_PATH}).",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DB_PATH,
        help=f"SQLite veritabanı yolu (varsayılan: {DB_PATH}).",
    )
    args = parser.parse_args()

    if args.init_csv:
        created = ensure_manual_csv(args.csv)
        print(f"Manuel CSV şablonu hazır: {created}")

    if args.do_import:
        ensure_manual_csv(args.csv)
        saved, errors = import_manual_matches(csv_path=args.csv, db_path=args.db)
        print(f"Manuel içe aktarma tamamlandı -> Eklenen/Güncellenen maç: {saved}")
        if errors:
            print(f"Tespit edilen doğrulama hataları ({len(errors)} adet):")
            for err in errors:
                print(f"  - {err}")
        elif saved == 0:
            print(
                f"Not: '{args.csv}' dosyasında henüz veri satırı bulunmuyor. "
                "Örnek biçim için 'data/manual_matches_example.csv' ve 'MANUAL_DATA_GUIDE.md' dosyalarına bakabilirsiniz."
            )

    if args.report or (not args.do_import and not args.init_csv):
        print(format_gap_report(db_path=args.db))


if __name__ == "__main__":
    main()
