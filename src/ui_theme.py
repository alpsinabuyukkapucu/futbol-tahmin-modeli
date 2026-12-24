"""Futbol Tahmin Modeli — Maç Gecesi Neon (TV Yayın / Skorboard) UI Tema Kitaplığı.

Streamlit 1.68+ ve Plotly 6/7+ ile tam uyumlu, sıfır deprecation uyarılı,
Türkçe karakter destekli yeniden kullanılabilir görsel bileşenler sağlar.
"""

from __future__ import annotations

import html
import re
from typing import Mapping, Sequence

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

# ---------------------------------------------------------------------------
# Maç Gecesi Neon Renk Paleti
# ---------------------------------------------------------------------------
PALETTE: dict[str, str] = {
    "bg": "#07090F",              # Derin gece siyahı
    "bg_sidebar": "#0A0D16",      # Yan panel zemini
    "surface": "#10141F",         # Kart yüzeyi
    "surface_alt": "#151B2B",     # Yükseltilmiş kart / hover yüzeyi
    "border": "#1F2937",          # İnce kenarlık
    "border_strong": "#334155",   # Vurgu / hover kenarlığı
    "primary": "#22C55E",         # Elektrik saha yeşili (Ev Sahibi / Galibiyet)
    "primary_light": "#4ADE80",   # Parlak neon yeşil
    "secondary": "#38BDF8",       # Elektrik buz mavisi (Deplasman)
    "draw": "#FACC15",            # Neon altın (Beraberlik)
    "danger": "#F43F5E",          # Canlı gül kırmızısı (Mağlubiyet)
    "text": "#F8FAFC",            # Yüksek kontrast parlak metin
    "text_muted": "#94A3B8",      # İkincil açıklama metni
    "text_subtle": "#64748B",     # Soluk dipnot
    "grid": "rgba(148, 163, 184, 0.12)",
    "plot_bg": "rgba(16, 20, 31, 0.65)",
}

CHART_COLORS: list[str] = [
    "#22C55E",  # Elektrik yeşili
    "#38BDF8",  # Buz mavisi
    "#FACC15",  # Neon altın
    "#F43F5E",  # Canlı kırmızı
    "#A78BFA",  # Mor
    "#2DD4BF",  # Turkuaz
    "#FB923C",  # Turuncu
    "#60A5FA",  # Mavi
]

_FONT_STACK = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"

_CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');

/* ---- Genel Tipografi & Gece Stadyumu Zemini ---- */
html, body, [class*="css"], .stApp {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
    color: #F8FAFC;
}

.stApp {
    background:
        radial-gradient(880px 400px at 8% -6%, rgba(34, 197, 94, 0.11), transparent 62%),
        radial-gradient(740px 360px at 92% -8%, rgba(56, 189, 248, 0.09), transparent 62%),
        #07090F;
}

section.main > div.block-container {
    padding-top: 1.05rem;
    padding-bottom: 2.6rem;
    max-width: 1320px;
}

/* ---- Sade Yan Panel ---- */
section[data-testid="stSidebar"] {
    background-color: #0A0D16;
    border-right: 1px solid #1F2937;
}

section[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.1rem;
}

/* ---- Kompakt Tek Satır Üst Yayın Çubuğu ---- */
.ft-topbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem 1.25rem;
    background: linear-gradient(90deg, rgba(16, 20, 31, 0.96) 0%, rgba(12, 24, 22, 0.92) 55%, rgba(16, 20, 31, 0.96) 100%);
    border: 1px solid #1F2937;
    border-top: 2px solid #22C55E;
    border-radius: 0.9rem;
    padding: 0.75rem 1.15rem;
    margin-bottom: 0.9rem;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45);
}

.ft-topbar-left {
    display: flex;
    align-items: center;
    gap: 0.7rem;
    min-width: 0;
}

.ft-live-dot {
    width: 10px;
    height: 10px;
    border-radius: 999px;
    background: #22C55E;
    box-shadow: 0 0 12px rgba(34, 197, 94, 0.9);
    flex-shrink: 0;
}

.ft-brand-title {
    font-size: 1.08rem;
    font-weight: 900;
    letter-spacing: 0.02em;
    color: #F8FAFC;
    line-height: 1.15;
}

.ft-brand-sub {
    font-size: 0.78rem;
    color: #94A3B8;
    font-weight: 500;
}

.ft-topbar-pills {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.42rem;
}

.ft-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.26rem 0.68rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    color: #E2E8F0;
    background: rgba(7, 9, 15, 0.72);
    border: 1px solid #263143;
    font-variant-numeric: tabular-nums;
}

.ft-pill--neon {
    color: #4ADE80;
    border-color: rgba(34, 197, 94, 0.42);
    background: rgba(34, 197, 94, 0.1);
}

