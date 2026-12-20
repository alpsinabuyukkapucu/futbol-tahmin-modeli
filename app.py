"""Futbol Tahmin Modeli — Basit Streamlit Web Arayüzü."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import DB_PATH
from src.database import get_db_summary, init_db, load_matches_df
from src.model import EloParams, calculate_ratings, predict_match_probabilities

st.set_page_config(
    page_title="Futbol Tahmin Modeli",
    page_icon="⚽",
    layout="wide",
)

st.title("⚽ Futbol Tahmin Modeli & Takım Gücü Simülatörü")
st.caption(
    "2010'dan günümüze UEFA ilk 15 lig maç verileri üzerinde başlangıç Elo modeli. "
    "Kendi özel takım gücü formülünüzü `src/model.py` içine entegre edebiliriz."
)

if not DB_PATH.exists():
    init_db()
    st.warning(
        "Veritabanında henüz maç verisi yok. Terminalde şu komutu çalıştırarak verileri indirebilirsiniz:\n\n"
        "```powershell\npython -m src.fetch_data\n```"
    )
    st.stop()


@st.cache_data(show_spinner="Veritabanı yükleniyor...")
def cached_load_matches() -> pd.DataFrame:
    return load_matches_df()


@st.cache_data(show_spinner="Takım güçleri hesaplanıyor...")
def cached_ratings(k_factor: float, home_adv: float, use_gd: bool, draw_param: float):
    matches = cached_load_matches()
    params = EloParams(
        k_factor=k_factor,
        home_advantage=home_adv,
        use_goal_diff=use_gd,
        draw_param=draw_param,
    )
    return calculate_ratings(matches, params)


matches_df = cached_load_matches()
if matches_df.empty:
    st.warning(
        "Veritabanı dosyası var ancak içi boş. `python -m src.fetch_data` komutuyla maçları indirin."
    )
    st.stop()

# Yan panel: Model parametreleri
st.sidebar.header("⚙️ Model Ayarları")
k_factor = st.sidebar.slider("K Katsayısı (güncelleme hızı)", 5, 50, 20, step=1)
home_adv = st.sidebar.slider("Ev Sahibi Avantajı (puan)", 0, 150, 65, step=5)
draw_param = st.sidebar.slider("Beraberlik Katsayısı", 0.3, 1.4, 0.75, step=0.05)
use_gd = st.sidebar.checkbox("Gol farkı çarpanını kullan", value=True)

ratings_df, history_df, metrics = cached_ratings(k_factor, home_adv, use_gd, draw_param)

# Üst özet metrikleri
c1, c2, c3, c4 = st.columns(4)
c1.metric("Toplam Maç", f"{len(matches_df):,}")
c2.metric("Lig Sayısı", f"{matches_df['league_code'].nunique()}")
c3.metric("Takım Sayısı", f"{len(ratings_df):,}")
if metrics:
    c4.metric(
        "Son %20 Doğruluk (Backtest)",
        f"%{metrics['accuracy'] * 100:.1f}",
        help=f"{metrics['backtest_matches']:,} maç | Brier: {metrics['brier_score']:.3f} | LogLoss: {metrics['log_loss']:.3f}",
    )

tab_sim, tab_rank, tab_hist, tab_db = st.tabs(
    ["🎯 Maç Simülatörü", "📊 Takım Güçleri", "📈 Güç Gelişimi", "🗄️ Veritabanı"]
)

# 1) Maç Simülatörü
with tab_sim:
    st.subheader("Maç Olasılığı ve Senaryo Simülasyonu")
    league_options = (
        ratings_df[["league_code", "country", "league_name"]]
        .drop_duplicates()
        .sort_values("country")
    )
    league_labels = {
        row.league_code: f"{row.country} — {row.league_name} ({row.league_code})"
        for row in league_options.itertuples(index=False)
    }

    col_h, col_a = st.columns(2)
    with col_h:
        home_league = st.selectbox(
            "Ev Sahibi Lig",
            options=list(league_labels.keys()),
            format_func=lambda c: league_labels[c],
            index=list(league_labels.keys()).index("T1") if "T1" in league_labels else 0,
        )
        home_teams = (
            ratings_df.loc[ratings_df["league_code"] == home_league]
            .sort_values("rating", ascending=False)["team_name"]
            .tolist()
        )
        home_team = st.selectbox("Ev Sahibi Takım", home_teams, index=0)
        home_adj = st.slider("Ev Sahibi Senaryo Ayarı (+/- güç)", -200, 200, 0, step=5)

    with col_a:
        away_league = st.selectbox(
            "Deplasman Lig",
            options=list(league_labels.keys()),
            format_func=lambda c: league_labels[c],
            index=list(league_labels.keys()).index("T1") if "T1" in league_labels else 0,
        )
        away_teams = (
            ratings_df.loc[ratings_df["league_code"] == away_league]
            .sort_values("rating", ascending=False)["team_name"]
            .tolist()
        )
        default_away_idx = 1 if len(away_teams) > 1 and home_league == away_league else 0
        away_team = st.selectbox("Deplasman Takım", away_teams, index=default_away_idx)
        away_adj = st.slider("Deplasman Senaryo Ayarı (+/- güç)", -200, 200, 0, step=5)

    neutral = st.checkbox("Tarafsız saha (ev sahibi avantajı yok)", value=False)

    if home_league != away_league:
        st.info(
            "Not: Farklı liglerden iki takım karşılaştırılıyor. Her ligin Elo puanı kendi içinde "
            "hesaplandığı için uluslararası lig güç katsayısını ileride modelinize ekleyebiliriz."
        )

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

    m1, m2, m3 = st.columns(3)
    m1.metric(f"{home_team} Kazanır (1)", f"%{probs['home_win'] * 100:.1f}", f"Güç: {eff_home:.1f}")
    m2.metric("Beraberlik (X)", f"%{probs['draw'] * 100:.1f}", f"Fark: {probs['expected_diff']:+.1f}")
    m3.metric(f"{away_team} Kazanır (2)", f"%{probs['away_win'] * 100:.1f}", f"Güç: {eff_away:.1f}")

    fig = go.Figure(
        data=[
            go.Bar(
                x=[f"{home_team} (1)", "Beraberlik (X)", f"{away_team} (2)"],
                y=[probs["home_win"] * 100, probs["draw"] * 100, probs["away_win"] * 100],
                text=[
                    f"%{probs['home_win'] * 100:.1f}",
                    f"%{probs['draw'] * 100:.1f}",
                    f"%{probs['away_win'] * 100:.1f}",
                ],
                textposition="auto",
                marker_color=["#2563eb", "#64748b", "#dc2626"],
            )
        ]
    )
    fig.update_layout(
        yaxis_title="Olasılık (%)",
        yaxis_range=[0, 100],
        height=320,
        margin=dict(t=20, b=20),
    )
    st.plotly_chart(fig, width="stretch")

# 2) Takım Güçleri
with tab_rank:
    st.subheader("Takım Güç Sıralaması")
    filter_choice = st.selectbox(
        "Lig Filtresi",
        options=["ALL"] + list(league_labels.keys()),
        format_func=lambda c: "Tüm Ligler" if c == "ALL" else league_labels[c],
    )
    only_active = st.checkbox("Sadece son 1 yılda maçı olan takımlar", value=True)

    view = ratings_df.copy()
    if filter_choice != "ALL":
        view = view[view["league_code"] == filter_choice]
    if only_active and not view.empty:
        max_date = pd.to_datetime(view["last_match_date"]).max()
        cutoff = (max_date - pd.Timedelta(days=365)).strftime("%Y-%m-%d")
        view = view[view["last_match_date"] >= cutoff]

    view = view.reset_index(drop=True)
    view.index = view.index + 1
    st.dataframe(
        view[
            [
                "country",
                "league_name",
                "team_name",
                "rating",
                "matches_played",
                "wins",
                "draws",
                "losses",
                "goal_diff",
                "form_last5",
                "last_match_date",
            ]
        ].rename(
            columns={
                "country": "Ülke",
                "league_name": "Lig",
                "team_name": "Takım",
                "rating": "Güç (Elo)",
                "matches_played": "O",
                "wins": "G",
                "draws": "B",
                "losses": "M",
                "goal_diff": "AV",
                "form_last5": "Son 5",
                "last_match_date": "Son Maç",
            }
        ),
        width="stretch",
        height=520,
    )

# 3) Güç Gelişimi
with tab_hist:
    st.subheader("Zaman İçinde Takım Gücü Gelişimi (2010–Günümüz)")
    hist_league = st.selectbox(
        "Lig Seçin",
        options=list(league_labels.keys()),
        format_func=lambda c: league_labels[c],
        index=list(league_labels.keys()).index("T1") if "T1" in league_labels else 0,
        key="hist_league",
    )
    available_teams = sorted(
        ratings_df.loc[ratings_df["league_code"] == hist_league, "team_name"].tolist()
    )
    default_sel = ratings_df.loc[
        ratings_df["league_code"] == hist_league, "team_name"
    ].head(3).tolist()
    selected_teams = st.multiselect(
        "Karşılaştırılacak Takımlar",
        options=available_teams,
        default=default_sel,
    )
    if selected_teams:
        sub = history_df[
            (history_df["league_code"] == hist_league)
            & (history_df["team_name"].isin(selected_teams))
        ]
        line_fig = px.line(
            sub,
            x="match_date",
            y="rating",
            color="team_name",
            labels={"match_date": "Tarih", "rating": "Takım Gücü (Elo)", "team_name": "Takım"},
        )
        line_fig.update_layout(height=450)
        st.plotly_chart(line_fig, width="stretch")

# 4) Veritabanı
with tab_db:
    st.subheader("Lig Bazlı Veritabanı Özeti")
    st.dataframe(get_db_summary(), width="stretch", hide_index=True)

    if metrics:
        st.subheader("İleriye Dönük Test Özeti (Son %20 Maç)")
        b1, b2, b3 = st.columns(3)
        b1.metric("Doğru Tahmin Oranı", f"%{metrics['accuracy'] * 100:.2f}")
        b2.metric("Brier Skoru (düşük = iyi)", f"{metrics['brier_score']:.4f}")
        b3.metric("Log Loss (düşük = iyi)", f"{metrics['log_loss']:.4f}")
