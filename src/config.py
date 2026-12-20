"""Proje ayarları ve UEFA İlk 15 lig tanımları."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "matches.db"

START_SEASON_YEAR = 2010  # 2010/11 sezonundan itibaren
END_SEASON_YEAR = 2026    # 2026/27 sezonuna kadar

# 2026/27 canlı UEFA ülke puanı sıralamasına göre ilk 15 ülke ve veri kaynağı kodları
# source_type:
#   - "season_csv": https://www.football-data.co.uk/mmz4281/{SSYY}/{code}.csv
#   - "extra_csv":  https://www.football-data.co.uk/new/{code}.csv
UEFA_TOP_15_LEAGUES = [
    {"code": "E0",  "country": "İngiltere",   "name": "Premier League",       "uefa_rank": 1,  "source_type": "season_csv"},
    {"code": "I1",  "country": "İtalya",      "name": "Serie A",              "uefa_rank": 2,  "source_type": "season_csv"},
    {"code": "SP1", "country": "İspanya",     "name": "La Liga",              "uefa_rank": 3,  "source_type": "season_csv"},
    {"code": "D1",  "country": "Almanya",     "name": "Bundesliga",           "uefa_rank": 4,  "source_type": "season_csv"},
    {"code": "F1",  "country": "Fransa",      "name": "Ligue 1",              "uefa_rank": 5,  "source_type": "season_csv"},
    {"code": "P1",  "country": "Portekiz",    "name": "Primeira Liga",        "uefa_rank": 6,  "source_type": "season_csv"},
    {"code": "B1",  "country": "Belçika",     "name": "Pro League",           "uefa_rank": 7,  "source_type": "season_csv"},
    {"code": "N1",  "country": "Hollanda",    "name": "Eredivisie",           "uefa_rank": 8,  "source_type": "season_csv"},
    {"code": "T1",  "country": "Türkiye",     "name": "Süper Lig",            "uefa_rank": 9,  "source_type": "season_csv"},
    {"code": "G1",  "country": "Yunanistan",  "name": "Super League Greece",  "uefa_rank": 10, "source_type": "season_csv"},
    {"code": "CZE", "country": "Çekya",       "name": "Czech First League",   "uefa_rank": 11, "source_type": "extra_csv"},
    {"code": "DNK", "country": "Danimarka",   "name": "Superliga",            "uefa_rank": 12, "source_type": "extra_csv"},
    {"code": "POL", "country": "Polonya",     "name": "Ekstraklasa",          "uefa_rank": 13, "source_type": "extra_csv"},
    {"code": "NOR", "country": "Norveç",      "name": "Eliteserien",          "uefa_rank": 14, "source_type": "extra_csv"},
    {"code": "ISR", "country": "İsrail",      "name": "Ligat ha'Al",          "uefa_rank": 15, "source_type": "extra_csv"},
]

# football-data.co.uk üzerinde mevcut olan ek yakın sıralamalı yedek ligler (isteğe bağlı)
EXTRA_EUROPEAN_LEAGUES = [
    {"code": "SWZ", "country": "İsviçre",     "name": "Super League",         "uefa_rank": 16, "source_type": "extra_csv"},
    {"code": "AUT", "country": "Avusturya",   "name": "Bundesliga",           "uefa_rank": 17, "source_type": "extra_csv"},
    {"code": "SC0", "country": "İskoçya",     "name": "Premiership",          "uefa_rank": 18, "source_type": "season_csv"},
]

ALL_LEAGUES = UEFA_TOP_15_LEAGUES + EXTRA_EUROPEAN_LEAGUES
LEAGUE_BY_CODE = {lg["code"]: lg for lg in ALL_LEAGUES}