/* ---- Modern 4 Sekmeli Neon Navigasyon ---- */
div[data-testid="stTabs"] [role="tablist"] {
    gap: 0.38rem;
    background-color: rgba(16, 20, 31, 0.88);
    border: 1px solid #1F2937;
    border-radius: 0.85rem;
    padding: 0.34rem;
    margin-bottom: 1rem;
    overflow-x: auto;
}

div[data-testid="stTabs"] button[role="tab"] {
    border-radius: 0.6rem;
    padding: 0.52rem 1.15rem;
    font-weight: 700;
    font-size: 0.9rem;
    color: #94A3B8;
    border: 1px solid transparent;
    transition: all 0.18s ease;
    white-space: nowrap;
}

div[data-testid="stTabs"] button[role="tab"]:hover {
    color: #F8FAFC;
    background-color: rgba(31, 41, 55, 0.75);
}

div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    color: #4ADE80;
    background: linear-gradient(135deg, rgba(34, 197, 94, 0.22), rgba(34, 197, 94, 0.06));
    border: 1px solid rgba(34, 197, 94, 0.55);
    box-shadow: 0 0 18px rgba(34, 197, 94, 0.16);
}

div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
    display: none;
}

/* ---- Yerel Streamlit Bileşen İyileştirmeleri ---- */
div[data-testid="stMetric"] {
    background: #10141F;
    border: 1px solid #1F2937;
    border-radius: 0.85rem;
    padding: 0.85rem 1.05rem;
}

div[data-testid="stDataFrame"],
div[data-testid="stDataEditor"] {
    border-radius: 0.8rem;
    overflow: hidden;
}

/* ---- TV Yayın / EA FC Tarzı VS Skorboard Kartı ---- */
.ft-scoreboard {
    position: relative;
    overflow: hidden;
    background:
        radial-gradient(460px 220px at 14% 25%, rgba(34, 197, 94, 0.12), transparent 70%),
        radial-gradient(460px 220px at 86% 25%, rgba(56, 189, 248, 0.11), transparent 70%),
        linear-gradient(180deg, #121826 0%, #0D111B 100%);
    border: 1px solid #263143;
    border-radius: 1.15rem;
    padding: 1.2rem 1.45rem 1.3rem 1.45rem;
    margin: 0.65rem 0 1rem 0;
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.55);
}

.ft-scoreboard::before {
    content: "";
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 3px;
    background: linear-gradient(90deg, #22C55E 0%, #FACC15 50%, #38BDF8 100%);
}

.ft-sb-meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding-bottom: 0.85rem;
    margin-bottom: 1rem;
    border-bottom: 1px solid rgba(38, 49, 67, 0.8);
    font-size: 0.78rem;
    color: #94A3B8;
}

.ft-sb-context {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-weight: 700;
    color: #E2E8F0;
    text-transform: uppercase;
    letter-spacing: 0.055em;
}

.ft-sb-diff {
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    color: #CBD5E1;
}

.ft-sb-grid {
    display: grid;
    grid-template-columns: 1.15fr 0.9fr 1.15fr;
    align-items: center;
    gap: 1rem;
}

@media (max-width: 760px) {
    .ft-sb-grid {
        grid-template-columns: 1fr;
        gap: 1.1rem;
    }
}

.ft-sb-team {
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 0.35rem;
    min-width: 0;
}

.ft-crest {
    width: 3.6rem;
    height: 3.6rem;
    border-radius: 0.95rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 1.15rem;
    font-weight: 900;
    letter-spacing: -0.02em;
    margin-bottom: 0.15rem;
}

.ft-crest--home {
    background: rgba(34, 197, 94, 0.14);
    border: 2px solid rgba(34, 197, 94, 0.75);
    color: #4ADE80;
    box-shadow: 0 0 22px rgba(34, 197, 94, 0.22);
}

.ft-crest--away {
    background: rgba(56, 189, 248, 0.14);
    border: 2px solid rgba(56, 189, 248, 0.75);
    color: #38BDF8;
    box-shadow: 0 0 22px rgba(56, 189, 248, 0.2);
}

.ft-sb-team-name {
    font-size: 1.18rem;
    font-weight: 800;
    letter-spacing: -0.015em;
    color: #F8FAFC;
    line-height: 1.2;
}

.ft-sb-elo {
    font-size: 0.82rem;
    color: #94A3B8;
    font-variant-numeric: tabular-nums;
}

.ft-sb-elo strong {
    color: #E2E8F0;
    font-weight: 700;
}

