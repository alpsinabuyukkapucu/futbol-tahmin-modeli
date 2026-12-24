"""Futbol Tahmin Modeli — Maç Gecesi Neon · 4 Ana Sekmeli Sade Arayüz."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import DB_PATH, INTERNATIONAL_CODES, LEAGUE_BY_CODE
from src.data_gaps import (
    MANUAL_COLUMNS,
    MANUAL_CSV_PATH,
    MANUAL_EXAMPLE_CSV_PATH,
    analyze_league_gaps,
    analyze_missing_stats,
    analyze_season_matrix,
    detect_suspicious_dates,
    ensure_manual_csv,
    get_manual_matches_df,
    import_manual_dataframe,
    import_manual_matches,
)
from src.database import get_db_summary, init_db, load_matches_df
from src.model import EloParams, calculate_ratings, predict_match_probabilities
from src.season_sim import get_league_rule, get_supported_sim_leagues, simulate_season
from src.standings import (
    compute_standings,
    get_available_seasons,
    get_recent_results,
    get_upcoming_fixtures,
)
from src.ui_theme import (
    CHART_COLORS,
    PALETTE,
    build_probability_bar_fig,
    inject_custom_css,
    render_kpi_row,
    render_match_scoreboard,
    render_section_header,
    render_team_form_card,
    render_topbar,
    style_plotly_fig,
)

st.set_page_config(
    page_title="PITCHLAB · Futbol Tahmin",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_custom_css()

if not DB_PATH.exists():
    init_db()
    st.warning(
        "Veritabanında henüz maç verisi yok. Terminalde sırayla çalıştırın:\n\n"
        "```powershell\npython -m src.fetch_data\npython -m src.fetch_international\n"
        "python -m src.fetch_recent_2627\npython -m src.fetch_fixtures\n```"
    )
    st.stop()


@st.cache_data(show_spinner="Veritabanı yükleniyor...")
def cached_load_matches() -> pd.DataFrame:
    return load_matches_df()


@st.cache_data(show_spinner="Birleşik takım güçleri hesaplanıyor...")
def cached_ratings(
    k_factor: float,
    home_adv: float,
    use_gd: bool,
    draw_param: float,
    include_intl: bool,
    cl_mult: float,
):
    matches = cached_load_matches()
    params = EloParams(
        k_factor=k_factor,
        home_advantage=home_adv,
        use_goal_diff=use_gd,
        draw_param=draw_param,
        include_international=include_intl,
        comp_multipliers={
            "CL": cl_mult,
            "EL": max(1.0, round(cl_mult - 0.15, 2)),
            "CONF": 1.0,
            "CWC": max(1.0, round(cl_mult - 0.15, 2)),
        },
    )
    return calculate_ratings(matches, params)


@st.cache_data(show_spinner=False)
def cached_upcoming_fixtures(league_code: str | None = None, limit: int = 200) -> pd.DataFrame:
    return get_upcoming_fixtures(league_code=league_code, limit=limit)


@st.cache_data(show_spinner="Sezon pota ihtimalleri simüle ediliyor...")
def cached_season_sim(
    league_code: str,
    season: str,
    n_sims: int,
    k_factor: float,
    home_adv: float,
    use_gd: bool,
    draw_param: float,
    include_intl: bool,
    cl_mult: float,
    seed: int = 42,
):
    m_df = cached_load_matches()
    r_df, _, _ = cached_ratings(k_factor, home_adv, use_gd, draw_param, include_intl, cl_mult)
    r_lookup = r_df.set_index("team_name")["rating"].to_dict()
    st_df = compute_standings(m_df, league_code=league_code, season=season)
    fx_df = get_upcoming_fixtures(league_code=league_code, limit=600)
    return simulate_season(
        standings_df=st_df,
        fixtures_df=fx_df,
        rating_lookup=r_lookup,
        league_code=league_code,
        n_sims=n_sims,
        home_advantage=home_adv,
        draw_param=draw_param,
        seed=seed,
    )


@st.cache_data(show_spinner=False)
def cached_gap_reports():
    return (
        analyze_league_gaps(),
        analyze_season_matrix(),
        analyze_missing_stats(),
        detect_suspicious_dates(),
        get_db_summary(),
    )


def _format_league_label(code: str, country: str | None = None, name: str | None = None) -> str:
    if code == "INTL":
        return "Diğer (Avrupa / Dünya Kupaları)"
    info = LEAGUE_BY_CODE.get(code)
    if info:
        return f"{info['country']} — {info['name']} ({code})"
    if country and name:
        return f"{country} — {name} ({code})"
    return code


def _apply_fixture_to_simulator(home_team: str, away_team: str, ratings_df: pd.DataFrame, comp_code: str) -> None:
    h_match = ratings_df[ratings_df["team_name"] == home_team]
    a_match = ratings_df[ratings_df["team_name"] == away_team]
    if not h_match.empty and not a_match.empty:
        st.session_state["sim_home_league"] = str(h_match.iloc[0]["league_code"])
        st.session_state["sim_home_team"] = home_team
        st.session_state["sim_away_league"] = str(a_match.iloc[0]["league_code"])
        st.session_state["sim_away_team"] = away_team
        st.session_state["sim_neutral"] = comp_code == "CWC"


matches_df = cached_load_matches()
if matches_df.empty:
    st.warning("Veritabanı dosyası var ancak içi boş. Veri indirme araçlarını çalıştırın.")
    st.stop()

# ---------------------------------------------------------------------------
# Sade Yan Panel (Varsayılan Kapalı — İsteyenler İçin Model Ayarları)
# ---------------------------------------------------------------------------
st.sidebar.markdown("### 🎛️ Model Ayarları")
include_intl = st.sidebar.checkbox(
    "Avrupa & Dünya kupalarını dahil et",
    value=True,
    help="UCL, UEL, Konferans Ligi ve Dünya Kulüpler Kupası maçları ligler arası güç puanı aktarır.",
)
with st.sidebar.expander("Gelişmiş Elo Parametreleri", expanded=False):
    k_factor = st.slider("K Katsayısı (güncelleme hızı)", 5, 50, 20, step=1)
    cl_mult = st.slider(
        "Şampiyonlar Ligi K Çarpanı",
        1.0,
        2.0,
        1.25,
        step=0.05,
        disabled=not include_intl,
    )
    home_adv = st.slider("Ev Sahibi Avantajı (puan)", 0, 150, 65, step=5)
    draw_param = st.slider("Beraberlik Katsayısı", 0.3, 1.4, 0.75, step=0.05)
    use_gd = st.checkbox("Gol farkı çarpanını kullan", value=True)

ratings_df, history_df, metrics = cached_ratings(
    k_factor, home_adv, use_gd, draw_param, include_intl, cl_mult
)
all_upcoming_df = cached_upcoming_fixtures(league_code=None, limit=400)

if metrics:
    st.sidebar.divider()
    st.sidebar.markdown("##### 📈 Model Doğrulama (Son %20)")
    st.sidebar.metric("Doğru Tahmin", f"%{metrics['accuracy'] * 100:.1f}")
    st.sidebar.caption(
        f"Brier: `{metrics['brier_score']:.3f}` · LogLoss: `{metrics['log_loss']:.3f}` · "
        f"{metrics['backtest_matches']:,} maç"
    )

# Tek Satırlık Kompakt Maç Gecesi Neon Üst Barı
last_match_date = str(matches_df["match_date"].max())
intl_count = int(matches_df["league_code"].isin(INTERNATIONAL_CODES).sum())
topbar_pills: list[tuple[str, bool]] = [
    (f"{matches_df['league_code'].nunique()} Lig & Kupa", False),
    (f"{len(matches_df):,} Maç", False),
    (f"{len(ratings_df):,} Kulüp", False),
]
if metrics:
    topbar_pills.append((f"Doğruluk %{metrics['accuracy'] * 100:.1f}", True))
topbar_pills.append((f"Güncel: {last_match_date}", False))

render_topbar(
    brand="PITCHLAB · MAÇ GECESİ",
    subtitle="Çapraz Lig Elo Tahmin & Sezon Simülasyon Platformu",
    pills=topbar_pills,
)

# Lig & turnuva sözlükleri
league_options_df = (
    ratings_df[["league_code", "country", "league_name"]]
    .drop_duplicates()
    .assign(_sort=lambda d: d["league_code"].eq("INTL").astype(int))
    .sort_values(["_sort", "country"])
)
league_labels = {
    row.league_code: _format_league_label(row.league_code, row.country, row.league_name)
    for row in league_options_df.itertuples(index=False)
}

all_comp_codes = sorted(
    matches_df["league_code"].unique().tolist(),
    key=lambda c: (LEAGUE_BY_CODE.get(c, {}).get("uefa_rank", 999), c),
)
comp_labels = {c: _format_league_label(c) for c in all_comp_codes}
rating_lookup = ratings_df.set_index("team_name")["rating"].to_dict()

# ---------------------------------------------------------------------------
# 4 Ana Sekmeli Sade Navigasyon
# ---------------------------------------------------------------------------
tab_match, tab_leagues, tab_power, tab_data = st.tabs([
    "⚽ Maç Merkezi",
    "🏆 Ligler & Sezon",
    "📊 Güç Analizi",
    "⚙️ Veri",
])

# ===========================================================================
# 1) MAÇ MERKEZİ (VS Skorboard + Simülatör + Fikstür & Son Sonuçlar)
# ===========================================================================
with tab_match:
    league_keys = list(league_labels.keys())
    default_t1_idx = league_keys.index("T1") if "T1" in league_keys else 0

    if "sim_home_league" not in st.session_state or st.session_state["sim_home_league"] not in league_keys:
        st.session_state["sim_home_league"] = league_keys[default_t1_idx]
    if "sim_away_league" not in st.session_state or st.session_state["sim_away_league"] not in league_keys:
        st.session_state["sim_away_league"] = league_keys[default_t1_idx]

    # Kompakt Ev Sahibi / Deplasman Seçim Satırı
    sel_col1, sel_col2 = st.columns(2)
    with sel_col1:
        home_league = st.selectbox(
            "Ev Sahibi Lig",
            options=league_keys,
            format_func=lambda c: league_labels[c],
            key="sim_home_league",
        )
        home_teams = (
            ratings_df.loc[ratings_df["league_code"] == home_league]
            .sort_values("rating", ascending=False)["team_name"]
            .tolist()
        )
        if "sim_home_team" not in st.session_state or st.session_state["sim_home_team"] not in home_teams:
            st.session_state["sim_home_team"] = home_teams[0]
        home_team = st.selectbox("Ev Sahibi Takım", home_teams, key="sim_home_team")

    with sel_col2:
        away_league = st.selectbox(
            "Deplasman Lig",
            options=league_keys,
            format_func=lambda c: league_labels[c],
            key="sim_away_league",
        )
        away_teams = (
            ratings_df.loc[ratings_df["league_code"] == away_league]
            .sort_values("rating", ascending=False)["team_name"]
            .tolist()
        )
        default_away_idx = 1 if len(away_teams) > 1 and home_league == away_league else 0
        if "sim_away_team" not in st.session_state or st.session_state["sim_away_team"] not in away_teams:
            st.session_state["sim_away_team"] = away_teams[default_away_idx]
        away_team = st.selectbox("Deplasman Takım", away_teams, key="sim_away_team")

    # Senaryo & Hızlı Fikstür Araçları (Ekranı boğmamak için tek satırda daraltılabilir)
    tool_c1, tool_c2 = st.columns(2)
    with tool_c1:
        with st.expander("⚡ Yaklaşan Fikstürden Hızlı Maç Yükle", expanded=False):
            valid_fix = all_upcoming_df[
                all_upcoming_df["home_team"].isin(rating_lookup)
                & all_upcoming_df["away_team"].isin(rating_lookup)
            ].head(100) if not all_upcoming_df.empty else pd.DataFrame()
            if not valid_fix.empty:
                fix_labels = [
                    f"{r.match_date} ({r.league_code}) — {r.home_team} vs {r.away_team}"
                    for r in valid_fix.itertuples(index=False)
                ]
                chosen_idx = st.selectbox(
                    "Karşılaşma seçin",
                    options=list(range(len(fix_labels))),
                    format_func=lambda i: fix_labels[i],
                    key="quick_fixture_idx",
                )
                if st.button("Skorboard'a Yükle", type="primary", width="stretch"):
                    chosen = valid_fix.iloc[chosen_idx]
                    _apply_fixture_to_simulator(
                        str(chosen["home_team"]),
                        str(chosen["away_team"]),
                        ratings_df,
                        str(chosen["league_code"]),
                    )
                    st.rerun()
            else:
                st.caption("Kayıtlı yakın fikstür bulunamadı.")

    with tool_c2:
        with st.expander("🎚️ Senaryo Güç Ayarı & Tarafsız Saha", expanded=False):
            adj_c1, adj_c2 = st.columns(2)
            with adj_c1:
                home_adj = st.slider("Ev Sahibi (+/-)", -200, 200, 0, step=5, key="sim_home_adj")
            with adj_c2:
                away_adj = st.slider("Deplasman (+/-)", -200, 200, 0, step=5, key="sim_away_adj")
            neutral = st.checkbox("Tarafsız saha (ev sahibi avantajı yok)", key="sim_neutral")

    h_row = ratings_df[
        (ratings_df["league_code"] == home_league) & (ratings_df["team_name"] == home_team)
    ].iloc[0]
    a_row = ratings_df[
        (ratings_df["league_code"] == away_league) & (ratings_df["team_name"] == away_team)
    ].iloc[0]

    eff_home = float(h_row["rating"]) + home_adj
    eff_away = float(a_row["rating"]) + away_adj

    probs = predict_match_probabilities(
        eff_home,
        eff_away,
        home_advantage=home_adv,
        neutral_ground=neutral,
        draw_param=draw_param,
    )

    if home_league == away_league:
        ctx_label = league_labels[home_league]
    elif include_intl:
        ctx_label = "Çapraz Lig Karşılaşması · Küresel Elo Havuzu"
    else:
        ctx_label = "Çapraz Lig · Uluslararası Kupalar Kapalı"

    # Yıldız Görsel: Maç Gecesi Neon VS Skorboard Kartı
    render_match_scoreboard(
        home_team=home_team,
        away_team=away_team,
        probs=probs,
        home_rating=eff_home,
        away_rating=eff_away,
        home_form=str(h_row["form_last5"]),
        away_form=str(a_row["form_last5"]),
        context_label=ctx_label,
        neutral_ground=neutral,
    )

    if home_league != away_league and not include_intl:
        st.warning("Uluslararası kupalar yan panelde kapalı olduğu için farklı lig takımları bağımsız puanlanır.")

    # Alt Görünüm Seçici: Yaklaşan Fikstür / Son Sonuçlar / Olasılık Grafiği
    mc_view = st.segmented_control(
        "Alt Görünüm",
        options=["🗓️ Yaklaşan Fikstür", "✅ Son Sonuçlar", "📊 Olasılık Grafiği"],
        default="🗓️ Yaklaşan Fikstür",
        label_visibility="collapsed",
        key="match_center_subview",
    ) or "🗓️ Yaklaşan Fikstür"

    if mc_view == "📊 Olasılık Grafiği":
        prob_fig = build_probability_bar_fig(home_team, away_team, probs)
        st.plotly_chart(prob_fig, width="stretch")
    else:
        fx_c1, fx_c2 = st.columns([2.2, 1])
        with fx_c1:
            fx_league_opts = ["ALL"] + all_comp_codes
            fx_league = st.selectbox(
                "Lig / Turnuva Filtresi",
                options=fx_league_opts,
                format_func=lambda c: "Tüm Ligler ve Kupalar" if c == "ALL" else comp_labels[c],
                index=fx_league_opts.index("T1") if "T1" in fx_league_opts else 0,
                key="fx_league",
            )
        with fx_c2:
            fx_limit = st.slider("Kayıt sayısı", 10, 100, 30, step=10, key="fx_limit")

        sel_code = None if fx_league == "ALL" else fx_league

        if mc_view == "🗓️ Yaklaşan Fikstür":
            upcoming_df = get_upcoming_fixtures(league_code=sel_code, limit=fx_limit)
            if not upcoming_df.empty:
                up_view = upcoming_df.copy()
                p1_list, px_list, p2_list = [], [], []
                for r in up_view.itertuples(index=False):
                    hr = rating_lookup.get(r.home_team)
                    ar = rating_lookup.get(r.away_team)
                    if hr is not None and ar is not None:
                        pr = predict_match_probabilities(
                            hr, ar, home_advantage=home_adv, neutral_ground=(r.league_code == "CWC"), draw_param=draw_param
                        )
                        p1_list.append(f"%{pr['home_win'] * 100:.0f}")
                        px_list.append(f"%{pr['draw'] * 100:.0f}")
                        p2_list.append(f"%{pr['away_win'] * 100:.0f}")
                    else:
                        p1_list.append("—")
                        px_list.append("—")
                        p2_list.append("—")
                up_view["%1"] = p1_list
                up_view["%X"] = px_list
                up_view["%2"] = p2_list
                st.dataframe(
                    up_view[["match_date", "match_time", "league_code", "home_team", "away_team", "%1", "%X", "%2"]].rename(
                        columns={
                            "match_date": "Tarih",
                            "match_time": "Saat",
                            "league_code": "Lig",
                            "home_team": "Ev Sahibi",
                            "away_team": "Deplasman",
                        }
                    ),
                    width="stretch",
                    hide_index=True,
                    height=430,
                )
            else:
                st.info("Bu filtre için kayıtlı gelecek fikstür bulunamadı.")
        else:
            recent_df = get_recent_results(matches_df, league_code=sel_code, limit=fx_limit)
            if not recent_df.empty:
                st.dataframe(
                    recent_df[["match_date", "league_code", "home_team", "score", "away_team", "ht_score"]].rename(
                        columns={
                            "match_date": "Tarih",
                            "league_code": "Lig",
                            "home_team": "Ev Sahibi",
                            "score": "Skor",
                            "away_team": "Deplasman",
                            "ht_score": "İY",
                        }
                    ),
                    width="stretch",
                    hide_index=True,
                    height=430,
                )
            else:
                st.info("Bu filtre için maç sonucu bulunamadı.")

# ===========================================================================
# 2) LİGLER & SEZON (Tek Lig Seçimi → Puan Durumu & Monte Carlo Pota)
# ===========================================================================
with tab_leagues:
    sim_supported = [c for c in get_supported_sim_leagues() if c in all_comp_codes]

    lg_c1, lg_c2 = st.columns([2, 1.4])
    with lg_c1:
        active_league = st.selectbox(
            "Lig / Turnuva",
            options=all_comp_codes,
            format_func=lambda c: comp_labels[c],
            index=all_comp_codes.index("T1") if "T1" in all_comp_codes else 0,
            key="unified_league_code",
        )
    with lg_c2:
        st.markdown("<div style='height: 1.65rem;'></div>", unsafe_allow_html=True)
        league_mode = st.segmented_control(
            "Görünüm",
            options=["📋 Puan Durumu", "🎲 Sezon Pota İhtimalleri"],
            default="📋 Puan Durumu",
            label_visibility="collapsed",
            key="league_view_mode",
        ) or "📋 Puan Durumu"

    seasons = get_available_seasons(matches_df, active_league)

    if league_mode == "📋 Puan Durumu":
        if seasons:
            st_season = st.selectbox("Sezon", options=seasons, index=0, key="standings_season")
            standings_df = compute_standings(matches_df, league_code=active_league, season=st_season)
            if not standings_df.empty:
                leader = standings_df.iloc[0]
                top_scorer = standings_df.sort_values("AG", ascending=False).iloc[0]
                total_played = int(standings_df["O"].sum() // 2)
                total_goals = int(standings_df["AG"].sum())
                avg_goals = total_goals / total_played if total_played > 0 else 0.0

                render_kpi_row([
                    ("Lider", str(leader["Takım"]), f"{int(leader['P'])} puan · AV {int(leader['AV']):+d}"),
                    ("En Golcü", str(top_scorer["Takım"]), f"{int(top_scorer['AG'])} gol"),
                    ("Oynanan Maç", f"{total_played:,}", f"{st_season} sezonu"),
                    ("Maç Başına Gol", f"{avg_goals:.2f}", f"Toplam {total_goals:,} gol"),
                ])

                st.dataframe(standings_df, width="stretch", hide_index=True, height=500)

                st.markdown("##### 🔥 İlk 4 Takım Form Şeridi")
                top4_cols = st.columns(min(4, len(standings_df)))
                for col, row in zip(top4_cols, standings_df.head(4).to_dict(orient="records")):
                    with col:
                        render_team_form_card(row["Sıra"], row["Takım"], row["P"], row["Son 5"])
            else:
                st.info("Bu lig/sezon için puan durumu hesaplanabilecek maç bulunamadı.")
        else:
            st.info("Seçili lig için sezon verisi bulunamadı.")
    else:
        # Monte Carlo Sezon Pota İhtimalleri
        sim_league = active_league if active_league in sim_supported else (sim_supported[0] if sim_supported else active_league)
        if active_league not in sim_supported:
            st.info(f"Sezon pota simülasyonu şu an `{active_league}` için tanımlı değil; yerine `{comp_labels[sim_league]}` gösteriliyor.")

        sim_seasons = get_available_seasons(matches_df, sim_league)
        active_sim_season = sim_seasons[0] if sim_seasons else "2026-2027"

        with st.expander("⚙️ Simülasyon Ayarları (Tur Sayısı & Tohum)", expanded=False):
            sc1, sc2 = st.columns([2, 1])
            with sc1:
                n_sims = st.select_slider(
                    "Simülasyon Sayısı",
                    options=[1000, 2500, 5000, 10000, 20000],
                    value=5000,
                    key="season_sim_count",
                )
            with sc2:
                sim_seed = st.number_input(
                    "Rastgele Tohum",
                    min_value=1,
                    max_value=99999,
                    value=42,
                    step=1,
                    key="season_sim_seed",
                )

        rule = get_league_rule(sim_league)
        zone_pills = "".join(
            f"<span style='display:inline-flex;align-items:center;gap:0.36rem;"
            f"padding:0.22rem 0.62rem;border-radius:999px;font-size:0.76rem;font-weight:700;"
            f"background:rgba(7,9,15,0.8);border:1px solid {z.color};color:#F8FAFC;'>"
            f"<span style='width:8px;height:8px;border-radius:50%;background:{z.color};'></span>"
            f"{z.label}</span>"
            for z in rule.zones
        )
        st.markdown(
            f"<div style='background:#10141F;border:1px solid #1F2937;border-radius:0.85rem;"
            f"padding:0.85rem 1.05rem;margin:0.35rem 0 0.9rem 0;'>"
            f"<div style='font-size:0.84rem;font-weight:800;color:#F8FAFC;margin-bottom:0.25rem;'>"
            f"📌 {rule.title} — {active_sim_season}</div>"
            f"<div style='font-size:0.82rem;color:#94A3B8;margin-bottom:0.55rem;'>{rule.format_note}</div>"
            f"<div style='display:flex;flex-wrap:wrap;gap:0.38rem;'>{zone_pills}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        sim_summary_df, sim_rank_mat, sim_meta = cached_season_sim(
            sim_league,
            active_sim_season,
            int(n_sims),
            k_factor,
            home_adv,
            use_gd,
            draw_param,
            include_intl,
            cl_mult,
            int(sim_seed),
        )

        for w_msg in sim_meta.get("warnings", []):
            st.info(f"ℹ️ {w_msg}")

        if not sim_summary_df.empty:
            champ_col = next((c for c in sim_summary_df.columns if c in ("% Şampiyon", "% Lider (1)")), None)
            risk_col = next(
                (c for c in sim_summary_df.columns if c in ("% Küme Düşme", "% Küme Düşme (Son 3)", "% Küme Düşme (Son 2)", "% Küme Düşme (Son)", "% Doğr. Düşme", "% Elendi (25–36)")),
                None,
            )
            top_target_col = next(
                (c for c in sim_summary_df.columns if c in ("% İlk 8 (Son 16)", "% Top 4")),
                None,
            )

            kpi_sim = []
            if champ_col:
                top_c = sim_summary_df.sort_values(champ_col, ascending=False).iloc[0]
                kpi_sim.append(("Şampiyon / Lider Favorisi", str(top_c["Takım"]), f"%{top_c[champ_col]:.1f} · Ort. {top_c['Ort. Puan']:.1f} P"))
            if top_target_col:
                top_t = sim_summary_df.sort_values(top_target_col, ascending=False).iloc[0]
                kpi_sim.append((f"En Güçlü {top_target_col.replace('% ', '')}", str(top_t["Takım"]), f"%{top_t[top_target_col]:.1f}"))
            if risk_col:
                top_r = sim_summary_df.sort_values(risk_col, ascending=False).iloc[0]
                kpi_sim.append((f"En Yüksek {risk_col.replace('% ', '')}", str(top_r["Takım"]), f"%{top_r[risk_col]:.1f} · Ort. {top_r['Ort. Puan']:.1f} P"))
            kpi_sim.append(("Simülasyon / Fikstür", f"{sim_meta['n_sims']:,}".replace(",", "."), f"{sim_meta['n_fixtures']} maç · {sim_meta['n_teams']} takım"))
            render_kpi_row(kpi_sim)

            sim_view = st.segmented_control(
                "Simülasyon Görünümü",
                options=["📋 Pota Tablosu", "📊 Bölge Dağılımı", "🔥 Sıra Isı Haritası"],
                default="📋 Pota Tablosu",
                label_visibility="collapsed",
                key="season_sim_subview",
            ) or "📋 Pota Tablosu"

            if sim_view == "📋 Pota Tablosu":
                col_cfg: dict = {
                    "Sıra": st.column_config.NumberColumn("Tahm.", width="small"),
                    "Mevcut Sıra": st.column_config.NumberColumn("Mevc.", width="small"),
                    "Takım": st.column_config.TextColumn("Takım", width="medium"),
                    "Elo": st.column_config.NumberColumn("Elo", format="%.1f", width="small"),
                    "Bekl. Sıra": st.column_config.NumberColumn("Bekl. Sıra", format="%.2f", width="small"),
                    "Ort. Puan": st.column_config.NumberColumn("Ort. P", format="%.1f", width="small"),
                }
                for c in sim_summary_df.columns:
                    if c.startswith("% "):
                        col_cfg[c] = st.column_config.ProgressColumn(
                            c, format="%.1f%%", min_value=0.0, max_value=100.0, width="small"
                        )
                st.dataframe(
                    sim_summary_df,
                    column_config=col_cfg,
                    width="stretch",
                    hide_index=True,
                    height=min(660, 62 + len(sim_summary_df) * 35),
                )
                st.caption("P10–P90 sütunu simülasyonların %80'inin düştüğü sezon sonu puan aralığını gösterir.")

            elif sim_view == "📊 Bölge Dağılımı":
                zone_df = sim_meta["zone_probs_df"]
                fig_zone = go.Figure()
                z_plot = zone_df.iloc[::-1].copy()
                for z in rule.zones:
                    if z.label not in z_plot.columns:
                        continue
                    vals = z_plot[z.label].tolist()
                    fig_zone.add_trace(
                        go.Bar(
                            y=z_plot["Takım"].tolist(),
                            x=vals,
                            name=z.label,
                            orientation="h",
                            marker=dict(color=z.color, line=dict(color="#07090F", width=0.8)),
                            text=[f"%{v:.0f}" if v >= 8.0 else "" for v in vals],
                            textposition="inside",
                            insidetextanchor="middle",
                            textfont=dict(color="#07090F", size=11, weight="bold"),
                            hovertemplate=f"<b>%{{y}}</b><br>{z.label}: %{{x:.1f}}%<extra></extra>",
                        )
                    )
                fig_zone.update_layout(barmode="stack")
                fig_zone.update_xaxes(range=[0, 100], title="Olasılık (%)", ticksuffix="%")
                fig_zone.update_yaxes(title="")
                style_plotly_fig(fig_zone, height=max(460, len(z_plot) * 28 + 110))
                st.plotly_chart(fig_zone, width="stretch")

            else:
                if not sim_rank_mat.empty:
                    h_plot = sim_rank_mat.iloc[::-1]
                    text_vals = [[f"{v:.0f}" if v >= 1.0 else "" for v in row] for row in h_plot.to_numpy()]
                    fig_heat = go.Figure(
                        data=go.Heatmap(
                            z=h_plot.to_numpy(),
                            x=[f"{c}." for c in h_plot.columns],
                            y=h_plot.index.tolist(),
                            text=text_vals,
                            texttemplate="%{text}",
                            textfont=dict(size=10),
                            colorscale=[
                                [0.0, "#07090F"],
                                [0.05, "#112437"],
                                [0.25, "#0284C7"],
                                [0.55, "#22C55E"],
                                [1.0, "#FACC15"],
                            ],
                            zmin=0.0,
                            zmax=max(25.0, float(h_plot.to_numpy().max())),
                            colorbar=dict(title="Olasılık (%)"),
                            hovertemplate="<b>%{y}</b><br>Sıra: %{x}<br>Olasılık: %{z:.1f}%<extra></extra>",
                        )
                    )
                    fig_heat.update_xaxes(title="Sezon Sonu Sırası", side="top")
                    fig_heat.update_yaxes(title="")
                    style_plotly_fig(fig_heat, height=max(480, len(h_plot) * 26 + 110))
                    st.plotly_chart(fig_heat, width="stretch")
        else:
            st.warning("Seçili lig için simülasyon oluşturulamadı.")

# ===========================================================================
# 3) GÜÇ ANALİZİ (Küresel Elo Sıralaması + Güç Gelişimi Grafiği)
# ===========================================================================
with tab_power:
    power_mode = st.segmented_control(
        "Güç Analizi Görünümü",
        options=["🌍 Küresel Elo Sıralaması", "📈 Güç Gelişimi (2010–Günümüz)"],
        default="🌍 Küresel Elo Sıralaması",
        label_visibility="collapsed",
        key="power_view_mode",
    ) or "🌍 Küresel Elo Sıralaması"

    if power_mode == "🌍 Küresel Elo Sıralaması":
        rk_c1, rk_c2, rk_c3 = st.columns([2, 1.3, 1])
        with rk_c1:
            filter_choice = st.selectbox(
                "Lig Filtresi",
                options=["ALL", "ALL_DOMESTIC", "INTL_ONLY"] + list(league_labels.keys()),
                format_func=lambda c: (
                    "Tüm Takımlar (Avrupa / Dünya Kupaları Dahil)"
                    if c == "ALL"
                    else (
                        "Sadece Takip Edilen Ligler (UEFA İlk 15 + Yedekler)"
                        if c == "ALL_DOMESTIC"
                        else (
                            "Sadece Ligi Olmayanlar (Avrupa / Dünya ≥1 Maç)"
                            if c == "INTL_ONLY"
                            else league_labels[c]
                        )
                    )
                ),
            )
        with rk_c2:
            search_q = st.text_input("Takım Ara", placeholder="Galatasaray, Real, Shakhtar...")
        with rk_c3:
            st.markdown("<div style='height: 1.7rem;'></div>", unsafe_allow_html=True)
            only_active = st.checkbox("Sadece son 1 yıl aktif", value=False)

        view = ratings_df.copy()
        if filter_choice == "ALL_DOMESTIC":
            view = view[view["league_code"] != "INTL"]
        elif filter_choice == "INTL_ONLY":
            view = view[view["league_code"] == "INTL"]
        elif filter_choice != "ALL":
            view = view[view["league_code"] == filter_choice]

        if search_q.strip():
            view = view[view["team_name"].str.contains(search_q.strip(), case=False, na=False)]

        if only_active and not view.empty:
            max_date = pd.to_datetime(view["last_match_date"]).max()
            cutoff = (max_date - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
            view = view[view["last_match_date"] >= cutoff]

        view = view.reset_index(drop=True)
        view.index = view.index + 1

        render_kpi_row([
            ("Listelenen Kulüp", f"{len(view):,}", "Küresel havuz"),
            ("Zirvedeki Takım", str(view.iloc[0]["team_name"]) if not view.empty else "—", f"Elo: {view.iloc[0]['rating']:.1f}" if not view.empty else None),
            ("Ortalama Güç", f"{view['rating'].mean():.1f}" if not view.empty else "—", "Filtre ortalaması"),
            ("Lig Dışı Kulüp", f"{int((view['league_code'] == 'INTL').sum()):,}" if not view.empty else "0", "Avrupa / Dünya ≥1 maç"),
        ])

        st.dataframe(
            view[
                [
                    "country", "league_name", "team_name", "rating",
                    "matches_played", "intl_matches", "wins", "draws", "losses",
                    "goal_diff", "form_last5", "last_match_date",
                ]
            ].rename(
                columns={
                    "country": "Ülke",
                    "league_name": "Lig",
                    "team_name": "Takım",
                    "rating": "Güç (Elo)",
                    "matches_played": "O",
                    "intl_matches": "Avr/Dün",
                    "wins": "G",
                    "draws": "B",
                    "losses": "M",
                    "goal_diff": "AV",
                    "form_last5": "Son 5",
                    "last_match_date": "Son Maç",
                }
            ),
            width="stretch",
            height=540,
        )
    else:
        h_c1, h_c2 = st.columns([1, 2])
        with h_c1:
            hist_league = st.selectbox(
                "Lig Seçin",
                options=["ALL_POOL"] + list(league_labels.keys()),
                format_func=lambda c: "Tüm Küresel Havuz" if c == "ALL_POOL" else league_labels[c],
                index=(["ALL_POOL"] + list(league_labels.keys())).index("T1") if "T1" in league_labels else 0,
                key="hist_league",
            )
        if hist_league == "ALL_POOL":
            available_teams = ratings_df.sort_values("rating", ascending=False)["team_name"].tolist()
        else:
            available_teams = (
                ratings_df.loc[ratings_df["league_code"] == hist_league]
                .sort_values("rating", ascending=False)["team_name"]
                .tolist()
            )
        with h_c2:
            selected_teams = st.multiselect(
                "Karşılaştırılacak Takımlar",
                options=available_teams,
                default=available_teams[:3],
            )

        if selected_teams:
            sub = history_df[history_df["team_name"].isin(selected_teams)].copy()
            line_fig = px.line(
                sub,
                x="match_date",
                y="rating",
                color="team_name",
                color_discrete_sequence=CHART_COLORS,
                labels={"match_date": "Tarih", "rating": "Takım Gücü (Elo)", "team_name": "Takım"},
            )
            line_fig.add_hline(
                y=1500,
                line_dash="dot",
                line_color=PALETTE["text_subtle"],
                annotation_text="Baz 1500",
            )
            style_plotly_fig(line_fig, height=470)
            st.plotly_chart(line_fig, width="stretch")

# ===========================================================================
# 4) VERİ (Eksik Veriler, Manuel Maç Girişi & Veritabanı)
# ===========================================================================
with tab_data:
    render_section_header(
        "Veri Kalitesi & Manuel Maç Girişi",
        "Lig/sezon boşluklarını inceleyin, doğrudan tablodan maç ekleyin veya manual_matches.csv ile aktarın.",
    )
    gaps_df, season_matrix_df, missing_stats_df, susp_dates_df, db_summary_df = cached_gap_reports()
    manual_db_df = get_manual_matches_df()

    critical_count = int((gaps_df["Öncelik"].isin(["Kritik", "Yüksek"])).sum()) if not gaps_df.empty else 0
    render_kpi_row([
        ("Kritik / Yüksek Eksik", f"{critical_count}", f"Toplam {len(gaps_df)} lig/turnuva"),
        ("Manuel Eklenen Maç", f"{len(manual_db_df):,}", "source='manual'"),
        ("Uluslararası Maç", f"{intl_count:,}", "CL / EL / CONF / CWC"),
        (
            "Backtest Doğruluk",
            f"%{metrics['accuracy'] * 100:.2f}" if metrics else "—",
            f"Brier {metrics['brier_score']:.3f} · LogLoss {metrics['log_loss']:.3f}" if metrics else None,
        ),
    ])

    data_mode = st.segmented_control(
        "Veri Bölümü",
        options=["🔍 Eksik Raporu", "✍️ Elle Maç Gir / CSV", "🗓️ Sezon Matrisi & DB"],
        default="🔍 Eksik Raporu",
        label_visibility="collapsed",
        key="data_tab_subview",
    ) or "🔍 Eksik Raporu"

    if data_mode == "🔍 Eksik Raporu":
        st.markdown("#### Lig / Turnuva Bazlı Eksik Özeti")
        st.dataframe(gaps_df, width="stretch", hide_index=True)

        c_stat, c_susp = st.columns(2)
        with c_stat:
            st.markdown("#### İstatistik Kolon Doluluk Oranları")
            st.dataframe(missing_stats_df, width="stretch", hide_index=True)
        with c_susp:
            st.markdown("#### Şüpheli Tarih / Boşluk Uyarıları")
            st.dataframe(susp_dates_df, width="stretch", hide_index=True)

    elif data_mode == "✍️ Elle Maç Gir / CSV":
        ensure_manual_csv()
        st.info(
            "Zorunlu sütunlar: **`league_code`**, **`season`**, **`match_date`** (`YYYY-MM-DD`), "
            "**`home_team`**, **`away_team`**, **`home_goals`**, **`away_goals`**. "
            "Diğer 9 sütun isteğe bağlıdır."
        )

        blank_editor_df = pd.DataFrame(columns=MANUAL_COLUMNS)
        edited_df = st.data_editor(
            blank_editor_df,
            num_rows="dynamic",
            width="stretch",
            key="manual_matches_editor",
        )
        if st.button("Tablodaki Maçları Veritabanına Kaydet", type="primary"):
            saved_cnt, errs = import_manual_dataframe(edited_df)
            if saved_cnt > 0:
                st.success(f"{saved_cnt} maç veritabanına (`source='manual'`) eklendi!")
                st.cache_data.clear()
            if errs:
                st.warning("Bazı satırlar doğrulamadan geçemedi:\n- " + "\n- ".join(errs[:15]))
            if saved_cnt == 0 and not errs:
                st.info("Kaydedilecek dolu satır bulunamadı.")

        st.divider()
        c_up, c_dl = st.columns(2)
        with c_up:
            st.markdown("##### 📄 `manual_matches.csv` Yükle")
            uploaded = st.file_uploader("Doldurduğunuz CSV dosyasını seçin", type=["csv"])
            if uploaded is not None and st.button("Yüklenen CSV'yi İçe Aktar"):
                tmp_path = MANUAL_CSV_PATH.parent / "_uploaded_manual.csv"
                tmp_path.write_bytes(uploaded.getvalue())
                try:
                    saved_cnt, errs = import_manual_matches(tmp_path)
                    if saved_cnt > 0:
                        st.success(f"{saved_cnt} maç CSV'den veritabanına aktarıldı!")
                        st.cache_data.clear()
                    if errs:
                        st.warning("Hatalı satırlar:\n- " + "\n- ".join(errs[:15]))
                finally:
                    tmp_path.unlink(missing_ok=True)
        with c_dl:
            st.markdown("##### ⬇️ Şablon ve Örnek Dosyalar")
            template_csv = pd.DataFrame(columns=MANUAL_COLUMNS).to_csv(index=False).encode("utf-8")
            st.download_button(
                "Boş manual_matches.csv Şablonu İndir",
                data=template_csv,
                file_name="manual_matches.csv",
                mime="text/csv",
                width="stretch",
            )
            if MANUAL_EXAMPLE_CSV_PATH.exists():
                st.download_button(
                    "Örnek Doldurulmuş CSV İndir (2 satır)",
                    data=MANUAL_EXAMPLE_CSV_PATH.read_bytes(),
                    file_name="manual_matches_example.csv",
                    mime="text/csv",
                    width="stretch",
                )

        if not manual_db_df.empty:
            st.markdown("##### Veritabanındaki Manuel Eklenmiş Maçlar")
            st.dataframe(manual_db_df, width="stretch", hide_index=True)

    else:
        st.markdown("#### Lig × Sezon Maç Sayıları Matrisi (0 = Eksik Sezon)")
        st.dataframe(season_matrix_df, width="stretch", height=520)
        st.markdown("#### Genel Veritabanı Özeti")
        st.dataframe(db_summary_df, width="stretch", hide_index=True)
