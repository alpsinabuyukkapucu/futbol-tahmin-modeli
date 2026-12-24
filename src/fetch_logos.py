"""Veritabanındaki tüm futbol kulüplerinin resmi logolarını çok katmanlı kaynaklardan
çekip `data/logos/` klasörüne indirir ve SQLite `team_logos` tablosuna kaydeder.

Kaynak katmanları:
  1. ESPN Public Soccer API (55+ ulusal 1./2. lig + UEFA & FIFA turnuva kataloğu)
  2. TheSportsDB Public API (kalan kulüpler için arama)
  3. Wikipedia / Wikimedia REST API (nadir kulüpler için son yedek)

Kullanım:
    python -u -m src.fetch_logos
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
from difflib import SequenceMatcher
from pathlib import Path
import re
import sys
import time
from typing import Optional
import unicodedata

import requests

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import BASE_DIR, DB_PATH, DOMESTIC_LEAGUE_CODES
from src.database import get_connection
from src.logos import LOGOS_DIR, init_logos_table
from src.team_matcher import CURATED_ALIASES, normalize_name, strip_tokens

USER_AGENT = "FutbolTahminModeli/1.0 (Educational Football Analytics; local logo cache)"

# Bizim lig kodu -> ESPN lig slug'ları (1. + 2. ligler düşen takımlar dahil)
LEAGUE_TO_ESPN_SLUGS: dict[str, list[str]] = {
    "E0": ["eng.1", "eng.2", "eng.3"],
    "SP1": ["esp.1", "esp.2"],
    "I1": ["ita.1", "ita.2"],
    "D1": ["ger.1", "ger.2"],
    "F1": ["fra.1", "fra.2"],
    "P1": ["por.1", "por.2"],
    "N1": ["ned.1", "ned.2"],
    "B1": ["bel.1"],
    "T1": ["tur.1", "tur.2"],
    "G1": ["gre.1"],
    "CZE": ["cze.1"],
    "DNK": ["den.1"],
    "POL": ["pol.1"],
    "NOR": ["nor.1"],
    "ISR": ["isr.1"],
    "SWZ": ["sui.1"],
    "AUT": ["aut.1"],
    "SC0": ["sco.1", "sco.2"],
}

# Avrupa / Dünya kupaları + lig dışı 271 kulübü yakalamak için ek ESPN ligleri
EXTRA_ESPN_SLUGS: list[str] = [
    "uefa.champions",
    "uefa.europa",
    "uefa.europa.conf",
    "fifa.cwc",
    "rus.1",
    "ukr.1",
    "swe.1",
    "fin.1",
    "irl.1",
    "rou.1",
    "hun.1",
    "cro.1",
    "srb.1",
    "bul.1",
    "svk.1",
    "svn.1",
    "cyp.1",
    "bra.1",
    "arg.1",
    "mex.1",
    "usa.1",
    "ksa.1",
    "jpn.1",
    "aus.1",
    "rsa.1",
    "egy.1",
    "chi.1",
    "col.1",
    "ecu.1",
    "uru.1",
    "par.1",
    "chn.1",
    "kor.1",
    "wal.1",
    "nir.1",
    "isl.1",
]

# Kısa / kısaltılmış football-data.co.uk takım adları -> arama dostu tam isimler
DB_TO_SEARCH_NAMES: dict[str, list[str]] = {
    "Man United": ["Manchester United"],
    "Man City": ["Manchester City"],
    "Nott'm Forest": ["Nottingham Forest"],
    "West Brom": ["West Bromwich Albion"],
    "Wolves": ["Wolverhampton Wanderers"],
    "QPR": ["Queens Park Rangers"],
    "Sheffield Weds": ["Sheffield Wednesday"],
    "Ath Madrid": ["Atletico Madrid", "Atlético Madrid"],
    "Ath Bilbao": ["Athletic Club", "Athletic Bilbao"],
    "Sociedad": ["Real Sociedad"],
    "Betis": ["Real Betis"],
    "Celta": ["Celta Vigo"],
    "Espanol": ["Espanyol", "RCD Espanyol"],
    "Vallecano": ["Rayo Vallecano"],
    "La Coruna": ["Deportivo La Coruna", "Deportivo de La Coruña"],
    "Sp Gijon": ["Sporting Gijon"],
    "MGladbach": ["Borussia Monchengladbach", "Borussia Mönchengladbach"],
    "M'gladbach": ["Borussia Monchengladbach"],
    "Ein Frankfurt": ["Eintracht Frankfurt"],
    "FC Koln": ["1. FC Koln", "FC Cologne"],
    "Greuther Furth": ["SpVgg Greuther Furth"],
    "Fortuna Dusseldorf": ["Fortuna Dusseldorf"],
    "Paris SG": ["Paris Saint-Germain"],
    "St Etienne": ["AS Saint-Etienne", "Saint-Etienne"],
    "Evian Thonon Gaillard": ["Evian Thonon Gaillard"],
    "Sp Lisbon": ["Sporting CP", "Sporting Lisbon"],
    "Sp Braga": ["SC Braga", "Braga"],
    "Guimaraes": ["Vitoria Guimaraes", "Vitoria SC"],
    "Pacos Ferreira": ["Pacos de Ferreira"],
    "Buyuksehyr": ["Istanbul Basaksehir", "Basaksehir"],
    "Goztep": ["Goztepe", "Göztepe"],
    "Ad. Demirspor": ["Adana Demirspor"],
    "Karagumruk": ["Fatih Karagumruk"],
    "Gaziantep": ["Gaziantep FK"],
    "Rizespor": ["Caykur Rizespor"],
    "Ankaragucu": ["MKE Ankaragucu"],
    "St. Gilloise": ["Union Saint-Gilloise", "Royale Union Saint-Gilloise"],
    "Standard": ["Standard Liege"],
    "Waregem": ["Zulte Waregem"],
    "St Truiden": ["Sint-Truiden", "STVV"],
    "OH Leuven": ["Oud-Heverlee Leuven"],
    "Mouscron": ["Royal Excel Mouscron"],
    "Waasland-Beveren": ["SK Beveren", "Waasland-Beveren"],
    "Beerschot VA": ["Beerschot"],
    "RWD Molenbeek": ["RWD Molenbeek"],
    "PSV Eindhoven": ["PSV", "PSV Eindhoven"],
    "AZ Alkmaar": ["AZ", "AZ Alkmaar"],
    "For Sittard": ["Fortuna Sittard"],
    "Roda": ["Roda JC"],
    "Den Haag": ["ADO Den Haag"],
    "Graafschap": ["De Graafschap"],
    "NAC Breda": ["NAC Breda"],
    "AEK": ["AEK Athens"],
    "Olympiakos": ["Olympiacos", "Olympiakos"],
    "Aris": ["Aris Thessaloniki"],
    "OFI Crete": ["OFI"],
    "Giannina": ["PAS Giannina"],
    "Volos NFC": ["Volos"],
    "Lamia": ["PAS Lamia"],
    "Kallithea": ["Athens Kallithea"],
    "Verona": ["Hellas Verona"],
    "Milan": ["AC Milan"],
    "Inter": ["Internazionale", "Inter Milan"],
    "Spal": ["SPAL"],
    "Legia": ["Legia Warsaw", "Legia Warszawa"],
    "Rakow": ["Rakow Czestochowa"],
    "Jagiellonia": ["Jagiellonia Bialystok"],
    "Wisla": ["Wisla Krakow"],
    "Piast Gliwice": ["Piast Gliwice"],
    "Cracovia": ["KS Cracovia"],
    "SK Rapid": ["Rapid Vienna", "SK Rapid Wien"],
    "Austria Vienna": ["FK Austria Wien", "Austria Wien"],
    "Salzburg": ["Red Bull Salzburg", "FC Salzburg"],
    "Hearts": ["Heart of Midlothian"],
    "Dundee": ["Dundee FC"],
    "St Johnstone": ["St. Johnstone"],
    "St Mirren": ["St. Mirren"],
    "Partick": ["Partick Thistle"],
    "Inverness C": ["Inverness Caledonian Thistle"],
    "FC Copenhagen": ["FC Copenhagen", "F.C. Copenhagen"],
    "Aarhus": ["AGF Aarhus", "AGF"],
    "Aalborg": ["AaB", "Aalborg BK"],
    "Bodo/Glimt": ["Bodo/Glimt", "FK Bodo/Glimt"],
    "St. Gallen": ["FC St. Gallen"],
    "Grasshoppers": ["Grasshopper Club Zurich"],
    "Maccabi Tel Aviv": ["Maccabi Tel Aviv"],
    "Maccabi Haifa": ["Maccabi Haifa"],
    "H. Beer Sheva": ["Hapoel Beer Sheva"],
    "Sparta Prague": ["AC Sparta Prague"],
    "AC Sparta Praha (CZE)": ["Sparta Prague", "AC Sparta Praha"],
    "Slavia Prague": ["SK Slavia Prague"],
    "Plzen": ["Viktoria Plzen"],
    "Ostrava": ["Banik Ostrava"],
    "Liberec": ["Slovan Liberec", "FC Slovan Liberec"],
    "Bohemians": ["Bohemians 1905", "Bohemians Prague 1905"],
    "Hradec Kralove": ["FC Hradec Kralove"],
    "FK Pardubice": ["FK Pardubice", "Pardubice"],
    "1. FC Slovácko (CZE)": ["Slovacko", "1. FC Slovacko"],
    "FK Mladá Boleslav (CZE)": ["Mlada Boleslav"],
    "Charleroi": ["Sporting Charleroi", "RSC Charleroi"],
    "Oostende": ["KV Oostende"],
    "Zwolle": ["PEC Zwolle"],
    "Bordeaux": ["Girondins de Bordeaux", "Bordeaux"],
    "Ross County": ["Ross County"],
    "Hamilton": ["Hamilton Academical"],
    "Gornik Z.": ["Gornik Zabrze"],
    "Gornik Zabrze": ["Gornik Zabrze"],
    "Zaglebie": ["Zaglebie Lubin"],
    "Lechia Gdansk": ["Lechia Gdansk"],
    "Pogon Szczecin": ["Pogon Szczecin"],
    "Slask Wroclaw": ["Slask Wroclaw"],
    "Korona Kielce": ["Korona Kielce"],
    "Motor Lublin": ["Motor Lublin"],
    "GKS Katowice": ["GKS Katowice"],
    "Odd": ["Odds BK", "Odd Grenland"],
    "Haugesund": ["FK Haugesund"],
    "Stromsgodset": ["Stromsgodset IF"],
    "Stabaek": ["Stabaek Fotball"],
    "Altach": ["SCR Altach", "Rheindorf Altach"],
    "Admira": ["Admira Wacker", "FC Admira Wacker"],
    "LASK": ["LASK Linz", "LASK"],
    "Lausanne": ["FC Lausanne-Sport", "Lausanne Sport"],
    "Boavista": ["Boavista FC"],
    "Setubal": ["Vitoria de Setubal", "Vitoria Setubal"],
    "Chievo": ["Chievo Verona", "ChievoVerona"],
    "Xanthi": ["AO Xanthi", "Skoda Xanthi"],
    "Panionios": ["Panionios Athens", "Panionios"],
    "Hap. Ramat Gan": ["Hapoel Ramat Gan"],
    "Netanya": ["Maccabi Netanya"],
    "Kiryat Shmona": ["Hapoel Ironi Kiryat Shmona", "Ironi Kiryat Shmona"],
    "Crvena Zvezda (SRB)": ["Red Star Belgrade", "FK Crvena Zvezda"],
    "Ferencvárosi TC (HUN)": ["Ferencvaros", "Ferencvarosi TC"],
    "Dinamo Kiev (UKR)": ["Dynamo Kyiv", "Dynamo Kiev"],
    "CSKA Moskva (RUS)": ["CSKA Moscow"],
    "Lokomotiv Moskva (RUS)": ["Lokomotiv Moscow"],
    "Spartak Moskva (RUS)": ["Spartak Moscow"],
    "APOEL Nikosia (CYP)": ["APOEL Nicosia", "APOEL"],
    "Omonia Nikosia (CYP)": ["Omonia Nicosia", "AC Omonia"],
    "Amedspor": ["Amed Sportif", "Amed SK"],
    "Erzurumspor": ["Erzurumspor FK", "BB Erzurumspor"],
}


def _slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s[:90] or "team"


def _strip_country_suffix(name: str) -> tuple[str, str]:
    """'Shakhtar Donetsk (UKR)' -> ('Shakhtar Donetsk', 'UKR')."""
    m = re.match(r"^(.*?)\s*\(([A-Z]{2,3})\)\s*$", name.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return name.strip(), ""


def _build_reverse_alias_map() -> dict[str, list[str]]:
    rev: dict[str, list[str]] = {}
    for (_, alias_norm), canonical in CURATED_ALIASES.items():
        rev.setdefault(canonical, []).append(alias_norm)
    for canonical, names in DB_TO_SEARCH_NAMES.items():
        rev.setdefault(canonical, []).extend(names)
    return rev


def _load_all_db_teams(db_path: Path = DB_PATH) -> list[tuple[str, str]]:
    """Veritabanındaki tüm benzersiz takımları `(team_name, primary_league_code)` olarak döndürür."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT team, league_code, COUNT(*) AS cnt FROM (
                SELECT home_team AS team, league_code FROM matches
                UNION ALL
                SELECT away_team AS team, league_code FROM matches
            )
            GROUP BY team, league_code
            """
        ).fetchall()
        has_fixtures = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fixtures'"
        ).fetchone()
        fix_rows = (
            conn.execute(
                """
                SELECT DISTINCT team, league_code FROM (
                    SELECT home_team AS team, league_code FROM fixtures
                    UNION
                    SELECT away_team AS team, league_code FROM fixtures
                )
                """
            ).fetchall()
            if has_fixtures
            else []
        )

    best: dict[str, tuple[int, int, str]] = {}
    for team, lg, cnt in rows:
        is_dom = 1 if lg in DOMESTIC_LEAGUE_CODES else 0
        prev = best.get(team)
        if prev is None or (is_dom, cnt) > (prev[0], prev[1]):
            best[team] = (is_dom, int(cnt), str(lg))
    for team, lg in fix_rows:
        if team not in best:
            is_dom = 1 if lg in DOMESTIC_LEAGUE_CODES else 0
            best[team] = (is_dom, 0, str(lg))

    # Önce yerel lig takımları ve yüksek maç sayısına sahip olanlar
    ordered = sorted(best.items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]))
    return [(team, info[2]) for team, info in ordered]


# ---------------------------------------------------------------------------
# Katman 1: ESPN Toplu Katalog
# ---------------------------------------------------------------------------
def _fetch_espn_slug(slug: str) -> tuple[str, list[dict]]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams?limit=250"
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=12)
        if r.status_code != 200:
            return slug, []
        data = r.json()
        teams_out: list[dict] = []
        for sport in data.get("sports", []):
            for league in sport.get("leagues", []):
                for entry in league.get("teams", []):
                    t = entry.get("team", entry)
                    logos = t.get("logos") or []
                    logo_url = ""
                    if logos:
                        logo_url = logos[0].get("href", "")
                    elif t.get("id"):
                        logo_url = f"https://a.espncdn.com/i/teamlogos/soccer/500/{t['id']}.png"
                    if not logo_url:
                        continue
                    names = {
                        str(t.get("displayName") or "").strip(),
                        str(t.get("shortDisplayName") or "").strip(),
                        str(t.get("name") or "").strip(),
                        str(t.get("location") or "").strip(),
                    }
                    names.discard("")
                    teams_out.append(
                        {
                            "id": str(t.get("id", "")),
                            "display_name": str(t.get("displayName") or t.get("name") or ""),
                            "names": list(names),
                            "norm_names": [normalize_name(n) for n in names if normalize_name(n)],
                            "stripped_names": [strip_tokens(n) for n in names if strip_tokens(n)],
                            "logo_url": logo_url,
                            "slug": slug,
                        }
                    )
        return slug, teams_out
    except Exception:
        return slug, []


def _build_espn_catalog() -> tuple[dict[str, list[dict]], list[dict]]:
    all_slugs = list(dict.fromkeys([s for sl in LEAGUE_TO_ESPN_SLUGS.values() for s in sl] + EXTRA_ESPN_SLUGS))
    by_slug: dict[str, list[dict]] = {}
    unique_by_id: dict[str, dict] = {}

    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(_fetch_espn_slug, slug) for slug in all_slugs]
        for fut in as_completed(futs):
            slug, items = fut.result()
            if items:
                by_slug[slug] = items
                for it in items:
                    key = it["id"] or it["display_name"]
                    if key not in unique_by_id:
                        unique_by_id[key] = it

    return by_slug, list(unique_by_id.values())


def _match_in_espn_pool(
    query_variants: list[str],
    pool: list[dict],
    fuzzy_threshold: float = 0.86,
) -> Optional[dict]:
    if not pool:
        return None
    q_norms = [normalize_name(q) for q in query_variants if normalize_name(q)]
    q_strips = [strip_tokens(q) for q in query_variants if strip_tokens(q)]

    # 1) Tam normalize eşleşme
    for qn in q_norms:
        for item in pool:
            if qn in item["norm_names"]:
                return item

    # 2) Token temizlenmiş tam eşleşme
    for qs in q_strips:
        if len(qs) < 3:
            continue
        for item in pool:
            if qs in item["stripped_names"]:
                return item

    # 3) Yüksek eşikli bulanık eşleşme
    best_item = None
    best_score = 0.0
    for qs in q_strips:
        if len(qs) < 4:
            continue
        for item in pool:
            for cs in item["stripped_names"]:
                if len(cs) < 4:
                    continue
                sc = SequenceMatcher(None, qs, cs).ratio()
                if sc > best_score:
                    best_score = sc
                    best_item = item
    if best_item and best_score >= fuzzy_threshold:
        return best_item
    return None


# ---------------------------------------------------------------------------
# Katman 2: ESPN Global Search API (düşen kulüpler, alt ligler, Avrupa ön elemeleri)
# ---------------------------------------------------------------------------
_WOMEN_OR_YOUTH_RE = re.compile(
    r"\b(women|woman|femenino|feminin|feminine|frauen|ladies|girls|u17|u18|u19|u20|u21|u23|reserves|youth|b team|ii)\b",
    re.IGNORECASE,
)


def _search_espn_global(
    query_variants: list[str],
    primary_league: str,
    session: requests.Session,
) -> Optional[tuple[str, str, str]]:
    """ESPN küresel futbol arama API'sinden erkek A takımı logosu arar."""
    preferred_slugs = set(LEAGUE_TO_ESPN_SLUGS.get(primary_league, []))
    seen_q: set[str] = set()
    best_overall: Optional[tuple[float, str, str, str]] = None

    for raw_q in query_variants:
        q = raw_q.strip()
        if not q or len(q) < 2 or q.lower() in seen_q:
            continue
        seen_q.add(q.lower())
        q_norm = normalize_name(q)
        q_strip = strip_tokens(q)

        try:
            r = session.get(
                "https://site.web.api.espn.com/apis/common/v3/search",
                params={"query": q, "limit": 8, "type": "team", "sport": "soccer"},
                timeout=10,
            )
            if r.status_code != 200:
                continue
            items = (r.json() or {}).get("items") or []
            for it in items:
                if str(it.get("sport", "")).lower() != "soccer":
                    continue
                dname = str(it.get("displayName") or it.get("name") or "").strip()
                slug = str(it.get("defaultLeagueSlug") or it.get("league") or "").lower()
                if not dname:
                    continue
                if _WOMEN_OR_YOUTH_RE.search(dname) or ".w" in slug or "women" in slug or "wsl" in slug:
                    continue

                logos = it.get("logos") or []
                logo_url = logos[0].get("href", "") if logos else ""
                if not logo_url and it.get("id"):
                    logo_url = f"https://a.espncdn.com/i/teamlogos/soccer/500/{it['id']}.png"
                if not logo_url:
                    continue

                cand_texts = [
                    dname,
                    str(it.get("name") or ""),
                    str(it.get("location") or ""),
                ]
                score = 0.0
                for ct in cand_texts:
                    cn = normalize_name(ct)
                    cs = strip_tokens(ct)
                    if not cn:
                        continue
                    if cn == q_norm:
                        score = max(score, 1.0)
                    elif cs and q_strip and cs == q_strip:
                        score = max(score, 0.96)
                    elif cs and q_strip and (
                        (len(q_strip) >= 4 and q_strip in cs.split())
                        or (len(cs) >= 4 and cs in q_strip.split())
                    ):
                        score = max(score, 0.90)
                    elif cs and q_strip:
                        score = max(score, SequenceMatcher(None, q_strip, cs).ratio())

                if preferred_slugs and slug in preferred_slugs:
                    score += 0.08
                elif preferred_slugs and any(slug.startswith(ps.split(".")[0] + ".") for ps in preferred_slugs):
                    score += 0.04

                if score >= 0.78 and (best_overall is None or score > best_overall[0]):
                    best_overall = (score, logo_url, dname, slug or "global")
                    if score >= 1.02:
                        return logo_url, dname, slug or "global"
        except Exception:
            continue

    if best_overall is not None:
        return best_overall[1], best_overall[2], best_overall[3]
    return None