.ft-sb-center {
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 0.3rem;
    padding: 0.5rem 0.65rem;
    border-radius: 0.95rem;
    background: rgba(7, 9, 15, 0.55);
    border: 1px solid rgba(38, 49, 67, 0.85);
}

.ft-vs-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.16rem 0.75rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 900;
    letter-spacing: 0.12em;
    color: #052E16;
    background: #22C55E;
    box-shadow: 0 0 14px rgba(34, 197, 94, 0.45);
}

.ft-sb-main-pct {
    font-size: 2.35rem;
    font-weight: 900;
    letter-spacing: -0.035em;
    line-height: 1.08;
    font-variant-numeric: tabular-nums;
    margin-top: 0.12rem;
}

.ft-sb-fav-label {
    font-size: 0.76rem;
    font-weight: 700;
    color: #CBD5E1;
}

.ft-sb-bar-wrap {
    margin-top: 1.15rem;
}

.ft-prob-bar-track {
    display: flex;
    width: 100%;
    height: 0.82rem;
    border-radius: 999px;
    overflow: hidden;
    background: #1B2334;
    gap: 3px;
}

.ft-prob-bar-seg {
    height: 100%;
    transition: width 0.35s ease;
}

.ft-sb-outcomes {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.65rem;
    margin-top: 0.85rem;
}

@media (max-width: 640px) {
    .ft-sb-outcomes {
        grid-template-columns: 1fr;
    }
}

.ft-outcome-pill {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding: 0.62rem 0.85rem;
    border-radius: 0.75rem;
    background: rgba(7, 9, 15, 0.62);
    border: 1px solid #1F2937;
    font-variant-numeric: tabular-nums;
}

