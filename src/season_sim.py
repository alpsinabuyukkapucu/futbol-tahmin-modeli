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
        title="UEFA Şampiyonlar Ligi — Lig Aşaması",
        format_note="36 takım · İlk 8 doğrudan Son 16, 9–24 arası play-off turu, 25–36 arası Avrupa'dan elenir.",
        zones=[
            ZoneDef("top8", "İlk 8 (Son 16)", 1, 8, _C_UCL),
            ZoneDef("playoff", "Play-off (9–24)", 9, 24, _C_UEL),
            ZoneDef("elim", "Elendi (25–36)", 25, -1, _C_REL),
        ],
        thresholds=[
            ThresholdDef("champ", "Lider (1)", 1, 1),
            ThresholdDef("top2", "Top 2", 1, 2),
            ThresholdDef("top4", "Top 4", 1, 4),
            ThresholdDef("top8", "İlk 8 (Son 16)", 1, 8),
            ThresholdDef("playoff", "Play-off (9–24)", 9, 24),
            ThresholdDef("elim", "Elendi (25–36)", 25, -1),
        ],
        is_knockout_league_phase=True,
    ),
    "EL": LeagueRule(
        code="EL",
        title="UEFA Avrupa Ligi — Lig Aşaması",
        format_note="36 takım · İlk 8 doğrudan Son 16, 9–24 arası play-off turu, 25–36 arası Avrupa'dan elenir.",
        zones=[
            ZoneDef("top8", "İlk 8 (Son 16)", 1, 8, _C_UCL),
            ZoneDef("playoff", "Play-off (9–24)", 9, 24, _C_UEL),
            ZoneDef("elim", "Elendi (25–36)", 25, -1, _C_REL),
        ],
        thresholds=[
            ThresholdDef("champ", "Lider (1)", 1, 1),
            ThresholdDef("top2", "Top 2", 1, 2),
            ThresholdDef("top4", "Top 4", 1, 4),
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

        # Ayrık bölge sütunları (grafikler için gizli ön ek yerine ayrı bir DataFrame döndürmeye gerek kalmasın diye meta/ayrı kullanım)
        summary_rows.append(row_data)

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
    }
    return summary_df, rank_probs_df, meta