LEAGUE_TO_COUNTRY_HINT: dict[str, str] = {
    "E0": "England",
    "SP1": "Spain",
    "I1": "Italy",
    "D1": "Germany",
    "F1": "France",
    "P1": "Portugal",
    "N1": "Netherlands",
    "B1": "Belgium",
    "T1": "Turkey",
    "G1": "Greece",
    "CZE": "Czech",
    "DNK": "Denmark",
    "POL": "Poland",
    "NOR": "Norway",
    "ISR": "Israel",
    "SWZ": "Switzerland",
    "AUT": "Austria",
    "SC0": "Scotland",
}

_NON_FOOTBALL_TITLE_RE = re.compile(
    r"\b(b\.c\.|basketball|volleyball|handball|hockey|rugby|women|ladies|femenino|frauen|season|stadium|arena|derby|manager|player|u19|u21)\b",
    re.IGNORECASE,
)


def _wiki_page_to_logo(p: dict, q_strip: str) -> Optional[tuple[float, str, str]]:
    title = str(p.get("title") or "")
    pimg = str(p.get("pageimage") or "")
    thumb = str((p.get("thumbnail") or {}).get("source") or "")
    if not title or not thumb or not pimg:
        return None
    if _NON_FOOTBALL_TITLE_RE.search(title):
        return None
    low_img = pimg.lower()
    if not (low_img.endswith(".svg") or low_img.endswith(".png")):
        return None
    if any(bad in low_img for bad in ("flag_of_", "map_", "location", "stadium", "kit_body", "commons-logo")):
        return None
    t_strip = strip_tokens(title)
    if not t_strip or not q_strip:
        return None
    if t_strip == q_strip:
        sc = 1.0
    elif len(q_strip) >= 4 and (q_strip in t_strip.split() or t_strip in q_strip.split()):
        sc = 0.90
    else:
        sc = SequenceMatcher(None, q_strip, t_strip).ratio()
    if any(tok in low_img for tok in ("logo", "crest", "badge", "emblem", "herb", "wappen", "escudo")):
        sc += 0.06
    return (sc, thumb, title) if sc >= 0.70 else None


