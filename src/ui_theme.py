"""Futbol Tahmin Modeli — Maç Gecesi Neon · Keskin Dikdörtgen & Yumuşak Geçişli Grafik Teması.

Streamlit 1.68+ ve Plotly 7+ ile tam uyumlu, sıfır emoji / %100 özel SVG ikonlu,
sol navigasyon barlı UI bileşen kitaplığı.
"""

from __future__ import annotations

import html
import re
from typing import Mapping, Sequence

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from src.icons import icon_data_uri, icon_svg

# ---------------------------------------------------------------------------
# Maç Gecesi Neon Renk Paleti (Değişmez)
# ---------------------------------------------------------------------------
PALETTE: dict[str, str] = {
    "bg": "#07090F",              # Derin gece siyahı
    "bg_sidebar": "#0A0D16",      # Sol menü zemini
    "surface": "#10141F",         # Kart yüzeyi
    "surface_alt": "#151B2B",     # Yükseltilmiş kart / hover yüzeyi
    "border": "#1F2937",          # Keskin 1px kenarlık
    "border_strong": "#334155",   # Vurgu / hover kenarlığı
    "primary": "#22C55E",         # Elektrik saha yeşili (Ev Sahibi / Galibiyet)
    "primary_light": "#4ADE80",   # Parlak neon yeşil
    "secondary": "#38BDF8",       # Elektrik buz mavisi (Deplasman)
    "draw": "#FACC15",            # Neon altın (Beraberlik)
    "danger": "#F43F5E",          # Canlı gül kırmızısı (Mağlubiyet)
    "text": "#F8FAFC",            # Yüksek kontrast parlak metin
    "text_muted": "#94A3B8",      # İkincil açıklama metni
    "text_subtle": "#64748B",     # Soluk dipnot
    "grid": "rgba(148, 163, 184, 0.11)",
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

_FONT_STACK = "'Barlow', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
_DISPLAY_FONT = "'Barlow Condensed', 'Barlow', -apple-system, BlinkMacSystemFont, sans-serif"

# Sol menü buton anahtarları -> özel SVG ikon adları
_NAV_ICON_KEYS: dict[str, str] = {
    "nav_home": "home",
    "nav_match": "match_center",
    "nav_leagues": "leagues",
    "nav_power": "power",
    "nav_data": "data",
}


def _build_nav_icon_css() -> str:
    """Sol navigasyon butonlarının her biri için özel SVG ::before ikon CSS'ini üretir."""
    rules: list[str] = []
    for key, icon_name in _NAV_ICON_KEYS.items():
        uri_muted = icon_data_uri(icon_name, color="#94A3B8")
        uri_hover = icon_data_uri(icon_name, color="#F8FAFC")
        uri_active = icon_data_uri(icon_name, color="#4ADE80")
        rules.append(
            f"""
            section[data-testid="stSidebar"] .st-key-{key} button::before {{
                content: "";
                display: inline-block;
                width: 18px;
                height: 18px;
                margin-right: 0.65rem;
                flex-shrink: 0;
                background-image: url("{uri_muted}");
                background-size: 18px 18px;
                background-repeat: no-repeat;
                background-position: center;
                transition: transform 0.16s ease;
            }}
            section[data-testid="stSidebar"] .st-key-{key} button:hover::before {{
                background-image: url("{uri_hover}");
            }}
            section[data-testid="stSidebar"] .st-key-{key} button[kind="primary"]::before {{
                background-image: url("{uri_active}");
            }}
            """
        )
    return "\n".join(rules)


def _build_custom_css() -> str:
    nav_icons = _build_nav_icon_css()
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800&family=Barlow:wght@400;500;600;700&display=swap');

/* ---- Genel Tipografi (Barlow + Barlow Condensed — TV Yayın / Skorboard) ---- */
html, body, [class*="css"], .stApp {{
    font-family: 'Barlow', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
    color: #F8FAFC;
}}

h1, h2, h3,
.ft-side-brand-name,
.ft-brand-title,
.ft-section-title,
.ft-sb-team-name,
.ft-sb-main-pct,
.ft-outcome-pct,
.ft-kpi-value,
.ft-side-stat-val,
.ft-crest,
.ft-vs-pill,
.ft-landing-title,
.ft-profile-name,
.ft-profile-elo-val,
.ft-comp-title,
.ft-comp-rank,
.ft-comp-prob-val {{
    font-family: 'Barlow Condensed', 'Barlow', sans-serif !important;
}}

.stApp {{
    background:
        radial-gradient(880px 400px at 14% -8%, rgba(34, 197, 94, 0.09), transparent 62%),
        radial-gradient(740px 360px at 92% -10%, rgba(56, 189, 248, 0.08), transparent 62%),
        #07090F;
}}

section.main > div.block-container {{
    padding-top: 1.05rem;
    padding-bottom: 2.6rem;
    max-width: 1340px;
}}

/* ---- Sol Menü (Sidebar) — Sert Dikdörtgen & Yumuşak Köşe ---- */
section[data-testid="stSidebar"] {{
    background-color: #0A0D16;
    border-right: 1px solid #1F2937;
}}

section[data-testid="stSidebar"] > div:first-child {{
    padding-top: 0.95rem;
}}

.ft-side-brand {{
    display: flex;
    align-items: center;
    gap: 0.72rem;
    padding: 0.78rem 0.88rem;
    margin-bottom: 0.9rem;
    background: linear-gradient(135deg, #101522 0%, #0D1917 100%);
    border: 1px solid #1F2937;
    border-left: 3px solid #22C55E;
    border-radius: 5px;
}}

.ft-side-brand-icon {{
    width: 2.15rem;
    height: 2.15rem;
    border-radius: 4px;
    background: rgba(34, 197, 94, 0.14);
    border: 1px solid rgba(34, 197, 94, 0.45);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: #4ADE80;
    flex-shrink: 0;
}}

.ft-side-brand-name {{
    font-size: 1.24rem;
    font-weight: 800;
    letter-spacing: 0.08em;
    color: #F8FAFC;
    line-height: 1.08;
}}

.ft-side-brand-tag {{
    font-size: 0.72rem;
    font-weight: 600;
    color: #94A3B8;
    letter-spacing: 0.05em;
}}

.ft-side-label {{
    font-size: 0.68rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.09em;
    color: #64748B;
    margin: 0.45rem 0 0.45rem 0.15rem;
}}

/* Sol menü butonları: keskin dikdörtgen + 5px yumuşak köşe */
section[data-testid="stSidebar"] [class*="st-key-nav_"] button {{
    width: 100%;
    justify-content: flex-start !important;
    text-align: left !important;
    padding: 0.62rem 0.85rem !important;
    border-radius: 5px !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
    letter-spacing: -0.005em !important;
    background: #0D111C !important;
    color: #94A3B8 !important;
    border: 1px solid #1B2333 !important;
    box-shadow: none !important;
    transition: all 0.16s ease !important;
}}

section[data-testid="stSidebar"] [class*="st-key-nav_"] button:hover {{
    background: #141B2B !important;
    color: #F8FAFC !important;
    border-color: #334155 !important;
}}

section[data-testid="stSidebar"] [class*="st-key-nav_"] button[kind="primary"] {{
    background: linear-gradient(90deg, rgba(34, 197, 94, 0.18) 0%, rgba(16, 20, 31, 0.95) 100%) !important;
    color: #F8FAFC !important;
    border: 1px solid rgba(34, 197, 94, 0.45) !important;
    border-left: 3px solid #22C55E !important;
    box-shadow: 0 4px 16px rgba(34, 197, 94, 0.12) !important;
}}

section[data-testid="stSidebar"] [class*="st-key-nav_"] {{
    margin-bottom: -0.35rem;
}}

{nav_icons}

/* ---- Genel Streamlit Bileşenleri (Keskin Dikdörtgen + 5px Yumuşak Köşe) ---- */
div[data-testid="stMetric"] {{
    background: #10141F;
    border: 1px solid #1F2937;
    border-radius: 5px;
    padding: 0.8rem 1rem;
}}

div[data-testid="stDataFrame"],
div[data-testid="stDataEditor"] {{
    border-radius: 5px;
    overflow: hidden;
}}

div[data-testid="stExpander"] {{
    border-radius: 5px !important;
    border-color: #1F2937 !important;
    background: #0D111C !important;
}}

div[data-testid="stSegmentedControl"] > div {{
    border-radius: 5px !important;
    background: #0D111C !important;
    border: 1px solid #1F2937 !important;
}}

div[data-testid="stSegmentedControl"] button {{
    border-radius: 4px !important;
    font-weight: 700 !important;
}}

/* ---- Tek Satırlık Sert Dikdörtgen Üst Yayın Barı ---- */
.ft-topbar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.7rem 1.1rem;
    background: linear-gradient(90deg, #10141F 0%, #0E1A18 55%, #10141F 100%);
    border: 1px solid #1F2937;
    border-left: 3px solid #22C55E;
    border-radius: 6px;
    padding: 0.68rem 1.05rem;
    margin-bottom: 1rem;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.42);
}}

