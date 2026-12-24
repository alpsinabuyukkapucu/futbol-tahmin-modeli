"""Lig kurallarına göre sezon sonu pota ihtimalleri (Monte Carlo simülasyonu).

Mevcut puan durumu, kalan 2026/27 fikstürü ve birleşik Elo takım güçlerini kullanarak
her takımın Şampiyonluk, Top 2, Top 4, Top 5, Avrupa kupaları, play-off ve küme düşme
olasılıklarını vektörleştirilmiş NumPy simülasyonuyla hesaplar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from src.model import predict_match_probabilities


@dataclass(frozen=True)
class ZoneDef:
    """Ayrık lig bölgesi (yığılmış grafik ve renkli lejant için)."""

    key: str
    label: str
    start: int  # 1-tabanlı başlangıç sırası (dahil). Negatif ise sondan: -1 = son takım
    end: int    # 1-tabanlı bitiş sırası (dahil). Negatif ise sondan: -1 = son takım
    color: str


@dataclass(frozen=True)
class ThresholdDef:
    """Tabloda gösterilecek pota / hedef olasılık sütunu."""

    key: str
    label: str
    start: int  # 1-tabanlı (dahil)
    end: int    # 1-tabanlı (dahil). Negatif ise sondan: -1 = son takım


@dataclass(frozen=True)
class LeagueRule:
    """Bir lig veya turnuvanın sıra tabanlı pota kuralları."""

    code: str
    title: str
    format_note: str
    zones: list[ZoneDef] = field(default_factory=list)
    thresholds: list[ThresholdDef] = field(default_factory=list)
    is_knockout_league_phase: bool = False


def _resolve_bound(bound: int, n_teams: int) -> int:
    """Pozitif 1-tabanlı veya negatif sondan-tabanlı sınırı [1, n_teams] aralığına çeker."""
    if bound < 0:
        return max(1, min(n_teams, n_teams + 1 + bound))
    return max(1, min(n_teams, bound))


def resolve_range(start: int, end: int, n_teams: int) -> tuple[int, int]:
    s = _resolve_bound(start, n_teams)
    e = _resolve_bound(end, n_teams)
    return (s, e) if s <= e else (e, s)


# Standart renkler (koyu spor-analitik tema ile uyumlu)
_C_CHAMP = "#FACC15"     # Altın — Şampiyon
_C_UCL = "#10B981"       # Zümrüt — Şampiyonlar Ligi
_C_UCL_Q = "#2DD4BF"     # Turkuaz — ŞL Eleme
_C_UEL = "#38BDF8"       # Gök mavisi — Avrupa Ligi
_C_UECL = "#A78BFA"      # Lavanta — Konferans Ligi / Play-off
_C_PO = "#60A5FA"        # Mavi — Şampiyonluk Play-off / Orta-üst
_C_MID = "#334155"       # Arduvaz — Orta sıra / güvenli bölge
_C_REL_PO = "#FB923C"    # Turuncu — Düşme Play-off / Play-out
_C_REL = "#F43F5E"       # Gül kırmızısı — Küme Düşme / Elendi


def _std_thresholds(extra: list[ThresholdDef]) -> list[ThresholdDef]:
    return [
        ThresholdDef("champ", "Şampiyon", 1, 1),
        ThresholdDef("top2", "Top 2", 1, 2),
        ThresholdDef("top4", "Top 4", 1, 4),
        ThresholdDef("top5", "Top 5", 1, 5),
        *extra,
    ]


LEAGUE_RULES: dict[str, LeagueRule] = {
    "E0": LeagueRule(
        code="E0",
        title="Premier League (İngiltere)",
        format_note="20 takım · İlk 4 doğrudan Şampiyonlar Ligi, 5. Avrupa Ligi, son 3 takım Championship'e düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "ŞL (2–4)", 2, 4, _C_UCL),
            ZoneDef("uel", "Avrupa Ligi (5)", 5, 5, _C_UEL),
            ZoneDef("uecl", "Avrupa/Konf. (6)", 6, 6, _C_UECL),
            ZoneDef("mid", "Orta Sıra (7–17)", 7, -4, _C_MID),
            ZoneDef("rel", "Küme Düşme (Son 3)", -3, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("europe", "Avrupa (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme", -3, -1),
        ]),
    ),
    "I1": LeagueRule(
        code="I1",
        title="Serie A (İtalya)",
        format_note="20 takım · İlk 4 Şampiyonlar Ligi, 5. Avrupa Ligi, 6. Konferans Ligi, son 3 takım Serie B'ye düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "ŞL (2–4)", 2, 4, _C_UCL),
            ZoneDef("uel", "Avrupa Ligi (5)", 5, 5, _C_UEL),
            ZoneDef("uecl", "Konferans (6)", 6, 6, _C_UECL),
            ZoneDef("mid", "Orta Sıra (7–17)", 7, -4, _C_MID),
            ZoneDef("rel", "Küme Düşme (Son 3)", -3, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("europe", "Avrupa (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme", -3, -1),
        ]),
    ),
    "SP1": LeagueRule(
        code="SP1",
        title="La Liga (İspanya)",
        format_note="20 takım · İlk 4 Şampiyonlar Ligi, 5. Avrupa Ligi, 6. Konferans Ligi, son 3 takım Segunda'ya düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "ŞL (2–4)", 2, 4, _C_UCL),
            ZoneDef("uel", "Avrupa Ligi (5)", 5, 5, _C_UEL),
            ZoneDef("uecl", "Konferans (6)", 6, 6, _C_UECL),
            ZoneDef("mid", "Orta Sıra (7–17)", 7, -4, _C_MID),
            ZoneDef("rel", "Küme Düşme (Son 3)", -3, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("europe", "Avrupa (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme", -3, -1),
        ]),
    ),
    "D1": LeagueRule(
        code="D1",
        title="Bundesliga (Almanya)",
        format_note="18 takım · İlk 4 Şampiyonlar Ligi, 5. Avrupa Ligi, 6. Konferans, 16. düşme play-off'u, son 2 doğrudan düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "ŞL (2–4)", 2, 4, _C_UCL),
            ZoneDef("uel", "Avrupa Ligi (5)", 5, 5, _C_UEL),
            ZoneDef("uecl", "Konferans (6)", 6, 6, _C_UECL),
            ZoneDef("mid", "Orta Sıra (7–15)", 7, -4, _C_MID),
            ZoneDef("rel_po", "Düşme PO (16)", -3, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("europe", "Avrupa (İlk 6)", 1, 6),
            ThresholdDef("rel_po", "Düşme PO", -3, -3),
            ThresholdDef("rel", "Küme Düşme", -2, -1),
        ]),
    ),
    "F1": LeagueRule(
        code="F1",
        title="Ligue 1 (Fransa)",
        format_note="18 takım · İlk 3 doğrudan ŞL, 4. ŞL eleme, 5. AL, 6. Konferans, 16. düşme play-off'u, son 2 düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "ŞL (2–3)", 2, 3, _C_UCL),
            ZoneDef("ucl_q", "ŞL Eleme (4)", 4, 4, _C_UCL_Q),
            ZoneDef("uel", "Avrupa Ligi (5)", 5, 5, _C_UEL),
            ZoneDef("uecl", "Konferans (6)", 6, 6, _C_UECL),
            ZoneDef("mid", "Orta Sıra (7–15)", 7, -4, _C_MID),
            ZoneDef("rel_po", "Düşme PO (16)", -3, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("ucl_dir", "Doğr. ŞL (1–3)", 1, 3),
            ThresholdDef("europe", "Avrupa (İlk 6)", 1, 6),
            ThresholdDef("rel_po", "Düşme PO", -3, -3),
            ThresholdDef("rel", "Küme Düşme", -2, -1),
        ]),
    ),
    "T1": LeagueRule(
        code="T1",
        title="Süper Lig (Türkiye)",
        format_note="18 takım · Şampiyon ŞL, 2. ŞL eleme, 3. Avrupa Ligi, 4. Konferans Ligi, son 3 takım 1. Lig'e düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon / ŞL (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl_q", "ŞL Eleme (2)", 2, 2, _C_UCL_Q),
            ZoneDef("uel", "Avrupa Ligi (3)", 3, 3, _C_UEL),
            ZoneDef("uecl", "Konferans (4)", 4, 4, _C_UECL),
            ZoneDef("mid", "Orta Sıra (5–15)", 5, -4, _C_MID),
            ZoneDef("rel", "Küme Düşme (Son 3)", -3, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("rel", "Küme Düşme", -3, -1),
        ]),
    ),
    "P1": LeagueRule(
        code="P1",
        title="Primeira Liga (Portekiz)",
        format_note="18 takım · İlk 2 ŞL (1. doğrudan, 2. eleme), 3. AL, 4. Konferans, 16. düşme play-off'u, son 2 düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl_q", "ŞL Eleme (2)", 2, 2, _C_UCL_Q),
            ZoneDef("uel", "Avrupa Ligi (3)", 3, 3, _C_UEL),
            ZoneDef("uecl", "Konferans (4)", 4, 4, _C_UECL),
            ZoneDef("mid", "Orta Sıra (5–15)", 5, -4, _C_MID),
            ZoneDef("rel_po", "Düşme PO (16)", -3, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("rel_po", "Düşme PO", -3, -3),
            ThresholdDef("rel", "Küme Düşme", -2, -1),
        ]),
    ),
    "N1": LeagueRule(
        code="N1",
        title="Eredivisie (Hollanda)",
        format_note="18 takım · İlk 2 doğrudan ŞL, 3. ŞL eleme, 4. AL, 5. Konferans PO, 16. düşme PO, son 2 düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Doğr. ŞL (2)", 2, 2, _C_UCL),
            ZoneDef("ucl_q", "ŞL Eleme (3)", 3, 3, _C_UCL_Q),
            ZoneDef("uel", "Avrupa Ligi (4)", 4, 4, _C_UEL),
            ZoneDef("uecl", "Konferans PO (5–8)", 5, 8, _C_UECL),
            ZoneDef("mid", "Orta Sıra (9–15)", 9, -4, _C_MID),
            ZoneDef("rel_po", "Düşme PO (16)", -3, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("ucl", "ŞL (İlk 3)", 1, 3),
            ThresholdDef("rel_po", "Düşme PO", -3, -3),
            ThresholdDef("rel", "Küme Düşme", -2, -1),
        ]),
    ),
    "B1": LeagueRule(
        code="B1",
        title="Pro League (Belçika)",
        format_note="Normal sezon · İlk 6 Şampiyonluk Play-off'una kalır; son sıralar Play-out / küme düşme hattına gider.",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl_q", "Avrupa (2–4)", 2, 4, _C_UCL),
            ZoneDef("po", "Şamp. PO (5–6)", 5, 6, _C_PO),
            ZoneDef("mid", "Avrupa PO (7–12)", 7, -5, _C_MID),
            ZoneDef("rel_po", "Play-out", -4, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Şamp. PO (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme (Son 2)", -2, -1),
        ]),
    ),
    "G1": LeagueRule(
        code="G1",
        title="Super League (Yunanistan)",
        format_note="14 takım · Normal sezon ilk 4 Şampiyonluk Grubu, 5–8 Avrupa PO, 9–14 Play-out (son 2 düşer).",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("po", "Şamp. Grubu (2–4)", 2, 4, _C_UCL),
            ZoneDef("uecl", "Avrupa PO (5–8)", 5, 8, _C_UECL),
            ZoneDef("rel_po", "Play-out (9–12)", 9, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top8", "İlk 8", 1, 8),
            ThresholdDef("rel", "Küme Düşme (Son 2)", -2, -1),
        ]),
    ),
    "CZE": LeagueRule(
        code="CZE",
        title="Czech First League (Çekya)",
        format_note="16 takım · Normal sezon ilk 6 Şampiyonluk Grubu, 7–10 orta play-off, son 6 düşme grubu (son 1 doğrudan düşer).",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Üst Sıra (2–4)", 2, 4, _C_UCL),
            ZoneDef("po", "Şamp. Grubu (5–6)", 5, 6, _C_PO),
            ZoneDef("mid", "Orta Grup (7–10)", 7, 10, _C_MID),
            ZoneDef("rel_po", "Düşme Grubu", 11, -2, _C_REL_PO),
            ZoneDef("rel", "Doğr. Düşme (Son)", -1, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Şamp. Grubu (İlk 6)", 1, 6),
            ThresholdDef("rel_grp", "Düşme Grubu", 11, -1),
            ThresholdDef("rel", "Doğr. Düşme", -1, -1),
        ]),
    ),
    "DNK": LeagueRule(
        code="DNK",
        title="Superliga (Danimarka)",
        format_note="12 takım · Normal sezon ilk 6 Şampiyonluk Play-off'u, son 6 Küme Düşme Play-off'u (son 2 düşer).",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Üst Sıra (2–3)", 2, 3, _C_UCL),
            ZoneDef("po", "Şamp. PO (4–6)", 4, 6, _C_PO),
            ZoneDef("rel_po", "Düşme Grubu (7–10)", 7, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Şamp. PO (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme (Son 2)", -2, -1),
        ]),
    ),
    "POL": LeagueRule(
        code="POL",
        title="Ekstraklasa (Polonya)",
        format_note="18 takım · İlk 4 Avrupa kupaları hattı, son 3 takım 1. Liga'ya düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Avrupa (2–4)", 2, 4, _C_UCL),
            ZoneDef("mid", "Orta Sıra (5–15)", 5, -4, _C_MID),
            ZoneDef("rel", "Küme Düşme (Son 3)", -3, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("rel", "Küme Düşme (Son 3)", -3, -1),
        ]),
    ),
    "NOR": LeagueRule(
        code="NOR",
        title="Eliteserien (Norveç)",
        format_note="Takvim yılı ligi · İlk 4 Avrupa hattı, sondan 3. düşme play-off'u, son 2 takım küme düşer.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Avrupa (2–4)", 2, 4, _C_UCL),
            ZoneDef("mid", "Orta Sıra", 5, -4, _C_MID),
            ZoneDef("rel_po", "Düşme PO", -3, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("rel_po", "Düşme PO", -3, -3),
            ThresholdDef("rel", "Küme Düşme (Son 2)", -2, -1),
        ]),
    ),
    "ISR": LeagueRule(
        code="ISR",
        title="Ligat ha'Al (İsrail)",
        format_note="14 takım · Normal sezon ilk 6 Şampiyonluk Play-off'u, 7–14 Küme Düşme Play-off'u (son 2 düşer).",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Üst Sıra (2–3)", 2, 3, _C_UCL),
            ZoneDef("po", "Şamp. PO (4–6)", 4, 6, _C_PO),
            ZoneDef("rel_po", "Düşme PO (7–12)", 7, -3, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son 2)", -2, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Şamp. PO (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme (Son 2)", -2, -1),
        ]),
    ),
    "SWZ": LeagueRule(
        code="SWZ",
        title="Super League (İsviçre)",
        format_note="12 takım · Normal sezon ilk 6 Şampiyonluk Grubu, 11. düşme play-off'u, 12. doğrudan düşer.",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Avrupa (2–4)", 2, 4, _C_UCL),
            ZoneDef("po", "Şamp. Grubu (5–6)", 5, 6, _C_PO),
            ZoneDef("mid", "Düşme Grubu (7–10)", 7, -3, _C_MID),
            ZoneDef("rel_po", "Düşme PO (11)", -2, -2, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son)", -1, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Şamp. Grubu (İlk 6)", 1, 6),
            ThresholdDef("rel_po", "Düşme PO", -2, -2),
            ThresholdDef("rel", "Küme Düşme", -1, -1),
        ]),
    ),
    "AUT": LeagueRule(
        code="AUT",
        title="Bundesliga (Avusturya)",
        format_note="12 takım · Normal sezon ilk 6 Şampiyonluk Grubu, 7–12 Küme Düşme Grubu (son takım düşer).",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Avrupa (2–4)", 2, 4, _C_UCL),
            ZoneDef("po", "Şamp. Grubu (5–6)", 5, 6, _C_PO),
            ZoneDef("rel_po", "Düşme Grubu (7–11)", 7, -2, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son)", -1, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Şamp. Grubu (İlk 6)", 1, 6),
            ThresholdDef("rel", "Küme Düşme (Son)", -1, -1),
        ]),
    ),
    "SC0": LeagueRule(
        code="SC0",
        title="Premiership (İskoçya)",
        format_note="12 takım · İlk 6 Şampiyonluk Grubu, 11. düşme play-off'u, 12. doğrudan düşer.",
        zones=[
            ZoneDef("champ", "Lider (1)", 1, 1, _C_CHAMP),
            ZoneDef("ucl", "Avrupa (2–4)", 2, 4, _C_UCL),
            ZoneDef("po", "Üst Grup (5–6)", 5, 6, _C_PO),
            ZoneDef("mid", "Alt Grup (7–10)", 7, -3, _C_MID),
            ZoneDef("rel_po", "Düşme PO (11)", -2, -2, _C_REL_PO),
            ZoneDef("rel", "Küme Düşme (Son)", -1, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("top6", "Üst Grup (İlk 6)", 1, 6),
            ThresholdDef("rel_po", "Düşme PO", -2, -2),
            ThresholdDef("rel", "Küme Düşme", -1, -1),
        ]),
    ),
    "CL": LeagueRule(
        code="CL",
        title="UEFA Şampiyonlar Ligi — Güncel Format (Lig + Eleme)",
        format_note="36 takım, 8 maçlık lig aşaması · İlk 8 doğrudan Son 16, 9–24 çift maçlı play-off, 25–36 elenir. Sabit tenis tipi eleme ağacı (Son 16 → Çeyrek → Yarı Final → Tek Maç Final).",
        zones=[
            ZoneDef("top8", "İlk 8 (Son 16)", 1, 8, _C_UCL),
            ZoneDef("playoff", "Play-off (9–24)", 9, 24, _C_UEL),
            ZoneDef("elim", "Elendi (25–36)", 25, -1, _C_REL),
        ],
        thresholds=[
            ThresholdDef("champ", "Lider (1)", 1, 1),
            ThresholdDef("top8", "İlk 8 (Son 16)", 1, 8),
            ThresholdDef("playoff", "Play-off (9–24)", 9, 24),
            ThresholdDef("elim", "Elendi (25–36)", 25, -1),
        ],
        is_knockout_league_phase=True,
    ),
    "EL": LeagueRule(
        code="EL",
        title="UEFA Avrupa Ligi — Güncel Format (Lig + Eleme)",
        format_note="36 takım, 8 maçlık lig aşaması · İlk 8 doğrudan Son 16, 9–24 çift maçlı play-off, 25–36 elenir. Sabit tenis tipi eleme ağacı (Son 16 → Çeyrek → Yarı Final → Tek Maç Final).",
        zones=[
            ZoneDef("top8", "İlk 8 (Son 16)", 1, 8, _C_UCL),
            ZoneDef("playoff", "Play-off (9–24)", 9, 24, _C_UEL),
            ZoneDef("elim", "Elendi (25–36)", 25, -1, _C_REL),
        ],
        thresholds=[
            ThresholdDef("champ", "Lider (1)", 1, 1),
            ThresholdDef("top8", "İlk 8 (Son 16)", 1, 8),
            ThresholdDef("playoff", "Play-off (9–24)", 9, 24),
            ThresholdDef("elim", "Elendi (25–36)", 25, -1),
        ],
        is_knockout_league_phase=True,
    ),
    "CONF": LeagueRule(
        code="CONF",
        title="UEFA Konferans Ligi — Güncel Format (Lig + Eleme)",
        format_note="36 takım, 6 maçlık lig aşaması · İlk 8 doğrudan Son 16, 9–24 çift maçlı play-off, 25–36 elenir. Sabit tenis tipi eleme ağacı (Son 16 → Çeyrek → Yarı Final → Tek Maç Final).",
        zones=[
            ZoneDef("top8", "İlk 8 (Son 16)", 1, 8, _C_UCL),
            ZoneDef("playoff", "Play-off (9–24)", 9, 24, _C_UEL),
            ZoneDef("elim", "Elendi (25–36)", 25, -1, _C_REL),
        ],
        thresholds=[
            ThresholdDef("champ", "Lider (1)", 1, 1),
            ThresholdDef("top8", "İlk 8 (Son 16)", 1, 8),
            ThresholdDef("playoff", "Play-off (9–24)", 9, 24),
            ThresholdDef("elim", "Elendi (25–36)", 25, -1),
        ],
        is_knockout_league_phase=True,
    ),
}


def get_league_rule(league_code: str) -> LeagueRule:
    """Lig koduna göre kural tanımını döndürür; yoksa genel kural üretir."""
    if league_code in LEAGUE_RULES:
        return LEAGUE_RULES[league_code]
    return LeagueRule(
        code=league_code,
        title=f"{league_code} — Genel Sıralama",
        format_note="Genel kural: Şampiyon, Top 2, Top 4, Top 5 ve son 3 sıra.",
        zones=[
            ZoneDef("champ", "Şampiyon (1)", 1, 1, _C_CHAMP),
            ZoneDef("top4", "Top 4 (2–4)", 2, 4, _C_UCL),
            ZoneDef("mid", "Orta Sıra", 5, -4, _C_MID),
            ZoneDef("rel", "Son 3 Sıra", -3, -1, _C_REL),
        ],
        thresholds=_std_thresholds([
            ThresholdDef("rel", "Son 3 Sıra", -3, -1),
        ]),
    )


def get_supported_sim_leagues() -> list[str]:
    """Simülasyon destekleyen lig ve UEFA turnuva kodlarını öncelik sırasıyla döndürür."""
    return list(LEAGUE_RULES.keys())


def _win_prob_two_leg_vec(
    r_a: np.ndarray,
    r_b: np.ndarray,
    home_adv_second_leg: float = 0.0,
) -> np.ndarray:
    """Çift maçlı eleme serisinde A takımının tur atlama olasılığı (vektörleştirilmiş).

    İki maç boyunca ev sahibi avantajı büyük ölçüde dengelenir; rövanşı evinde oynayan
    seri başı takıma (A) uzatma/atmosfer için hafif bir ek avantaj tanınır ve iki maçlık
    seri varyansı tek maça göre daha düşük (ölçek 320) modellenir.
    """
    diff = (r_a - r_b) + home_adv_second_leg
    diff = np.clip(diff, -1600.0, 1600.0)
    return 1.0 / (1.0 + np.power(10.0, -diff / 320.0))


def _win_prob_single_neutral_vec(
    r_a: np.ndarray,
    r_b: np.ndarray,
    draw_param: float = 0.75,
) -> np.ndarray:
    """Tek maçlı tarafsız saha Final maçında A'nın şampiyonluk olasılığı (beraberlik → %50/%50 penaltı)."""
    diff = np.clip((r_a - r_b) / 400.0, -4.0, 4.0)
    ratio = np.power(10.0, diff)
    # Davidson modelinde p_a + 0.5 * p_d = (ratio + 0.5*d*sqrt(ratio)) / (ratio + 1 + d*sqrt(ratio))
    # Bu değer simetrik ve Elo puanına doğal bağlıdır.
    sqrt_r = np.sqrt(ratio)
    draw_term = draw_param * sqrt_r
    return (ratio + 0.5 * draw_term) / (ratio + 1.0 + draw_term)