def _batch_wikipedia_logos(
    items: list[tuple[str, str, list[str]]],
    session: requests.Session,
) -> dict[str, tuple[str, str]]:
    """50'şerli toplu `titles=` + nazik tek-iş-parçacıklı arama ile rate-limit yemeden Wikipedia logolarını çeker."""
    found: dict[str, tuple[str, str]] = {}

    # Aşama A: 45'erli toplu doğrudan başlık sorgusu (sıfır arama yükü, ~16 istek!)
    cand_to_team: dict[str, str] = {}
    all_titles: list[str] = []
    for t_name, _lg, variants in items:
        base = variants[0].strip()
        cands = [base, f"{base} F.C.", f"FC {base}"]
        if len(variants) > 1 and variants[1].strip():
            cands.append(variants[1].strip())
        for cand in dict.fromkeys(cands):
            if cand and cand not in cand_to_team:
                cand_to_team[cand] = t_name
                all_titles.append(cand)

    total_chunks = (len(all_titles) + 44) // 45
    for idx_c, i in enumerate(range(0, len(all_titles), 45), 1):
        chunk = all_titles[i : i + 45]
        try:
            r = session.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "titles": "|".join(chunk),
                    "redirects": 1,
                    "prop": "pageimages",
                    "piprop": "thumbnail|name",
                    "pilicense": "any",
                    "pithumbsize": 180,
                    "format": "json",
                },
                timeout=10,
            )
            if r.status_code == 429:
                time.sleep(1.5)
                continue
            if r.status_code != 200:
                continue
            qdata = r.json().get("query") or {}
            norm_map = {n["to"]: n["from"] for n in qdata.get("normalized", [])}
            redir_map: dict[str, list[str]] = {}
            for rd in qdata.get("redirects", []):
                redir_map.setdefault(rd["to"], []).append(rd["from"])

            for p in (qdata.get("pages") or {}).values():
                if "missing" in p:
                    continue
                ptitle = str(p.get("title") or "")
                origins = [ptitle]
                if ptitle in redir_map:
                    origins.extend(redir_map[ptitle])
                expanded = []
                for o in origins:
                    expanded.append(o)
                    if o in norm_map:
                        expanded.append(norm_map[o])
                for orig in expanded:
                    t_name = cand_to_team.get(orig)
                    if t_name and t_name not in found:
                        res = _wiki_page_to_logo(p, strip_tokens(_strip_country_suffix(t_name)[0]))
                        if res:
                            found[t_name] = (res[1], res[2])
        except Exception:
            continue
        if idx_c % 5 == 0 or idx_c == total_chunks:
            print(f"  Wikipedia batch: {idx_c}/{total_chunks} (eşleşen: {len(found)})", flush=True)
        time.sleep(0.15)

    print(f"  Wikipedia toplu başlık eşleşmesi: {len(found)}/{len(items)}", flush=True)
    return found