.ft-outcome-pill--fav {
    border-color: var(--ft-accent, #22C55E);
    background: rgba(34, 197, 94, 0.08);
}

.ft-outcome-left {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    min-width: 0;
}

.ft-prob-code {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 1.6rem;
    height: 1.45rem;
    padding: 0 0.42rem;
    border-radius: 0.4rem;
    font-size: 0.74rem;
    font-weight: 900;
    color: #07090F;
    background: var(--ft-accent, #22C55E);
    flex-shrink: 0;
}

.ft-outcome-name {
    font-size: 0.82rem;
    font-weight: 600;
    color: #CBD5E1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}

.ft-outcome-right {
    display: flex;
    align-items: baseline;
    gap: 0.45rem;
    flex-shrink: 0;
}

.ft-outcome-pct {
    font-size: 1.05rem;
    font-weight: 800;
    color: #F8FAFC;
}

.ft-outcome-odds {
    font-size: 0.75rem;
    color: #94A3B8;
    font-weight: 600;
}

/* ---- Hero Banner (geriye dönük uyumlu) ---- */
.ft-hero {
    position: relative;
    overflow: hidden;
    background: linear-gradient(135deg, #10141F 0%, #0E1726 58%, #0B1F19 100%);
    border: 1px solid #1F2937;
    border-radius: 1rem;
    padding: 1.35rem 1.65rem;
    margin-bottom: 1.1rem;
}

.ft-hero::before {
    content: "";
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: linear-gradient(90deg, #22C55E 0%, #FACC15 50%, #38BDF8 100%);
}

.ft-hero-title {
    margin: 0 0 0.35rem 0;
    font-size: 1.55rem;
    font-weight: 800;
    color: #F8FAFC;
}

.ft-hero-subtitle {
    margin: 0;
    font-size: 0.9rem;
    color: #94A3B8;
    line-height: 1.5;
}

.ft-hero-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
    margin-top: 0.85rem;
}

.ft-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.38rem;
    padding: 0.28rem 0.72rem;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    color: #E2E8F0;
    background: rgba(7, 9, 15, 0.75);
    border: 1px solid #263143;
}

.ft-badge-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #22C55E;
    box-shadow: 0 0 8px rgba(34, 197, 94, 0.85);
}

/* ---- KPI Kart Satırı ---- */
.ft-kpi-grid {
    display: grid;
    grid-template-columns: repeat(var(--ft-cols, 4), minmax(0, 1fr));
    gap: 0.8rem;
    margin-bottom: 1.1rem;
}

@media (max-width: 960px) {
    .ft-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}

@media (max-width: 560px) {
    .ft-kpi-grid {
        grid-template-columns: 1fr;
    }
}

.ft-kpi-card {
    background: linear-gradient(180deg, #131927 0%, #10141F 100%);
    border: 1px solid #1F2937;
    border-radius: 0.9rem;
    padding: 0.95rem 1.15rem;
    transition: border-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}

.ft-kpi-card:hover {
    border-color: rgba(34, 197, 94, 0.5);
    transform: translateY(-2px);
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.45);
}

.ft-kpi-label {
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.055em;
    color: #94A3B8;
    margin-bottom: 0.35rem;
}

.ft-kpi-value {
    font-size: 1.52rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #F8FAFC;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
}

.ft-kpi-delta {
    margin-top: 0.38rem;
    font-size: 0.78rem;
    font-weight: 500;
    color: #94A3B8;
}

.ft-kpi-delta--pos { color: #4ADE80; }
.ft-kpi-delta--neg { color: #FB7185; }

/* ---- Bölüm Başlığı ---- */
.ft-section-header {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    padding-left: 0.8rem;
    border-left: 3px solid #22C55E;
    margin: 0.25rem 0 0.9rem 0;
}

.ft-section-title {
    margin: 0;
    font-size: 1.14rem;
    font-weight: 800;
    letter-spacing: -0.015em;
    color: #F8FAFC;
}

.ft-section-desc {
    margin: 0;
    font-size: 0.84rem;
    color: #94A3B8;
    line-height: 1.45;
}

/* ---- Form Rozetleri (G / B / M) ---- */
.ft-form-group {
    display: inline-flex;
    align-items: center;
    gap: 0.26rem;
    vertical-align: middle;
}

.ft-form-badge {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.42rem;
    height: 1.42rem;
    border-radius: 0.38rem;
    font-size: 0.71rem;
    font-weight: 900;
    line-height: 1;
}

.ft-form-g {
    background: rgba(34, 197, 94, 0.2);
    color: #4ADE80;
    border: 1px solid rgba(34, 197, 94, 0.55);
}

.ft-form-b {
    background: rgba(250, 204, 21, 0.16);
    color: #FDE047;
    border: 1px solid rgba(250, 204, 21, 0.48);
}

.ft-form-m {
    background: rgba(244, 63, 94, 0.18);
    color: #FB7185;
    border: 1px solid rgba(244, 63, 94, 0.52);
}

.ft-form-empty {
    color: #64748B;
    font-size: 0.8rem;
    font-weight: 600;
}

/* ---- Klasik 3'lü Olasılık Kartları (geriye dönük uyumlu) ---- */
.ft-prob-wrapper {
    background: #0D111B;
    border: 1px solid #1F2937;
    border-radius: 1rem;
    padding: 1.1rem;
    margin: 0.8rem 0 1rem 0;
}

.ft-prob-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.8rem;
}

@media (max-width: 720px) {
    .ft-prob-grid {
        grid-template-columns: 1fr;
    }
}

.ft-prob-card {
    position: relative;
    background: #10141F;
    border: 1px solid #1F2937;
    border-radius: 0.85rem;
    padding: 0.95rem 1.1rem;
    overflow: hidden;
}

.ft-prob-card::before {
    content: "";
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: var(--ft-accent, #22C55E);
}

.ft-prob-card--fav {
    border-color: var(--ft-accent, #22C55E);
    box-shadow: 0 0 18px rgba(34, 197, 94, 0.14);
}

.ft-prob-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.5rem;
}

.ft-prob-fav-pill {
    font-size: 0.67rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--ft-accent, #22C55E);
    border: 1px solid var(--ft-accent, #22C55E);
    padding: 0.12rem 0.46rem;
    border-radius: 999px;
}

.ft-prob-team {
    font-size: 0.92rem;
    font-weight: 700;
    color: #E2E8F0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}

.ft-prob-pct {
    font-size: 1.95rem;
    font-weight: 900;
    color: #F8FAFC;
    line-height: 1.15;
    margin: 0.3rem 0 0.4rem 0;
    font-variant-numeric: tabular-nums;
}

.ft-prob-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 0.77rem;
    color: #94A3B8;
    font-variant-numeric: tabular-nums;
}

.ft-prob-bar-legend {
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 0.55rem;
    font-size: 0.76rem;
    color: #94A3B8;
    font-variant-numeric: tabular-nums;
}
</style>
"""


def _normalize_probs(probs: Mapping[str, float]) -> tuple[float, float, float]:
    """Olasılık sözlüğünü (0..1 veya 0..100) toplamı 100 olan yüzdelere çevirir."""
    h = max(float(probs.get("home_win", 0.0)), 0.0)
    d = max(float(probs.get("draw", 0.0)), 0.0)
    a = max(float(probs.get("away_win", 0.0)), 0.0)
    total = h + d + a
    if total <= 0.0:
        return 33.33, 33.34, 33.33
    return (h / total) * 100.0, (d / total) * 100.0, (a / total) * 100.0


def _fair_odds(pct: float) -> str:
    """Yüzde olasılıktan ima edilen adil oranı üretir."""
    if pct <= 0.2:
        return "—"
    return f"{100.0 / pct:.2f}"


def _team_monogram(team_name: str) -> str:
    """Takım adından 2-3 harfli skorboard kısaltması üretir (ör. Galatasaray -> GAL / Real Madrid -> RM)."""
    cleaned = re.sub(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşü\s]", " ", str(team_name)).strip()
    parts = [p for p in cleaned.split() if p.upper() not in {"FC", "FK", "SK", "SC", "AC", "AS", "CF", "CD", "UD", "BK", "IF", "SV"}]
    if not parts:
        parts = cleaned.split() or ["FC"]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    word = parts[0]
    return word[:3].upper() if len(word) >= 3 else word.upper()


def inject_custom_css() -> None:
    """Maç Gecesi Neon CSS kurallarını sayfaya enjekte eder."""
    st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)


def render_topbar(
    brand: str,
    subtitle: str,
    pills: Sequence[tuple[str, bool]] | Sequence[str] | None = None,
) -> None:
    """Tek satırlık kompakt Maç Gecesi Neon üst bilgi çubuğu çizer.

    Args:
        brand: Sol taraftaki kısa marka başlığı.
        subtitle: Marka başlığının hemen altındaki tek satır açıklama.
        pills: Metin listesi veya ``(metin, neon_vurgulu_mu)`` çiftleri.
    """
    pills_html = ""
    if pills:
        rendered: list[str] = []
        for item in pills:
            if isinstance(item, tuple):
                txt, is_neon = str(item[0]), bool(item[1])
            else:
                txt, is_neon = str(item), False
            if not txt.strip():
                continue
            cls = "ft-pill ft-pill--neon" if is_neon else "ft-pill"
            rendered.append(f'<span class="{cls}">{html.escape(txt)}</span>')
        if rendered:
            pills_html = f'<div class="ft-topbar-pills">{"".join(rendered)}</div>'

    markup = (
        '<div class="ft-topbar">'
        '<div class="ft-topbar-left">'
        '<span class="ft-live-dot"></span>'
        '<div>'
        f'<div class="ft-brand-title">{html.escape(brand)}</div>'
        f'<div class="ft-brand-sub">{html.escape(subtitle)}</div>'
        '</div>'
        '</div>'
        f'{pills_html}'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_match_scoreboard(
    home_team: str,
    away_team: str,
    probs: Mapping[str, float],
    home_rating: float,
    away_rating: float,
    home_form: str | None = None,
    away_form: str | None = None,
    context_label: str = "Maç Simülasyonu",
    neutral_ground: bool = False,
) -> None:
    """TV yayın / skorboard tarzında çarpıcı VS maç kartı çizer."""
    p_home, p_draw, p_away = _normalize_probs(probs)
    exp_diff = float(probs.get("expected_diff", home_rating - away_rating))
    raw_diff = float(home_rating) - float(away_rating)

    # Favori belirleme
    if p_home >= p_away and p_home >= p_draw:
        fav_code = "1"
        fav_pct = p_home
        fav_color = PALETTE["primary"]
        fav_text = f"{home_team} Favori" if (p_home - p_away) >= 4.0 else "Dengeli · Hafif Ev"
    elif p_away > p_home and p_away >= p_draw:
        fav_code = "2"
        fav_pct = p_away
        fav_color = PALETTE["secondary"]
        fav_text = f"{away_team} Favori" if (p_away - p_home) >= 4.0 else "Dengeli · Hafif Dep."
    else:
        fav_code = "X"
        fav_pct = p_draw
        fav_color = PALETTE["draw"]
        fav_text = "Beraberlik Önde"

    safe_home = html.escape(home_team)
    safe_away = html.escape(away_team)
    safe_ctx = html.escape(context_label)
    venue_note = "Tarafsız Saha" if neutral_ground else f"Ev Avantajlı Fark: {exp_diff:+.1f}"

    outcomes = [
        ("1", home_team, p_home, PALETTE["primary"], fav_code == "1"),
        ("X", "Beraberlik", p_draw, PALETTE["draw"], fav_code == "X"),
        ("2", away_team, p_away, PALETTE["secondary"], fav_code == "2"),
    ]
    outcome_cards: list[str] = []
    for code, name, pct, accent, is_fav in outcomes:
        fav_cls = " ft-outcome-pill--fav" if is_fav else ""
        outcome_cards.append(
            f'<div class="ft-outcome-pill{fav_cls}" style="--ft-accent: {accent};">'
            '<div class="ft-outcome-left">'
            f'<span class="ft-prob-code">{code}</span>'
            f'<span class="ft-outcome-name" title="{html.escape(name)}">{html.escape(name)}</span>'
            '</div>'
            '<div class="ft-outcome-right">'
            f'<span class="ft-outcome-pct">%{pct:.1f}</span>'
            f'<span class="ft-outcome-odds">({_fair_odds(pct)})</span>'
            '</div>'
            '</div>'
        )

    markup = (
        '<div class="ft-scoreboard">'
        '<div class="ft-sb-meta">'
        f'<span class="ft-sb-context">⚡ {safe_ctx}</span>'
        f'<span class="ft-sb-diff">Ham Elo Farkı: {raw_diff:+.1f} · {html.escape(venue_note)}</span>'
        '</div>'
        '<div class="ft-sb-grid">'
        # Sol: Ev Sahibi
        '<div class="ft-sb-team">'
        f'<div class="ft-crest ft-crest--home">{html.escape(_team_monogram(home_team))}</div>'
        f'<div class="ft-sb-team-name">{safe_home}</div>'
        f'<div class="ft-sb-elo">Elo <strong>{home_rating:.1f}</strong></div>'
        f'<div>{render_form_badges(home_form)}</div>'
        '</div>'
        # Orta: VS + Ana Olasılık
        '<div class="ft-sb-center">'
        '<span class="ft-vs-pill">VS</span>'
        f'<div class="ft-sb-main-pct" style="color: {fav_color};">%{fav_pct:.1f}</div>'
        f'<div class="ft-sb-fav-label">{html.escape(fav_text)}</div>'
        '</div>'
        # Sağ: Deplasman
        '<div class="ft-sb-team">'
        f'<div class="ft-crest ft-crest--away">{html.escape(_team_monogram(away_team))}</div>'
        f'<div class="ft-sb-team-name">{safe_away}</div>'
        f'<div class="ft-sb-elo">Elo <strong>{away_rating:.1f}</strong></div>'
        f'<div>{render_form_badges(away_form)}</div>'
        '</div>'
        '</div>'
        # Olasılık çubuğu + 3 sonuç hapı
        '<div class="ft-sb-bar-wrap">'
        '<div class="ft-prob-bar-track" aria-label="Maç olasılık dağılımı">'
        f'<div class="ft-prob-bar-seg" style="width: {p_home:.2f}%; background: {PALETTE["primary"]};"></div>'
        f'<div class="ft-prob-bar-seg" style="width: {p_draw:.2f}%; background: {PALETTE["draw"]};"></div>'
        f'<div class="ft-prob-bar-seg" style="width: {p_away:.2f}%; background: {PALETTE["secondary"]};"></div>'
        '</div>'
        f'<div class="ft-sb-outcomes">{"".join(outcome_cards)}</div>'
        '</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_team_form_card(rank: int | str, team_name: str, points: int | str, form_str: str | None) -> None:
    """Puan durumu altındaki öne çıkan takım form kartını çizer."""
    markup = (
        '<div class="ft-kpi-card">'
        f'<div class="ft-kpi-label">#{html.escape(str(rank))} · {html.escape(str(team_name))}</div>'
        f'<div class="ft-kpi-value">{html.escape(str(points))} P</div>'
        f'<div style="margin-top:0.45rem;">{render_form_badges(form_str)}</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_hero(
    title: str,
    subtitle: str,
    badges: Sequence[str] | None = None,
) -> None:
    """Üstte başlık banner'ı ve opsiyonel özet rozetleri çizer."""
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)

    badges_html = ""
    if badges:
        pills = "".join(
            f'<span class="ft-badge"><span class="ft-badge-dot"></span>{html.escape(str(b))}</span>'
            for b in badges
            if str(b).strip()
        )
        if pills:
            badges_html = f'<div class="ft-hero-badges">{pills}</div>'

    markup = (
        '<div class="ft-hero">'
        f'<h1 class="ft-hero-title">{safe_title}</h1>'
        f'<p class="ft-hero-subtitle">{safe_sub}</p>'
        f"{badges_html}"
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_kpi_row(items: Sequence[tuple[str, str, str | None]]) -> None:
    """Özel tasarım KPI kart satırı çizer."""
    if not items:
        return

    cols = max(1, min(len(items), 6))
    cards: list[str] = []
    for label, value, sub in items:
        safe_label = html.escape(str(label))
        safe_value = html.escape(str(value))
        sub_html = ""
        if sub is not None and str(sub).strip():
            raw_sub = str(sub).strip()
            delta_cls = "ft-kpi-delta"
            if raw_sub.startswith("+") or raw_sub.startswith("▲"):
                delta_cls += " ft-kpi-delta--pos"
            elif raw_sub.startswith("-") or raw_sub.startswith("▼"):
                delta_cls += " ft-kpi-delta--neg"
            sub_html = f'<div class="{delta_cls}">{html.escape(raw_sub)}</div>'

        cards.append(
            '<div class="ft-kpi-card">'
            f'<div class="ft-kpi-label">{safe_label}</div>'
            f'<div class="ft-kpi-value">{safe_value}</div>'
            f"{sub_html}"
            "</div>"
        )

    markup = f'<div class="ft-kpi-grid" style="--ft-cols: {cols};">{"".join(cards)}</div>'
    st.markdown(markup, unsafe_allow_html=True)


def render_form_badges(form_str: str | None) -> str:
    """``"GMBGG"`` benzeri form metnini renkli HTML rozetlerine dönüştürür."""
    if not form_str:
        return '<span class="ft-form-empty">—</span>'

    badges: list[str] = []
    for ch in str(form_str).upper():
        if ch in ("G", "W"):
            badges.append('<span class="ft-form-badge ft-form-g" title="Galibiyet">G</span>')
        elif ch in ("B", "D"):
            badges.append('<span class="ft-form-badge ft-form-b" title="Beraberlik">B</span>')
        elif ch in ("M", "L"):
            badges.append('<span class="ft-form-badge ft-form-m" title="Mağlubiyet">M</span>')

    if not badges:
        return '<span class="ft-form-empty">—</span>'

    return f'<span class="ft-form-group">{"".join(badges)}</span>'


def render_prob_cards(
    home_team: str,
    away_team: str,
    probs: Mapping[str, float],
    home_rating: float,
    away_rating: float,
) -> None:
    """3 ihtimalli (1 / X / 2) klasik olasılık kartları + dağılım çubuğu çizer."""
    p_home, p_draw, p_away = _normalize_probs(probs)
    exp_diff = float(probs.get("expected_diff", home_rating - away_rating))
    raw_diff = float(home_rating) - float(away_rating)

    max_p = max(p_home, p_draw, p_away)
    cards_spec = [
        ("1", home_team, p_home, PALETTE["primary"], f"Elo: <strong>{home_rating:.1f}</strong>", f"Oran: <strong>{_fair_odds(p_home)}</strong>", p_home == max_p),
        ("X", "Beraberlik", p_draw, PALETTE["draw"], f"Fark: <strong>{exp_diff:+.1f}</strong>", f"Oran: <strong>{_fair_odds(p_draw)}</strong>", p_draw == max_p and p_draw > p_home and p_draw > p_away),
        ("2", away_team, p_away, PALETTE["secondary"], f"Elo: <strong>{away_rating:.1f}</strong>", f"Oran: <strong>{_fair_odds(p_away)}</strong>", p_away == max_p and p_away > p_home),
    ]

    cards_html: list[str] = []
    for code, title, pct, accent, meta_left, meta_right, is_fav in cards_spec:
        fav_cls = " ft-prob-card--fav" if is_fav else ""
        fav_pill = '<span class="ft-prob-fav-pill">Favori</span>' if is_fav else ""
        cards_html.append(
            f'<div class="ft-prob-card{fav_cls}" style="--ft-accent: {accent};">'
            '<div class="ft-prob-top">'
            f'<span class="ft-prob-code">{code}</span>'
            f"{fav_pill}"
            "</div>"
            f'<div class="ft-prob-team" title="{html.escape(title)}">{html.escape(title)}</div>'
            f'<div class="ft-prob-pct">%{pct:.1f}</div>'
            '<div class="ft-prob-meta">'
            f"<span>{meta_left}</span>"
            f"<span>{meta_right}</span>"
            "</div>"
            "</div>"
        )

    bar_html = (
        '<div class="ft-prob-bar-track" style="margin-top:0.95rem;" aria-label="Maç olasılık dağılımı">'
        f'<div class="ft-prob-bar-seg" style="width: {p_home:.2f}%; background: {PALETTE["primary"]};"></div>'
        f'<div class="ft-prob-bar-seg" style="width: {p_draw:.2f}%; background: {PALETTE["draw"]};"></div>'
        f'<div class="ft-prob-bar-seg" style="width: {p_away:.2f}%; background: {PALETTE["secondary"]};"></div>'
        "</div>"
        '<div class="ft-prob-bar-legend">'
        f'<span><strong style="color:{PALETTE["primary"]};">1</strong> {html.escape(home_team)}: %{p_home:.1f}</span>'
        f'<span>Ham Fark: <strong style="color:#E2E8F0;">{raw_diff:+.1f}</strong> · Efektif: <strong style="color:#E2E8F0;">{exp_diff:+.1f}</strong></span>'
        f'<span><strong style="color:{PALETTE["secondary"]};">2</strong> {html.escape(away_team)}: %{p_away:.1f}</span>'
        "</div>"
    )

    st.markdown(
        f'<div class="ft-prob-wrapper"><div class="ft-prob-grid">{"".join(cards_html)}</div>{bar_html}</div>',
        unsafe_allow_html=True,
    )


def style_plotly_fig(fig: go.Figure, height: int = 360) -> go.Figure:
    """Tüm Plotly grafiklerine Maç Gecesi Neon koyu tema uygular."""
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(0, 0, 0, 0)",
        plot_bgcolor=PALETTE["plot_bg"],
        font=dict(
            family=_FONT_STACK,
            size=12.5,
            color=PALETTE["text"],
        ),
        colorway=CHART_COLORS,
        margin=dict(l=48, r=24, t=42, b=40),
        hoverlabel=dict(
            bgcolor="#0D111B",
            bordercolor="#334155",
            font=dict(family=_FONT_STACK, size=12.5, color="#F8FAFC"),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            bgcolor="rgba(0, 0, 0, 0)",
            font=dict(color="#CBD5E1", size=12),
            title_text="",
        ),
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor=PALETTE["grid"],
        zeroline=False,
        linecolor=PALETTE["border"],
        tickfont=dict(color="#CBD5E1"),
        title_font=dict(color="#94A3B8", size=12),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=PALETTE["grid"],
        zeroline=False,
        linecolor=PALETTE["border"],
        tickfont=dict(color="#CBD5E1"),
        title_font=dict(color="#94A3B8", size=12),
    )
    return fig


def build_probability_bar_fig(
    home_team: str,
    away_team: str,
    probs: Mapping[str, float],
) -> go.Figure:
    """3 ihtimalli olasılıkları yatay yığılmış yüzde çubuğu + dikey bar grafiği olarak döndürür."""
    p_home, p_draw, p_away = _normalize_probs(probs)

    fig = make_subplots(
        rows=2,
        cols=1,
        row_heights=[0.24, 0.76],
        vertical_spacing=0.18,
    )

    segments = [
        (f"{home_team} (1)", p_home, PALETTE["primary"]),
        ("Beraberlik (X)", p_draw, PALETTE["draw"]),
        (f"{away_team} (2)", p_away, PALETTE["secondary"]),
    ]

    for name, pct, color in segments:
        fig.add_trace(
            go.Bar(
                x=[pct],
                y=["Dağılım"],
                orientation="h",
                name=name,
                marker=dict(color=color, line=dict(color="#07090F", width=1.5)),
                text=[f"%{pct:.1f}" if pct >= 9.0 else ""],
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(color="#07090F", size=12, weight="bold"),
                hovertemplate=f"<b>{name}</b><br>Olasılık: %{{x:.1f}}%<extra></extra>",
                showlegend=True,
            ),
            row=1,
            col=1,
        )

    labels = [f"{home_team} (1)", "Beraberlik (X)", f"{away_team} (2)"]
    values = [p_home, p_draw, p_away]
    colors = [PALETTE["primary"], PALETTE["draw"], PALETTE["secondary"]]

    fig.add_trace(
        go.Bar(
            x=labels,
            y=values,
            marker=dict(
                color=colors,
                line=dict(color="rgba(248, 250, 252, 0.14)", width=1),
                cornerradius=8,
            ),
            text=[f"%{v:.1f}" for v in values],
            textposition="outside",
            textfont=dict(color="#F8FAFC", size=13),
            hovertemplate="<b>%{x}</b><br>Olasılık: %{y:.1f}%<extra></extra>",
            showlegend=False,
        ),
        row=2,
        col=1,
    )

    style_plotly_fig(fig, height=340)
    fig.update_layout(
        barmode="stack",
        margin=dict(l=48, r=24, t=44, b=34),
    )

    fig.update_xaxes(
        range=[0, 100],
        showgrid=False,
        showticklabels=False,
        linecolor="rgba(0,0,0,0)",
        row=1,
        col=1,
    )
    fig.update_yaxes(
        showgrid=False,
        showticklabels=False,
        linecolor="rgba(0,0,0,0)",
        row=1,
        col=1,
    )

    fig.update_xaxes(showgrid=False, row=2, col=1)
    fig.update_yaxes(
        title_text="Olasılık (%)",
        range=[0, max(100.0, max(values) + 12.0)],
        ticksuffix="%",
        row=2,
        col=1,
    )
    return fig


def render_section_header(title: str, description: str | None = None) -> None:
    """Sol neon yeşil aksan çizgili modern bölüm başlığı ve opsiyonel açıklama çizer."""
    safe_title = html.escape(title)
    desc_html = (
        f'<p class="ft-section-desc">{html.escape(description)}</p>'
        if description and description.strip()
        else ""
    )
    markup = (
        '<div class="ft-section-header">'
        f'<h2 class="ft-section-title">{safe_title}</h2>'
        f"{desc_html}"
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)