.ft-topbar-left {{
    display: flex;
    align-items: center;
    gap: 0.65rem;
    min-width: 0;
}}

.ft-topbar-icon {{
    width: 2rem;
    height: 2rem;
    border-radius: 4px;
    background: rgba(34, 197, 94, 0.13);
    border: 1px solid rgba(34, 197, 94, 0.4);
    color: #4ADE80;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}}

.ft-brand-title {{
    font-size: 1.28rem;
    font-weight: 800;
    letter-spacing: 0.025em;
    text-transform: uppercase;
    color: #F8FAFC;
    line-height: 1.08;
}}

.ft-brand-sub {{
    font-size: 0.76rem;
    color: #94A3B8;
    font-weight: 500;
}}

.ft-topbar-pills {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.38rem;
}}

.ft-pill {{
    display: inline-flex;
    align-items: center;
    gap: 0.32rem;
    padding: 0.24rem 0.6rem;
    border-radius: 4px;
    font-size: 0.73rem;
    font-weight: 600;
    color: #E2E8F0;
    background: #0A0D16;
    border: 1px solid #263143;
    font-variant-numeric: tabular-nums;
}}

.ft-pill--neon {{
    color: #4ADE80;
    border-color: rgba(34, 197, 94, 0.45);
    background: rgba(34, 197, 94, 0.1);
}}

/* ---- Keskin Dikdörtgen VS Skorboard Kartı ---- */
.ft-scoreboard {{
    position: relative;
    overflow: hidden;
    background:
        radial-gradient(460px 210px at 12% 24%, rgba(34, 197, 94, 0.1), transparent 70%),
        radial-gradient(460px 210px at 88% 24%, rgba(56, 189, 248, 0.09), transparent 70%),
        linear-gradient(180deg, #111624 0%, #0C101A 100%);
    border: 1px solid #263143;
    border-radius: 6px;
    padding: 1.15rem 1.35rem 1.25rem 1.35rem;
    margin: 0.6rem 0 1rem 0;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.5);
}}

.ft-scoreboard::before {{
    content: "";
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 3px;
    background: linear-gradient(90deg, #22C55E 0%, #FACC15 50%, #38BDF8 100%);
}}

.ft-sb-meta {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding-bottom: 0.78rem;
    margin-bottom: 0.95rem;
    border-bottom: 1px solid #1F2937;
    font-size: 0.76rem;
    color: #94A3B8;
}}

.ft-sb-context {{
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-weight: 700;
    color: #E2E8F0;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}}

.ft-sb-diff {{
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    color: #CBD5E1;
}}

.ft-sb-grid {{
    display: grid;
    grid-template-columns: 1.15fr 0.9fr 1.15fr;
    align-items: center;
    gap: 1rem;
}}

@media (max-width: 760px) {{
    .ft-sb-grid {{
        grid-template-columns: 1fr;
        gap: 1rem;
    }}
}}

.ft-sb-team {{
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 0.34rem;
    min-width: 0;
}}

.ft-crest {{
    width: 2.85rem;
    height: 2.85rem;
    border-radius: 5px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 0.94rem;
    font-weight: 900;
    letter-spacing: -0.02em;
    margin-bottom: 0.1rem;
    padding: 0.28rem;
    overflow: hidden;
}}

.ft-crest-img {{
    width: 100%;
    height: 100%;
    object-fit: contain;
    display: block;
    filter: drop-shadow(0 2px 5px rgba(0, 0, 0, 0.5));
}}

.ft-mini-logo {{
    width: 1.05rem;
    height: 1.05rem;
    object-fit: contain;
    vertical-align: middle;
    margin-right: 0.34rem;
}}

.ft-crest--home {{
    background: rgba(34, 197, 94, 0.11);
    border: 1.5px solid rgba(34, 197, 94, 0.65);
    color: #4ADE80;
    box-shadow: 0 0 18px rgba(34, 197, 94, 0.16);
}}

.ft-crest--away {{
    background: rgba(56, 189, 248, 0.11);
    border: 1.5px solid rgba(56, 189, 248, 0.65);
    color: #38BDF8;
    box-shadow: 0 0 18px rgba(56, 189, 248, 0.15);
}}

.ft-sb-team-name {{
    font-size: 1.42rem;
    font-weight: 800;
    letter-spacing: 0.015em;
    color: #F8FAFC;
    line-height: 1.12;
}}

.ft-sb-elo {{
    font-size: 0.81rem;
    color: #94A3B8;
    font-variant-numeric: tabular-nums;
}}

.ft-sb-elo strong {{
    color: #E2E8F0;
    font-weight: 700;
}}

.ft-sb-center {{
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 0.28rem;
    padding: 0.62rem 0.75rem;
    border-radius: 5px;
    background: rgba(7, 9, 15, 0.68);
    border: 1px solid #263143;
}}

.ft-vs-pill {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.15rem 0.7rem;
    border-radius: 3px;
    font-size: 0.7rem;
    font-weight: 900;
    letter-spacing: 0.12em;
    color: #052E16;
    background: #22C55E;
}}

.ft-sb-main-pct {{
    font-size: 2.75rem;
    font-weight: 800;
    letter-spacing: 0.01em;
    line-height: 1.02;
    font-variant-numeric: tabular-nums;
    margin-top: 0.08rem;
}}

.ft-sb-fav-label {{
    font-size: 0.75rem;
    font-weight: 700;
    color: #CBD5E1;
}}

/* Yumuşak Renk Geçişli (Gradient) Olasılık Çubuğu — Keskin Dikdörtgen Çerçeve */
.ft-sb-bar-wrap {{
    margin-top: 1.1rem;
}}

.ft-prob-gradient-bar {{
    width: 100%;
    height: 0.78rem;
    border-radius: 4px;
    border: 1px solid #263143;
    overflow: hidden;
}}

.ft-sb-outcomes {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.6rem;
    margin-top: 0.8rem;
}}

@media (max-width: 640px) {{
    .ft-sb-outcomes {{
        grid-template-columns: 1fr;
    }}
}}

.ft-outcome-pill {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding: 0.58rem 0.82rem;
    border-radius: 5px;
    background: #0A0E17;
    border: 1px solid #1F2937;
    font-variant-numeric: tabular-nums;
}}