def _search_wikipedia_logo(
    query_variants: list[str],
    primary_league: str,
    session: requests.Session,
) -> Optional[tuple[str, str]]:
    """Wikipedia REST API (`pilicense=any`) ile şeffaf PNG/SVG kulüp logosu arar."""
    country_hint = LEAGUE_TO_COUNTRY_HINT.get(primary_league, "")
    seen_q: set[str] = set()

    for raw_q in query_variants:
        q = raw_q.strip()
        if not q or len(q) < 2 or q.lower() in seen_q:
            continue
        seen_q.add(q.lower())
        q_strip = strip_tokens(q)
        sq = f"{q} {country_hint} football club" if country_hint else f"{q} football club"

        try:
            r = session.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": sq,
                    "gsrlimit": 4,
                    "prop": "pageimages",
                    "piprop": "thumbnail|name",
                    "pilicense": "any",
                    "pithumbsize": 180,
                    "format": "json",
                },
                timeout=10,
            )
            if r.status_code == 429:
                time.sleep(2.5)
                continue
            if r.status_code != 200:
                continue
            pages = list((r.json().get("query") or {}).get("pages", {}).values())
            best: Optional[tuple[float, str, str]] = None
            for p in pages:
                res = _wiki_page_to_logo(p, q_strip)
                if res and (best is None or res[0] > best[0]):
                    best = res
            if best:
                return best[1], best[2]
        except Exception:
            continue
    return None