def _sim_two_leg_tie(
    a_idx: np.ndarray,
    b_idx: np.ndarray,
    ratings: np.ndarray,
    rng: np.random.Generator,
    home_adv_second_leg: float = 12.0,
) -> np.ndarray:
    """a_idx (seri başı, rövanş evinde) ile b_idx arasındaki çift maçlı eleme galibini döndürür."""
    p_a = _win_prob_two_leg_vec(ratings[a_idx], ratings[b_idx], home_adv_second_leg=home_adv_second_leg)
    return np.where(rng.random(len(a_idx)) < p_a, a_idx, b_idx)


def _sim_pair_draw_swap(
    x: np.ndarray,
    y: np.ndarray,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    """UEFA kura çiftindeki iki takımı simülasyon bazlı %50/%50 rastgele dağıtır."""
    swap = rng.random(len(x)) < 0.5
    return np.where(swap, y, x), np.where(swap, x, y)


def _simulate_uefa_knockout(
    order: np.ndarray,
    ratings: np.ndarray,
    n_teams: int,
    rng: np.random.Generator,
    home_advantage: float = 65.0,
    draw_param: float = 0.75,
) -> dict[str, np.ndarray]:
    """2024/25+ resmi UEFA İsviçre sonrası sabit (tenis tipi) eleme ağacını simüle eder.

    Resmi Eşleşme Yapısı:
    - Play-off (çift maç, seri başı 9–16 rövanşı evinde):
        * (9/10)  vs (23/24)  -> Son 16'da (7/8) ile eşleşir
        * (11/12) vs (21/22)  -> Son 16'da (5/6) ile eşleşir
        * (13/14) vs (19/20)  -> Son 16'da (3/4) ile eşleşir
        * (15/16) vs (17/18)  -> Son 16'da (1/2) ile eşleşir
    - Sol / Sağ taraf:
        * Sol: (1/2 vs PO15-18) vs (7/8 vs PO9-10/23-24)  |  (5/6 vs PO11-12/21-22) vs (3/4 vs PO13-14/19-20)
        * Sağ: aynı yapıların diğer eşleri (1 ve 2 finale kadar karşılaşmaz!)
    - Çeyrek Final ve Yarı Final: çift maç (daha yüksek lig sıralı takım rövanşı evinde)
    - Final: tek maç, tarafsız saha (+ beraberlikte penaltı)

    Döndürür: her takım için 0..100 yüzde olasılık dizileri sözlüğü.
    """
    n_sims = order.shape[0]
    row_arange = np.arange(n_sims)

    r16_cnt = np.zeros(n_teams, dtype=np.float64)
    qf_cnt = np.zeros(n_teams, dtype=np.float64)
    sf_cnt = np.zeros(n_teams, dtype=np.float64)
    fin_cnt = np.zeros(n_teams, dtype=np.float64)
    ch_cnt = np.zeros(n_teams, dtype=np.float64)

    # Eğer takım sayısı 24'ten azsa eleme simülasyonu atlanır
    if n_teams < 24:
        return {}

    # 1) İlk 8 doğrudan Son 16'da (seri başı kura çiftleri: 1&2, 3&4, 5&6, 7&8)
    s1, s2 = _sim_pair_draw_swap(order[:, 0], order[:, 1], rng)
    s3, s4 = _sim_pair_draw_swap(order[:, 2], order[:, 3], rng)
    s5, s6 = _sim_pair_draw_swap(order[:, 4], order[:, 5], rng)
    s7, s8 = _sim_pair_draw_swap(order[:, 6], order[:, 7], rng)

    # 2) Play-off kura çiftleri (9/10 vs 23/24, 11/12 vs 21/22, 13/14 vs 19/20, 15/16 vs 17/18)
    p9, p10 = _sim_pair_draw_swap(order[:, 8], order[:, 9], rng)
    p23, p24 = _sim_pair_draw_swap(order[:, 22], order[:, 23], rng)
    p11, p12 = _sim_pair_draw_swap(order[:, 10], order[:, 11], rng)
    p21, p22 = _sim_pair_draw_swap(order[:, 20], order[:, 21], rng)
    p13, p14 = _sim_pair_draw_swap(order[:, 12], order[:, 13], rng)
    p19, p20 = _sim_pair_draw_swap(order[:, 18], order[:, 19], rng)
    p15, p16 = _sim_pair_draw_swap(order[:, 14], order[:, 15], rng)
    p17, p18 = _sim_pair_draw_swap(order[:, 16], order[:, 17], rng)

    # Hafif rövanş ev sahibi avantajı (~%18-20 of single-leg home advantage)
    leg2_adv = home_advantage * 0.18

    # Play-off kazananları (sol = _a, sağ = _b)
    po_1516_a = _sim_two_leg_tie(p15, p18, ratings, rng, home_adv_second_leg=leg2_adv)
    po_1516_b = _sim_two_leg_tie(p16, p17, ratings, rng, home_adv_second_leg=leg2_adv)

    po_1314_a = _sim_two_leg_tie(p13, p20, ratings, rng, home_adv_second_leg=leg2_adv)
    po_1314_b = _sim_two_leg_tie(p14, p19, ratings, rng, home_adv_second_leg=leg2_adv)

    po_1112_a = _sim_two_leg_tie(p11, p22, ratings, rng, home_adv_second_leg=leg2_adv)
    po_1112_b = _sim_two_leg_tie(p12, p21, ratings, rng, home_adv_second_leg=leg2_adv)

    po_910_a = _sim_two_leg_tie(p9, p24, ratings, rng, home_adv_second_leg=leg2_adv)
    po_910_b = _sim_two_leg_tie(p10, p23, ratings, rng, home_adv_second_leg=leg2_adv)

    # Son 16 katılımcılarını say (İlk 8 + 8 play-off galibi)
    r16_participants = [
        s1, s2, s3, s4, s5, s6, s7, s8,
        po_1516_a, po_1516_b, po_1314_a, po_1314_b,
        po_1112_a, po_1112_b, po_910_a, po_910_b,
    ]
    for arr in r16_participants:
        np.add.at(r16_cnt, arr, 1.0)

    # 3) Son 16 maçları (seri başı ilk 8 rövanşı evinde oynar)
    l1 = _sim_two_leg_tie(s1, po_1516_a, ratings, rng, home_adv_second_leg=leg2_adv)
    l2 = _sim_two_leg_tie(s7, po_910_a, ratings, rng, home_adv_second_leg=leg2_adv)
    l3 = _sim_two_leg_tie(s5, po_1112_a, ratings, rng, home_adv_second_leg=leg2_adv)
    l4 = _sim_two_leg_tie(s3, po_1314_a, ratings, rng, home_adv_second_leg=leg2_adv)

    r1 = _sim_two_leg_tie(s2, po_1516_b, ratings, rng, home_adv_second_leg=leg2_adv)
    r2 = _sim_two_leg_tie(s8, po_910_b, ratings, rng, home_adv_second_leg=leg2_adv)
    r3 = _sim_two_leg_tie(s6, po_1112_b, ratings, rng, home_adv_second_leg=leg2_adv)
    r4 = _sim_two_leg_tie(s4, po_1314_b, ratings, rng, home_adv_second_leg=leg2_adv)

    for arr in (l1, l2, l3, l4, r1, r2, r3, r4):
        np.add.at(qf_cnt, arr, 1.0)

    # Takımların lig aşaması sırası (QF/SF rövanş ev sahibi önceliği için)
    lg_ranks = np.empty_like(order)
    lg_ranks[row_arange[:, None], order] = np.arange(1, n_teams + 1)[None, :]

    def _higher_seed_tie(t_x: np.ndarray, t_y: np.ndarray) -> np.ndarray:
        x_better = lg_ranks[row_arange, t_x] < lg_ranks[row_arange, t_y]
        a_hi = np.where(x_better, t_x, t_y)
        b_lo = np.where(x_better, t_y, t_x)
        return _sim_two_leg_tie(a_hi, b_lo, ratings, rng, home_adv_second_leg=leg2_adv)

    # 4) Çeyrek Final (çift maç)
    l_qf1 = _higher_seed_tie(l1, l2)
    l_qf2 = _higher_seed_tie(l3, l4)
    r_qf1 = _higher_seed_tie(r1, r2)
    r_qf2 = _higher_seed_tie(r3, r4)

    for arr in (l_qf1, l_qf2, r_qf1, r_qf2):
        np.add.at(sf_cnt, arr, 1.0)

    # 5) Yarı Final (çift maç)
    fin_l = _higher_seed_tie(l_qf1, l_qf2)
    fin_r = _higher_seed_tie(r_qf1, r_qf2)

    for arr in (fin_l, fin_r):
        np.add.at(fin_cnt, arr, 1.0)

    # 6) Final (tek maç, tarafsız saha + penaltı)
    p_fin_l = _win_prob_single_neutral_vec(ratings[fin_l], ratings[fin_r], draw_param=draw_param)
    champ = np.where(rng.random(n_sims) < p_fin_l, fin_l, fin_r)
    np.add.at(ch_cnt, champ, 1.0)

    scale = 100.0 / n_sims
    return {
        "r16": r16_cnt * scale,
        "qf": qf_cnt * scale,
        "sf": sf_cnt * scale,
        "final": fin_cnt * scale,
        "champ": ch_cnt * scale,
    }


def simulate_season(
    standings_df: pd.DataFrame,
    fixtures_df: pd.DataFrame,
    rating_lookup: dict[str, float],
    league_code: str,
    n_sims: int = 5000,
    home_advantage: float = 65.0,
    draw_param: float = 0.75,
    seed: int = 42,
    default_rating: float = 1500.0,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Kalan fikstürü vektörleştirilmiş Monte Carlo ile simüle eder.

    Returns:
        summary_df: Takım bazlı beklenen puan, sıra ve pota olasılıkları (%)
        rank_probs_df: Takım × Sıra bitirme olasılık matrisi (%)
        meta: Simülasyon özeti, uyarılar ve kural bilgisi
    """
    rule = get_league_rule(league_code)
    warnings: list[str] = []

    if standings_df is None or standings_df.empty:
        return pd.DataFrame(), pd.DataFrame(), {
            "n_teams": 0,
            "n_sims": 0,
            "n_fixtures": 0,
            "rule": rule,
            "warnings": ["Bu lig/sezon için puan durumu verisi bulunamadı."],
        }

    # Takım listesini ve başlangıç puan/averajlarını al
    teams = standings_df["Takım"].astype(str).tolist()
    team_to_idx = {t: i for i, t in enumerate(teams)}

    # Sadece fikstürde yer alıp henüz puan durumunda görünmeyen takımlar olursa uyar
    valid_matches: list[tuple[int, int, float, float, float, float]] = []
    skipped_fixtures = 0
    if fixtures_df is not None and not fixtures_df.empty:
        neutral = league_code == "CWC"
        for row in fixtures_df.itertuples(index=False):
            h_name = str(row.home_team)
            a_name = str(row.away_team)
            if h_name not in team_to_idx or a_name not in team_to_idx:
                skipped_fixtures += 1
                continue
            hi = team_to_idx[h_name]
            ai = team_to_idx[a_name]
            if hi == ai:
                skipped_fixtures += 1
                continue
            hr = float(rating_lookup.get(h_name, default_rating))
            ar = float(rating_lookup.get(a_name, default_rating))
            pr = predict_match_probabilities(
                hr,
                ar,
                home_advantage=home_advantage,
                neutral_ground=neutral,
                draw_param=draw_param,
            )
            valid_matches.append((hi, ai, pr["home_win"], pr["draw"], pr["away_win"], pr["expected_diff"]))
    else:
        warnings.append(
            "Bu lig/turnuva için kayıtlı kalan fikstür bulunamadı; olasılıklar mevcut kesin sıralamayı yansıtır."
        )

    if skipped_fixtures > 0:
        warnings.append(
            f"{skipped_fixtures} fikstür satırında takım adı puan durumuyla birebir eşleşmediği için simülasyon dışında bırakıldı."
        )

    n_teams = len(teams)
    n_sims = max(100, int(n_sims))
    n_matches = len(valid_matches)

    if league_code in ("B1", "G1", "CZE", "DNK", "ISR", "SWZ", "AUT", "SC0"):
        warnings.append(
            "Bu ligde sezon normal etap + play-off/bölünme formatındadır; simülasyon kalan kayıtlı normal sezon maçları üzerinden hesaplanır."
        )

    # Başlangıç durumları
    base_pts = standings_df["P"].astype(np.float64).to_numpy()
    base_gd = standings_df["AV"].astype(np.float64).to_numpy()
    base_gf = standings_df["AG"].astype(np.float64).to_numpy()
    base_played = standings_df["O"].astype(np.int32).to_numpy()
    base_rank = standings_df["Sıra"].astype(np.int32).to_numpy()

    remaining_counts = np.zeros(n_teams, dtype=np.int32)
    pts = np.broadcast_to(base_pts, (n_sims, n_teams)).copy()
    gd = np.broadcast_to(base_gd, (n_sims, n_teams)).copy()
    gf = np.broadcast_to(base_gf, (n_sims, n_teams)).copy()

    rng = np.random.default_rng(seed)

    if n_matches > 0:
        # Tek seferde rastgele sayılar üret (yüksek hız)
        for hi, ai, p_h, p_d, _p_a, exp_diff in valid_matches:
            remaining_counts[hi] += 1
            remaining_counts[ai] += 1

            u = rng.random(n_sims)
            hw = u < p_h
            dr = (u >= p_h) & (u < (p_h + p_d))
            aw = ~(hw | dr)

            pts[hw, hi] += 3.0
            pts[dr, hi] += 1.0
            pts[dr, ai] += 1.0
            pts[aw, ai] += 3.0

            # Basit, güç farkına duyarlı gol farkı kırılımı (averaj ve atılan gol tie-break)
            margin_boost = float(np.clip(abs(exp_diff) / 450.0, 0.0, 1.0))
            if hw.any():
                k = int(hw.sum())
                g_diff = 1 + rng.poisson(0.65 + (margin_boost if exp_diff >= 0 else 0.15), size=k)
                g_lose = rng.poisson(0.55, size=k)
                gd[hw, hi] += g_diff
                gd[hw, ai] -= g_diff
                gf[hw, hi] += g_lose + g_diff
                gf[hw, ai] += g_lose
            if aw.any():
                k = int(aw.sum())
                g_diff = 1 + rng.poisson(0.65 + (margin_boost if exp_diff < 0 else 0.15), size=k)
                g_lose = rng.poisson(0.55, size=k)
                gd[aw, ai] += g_diff
                gd[aw, hi] -= g_diff
                gf[aw, ai] += g_lose + g_diff
                gf[aw, hi] += g_lose
            if dr.any():
                k = int(dr.sum())
                g_draw = rng.poisson(1.15, size=k)
                gf[dr, hi] += g_draw
                gf[dr, ai] += g_draw

    # Sıralama: Puan azalan -> Averaj azalan -> Atılan Gol azalan -> küçük rastgele kura
    tie_noise = rng.uniform(0.0, 1e-3, size=(n_sims, n_teams))
    composite_score = pts * 1_000_000.0 + gd * 1_000.0 + gf + tie_noise
    order = np.argsort(-composite_score, axis=1)

    # ranks[sim, team_idx] = 1..n_teams
    ranks = np.empty_like(order)
    row_idx = np.arange(n_sims)[:, None]
    ranks[row_idx, order] = np.arange(1, n_teams + 1)[None, :]

    # Takım × Sıra olasılık matrisi (%)
    rank_counts = np.zeros((n_teams, n_teams), dtype=np.float64)
    for r in range(1, n_teams + 1):
        rank_counts[:, r - 1] = (ranks == r).sum(axis=0)
    rank_probs_pct = (rank_counts / n_sims) * 100.0

    # UEFA 2024/25+ güncel formatında eleme ağacını da simüle et
    uefa_ko_probs: dict[str, np.ndarray] = {}
    if rule.is_knockout_league_phase and n_teams >= 24:
        ratings_arr = np.array(
            [float(rating_lookup.get(t, default_rating)) for t in teams],
            dtype=np.float64,
        )
        uefa_ko_probs = _simulate_uefa_knockout(
            order=order,
            ratings=ratings_arr,
            n_teams=n_teams,
            rng=rng,
            home_advantage=home_advantage,
            draw_param=draw_param,
        )

    # Özet tablo satırları
    mean_pts = pts.mean(axis=0)
    p10_pts = np.percentile(pts, 10, axis=0)
    p90_pts = np.percentile(pts, 90, axis=0)
    mean_rank = ranks.mean(axis=0)

    summary_rows: list[dict] = []
    for i, team in enumerate(teams):
        row_data: dict = {
            "Takım": team,
            "Mevcut Sıra": int(base_rank[i]),
            "O": int(base_played[i]),
            "Kalan": int(remaining_counts[i]),
            "Puan": int(base_pts[i]),
            "AV": int(base_gd[i]),
            "Elo": round(float(rating_lookup.get(team, default_rating)), 1),
            "Bekl. Sıra": round(float(mean_rank[i]), 2),
            "Ort. Puan": round(float(mean_pts[i]), 1),
            "P10–P90": f"{int(round(p10_pts[i]))}–{int(round(p90_pts[i]))}",
        }

        # Kümülatif / hedef eşikler (%)
        for th in rule.thresholds:
            s, e = resolve_range(th.start, th.end, n_teams)
            prob = float(rank_probs_pct[i, s - 1 : e].sum())
            row_data[f"% {th.label}"] = round(prob, 1)

        # UEFA eleme turları ihtimalleri (%)
        if uefa_ko_probs:
            row_data["% Son 16"] = round(float(uefa_ko_probs["r16"][i]), 1)
            row_data["% Çeyrek Final"] = round(float(uefa_ko_probs["qf"][i]), 1)
            row_data["% Yarı Final"] = round(float(uefa_ko_probs["sf"][i]), 1)
            row_data["% Final"] = round(float(uefa_ko_probs["final"][i]), 1)
            row_data["% Şampiyon"] = round(float(uefa_ko_probs["champ"][i]), 1)

        summary_rows.append(row_data)

    if uefa_ko_probs:
        summary_df = (
            pd.DataFrame(summary_rows)
            .sort_values(
                ["% Şampiyon", "% Final", "% Yarı Final", "% Çeyrek Final", "Bekl. Sıra"],
                ascending=[False, False, False, False, True],
            )
            .reset_index(drop=True)
        )
    else:
        summary_df = (
            pd.DataFrame(summary_rows)
            .sort_values(["Bekl. Sıra", "Ort. Puan", "AV"], ascending=[True, False, False])
            .reset_index(drop=True)
        )
    summary_df.insert(0, "Sıra", range(1, len(summary_df) + 1))

    # Takım × Sıra olasılık matrisi (beklenen sıraya göre dizili)
    ordered_teams = summary_df["Takım"].tolist()
    ordered_indices = [team_to_idx[t] for t in ordered_teams]
    rank_probs_df = pd.DataFrame(
        rank_probs_pct[ordered_indices, :],
        index=ordered_teams,
        columns=[str(r) for r in range(1, n_teams + 1)],
    )

    # Ayrık bölge olasılıkları DataFrame'i (yığılmış grafik için)
    zone_rows: list[dict] = []
    for team in ordered_teams:
        idx = team_to_idx[team]
        z_row: dict = {"Takım": team}
        for z in rule.zones:
            s, e = resolve_range(z.start, z.end, n_teams)
            z_row[z.label] = round(float(rank_probs_pct[idx, s - 1 : e].sum()), 2)
        zone_rows.append(z_row)
    zone_probs_df = pd.DataFrame(zone_rows)

    meta = {
        "n_teams": n_teams,
        "n_sims": n_sims,
        "n_fixtures": n_matches,
        "skipped_fixtures": skipped_fixtures,
        "rule": rule,
        "warnings": warnings,
        "zone_probs_df": zone_probs_df,
        "has_uefa_ko": bool(uefa_ko_probs),
    }
    return summary_df, rank_probs_df, meta
