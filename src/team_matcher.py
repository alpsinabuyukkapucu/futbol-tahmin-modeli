"""Uluslararası turnuva takım adlarını yerel lig adlarıyla eşleştirir.

Amaç: "FC Bayern München (GER)" ile yerel ligdeki "Bayern Munich" takımını
tek bir ortak kimliğe (`Bayern Munich`) bağlayıp Elo puanlarının ligler arası
akmasını sağlamak.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# Bilinen yaygın kaynak farkları (küçük harf, aksansız, noktalama temizlenmiş -> DB adı)
CURATED_ALIASES: dict[tuple[str, str], str] = {
    # İngiltere (E0)
    ("E0", "manchester united"): "Man United",
    ("E0", "manchester city"): "Man City",
    ("E0", "tottenham hotspur"): "Tottenham",
    ("E0", "wolverhampton wanderers"): "Wolves",
    ("E0", "brighton hove albion"): "Brighton",
    ("E0", "nottingham forest"): "Nott'm Forest",
    ("E0", "west ham united"): "West Ham",
    ("E0", "newcastle united"): "Newcastle",
    ("E0", "leicester city"): "Leicester",
    ("E0", "aston villa"): "Aston Villa",
    ("E0", "crystal palace"): "Crystal Palace",
    ("E0", "sheffield united"): "Sheffield United",
    ("E0", "leeds united"): "Leeds",
    # İtalya (I1)
    ("I1", "internazionale milano"): "Inter",
    ("I1", "internazionale"): "Inter",
    ("I1", "inter milan"): "Inter",
    ("I1", "ac milan"): "Milan",
    ("I1", "hellas verona"): "Verona",
    ("I1", "atalanta bergamo"): "Atalanta",
    ("I1", "bologna 1909"): "Bologna",
    # İspanya (SP1)
    ("SP1", "atletico de madrid"): "Ath Madrid",
    ("SP1", "atletico madrid"): "Ath Madrid",
    ("SP1", "club atletico de madrid"): "Ath Madrid",
    ("SP1", "athletic club"): "Ath Bilbao",
    ("SP1", "athletic bilbao"): "Ath Bilbao",
    ("SP1", "real sociedad de futbol"): "Sociedad",
    ("SP1", "real sociedad"): "Sociedad",
    ("SP1", "real betis balompie"): "Betis",
    ("SP1", "real betis"): "Betis",
    ("SP1", "celta de vigo"): "Celta",
    ("SP1", "rc celta de vigo"): "Celta",
    ("SP1", "deportivo alaves"): "Alaves",
    ("SP1", "espanyol barcelona"): "Espanol",
    ("SP1", "rcd espanyol"): "Espanol",
    ("SP1", "rayo vallecano"): "Vallecano",
    ("SP1", "real valladolid"): "Valladolid",
    ("SP1", "sd eibar"): "Eibar",
    ("SP1", "malaga"): "Malaga",
    # Almanya (D1)
    ("D1", "bayern munchen"): "Bayern Munich",
    ("D1", "bayer leverkusen"): "Leverkusen",
    ("D1", "borussia dortmund"): "Dortmund",
    ("D1", "borussia monchengladbach"): "M'gladbach",
    ("D1", "bor monchengladbach"): "M'gladbach",
    ("D1", "eintracht frankfurt"): "Ein Frankfurt",
    ("D1", "rasenballsport leipzig"): "RB Leipzig",
    ("D1", "rb leipzig"): "RB Leipzig",
    ("D1", "union berlin"): "Union Berlin",
    ("D1", "hertha bsc"): "Hertha",
    ("D1", "hertha berlin"): "Hertha",
    ("D1", "koln"): "FC Koln",
    ("D1", "mainz"): "Mainz",
    ("D1", "hoffenheim"): "Hoffenheim",
    ("D1", "schalke"): "Schalke 04",
    ("D1", "stuttgart"): "Stuttgart",
    ("D1", "freiburg"): "Freiburg",
    ("D1", "heidenheim"): "Heidenheim",
    ("D1", "wolfsburg"): "Wolfsburg",
    ("D1", "werder bremen"): "Werder Bremen",
    ("D1", "augsburg"): "Augsburg",
    # Fransa (F1)
    ("F1", "paris saint germain"): "Paris SG",
    ("F1", "psg"): "Paris SG",
    ("F1", "olympique lyonnais"): "Lyon",
    ("F1", "olympique de marseille"): "Marseille",
    ("F1", "olympique marseille"): "Marseille",
    ("F1", "as monaco"): "Monaco",
    ("F1", "stade rennais"): "Rennes",
    ("F1", "stade brestois"): "Brest",
    ("F1", "stade de reims"): "Reims",
    ("F1", "rc lens"): "Lens",
    ("F1", "lille osc"): "Lille",
    ("F1", "ogc nice"): "Nice",
    ("F1", "saint etienne"): "St Etienne",
    ("F1", "as saint etienne"): "St Etienne",
    ("F1", "rc strasbourg alsace"): "Strasbourg",
    ("F1", "toulouse"): "Toulouse",
    ("F1", "girondins de bordeaux"): "Bordeaux",
    ("F1", "montpellier"): "Montpellier",
    # Monako kulübü Fransa Ligue 1'de oynar
    ("MCO", "as monaco"): "Monaco",
    ("MCO", "monaco"): "Monaco",
    # Portekiz (P1)
    ("P1", "sporting clube de portugal"): "Sp Lisbon",
    ("P1", "sporting cp"): "Sp Lisbon",
    ("P1", "sporting lisbon"): "Sp Lisbon",
    ("P1", "sport lisboa e benfica"): "Benfica",
    ("P1", "sl benfica"): "Benfica",
    ("P1", "fc porto"): "Porto",
    ("P1", "sporting clube de braga"): "Sp Braga",
    ("P1", "sc braga"): "Sp Braga",
    ("P1", "vitoria guimaraes"): "Guimaraes",
    ("P1", "vitoria sc"): "Guimaraes",
    ("P1", "vitoria de guimaraes"): "Guimaraes",
    ("P1", "pacos de ferreira"): "Pacos Ferreira",
    ("P1", "rio ave"): "Rio Ave",
    ("P1", "belenenses"): "Belenenses",
    ("P1", "estoril praia"): "Estoril",
    ("P1", "arouca"): "Arouca",
    ("P1", "santa clara"): "Santa Clara",
    ("P1", "maritimo"): "Maritimo",
    # Belçika (B1)
    ("B1", "club brugge"): "Club Brugge",
    ("B1", "royal union saint gilloise"): "St. Gilloise",
    ("B1", "union saint gilloise"): "St. Gilloise",
    ("B1", "royale union saint gilloise"): "St. Gilloise",
    ("B1", "rsc anderlecht"): "Anderlecht",
    ("B1", "krc genk"): "Genk",
    ("B1", "kaa gent"): "Gent",
    ("B1", "royal antwerp"): "Antwerp",
    ("B1", "standard de liege"): "Standard",
    ("B1", "standard liege"): "Standard",
    ("B1", "cercle brugge"): "Cercle Brugge",
    ("B1", "zulte waregem"): "Waregem",
    # Hollanda (N1)
    ("N1", "psv"): "PSV Eindhoven",
    ("N1", "psv eindhoven"): "PSV Eindhoven",
    ("N1", "afc ajax"): "Ajax",
    ("N1", "feyenoord rotterdam"): "Feyenoord",
    ("N1", "az"): "AZ Alkmaar",
    ("N1", "az alkmaar"): "AZ Alkmaar",
    ("N1", "twente"): "Twente",
    ("N1", "go ahead eagles"): "Go Ahead Eagles",
    ("N1", "utrecht"): "Utrecht",
    ("N1", "vitesse"): "Vitesse",
    # Türkiye (T1)
    ("T1", "istanbul basaksehir"): "Buyuksehyr",
    ("T1", "medipol basaksehir"): "Buyuksehyr",
    ("T1", "rams basaksehir"): "Buyuksehyr",
    ("T1", "basaksehir"): "Buyuksehyr",
    ("T1", "fenerbahce"): "Fenerbahce",
    ("T1", "besiktas"): "Besiktas",
    ("T1", "galatasaray"): "Galatasaray",
    ("T1", "trabzonspor"): "Trabzonspor",
    ("T1", "adana demirspor"): "Ad. Demirspor",
    ("T1", "samsunspor"): "Samsunspor",
    ("T1", "sivasspor"): "Sivasspor",
    ("T1", "konyaspor"): "Konyaspor",
    ("T1", "alanyaspor"): "Alanyaspor",
    ("T1", "bursaspor"): "Bursaspor",
    ("T1", "goztepe"): "Goztep",
    ("T1", "caykur rizespor"): "Rizespor",
    ("T1", "karabukspor"): "Karabukspor",
    ("T1", "osmanlispor"): "Osmanlispor",
    ("T1", "yeni malatyaspor"): "Yeni Malatyaspor",
    ("T1", "akhisarspor"): "Akhisar Belediyespor",
    ("T1", "eskisehirspor"): "Eskisehirspor",
    ("T1", "gaziantepspor"): "Gaziantepspor",
    # Yunanistan (G1)
    ("G1", "olympiacos"): "Olympiakos",
    ("G1", "olympiakos"): "Olympiakos",
    ("G1", "olympiacos piraeus"): "Olympiakos",
    ("G1", "panathinaikos"): "Panathinaikos",
    ("G1", "paok"): "PAOK",
    ("G1", "paok thessaloniki"): "PAOK",
    ("G1", "aek athens"): "AEK",
    ("G1", "aek athen"): "AEK",
    ("G1", "aek"): "AEK",
    ("G1", "aris thessaloniki"): "Aris",
    ("G1", "asteras tripolis"): "Asteras Tripolis",
    ("G1", "atromitos"): "Atromitos",
    ("G1", "ofi crete"): "OFI Crete",
    # Danimarka (DNK)
    ("DNK", "kobenhavn"): "FC Copenhagen",
    ("DNK", "fc kobenhavn"): "FC Copenhagen",
    ("DNK", "copenhagen"): "FC Copenhagen",
    ("DNK", "midtjylland"): "Midtjylland",
    ("DNK", "brondby"): "Brondby",
    ("DNK", "nordsjaelland"): "Nordsjaelland",
    ("DNK", "silkeborg"): "Silkeborg",
    ("DNK", "agf"): "Aarhus",
    ("DNK", "agf aarhus"): "Aarhus",
    ("DNK", "randers"): "Randers FC",
    ("DNK", "aab"): "Aalborg",
    # Polonya (POL)
    ("POL", "legia warszawa"): "Legia",
    ("POL", "legia warsaw"): "Legia",
    ("POL", "lech poznan"): "Lech Poznan",
    ("POL", "rakow czestochowa"): "Rakow",
    ("POL", "jagiellonia bialystok"): "Jagiellonia",
    ("POL", "pogon szczecin"): "Pogon Szczecin",
    ("POL", "slask wroclaw"): "Slask Wroclaw",
    ("POL", "wisla krakow"): "Wisla",
    # Norveç (NOR)
    ("NOR", "bodo glimt"): "Bodo/Glimt",
    ("NOR", "molde"): "Molde",
    ("NOR", "rosenborg"): "Rosenborg",
    ("NOR", "viking"): "Viking",
    ("NOR", "brann"): "Brann",
    ("NOR", "lillestrom"): "Lillestrom",
    ("NOR", "stromsgodset"): "Stromsgodset",
    # İsviçre (SWZ)
    ("SWZ", "young boys"): "Young Boys",
    ("SWZ", "bsc young boys"): "Young Boys",
    ("SWZ", "basel"): "Basel",
    ("SWZ", "fc basel"): "Basel",
    ("SWZ", "zurich"): "Zurich",
    ("SWZ", "servette"): "Servette",
    ("SWZ", "lugano"): "Lugano",
    ("SWZ", "st gallen"): "St. Gallen",
    ("SWZ", "luzern"): "Luzern",
    # Avusturya (AUT)
    ("AUT", "red bull salzburg"): "Salzburg",
    ("AUT", "rb salzburg"): "Salzburg",
    ("AUT", "sturm graz"): "Sturm Graz",
    ("AUT", "rapid wien"): "SK Rapid",
    ("AUT", "austria wien"): "Austria Vienna",
    ("AUT", "lask"): "LASK",
    ("AUT", "wolfsberger"): "Wolfsberger AC",
    ("AUT", "hartberg"): "Hartberg",
    # İskoçya (SC0)
    ("SC0", "celtic"): "Celtic",
    ("SC0", "rangers"): "Rangers",
    ("SC0", "heart of midlothian"): "Hearts",
    ("SC0", "aberdeen"): "Aberdeen",
    ("SC0", "hibernian"): "Hibernian",
    ("SC0", "kilmarnock"): "Kilmarnock",
    ("SC0", "dundee united"): "Dundee United",
    ("SC0", "motherwell"): "Motherwell",
}

_STOP_TOKENS = {
    "fc", "cf", "sc", "sk", "fk", "ac", "as", "sv", "bk", "kv", "afc", "bsc",
    "bv", "jk", "if", "nk", "gnk", "ssc", "cd", "ud", "rc", "rcd", "vfb",
    "vfl", "tsg", "fsv", "ssv", "ogc", "osc", "rsc", "krc", "kaa", "sl",
    "ik", "bsk", "us", "ss", "bc", "ks", "mks", "kks", "ac", "fk", "pfc",
    "1", "04", "05", "07", "09", "1907", "1909", "1899", "1910", "1919",
    "1923", "1925", "1967", "29", "96", "98", "de", "la", "el", "the",
    "club", "futbol", "football", "calcio", "sport", "clube", "sporting",
    "kulubu", "spor", "belediye", "belediyespor",
}

_SPECIAL_CHARS = str.maketrans({
    "ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
    "ç": "c", "Ç": "c", "ö": "o", "Ö": "o", "ü": "u", "Ü": "u",
    "ø": "o", "Ø": "o", "å": "a", "Å": "a", "ł": "l", "Ł": "l",
    "ß": "ss", "æ": "ae", "œ": "oe",
})


def normalize_name(name: str) -> str:
    s = name.translate(_SPECIAL_CHARS)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def strip_tokens(name: str) -> str:
    norm = normalize_name(name)
    tokens = [t for t in norm.split() if t not in _STOP_TOKENS]
    return " ".join(tokens) if tokens else norm


def match_team_name(
    raw_name: str,
    country_code: str,
    league_code: str | None,
    domestic_teams_by_league: dict[str, list[str]],
) -> tuple[str, bool]:
    """Uluslararası takım adını yerel lig kanonik adına eşleştirir.

    Döndürür: (matched_name, was_matched_to_domestic)
    """
    # Monaco özel kuralı (MCO -> F1)
    if country_code == "MCO":
        league_code = "F1"

    norm = normalize_name(raw_name)
    stripped = strip_tokens(raw_name)

    # 1) Doğrudan küratörlü alias kontrolü
    for key_lg in (league_code, country_code):
        if not key_lg:
            continue
        if (key_lg, norm) in CURATED_ALIASES:
            cand = CURATED_ALIASES[(key_lg, norm)]
            if league_code and cand in domestic_teams_by_league.get(league_code, []):
                return cand, True
        if (key_lg, stripped) in CURATED_ALIASES:
            cand = CURATED_ALIASES[(key_lg, stripped)]
            if league_code and cand in domestic_teams_by_league.get(league_code, []):
                return cand, True

    # 2) Aynı ülke ligindeki takımlarla tam / token temizlenmiş / bulanık eşleşme
    if league_code and league_code in domestic_teams_by_league:
        candidates = domestic_teams_by_league[league_code]
        # Tam eşleşme
        for c in candidates:
            if normalize_name(c) == norm:
                return c, True
        # Token temizlenmiş tam eşleşme
        for c in candidates:
            cs = strip_tokens(c)
            if cs and cs == stripped:
                return c, True
        # İçerme eşleşmesi (ör. "galatasaray sk" <-> "galatasaray")
        best_contain = None
        for c in candidates:
            cs = strip_tokens(c)
            if len(cs) >= 4 and (cs in stripped.split() or (len(stripped) >= 4 and stripped in cs.split())):
                if best_contain is None or len(cs) > len(strip_tokens(best_contain)):
                    best_contain = c
        if best_contain:
            return best_contain, True

        # Bulanık eşleşme (aynı ülke içinde güvenli eşik >= 0.80)
        best_cand = None
        best_score = 0.0
        for c in candidates:
            sc = SequenceMatcher(None, stripped, strip_tokens(c)).ratio()
            if sc > best_score:
                best_score = sc
                best_cand = c
        if best_cand and best_score >= 0.80:
            return best_cand, True

    # Yerel liglerde olmayan kulüp (ör. Real Madrid'in oynadığı Palmeiras, Dinamo Zagreb vb.)
    clean = re.sub(r"\s+", " ", raw_name).strip()
    return f"{clean} ({country_code})" if country_code else clean, False