def _search_thesportsdb(query_variants: list[str], session: requests.Session) -> Optional[tuple[str, str]]:
    seen_q: set[str] = set()
    for raw_q in query_variants:
        q = raw_q.strip()
        if not q or q.lower() in seen_q:
            continue
        seen_q.add(q.lower())
        try:
            r = session.get(
                "https://www.thesportsdb.com/api/v1/json/3/searchteams.php",
                params={"t": q},
                timeout=10,
            )
            if r.status_code == 429:
                time.sleep(1.5)
                continue
            if r.status_code != 200:
                continue
            teams = (r.json() or {}).get("teams") or []
            q_strip = strip_tokens(q)
            best_badge = None
            best_name = ""
            best_score = 0.0
            for t in teams:
                if str(t.get("strSport", "")).lower() != "soccer":
                    continue
                badge = t.get("strBadge") or t.get("strTeamBadge") or ""
                if not badge:
                    continue
                cand_names = [
                    str(t.get("strTeam") or ""),
                    str(t.get("strTeamAlternate") or ""),
                    str(t.get("strTeamShort") or ""),
                ]
                for cn in cand_names:
                    for part in cn.split(","):
                        ps = strip_tokens(part)
                        if not ps:
                            continue
                        sc = 1.0 if ps == q_strip else SequenceMatcher(None, q_strip, ps).ratio()
                        if sc > best_score:
                            best_score = sc
                            best_badge = badge
                            best_name = str(t.get("strTeam") or q)
            if best_badge and best_score >= 0.78:
                return best_badge, best_name
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
# Logo Dosyasını Yerele İndirme
# ---------------------------------------------------------------------------
def _download_logo_file(team_name: str, logo_url: str, session: requests.Session) -> str:
    if not logo_url:
        return ""
    LOGOS_DIR.mkdir(parents=True, exist_ok=True)
    slug = _slugify(team_name)
    # ESPN 500px logoları için 160px combiner (hem keskin hem çok hafif ~5-12 KB!)
    fetch_url = logo_url
    if "a.espncdn.com/i/teamlogos/" in logo_url and "combiner" not in logo_url:
        rel = logo_url.split("a.espncdn.com", 1)[1]
        fetch_url = f"https://a.espncdn.com/combiner/i?img={rel}&h=140&w=140"

    dest = LOGOS_DIR / f"{slug}.png"
    if dest.exists() and dest.stat().st_size > 150:
        return str(dest.relative_to(BASE_DIR)).replace("\\", "/")

    for try_url in (fetch_url, logo_url):
        try:
            r = session.get(try_url, timeout=12)
            if r.status_code == 200 and len(r.content) > 150:
                ctype = r.headers.get("content-type", "").lower()
                if "svg" in ctype or try_url.lower().endswith(".svg"):
                    dest = LOGOS_DIR / f"{slug}.svg"
                dest.write_bytes(r.content)
                return str(dest.relative_to(BASE_DIR)).replace("\\", "/")
        except Exception:
            continue
    return ""