.ft-outcome-pill--fav {{
    border-color: var(--ft-accent, #22C55E);
    border-left: 3px solid var(--ft-accent, #22C55E);
    background: rgba(34, 197, 94, 0.07);
}}

.ft-outcome-left {{
    display: flex;
    align-items: center;
    gap: 0.48rem;
    min-width: 0;
}}

.ft-prob-code {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 1.52rem;
    height: 1.4rem;
    padding: 0 0.38rem;
    border-radius: 3px;
    font-size: 0.73rem;
    font-weight: 900;
    color: #07090F;
    background: var(--ft-accent, #22C55E);
    flex-shrink: 0;
}}

.ft-outcome-name {{
    font-size: 0.81rem;
    font-weight: 600;
    color: #CBD5E1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}

.ft-outcome-right {{
    display: flex;
    align-items: baseline;
    gap: 0.42rem;
    flex-shrink: 0;
}}

.ft-outcome-pct {{
    font-size: 1.22rem;
    font-weight: 800;
    letter-spacing: 0.01em;
    color: #F8FAFC;
}}

.ft-outcome-odds {{
    font-size: 0.74rem;
    color: #94A3B8;
    font-weight: 600;
}}

/* ---- KPI Kart Satırı (Keskin Dikdörtgen + 5px Köşe) ---- */
.ft-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(var(--ft-cols, 4), minmax(0, 1fr));
    gap: 0.75rem;
    margin-bottom: 1.05rem;
}}

@media (max-width: 960px) {{
    .ft-kpi-grid {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }}
}}

@media (max-width: 560px) {{
    .ft-kpi-grid {{
        grid-template-columns: 1fr;
    }}
}}

.ft-kpi-card {{
    background: linear-gradient(180deg, #121725 0%, #0E131E 100%);
    border: 1px solid #1F2937;
    border-top: 2px solid #263143;
    border-radius: 5px;
    padding: 0.9rem 1.08rem;
    transition: border-color 0.18s ease, transform 0.18s ease;
}}

.ft-kpi-card:hover {{
    border-color: rgba(34, 197, 94, 0.45);
    border-top-color: #22C55E;
    transform: translateY(-1px);
}}

.ft-kpi-label {{
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94A3B8;
    margin-bottom: 0.34rem;
}}

.ft-kpi-value {{
    font-size: 1.72rem;
    font-weight: 800;
    letter-spacing: 0.01em;
    color: #F8FAFC;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
}}

.ft-kpi-delta {{
    margin-top: 0.36rem;
    font-size: 0.77rem;
    font-weight: 500;
    color: #94A3B8;
}}

.ft-kpi-delta--pos {{ color: #4ADE80; }}
.ft-kpi-delta--neg {{ color: #FB7185; }}

/* ---- Bölüm Başlığı & Alt Başlık (Özel SVG İkonlu) ---- */
.ft-section-header {{
    display: flex;
    align-items: flex-start;
    gap: 0.65rem;
    padding: 0.15rem 0 0.15rem 0.78rem;
    border-left: 3px solid #22C55E;
    margin: 0.15rem 0 0.9rem 0;
}}

.ft-section-icon {{
    color: #4ADE80;
    margin-top: 0.12rem;
    flex-shrink: 0;
}}

.ft-section-title {{
    margin: 0;
    font-size: 1.32rem;
    font-weight: 800;
    letter-spacing: 0.02em;
    text-transform: uppercase;
    color: #F8FAFC;
    line-height: 1.18;
}}

.ft-section-desc {{
    margin: 0.16rem 0 0 0;
    font-size: 0.83rem;
    color: #94A3B8;
    line-height: 1.45;
}}

.ft-subheading {{
    display: flex;
    align-items: center;
    gap: 0.48rem;
    font-size: 0.92rem;
    font-weight: 700;
    color: #E2E8F0;
    margin: 0.85rem 0 0.55rem 0;
    letter-spacing: -0.01em;
}}

.ft-subheading-icon {{
    color: #4ADE80;
    display: inline-flex;
    align-items: center;
}}

/* ---- Lig Kural Kutusu & Bölge Etiketleri (Keskin Dikdörtgen) ---- */
.ft-rule-box {{
    background: #10141F;
    border: 1px solid #1F2937;
    border-left: 3px solid #22C55E;
    border-radius: 5px;
    padding: 0.85rem 1.05rem;
    margin: 0.4rem 0 0.9rem 0;
}}

.ft-rule-title {{
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.85rem;
    font-weight: 800;
    color: #F8FAFC;
    margin-bottom: 0.25rem;
}}

.ft-rule-note {{
    font-size: 0.81rem;
    color: #94A3B8;
    margin-bottom: 0.55rem;
}}

.ft-zone-strip {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.36rem;
}}

.ft-zone-tag {{
    display: inline-flex;
    align-items: center;
    gap: 0.36rem;
    padding: 0.2rem 0.56rem;
    border-radius: 4px;
    font-size: 0.74rem;
    font-weight: 700;
    background: #0A0D16;
    color: #F8FAFC;
}}

.ft-zone-dot {{
    width: 7px;
    height: 7px;
    border-radius: 2px;
    flex-shrink: 0;
}}

/* ---- Form Rozetleri (Keskin Kare + 3px Yumuşak Köşe) ---- */
.ft-form-group {{
    display: inline-flex;
    align-items: center;
    gap: 0.24rem;
    vertical-align: middle;
}}

.ft-form-badge {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.38rem;
    height: 1.38rem;
    border-radius: 3px;
    font-size: 0.7rem;
    font-weight: 900;
    line-height: 1;
}}

.ft-form-g {{
    background: rgba(34, 197, 94, 0.18);
    color: #4ADE80;
    border: 1px solid rgba(34, 197, 94, 0.55);
}}

.ft-form-b {{
    background: rgba(250, 204, 21, 0.15);
    color: #FDE047;
    border: 1px solid rgba(250, 204, 21, 0.48);
}}

.ft-form-m {{
    background: rgba(244, 63, 94, 0.18);
    color: #FB7185;
    border: 1px solid rgba(244, 63, 94, 0.52);
}}

.ft-form-empty {{
    color: #64748B;
    font-size: 0.8rem;
    font-weight: 600;
}}

/* ---- Sol Panel Mini Metrik Kutusu ---- */
.ft-side-stat {{
    background: #10141F;
    border: 1px solid #1F2937;
    border-radius: 5px;
    padding: 0.72rem 0.82rem;
    margin-top: 0.4rem;
}}

.ft-side-stat-head {{
    display: flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.7rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94A3B8;
}}

.ft-side-stat-val {{
    font-size: 1.65rem;
    font-weight: 800;
    letter-spacing: 0.015em;
    color: #4ADE80;
    margin: 0.15rem 0 0.15rem 0;
    font-variant-numeric: tabular-nums;
}}

.ft-side-stat-sub {{
    font-size: 0.72rem;
    color: #64748B;
    font-variant-numeric: tabular-nums;
}}

/* ---- Büyük Ana Ekran Seçim Kartları (Takım / Turnuva) ---- */
.ft-landing-hero {{
    background: linear-gradient(135deg, #101523 0%, #0D1917 55%, #0D1322 100%);
    border: 1px solid #263143;
    border-left: 3px solid #22C55E;
    border-radius: 6px;
    padding: 1.35rem 1.55rem;
    margin-bottom: 1.15rem;
}}

.ft-landing-title {{
    margin: 0;
    font-size: 2.05rem;
    font-weight: 800;
    letter-spacing: 0.02em;
    text-transform: uppercase;
    color: #F8FAFC;
    line-height: 1.08;
}}

.ft-landing-sub {{
    margin: 0.35rem 0 0 0;
    font-size: 0.92rem;
    color: #94A3B8;
    line-height: 1.45;
}}

.ft-choice-banner {{
    background: linear-gradient(180deg, #121827 0%, #0D121D 100%);
    border: 1px solid #263143;
    border-top: 3px solid var(--ft-choice-accent, #22C55E);
    border-radius: 6px;
    padding: 1.25rem 1.35rem 1.05rem 1.35rem;
    margin-bottom: 0.7rem;
}}

.ft-choice-head {{
    display: flex;
    align-items: center;
    gap: 0.78rem;
    margin-bottom: 0.45rem;
}}

.ft-choice-icon {{
    width: 2.7rem;
    height: 2.7rem;
    border-radius: 5px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border: 1px solid var(--ft-choice-accent, #22C55E);
    background: rgba(34, 197, 94, 0.12);
    color: var(--ft-choice-accent, #4ADE80);
    flex-shrink: 0;
}}

.ft-choice-title {{
    font-family: 'Barlow Condensed', 'Barlow', sans-serif !important;
    font-size: 1.65rem;
    font-weight: 800;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    color: #F8FAFC;
    line-height: 1.05;
}}

.ft-choice-desc {{
    font-size: 0.86rem;
    color: #94A3B8;
    line-height: 1.45;
}}

/* ---- Logolu Takım Profil Başlık Kartı ---- */
.ft-profile-card {{
    position: relative;
    overflow: hidden;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 1rem 1.5rem;
    background:
        radial-gradient(420px 180px at 8% 50%, rgba(34, 197, 94, 0.13), transparent 72%),
        linear-gradient(90deg, #111624 0%, #0D121C 100%);
    border: 1px solid #263143;
    border-left: 3px solid #22C55E;
    border-radius: 6px;
    padding: 1.1rem 1.35rem;
    margin-bottom: 1rem;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.45);
}}

.ft-profile-left {{
    display: flex;
    align-items: center;
    gap: 1rem;
    min-width: 0;
}}

.ft-profile-logo-box {{
    width: 3.55rem;
    height: 3.55rem;
    border-radius: 5px;
    background: rgba(34, 197, 94, 0.1);
    border: 1.5px solid rgba(34, 197, 94, 0.6);
    padding: 0.34rem;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-family: 'Barlow Condensed', 'Barlow', sans-serif !important;
    font-size: 1.25rem;
    font-weight: 800;
    color: #4ADE80;
    flex-shrink: 0;
}}

.ft-profile-name {{
    font-size: 1.95rem;
    font-weight: 800;
    letter-spacing: 0.02em;
    color: #F8FAFC;
    line-height: 1.05;
}}

.ft-profile-sub {{
    font-size: 0.84rem;
    color: #94A3B8;
    margin-top: 0.22rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.55rem;
}}

.ft-profile-right {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.7rem;
}}

.ft-profile-stat {{
    background: #0A0E17;
    border: 1px solid #1F2937;
    border-top: 2px solid #22C55E;
    border-radius: 5px;
    padding: 0.5rem 0.9rem;
    min-width: 112px;
    text-align: center;
}}

.ft-profile-stat-lbl {{
    font-size: 0.68rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: #94A3B8;
}}

.ft-profile-elo-val {{
    font-size: 1.55rem;
    font-weight: 800;
    color: #F8FAFC;
    line-height: 1.12;
    font-variant-numeric: tabular-nums;
}}

.ft-profile-stat-sub {{
    font-size: 0.73rem;
    color: #4ADE80;
    font-weight: 600;
}}

/* ---- Takım Sayfası Turnuva Durum Kartı (Sert Dikdörtgen + 5px Köşe) ---- */
.ft-comp-card {{
    background: linear-gradient(180deg, #121725 0%, #0E131E 100%);
    border: 1px solid #1F2937;
    border-left: 3px solid #22C55E;
    border-radius: 5px;
    padding: 0.95rem 1.15rem;
    margin-bottom: 0.65rem;
}}

.ft-comp-head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 0.6rem;
}}

.ft-comp-title {{
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    font-size: 1.28rem;
    font-weight: 800;
    letter-spacing: 0.015em;
    color: #F8FAFC;
}}

.ft-comp-season {{
    font-family: 'Barlow', sans-serif !important;
    font-size: 0.8rem;
    font-weight: 600;
    color: #64748B;
}}

.ft-comp-rank {{
    font-size: 1.32rem;
    font-weight: 800;
    color: #4ADE80;
    font-variant-numeric: tabular-nums;
}}

.ft-comp-stats {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.95rem;
    margin-top: 0.42rem;
    font-size: 0.84rem;
    color: #CBD5E1;
    font-variant-numeric: tabular-nums;
}}

.ft-comp-sim-note {{
    font-size: 0.8rem;
    color: #94A3B8;
    margin-top: 0.4rem;
}}

.ft-comp-probs {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.46rem;
    margin-top: 0.68rem;
}}

.ft-comp-prob-box {{
    background: #0A0D16;
    border: 1px solid #1F2937;
    border-top: 2px solid var(--ft-p-accent, #22C55E);
    border-radius: 4px;
    padding: 0.42rem 0.68rem;
    min-width: 102px;
    text-align: center;
}}

.ft-comp-prob-lbl {{
    font-size: 0.69rem;
    color: #94A3B8;
    font-weight: 600;
}}

.ft-comp-prob-val {{
    font-size: 1.28rem;
    color: #F8FAFC;
    font-weight: 800;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
}}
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
    if pct <= 0.2:
        return "—"
    return f"{100.0 / pct:.2f}"


def _team_monogram(team_name: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşü\s]", " ", str(team_name)).strip()
    parts = [p for p in cleaned.split() if p.upper() not in {"FC", "FK", "SK", "SC", "AC", "AS", "CF", "CD", "UD", "BK", "IF", "SV"}]
    if not parts:
        parts = cleaned.split() or ["FC"]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    word = parts[0]
    return word[:3].upper() if len(word) >= 3 else word.upper()


def inject_custom_css() -> None:
    """Keskin dikdörtgen + Maç Gecesi Neon CSS kurallarını enjekte eder."""
    st.markdown(_build_custom_css(), unsafe_allow_html=True)


def render_sidebar_brand() -> None:
    """Sol navigasyon menüsünün üstüne özel SVG logolu marka bloğu çizer."""
    markup = (
        '<div class="ft-side-brand">'
        f'<span class="ft-side-brand-icon">{icon_svg("brand_pitch", size=20, color="#4ADE80")}</span>'
        '<div>'
        '<div class="ft-side-brand-name">PITCHLAB</div>'
        '<div class="ft-side-brand-tag">MAÇ GECESİ ANALİTİK</div>'
        '</div>'
        '</div>'
        '<div class="ft-side-label">MENÜ</div>'
    )
    st.sidebar.markdown(markup, unsafe_allow_html=True)


def render_sidebar_accuracy_box(accuracy: float, brier: float, log_loss: float, n_matches: int) -> None:
    """Sol menünün altına model doğrulama özet kutusu çizer."""
    markup = (
        '<div class="ft-side-stat">'
        f'<div class="ft-side-stat-head">{icon_svg("chart", size=14, color="#4ADE80")} Model Doğrulama (Son %20)</div>'
        f'<div class="ft-side-stat-val">%{accuracy * 100:.1f}</div>'
        f'<div class="ft-side-stat-sub">Brier {brier:.3f} · LogLoss {log_loss:.3f}<br>{n_matches:,} test maçı</div>'
        '</div>'
    )
    st.sidebar.markdown(markup, unsafe_allow_html=True)


def render_topbar(
    brand: str,
    subtitle: str,
    pills: Sequence[tuple[str, bool]] | Sequence[str] | None = None,
    icon_name: str = "match_center",
) -> None:
    """Tek satırlık keskin dikdörtgen üst başlık ve özet şeridi çizer."""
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
        f'<span class="ft-topbar-icon">{icon_svg(icon_name, size=17, color="#4ADE80")}</span>'
        '<div>'
        f'<div class="ft-brand-title">{html.escape(brand)}</div>'
        f'<div class="ft-brand-sub">{html.escape(subtitle)}</div>'
        '</div>'
        '</div>'
        f'{pills_html}'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_sub_heading(title: str, icon_name: str = "chart") -> None:
    """Emoji yerine özel SVG ikonlu sayfa içi alt başlık çizer."""
    markup = (
        '<div class="ft-subheading">'
        f'<span class="ft-subheading-icon">{icon_svg(icon_name, size=16, color="#4ADE80")}</span>'
        f'<span>{html.escape(title)}</span>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_league_rule_box(title: str, season: str, format_note: str, zones: Sequence) -> None:
    """Sezon simülasyonu lig kuralı ve bölge etiketlerini keskin dikdörtgen kutuda çizer."""
    zone_tags = "".join(
        f'<span class="ft-zone-tag" style="border: 1px solid {z.color};">'
        f'<span class="ft-zone-dot" style="background: {z.color};"></span>'
        f'{html.escape(str(z.label))}</span>'
        for z in zones
    )
    markup = (
        '<div class="ft-rule-box">'
        f'<div class="ft-rule-title">{icon_svg("shield", size=15, color="#4ADE80")} {html.escape(title)} — {html.escape(season)}</div>'
        f'<div class="ft-rule-note">{html.escape(format_note)}</div>'
        f'<div class="ft-zone-strip">{zone_tags}</div>'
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
    home_logo: str = "",
    away_logo: str = "",
) -> None:
    """Keskin dikdörtgen çerçeveli, yumuşak renk geçişli olasılık barlı VS skorboard kartı çizer."""
    p_home, p_draw, p_away = _normalize_probs(probs)
    exp_diff = float(probs.get("expected_diff", home_rating - away_rating))
    raw_diff = float(home_rating) - float(away_rating)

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

    home_crest_inner = (
        f'<img src="{html.escape(home_logo, quote=True)}" alt="{safe_home}" class="ft-crest-img" />'
        if home_logo
        else html.escape(_team_monogram(home_team))
    )
    away_crest_inner = (
        f'<img src="{html.escape(away_logo, quote=True)}" alt="{safe_away}" class="ft-crest-img" />'
        if away_logo
        else html.escape(_team_monogram(away_team))
    )

    # 3 sonuç arasında yumuşak renk geçişli (smooth gradient) yatay bar durak noktaları
    stop_h = max(4.0, min(92.0, p_home))
    stop_mid = max(stop_h + 2.0, min(96.0, p_home + p_draw * 0.5))
    stop_d = max(stop_mid + 2.0, min(98.0, p_home + p_draw))
    blend = 4.5
    grad_css = (
        f"linear-gradient(90deg, "
        f"{PALETTE['primary']} 0%, "
        f"{PALETTE['primary']} {max(0.0, stop_h - blend):.1f}%, "
        f"{PALETTE['draw']} {stop_mid:.1f}%, "
        f"{PALETTE['secondary']} {min(100.0, stop_d + blend):.1f}%, "
        f"{PALETTE['secondary']} 100%)"
    )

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
        f'<span class="ft-sb-context">{icon_svg("bolt", size=14, color="#4ADE80")} {safe_ctx}</span>'
        f'<span class="ft-sb-diff">Ham Elo Farkı: {raw_diff:+.1f} · {html.escape(venue_note)}</span>'
        '</div>'
        '<div class="ft-sb-grid">'
        '<div class="ft-sb-team">'
        f'<div class="ft-crest ft-crest--home">{home_crest_inner}</div>'
        f'<div class="ft-sb-team-name">{safe_home}</div>'
        f'<div class="ft-sb-elo">Elo <strong>{home_rating:.1f}</strong></div>'
        f'<div>{render_form_badges(home_form)}</div>'
        '</div>'
        '<div class="ft-sb-center">'
        '<span class="ft-vs-pill">VS</span>'
        f'<div class="ft-sb-main-pct" style="color: {fav_color};">%{fav_pct:.1f}</div>'
        f'<div class="ft-sb-fav-label">{html.escape(fav_text)}</div>'
        '</div>'
        '<div class="ft-sb-team">'
        f'<div class="ft-crest ft-crest--away">{away_crest_inner}</div>'
        f'<div class="ft-sb-team-name">{safe_away}</div>'
        f'<div class="ft-sb-elo">Elo <strong>{away_rating:.1f}</strong></div>'
        f'<div>{render_form_badges(away_form)}</div>'
        '</div>'
        '</div>'
        '<div class="ft-sb-bar-wrap">'
        f'<div class="ft-prob-gradient-bar" style="background: {grad_css};" aria-label="Maç olasılık dağılımı"></div>'
        f'<div class="ft-sb-outcomes">{"".join(outcome_cards)}</div>'
        '</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_team_form_card(
    rank: int | str,
    team_name: str,
    points: int | str,
    form_str: str | None,
    logo_src: str = "",
) -> None:
    """Puan durumu altındaki öne çıkan takım form kartını keskin dikdörtgen kutuda çizer."""
    logo_html = (
        f'<img src="{html.escape(logo_src, quote=True)}" alt="" class="ft-mini-logo" />'
        if logo_src
        else ""
    )
    markup = (
        '<div class="ft-kpi-card">'
        f'<div class="ft-kpi-label">{logo_html}#{html.escape(str(rank))} · {html.escape(str(team_name))}</div>'
        f'<div class="ft-kpi-value">{html.escape(str(points))} P</div>'
        f'<div style="margin-top:0.45rem;">{render_form_badges(form_str)}</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_kpi_row(items: Sequence[tuple[str, str, str | None]]) -> None:
    """Keskin dikdörtgen + 5px yumuşak köşeli KPI kart satırı çizer."""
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
    """``"GMBGG"`` benzeri form metnini keskin kare renkli rozetlere çevirir."""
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
            bgcolor="#0A0D16",
            bordercolor="#334155",
            font=dict(family=_FONT_STACK, size=12.5, color="#F8FAFC"),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            traceorder="normal",
            bgcolor="rgba(0, 0, 0, 0)",
            font=dict(color="#CBD5E1", size=12.5),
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
    """Maç olasılıklarını üstte yumuşak renk geçişli dağılım şeridi + altta spline gradyan eğrisi olarak çizer."""
    p_home, p_draw, p_away = _normalize_probs(probs)

    fig = make_subplots(
        rows=2,
        cols=1,
        row_heights=[0.22, 0.78],
        vertical_spacing=0.18,
    )

    # Üst satır: 200 örneklemli kesintisiz yumuşak renk geçişli yatay olasılık şeridi
    p1 = max(0.02, min(0.94, p_home / 100.0))
    p2 = max(p1 + 0.02, min(0.98, (p_home + p_draw) / 100.0))
    blend = 0.06

    s1 = max(0.01, p1 - blend)
    s2 = min(0.97, max(s1 + 0.01, p1 + blend * 0.7))
    s3 = min(0.98, max(s2 + 0.005, p2 - blend * 0.7))
    s4 = min(0.995, max(s3 + 0.01, p2 + blend))

    smooth_scale = [
        [0.0, PALETTE["primary"]],
        [s1, PALETTE["primary"]],
        [s2, PALETTE["draw"]],
        [s3, PALETTE["draw"]],
        [s4, PALETTE["secondary"]],
        [1.0, PALETTE["secondary"]],
    ]

    n_steps = 200
    x_strip = [i * (100.0 / (n_steps - 1)) for i in range(n_steps)]
    z_strip = [[i / (n_steps - 1) for i in range(n_steps)]]
    hover_strip = [[
        f"<b>{html.escape(home_team)} (1):</b> %{p_home:.1f}<br>"
        f"<b>Beraberlik (X):</b> %{p_draw:.1f}<br>"
        f"<b>{html.escape(away_team)} (2):</b> %{p_away:.1f}"
        for _ in range(n_steps)
    ]]

    fig.add_trace(
        go.Heatmap(
            x=x_strip,
            y=["Dağılım"],
            z=z_strip,
            zmin=0.0,
            zmax=1.0,
            colorscale=smooth_scale,
            zsmooth="best",
            showscale=False,
            text=hover_strip,
            hovertemplate="%{text}<extra></extra>",
        ),
        row=1,
        col=1,
    )

    # Şerit üstünde her bölgenin merkezine net yüzde etiketleri
    centers_x = [p_home * 0.5, p_home + p_draw * 0.5, p_home + p_draw + p_away * 0.5]
    center_texts = [
        f"%{p_home:.1f}" if p_home >= 8.0 else "",
        f"%{p_draw:.1f}" if p_draw >= 8.0 else "",
        f"%{p_away:.1f}" if p_away >= 8.0 else "",
    ]
    fig.add_trace(
        go.Scatter(
            x=centers_x,
            y=["Dağılım", "Dağılım", "Dağılım"],
            mode="text",
            text=center_texts,
            textfont=dict(family=_DISPLAY_FONT, color="#07090F", size=14, weight="bold"),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    # Soldan sağa doğru sırayla legend işaretleri (1 -> X -> 2)
    for leg_name, leg_col in [
        (f"{home_team} (1)", PALETTE["primary"]),
        ("Beraberlik (X)", PALETTE["draw"]),
        (f"{away_team} (2)", PALETTE["secondary"]),
    ]:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                name=leg_name,
                marker=dict(symbol="square", size=10, color=leg_col),
                showlegend=True,
                hoverinfo="skip",
            ),
            row=1,
            col=1,
        )

    # Alt satır: Pürüzsüz spline eğrisi + yatay yumuşak renk geçişli (yeşil -> altın -> buz mavisi) alan dolgusu
    x_curve = [0.0, 0.45, 1.0, 1.55, 2.0]
    y_curve = [
        p_home,
        (p_home * 0.62 + p_draw * 0.38),
        p_draw,
        (p_draw * 0.38 + p_away * 0.62),
        p_away,
    ]

    fig.add_trace(
        go.Scatter(
            x=x_curve,
            y=y_curve,
            mode="lines",
            line=dict(shape="spline", smoothing=1.25, color="rgba(248, 250, 252, 0.8)", width=2.8),
            fill="tozeroy",
            fillgradient=dict(
                type="horizontal",
                colorscale=[
                    [0.0, "rgba(34, 197, 94, 0.52)"],
                    [0.32, "rgba(34, 197, 94, 0.32)"],
                    [0.50, "rgba(250, 204, 21, 0.44)"],
                    [0.68, "rgba(56, 189, 248, 0.32)"],
                    [1.0, "rgba(56, 189, 248, 0.52)"],
                ],
            ),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=2,
        col=1,
    )

    # 3 ana sonuç noktasında parlayan düğüm noktaları ve yüzde etiketleri
    pts_x = [0.0, 1.0, 2.0]
    pts_y = [p_home, p_draw, p_away]
    pts_lbl = [f"{home_team} (1)", "Beraberlik (X)", f"{away_team} (2)"]
    pts_col = [PALETTE["primary"], PALETTE["draw"], PALETTE["secondary"]]

    fig.add_trace(
        go.Scatter(
            x=pts_x,
            y=pts_y,
            mode="markers+text",
            text=[f"%{v:.1f}" for v in pts_y],
            textposition="top center",
            textfont=dict(family=_DISPLAY_FONT, color="#F8FAFC", size=15, weight="bold"),
            marker=dict(
                size=14,
                color=pts_col,
                line=dict(color="#07090F", width=2.5),
            ),
            customdata=pts_lbl,
            hovertemplate="<b>%{customdata}</b><br>Olasılık: %{y:.1f}%<extra></extra>",
            showlegend=False,
        ),
        row=2,
        col=1,
    )

    style_plotly_fig(fig, height=355)
    fig.update_layout(
        margin=dict(l=48, r=28, t=46, b=36),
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

    fig.update_xaxes(
        tickmode="array",
        tickvals=[0.0, 1.0, 2.0],
        ticktext=pts_lbl,
        range=[-0.22, 2.22],
        showgrid=False,
        row=2,
        col=1,
    )
    fig.update_yaxes(
        title_text="Olasılık (%)",
        range=[0, max(72.0, max(pts_y) + 18.0)],
        ticksuffix="%",
        row=2,
        col=1,
    )
    return fig


def build_smooth_zone_fig(zone_df, zones: Sequence) -> go.Figure:
    """Sezon pota bölge dağılımını her takım satırında yumuşak renk geçişli yatay şeritlerle çizer."""
    z_plot = zone_df.iloc[::-1].reset_index(drop=True)
    active_zones = [z for z in zones if z.label in z_plot.columns]
    if z_plot.empty or not active_zones:
        return style_plotly_fig(go.Figure(), height=360)

    def _hex_to_rgb(hx: str) -> tuple[int, int, int]:
        h = hx.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    def _mix_hex(c1: str, c2: str, t: float) -> str:
        r1, g1, b1 = _hex_to_rgb(c1)
        r2, g2, b2 = _hex_to_rgb(c2)
        r = int(round(r1 + (r2 - r1) * t))
        g = int(round(g1 + (g2 - g1) * t))
        b = int(round(b1 + (b2 - b1) * t))
        return f"rgb({r},{g},{b})"

    n_cols = 100
    n_rows = len(z_plot)
    fig = go.Figure()

    # Her takım satırında bölgeler arası yumuşak renk geçişi (100 piksellik akışkan şerit)
    img_rows: list[list[str]] = []
    hover_rows: list[list[str]] = []
    ann_x: list[float] = []
    ann_y: list[str] = []
    ann_txt: list[str] = []

    blend_w = 3.5  # yüzde cinsinden yumuşak geçiş genişliği
    for row_idx, row in z_plot.iterrows():
        team = str(row["Takım"])
        segs: list[tuple[float, float, str, str, float]] = []
        cursor = 0.0
        hover_parts: list[str] = [f"<b>{html.escape(team)}</b>"]
        for z in active_zones:
            v = max(float(row[z.label]), 0.0)
            if v > 0.05:
                segs.append((cursor, cursor + v, z.color, z.label, v))
                hover_parts.append(f"{html.escape(z.label)}: %{v:.1f}")
                if v >= 9.0:
                    ann_x.append(cursor + v * 0.5)
                    ann_y.append(team)
                    ann_txt.append(f"%{v:.0f}")
                cursor += v
        hover_text = "<br>".join(hover_parts)
        hover_rows.append([hover_text] * n_cols)

        # Her %1'lik sütun için yumuşak harmanlanmış renk hesapla
        row_colors: list[str] = []
        for col_i in range(n_cols):
            pos = col_i + 0.5
            chosen = active_zones[-1].color
            for s_idx, (a, b, col, _lbl, _val) in enumerate(segs):
                if a <= pos <= b or s_idx == len(segs) - 1:
                    chosen = col
                    # Sağ sınıra yakınsa sonraki bölge rengiyle yumuşak karıştır
                    if s_idx + 1 < len(segs) and (b - pos) < blend_w:
                        next_col = segs[s_idx + 1][2]
                        t = max(0.0, min(0.5, 0.5 * (1.0 - (b - pos) / blend_w)))
                        chosen = _mix_hex(col, next_col, t)
                    # Sol sınıra yakınsa önceki bölge rengiyle yumuşak karıştır
                    elif s_idx > 0 and (pos - a) < blend_w:
                        prev_col = segs[s_idx - 1][2]
                        t = max(0.0, min(0.5, 0.5 * (1.0 - (pos - a) / blend_w)))
                        chosen = _mix_hex(col, prev_col, t)
                    break
            row_colors.append(chosen)
        img_rows.append(row_colors)

    # Her 1%'lik yatay dilimi ince çubuklar olmadan tekil bar segmenti yerine yumuşak şekillerle çiz
    # Plotly Image yerine her satır için pürüzsüz RGB Image trace + kategori ekseni:
    rgb_img = []
    for r_cols in img_rows:
        rgb_row = []
        for c in r_cols:
            if c.startswith("rgb("):
                nums = [int(x) for x in c[4:-1].split(",")]
                rgb_row.append(nums)
            else:
                rgb_row.append(list(_hex_to_rgb(c)))
        rgb_img.append(rgb_row)

    # Satırlar arası net dikdörtgen ayrım için her takımı 3px şerit + 1px koyu ayırıcıyla büyüt
    bg_rgb = [7, 9, 15]
    band_h = 5
    gap_h = 2
    stride = band_h + gap_h
    expanded_img = []
    expanded_hover = []
    y_centers = []
    for r_idx in range(n_rows):
        for _ in range(band_h):
            expanded_img.append(rgb_img[r_idx])
            expanded_hover.append(hover_rows[r_idx])
        for _ in range(gap_h):
            expanded_img.append([bg_rgb] * n_cols)
            expanded_hover.append([""] * n_cols)
        y_centers.append(r_idx * stride + (band_h - 1) * 0.5)

    # Plotly Image y0=0 en üstten başlar; ters çevirip alttan yukarı hizalayalım
    fig.add_trace(
        go.Image(
            z=expanded_img[::-1],
            x0=0.5,
            dx=1.0,
            y0=0.0,
            dy=1.0,
            customdata=expanded_hover[::-1],
            hovertemplate="%{customdata}<extra></extra>",
        )
    )

    total_h = len(expanded_img)
    team_to_y = {
        str(z_plot.iloc[r_idx]["Takım"]): (total_h - 1) - y_centers[r_idx]
        for r_idx in range(n_rows)
    }

    if ann_x:
        fig.add_trace(
            go.Scatter(
                x=ann_x,
                y=[team_to_y[t] for t in ann_y],
                mode="text",
                text=ann_txt,
                textfont=dict(family=_DISPLAY_FONT, color="#07090F", size=12, weight="bold"),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    for z in active_zones:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                name=z.label,
                marker=dict(symbol="square", size=10, color=z.color),
                showlegend=True,
                hoverinfo="skip",
            )
        )

    style_plotly_fig(fig, height=max(460, n_rows * 29 + 110))
    fig.update_xaxes(range=[0, 100], title="Olasılık (%)", ticksuffix="%", showgrid=False)
    fig.update_yaxes(
        tickmode="array",
        tickvals=[team_to_y[str(z_plot.iloc[i]["Takım"])] for i in range(n_rows)],
        ticktext=[str(z_plot.iloc[i]["Takım"]) for i in range(n_rows)],
        autorange="reversed",
        showgrid=False,
        title="",
    )
    return fig


def build_smooth_elo_fig(history_sub_df, selected_teams: Sequence[str]) -> go.Figure:
    """Seçili takımların Elo zaman serisini yumuşak spline eğrisi ve gradyan dolguyla çizer."""
    fig = go.Figure()
    single_or_pair = len(selected_teams) <= 2

    for idx, team in enumerate(selected_teams):
        tdf = history_sub_df[history_sub_df["team_name"] == team].sort_values("match_date")
        if tdf.empty:
            continue
        color = CHART_COLORS[idx % len(CHART_COLORS)]
        # Hex -> rgb yumuşak gradyan dolgusu için
        r_i = int(color[1:3], 16)
        g_i = int(color[3:5], 16)
        b_i = int(color[5:7], 16)

        trace_kwargs: dict = dict(
            x=tdf["match_date"],
            y=tdf["rating"],
            mode="lines",
            name=str(team),
            line=dict(shape="spline", smoothing=0.95, color=color, width=2.6),
            hovertemplate=f"<b>{html.escape(str(team))}</b><br>Tarih: %{{x}}<br>Elo: %{{y:.1f}}<extra></extra>",
        )
        if single_or_pair:
            trace_kwargs["fill"] = "tozeroy"
            trace_kwargs["fillgradient"] = dict(
                type="vertical",
                colorscale=[
                    [0.0, f"rgba({r_i},{g_i},{b_i},0.01)"],
                    [1.0, f"rgba({r_i},{g_i},{b_i},0.28)"],
                ],
            )
        fig.add_trace(go.Scatter(**trace_kwargs))

    fig.add_hline(
        y=1500,
        line_dash="dot",
        line_color=PALETTE["text_subtle"],
        annotation_text="Baz 1500",
    )
    fig.update_xaxes(title="Tarih")
    fig.update_yaxes(title="Takım Gücü (Elo)")
    return style_plotly_fig(fig, height=470)


def render_section_header(
    title: str,
    description: str | None = None,
    icon_name: str | None = None,
) -> None:
    """Sol neon yeşil çizgili ve opsiyonel özel SVG ikonlu bölüm başlığı çizer."""
    safe_title = html.escape(title)
    icon_html = (
        f'<span class="ft-section-icon">{icon_svg(icon_name, size=18, color="#4ADE80")}</span>'
        if icon_name
        else ""
    )
    desc_html = (
        f'<p class="ft-section-desc">{html.escape(description)}</p>'
        if description and description.strip()
        else ""
    )
    markup = (
        '<div class="ft-section-header">'
        f"{icon_html}"
        "<div>"
        f'<h2 class="ft-section-title">{safe_title}</h2>'
        f"{desc_html}"
        "</div>"
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_landing_header(title: str, subtitle: str) -> None:
    """Ana açılış sayfasının üst başlık bloğunu çizer."""
    markup = (
        '<div class="ft-landing-hero">'
        f'<h1 class="ft-landing-title">{html.escape(title)}</h1>'
        f'<p class="ft-landing-sub">{html.escape(subtitle)}</p>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_choice_banner(title: str, description: str, icon_name: str, accent: str = "#22C55E") -> None:
    """Ana ekrandaki büyük Takım / Turnuva seçim kartı başlığını çizer."""
    icon_bg = "rgba(56, 189, 248, 0.12)" if accent == PALETTE["secondary"] else "rgba(34, 197, 94, 0.12)"
    markup = (
        f'<div class="ft-choice-banner" style="--ft-choice-accent: {accent};">'
        '<div class="ft-choice-head">'
        f'<span class="ft-choice-icon" style="background:{icon_bg};">{icon_svg(icon_name, size=24, color=accent)}</span>'
        f'<div class="ft-choice-title">{html.escape(title)}</div>'
        '</div>'
        f'<div class="ft-choice-desc">{html.escape(description)}</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_team_profile_header(
    team_name: str,
    country: str,
    league_name: str,
    rating: float,
    global_rank: int,
    total_teams: int,
    form_str: str | None = None,
    logo_src: str = "",
    active_comps: Sequence[str] | None = None,
) -> None:
    """Takım sayfasının üstünde logolu, Elo'lu ve form rozetli kulüp profil kartı çizer."""
    safe_team = html.escape(team_name)
    logo_inner = (
        f'<img src="{html.escape(logo_src, quote=True)}" alt="{safe_team}" class="ft-crest-img" />'
        if logo_src
        else html.escape(_team_monogram(team_name))
    )
    comp_txt = " · ".join(active_comps) if active_comps else "Tarihsel Havuz"
    markup = (
        '<div class="ft-profile-card">'
        '<div class="ft-profile-left">'
        f'<div class="ft-profile-logo-box">{logo_inner}</div>'
        '<div>'
        f'<div class="ft-profile-name">{safe_team}</div>'
        '<div class="ft-profile-sub">'
        f'<span>{html.escape(country)} · {html.escape(league_name)}</span>'
        f'<span>{render_form_badges(form_str)}</span>'
        '</div>'
        '</div>'
        '</div>'
        '<div class="ft-profile-right">'
        '<div class="ft-profile-stat">'
        '<div class="ft-profile-stat-lbl">Elo Gücü</div>'
        f'<div class="ft-profile-elo-val">{rating:.1f}</div>'
        f'<div class="ft-profile-stat-sub">Dünya #{global_rank} / {total_teams}</div>'
        '</div>'
        '<div class="ft-profile-stat" style="border-top-color:#38BDF8;">'
        '<div class="ft-profile-stat-lbl">Aktif Turnuva</div>'
        f'<div class="ft-profile-elo-val">{len(active_comps) if active_comps else 0}</div>'
        f'<div class="ft-profile-stat-sub" style="color:#38BDF8;">{html.escape(comp_txt)}</div>'
        '</div>'
        '</div>'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


def render_team_comp_card(
    comp_title: str,
    season: str,
    rank: int,
    n_teams: int,
    played: int,
    wins: int,
    draws: int,
    losses: int,
    gd: int,
    points: int,
    form_str: str | None,
    sim_note: str = "",
    prob_items: Sequence[tuple[str, float, str]] | None = None,
) -> None:
    """Takım sayfasında oynadığı her turnuvanın sıra ve sezon sonu pota ihtimalleri kartını çizer."""
    probs_html = ""
    if prob_items:
        boxes = "".join(
            f'<div class="ft-comp-prob-box" style="--ft-p-accent: {accent};">'
            f'<div class="ft-comp-prob-lbl">{html.escape(label)}</div>'
            f'<div class="ft-comp-prob-val">%{val:.1f}</div>'
            '</div>'
            for label, val, accent in prob_items
        )
        probs_html = f'<div class="ft-comp-probs">{boxes}</div>'

    note_html = f'<div class="ft-comp-sim-note">{sim_note}</div>' if sim_note else ""
    markup = (
        '<div class="ft-comp-card">'
        '<div class="ft-comp-head">'
        f'<div class="ft-comp-title">{icon_svg("leagues", size=16, color="#4ADE80")} {html.escape(comp_title)} '
        f'<span class="ft-comp-season">({html.escape(season)})</span></div>'
        f'<div class="ft-comp-rank">{rank}. Sıra <span class="ft-comp-season">/ {n_teams}</span></div>'
        '</div>'
        '<div class="ft-comp-stats">'
        f'<span><strong>{played}</strong> Maç</span>'
        f'<span><strong>{wins}G {draws}B {losses}M</strong></span>'
        f'<span>AV <strong>{gd:+d}</strong></span>'
        f'<span><strong>{points} Puan</strong></span>'
        f'<span>{render_form_badges(form_str)}</span>'
        '</div>'
        f'{note_html}'
        f'{probs_html}'
        '</div>'
    )
    st.markdown(markup, unsafe_allow_html=True)


# Geriye dönük uyumluluk için korunur
def render_hero(title: str, subtitle: str, badges: Sequence[str] | None = None) -> None:
    render_topbar(brand=title, subtitle=subtitle, pills=list(badges) if badges else None)


def render_prob_cards(
    home_team: str,
    away_team: str,
    probs: Mapping[str, float],
    home_rating: float,
    away_rating: float,
) -> None:
    render_match_scoreboard(
        home_team=home_team,
        away_team=away_team,
        probs=probs,
        home_rating=home_rating,
        away_rating=away_rating,
    )