def fetch_all_team_logos(
    db_path: Path = DB_PATH,
    use_thesportsdb: bool = True,
    max_tsdb_queries: int = 350,
    wiki_only: bool = False,
) -> dict[str, int]:
    """Veritabanındaki tüm takımlar için logoları bulur, indirir ve `team_logos` tablosuna kaydeder."""
    init_logos_table(db_path)
    teams = _load_all_db_teams(db_path)
    rev_aliases = _build_reverse_alias_map()

    # Halihazırda yerel dosyası indirilmiş kayıtları yükle (tekrar indirme yapma)
    with get_connection(db_path) as conn:
        existing = {
            r[0]: (r[1], r[2], r[3], r[4])
            for r in conn.execute(
                "SELECT team_name, logo_url, local_path, source, matched_name FROM team_logos"
            ).fetchall()
        }

    print(f"Toplam benzersiz takım: {len(teams)} (mevcut kayıt: {len(existing)})", flush=True)
    if wiki_only:
        espn_by_slug, espn_all = {}, []
    else:
        print("Katman 1: ESPN 55+ lig ve Avrupa/Dünya turnuva kataloğu indiriliyor...", flush=True)
        espn_by_slug, espn_all = _build_espn_catalog()
        print(f"  ESPN kataloğu hazır: {len(espn_by_slug)} lig/turnuva, {len(espn_all)} benzersiz kulüp.", flush=True)

    matched_records: dict[str, dict] = {}
    unmatched: list[tuple[str, str, list[str]]] = []
    unmatched_direct_wiki: list[tuple[str, str, list[str]]] = []

    for team_name, primary_lg in teams:
        # Mevcut ve yerel dosyası sağlam kaydı atla
        espn_already_404 = False
        if team_name in existing:
            ex_url, ex_local, ex_src, ex_mname = existing[team_name]
            if ex_local and (BASE_DIR / ex_local).exists() and (BASE_DIR / ex_local).stat().st_size > 150:
                continue
            if ex_src and ex_src.startswith("espn"):
                espn_already_404 = True

        clean_name, _ctry = _strip_country_suffix(team_name)
        variants = list(dict.fromkeys([clean_name] + rev_aliases.get(team_name, []) + [team_name]))

        if espn_already_404:
            # ESPN CDN'de görseli olmayan kulüpleri doğrudan Wikipedia katmanına aktar
            unmatched_direct_wiki.append((team_name, primary_lg, variants))
            continue

        # 1a) Önce kendi liginin ESPN havuzunda ara (yüksek isabet, düşük yanlış eşleşme)
        hit = None
        if primary_lg in LEAGUE_TO_ESPN_SLUGS:
            league_pool: list[dict] = []
            for s in LEAGUE_TO_ESPN_SLUGS[primary_lg]:
                league_pool.extend(espn_by_slug.get(s, []))
            hit = _match_in_espn_pool(variants, league_pool, fuzzy_threshold=0.80)

        # 1b) Kendi liginde yoksa tüm ESPN küresel havuzunda yüksek eşikle ara
        if hit is None:
            hit = _match_in_espn_pool(variants, espn_all, fuzzy_threshold=0.88)

        if hit is not None:
            matched_records[team_name] = {
                "team_name": team_name,
                "logo_url": hit["logo_url"],
                "source": f"espn:{hit['slug']}",
                "matched_name": hit["display_name"],
            }
        else:
            unmatched.append((team_name, primary_lg, variants))

    print(f"  Katman 1 (ESPN) eşleşen: {len(matched_records)} | Kalan: {len(unmatched)}", flush=True)

    # Katman 2: Kalan takımlar için ESPN Global Search API (çok yüksek kapsamlı!)
    espn_search_hits = 0
    still_unmatched: list[tuple[str, str, list[str]]] = []
    if unmatched and not wiki_only:
        print(f"Katman 2: Kalan {len(unmatched)} takım için ESPN Global Search taranıyor...", flush=True)

        def _espn_search_worker(item: tuple[str, str, list[str]]) -> tuple[str, str, list[str], Optional[tuple[str, str, str]]]:
            t_name, lg, variants = item
            s = requests.Session()
            s.headers.update({"User-Agent": USER_AGENT})
            res = _search_espn_global(variants[:3], lg, s)
            return t_name, lg, variants, res

        with ThreadPoolExecutor(max_workers=10) as ex:
            futs = [ex.submit(_espn_search_worker, item) for item in unmatched]
            for idx, fut in enumerate(as_completed(futs), 1):
                t_name, lg, variants, res = fut.result()
                if res:
                    logo_url, m_name, m_slug = res
                    matched_records[t_name] = {
                        "team_name": t_name,
                        "logo_url": logo_url,
                        "source": f"espn-search:{m_slug}",
                        "matched_name": m_name,
                    }
                    espn_search_hits += 1
                else:
                    still_unmatched.append((t_name, lg, variants))
                if idx % 80 == 0:
                    print(f"  ESPN Search ilerleme: {idx}/{len(unmatched)} (bulunan: {espn_search_hits})", flush=True)

        print(f"  Katman 2 (ESPN Search) ek eşleşen: {espn_search_hits} | Hâlâ kalan: {len(still_unmatched)}", flush=True)
    elif wiki_only:
        still_unmatched.extend(unmatched)

    # Katman 3: Son kalanlar + ESPN CDN 404 dönenler için Wikipedia (50'şerli batch + nazik arama)
    still_unmatched.extend(unmatched_direct_wiki)
    wiki_hits = 0
    if still_unmatched:
        print(f"Katman 3: Kalan {len(still_unmatched)} takım için Wikipedia toplu logo araması yapılıyor...", flush=True)
        ws = requests.Session()
        ws.headers.update({"User-Agent": USER_AGENT})
        wiki_found = _batch_wikipedia_logos(still_unmatched, ws)
        for t_name, (thumb_url, m_title) in wiki_found.items():
            matched_records[t_name] = {
                "team_name": t_name,
                "logo_url": thumb_url,
                "source": "wikipedia",
                "matched_name": m_title,
            }
            wiki_hits += 1
        print(f"  Katman 3 (Wikipedia) toplam eşleşen: {wiki_hits}", flush=True)
    tsdb_hits = wiki_hits

    # Tüm eşleşen logoları paralel olarak yerele indir
    print(f"\nToplam {len(matched_records)} kulübün logosu `data/logos/` klasörüne indiriliyor...", flush=True)
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    downloaded_ok = 0

    def _dl_worker(rec: dict) -> dict:
        s = requests.Session()
        s.headers.update({"User-Agent": USER_AGENT})
        local_rel = _download_logo_file(rec["team_name"], rec["logo_url"], s)
        return {
            "team_name": rec["team_name"],
            "logo_url": rec["logo_url"],
            "local_path": local_rel,
            "source": rec["source"],
            "matched_name": rec["matched_name"],
            "updated_at": now_iso,
        }

    final_rows: list[dict] = []
    # Wikimedia görsellerinde rate-limit olmaması için kontrollü eşzamanlılık (max_workers=3)
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_dl_worker, rec) for rec in matched_records.values()]
        for idx, fut in enumerate(as_completed(futs), 1):
            row = fut.result()
            if row["local_path"]:
                downloaded_ok += 1
            final_rows.append(row)
            if idx % 50 == 0:
                print(f"  İndirilen: {idx}/{len(matched_records)} (yerel dosya OK: {downloaded_ok})", flush=True)

    if final_rows:
        with get_connection(db_path) as conn:
            conn.executemany(
                """
                INSERT INTO team_logos (team_name, logo_url, local_path, source, matched_name, updated_at)
                VALUES (:team_name, :logo_url, :local_path, :source, :matched_name, :updated_at)
                ON CONFLICT(team_name) DO UPDATE SET
                    logo_url = excluded.logo_url,
                    local_path = COALESCE(NULLIF(excluded.local_path, ''), team_logos.local_path),
                    source = excluded.source,
                    matched_name = excluded.matched_name,
                    updated_at = excluded.updated_at;
                """,
                final_rows,
            )
            conn.commit()

    with get_connection(db_path) as conn:
        total_saved = conn.execute(
            "SELECT COUNT(*) FROM team_logos WHERE COALESCE(local_path, '') != ''"
        ).fetchone()[0]

    missing_count = len(teams) - int(total_saved)
    print(f"\nTAMAMLANDI: {total_saved}/{len(teams)} kulüp logosu yerel önbellekte hazır! (Eksik: {missing_count})", flush=True)
    return {
        "total_teams": len(teams),
        "espn_matched": len(matched_records) - tsdb_hits,
        "tsdb_matched": tsdb_hits,
        "downloaded_ok": downloaded_ok,
        "total_saved": int(total_saved),
        "missing": missing_count,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    fetch_all_team_logos(wiki_only=("--wiki-only" in sys.argv))


if __name__ == "__main__":
    main()
