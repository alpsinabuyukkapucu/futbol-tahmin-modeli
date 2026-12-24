"""Futbol Tahmin Modeli — Maç Gecesi Neon · Sol Menülü, Büyük Takım/Turnuva Girişli & Logolu Arayüz."""

from __future__ import annotations

import pandas as pd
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
from src.logos import get_team_logo_src, load_logo_map
from src.model import EloParams, calculate_ratings, predict_match_probabilities
from src.season_sim import get_league_rule, get_supported_sim_leagues, simulate_season
from src.standings import (
    compute_standings,
    get_available_seasons,
    get_recent_results,
    get_upcoming_fixtures,
)
from src.ui_theme import (
    PALETTE,
    build_probability_bar_fig,
    build_smooth_elo_fig,
    build_smooth_zone_fig,
    inject_custom_css,
    render_choice_banner,
    render_kpi_row,
    render_landing_header,
    render_league_rule_box,
    render_match_scoreboard,
    render_section_header,
    render_sidebar_accuracy_box,
    render_sidebar_brand,
    render_sub_heading,
    render_team_comp_card,
    render_team_form_card,
    render_team_profile_header,
    render_topbar,
    style_plotly_fig,
)

st.set_page_config(
    page_title="PITCHLAB · Futbol Analitik",
    page_icon="P",
    layout="wide",
    initial_sidebar_state="expanded",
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


# ---------------------------------------------------------------------------
# Önbellekli Veri & Hesaplama Fonksiyonları
# ---------------------------------------------------------------------------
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
def cached_standings(league_code: str, season: str) -> pd.DataFrame:
    return compute_standings(cached_load_matches(), league_code=league_code, season=season)


@st.cache_data(show_spinner=False)
def cached_upcoming_fixtures(
    league_code: str | None = None,
    team_name: str | None = None,
    limit: int = 200,
) -> pd.DataFrame:
    return get_upcoming_fixtures(league_code=league_code, team_name=team_name, limit=limit)


@st.cache_data(show_spinner=False)
def cached_logo_map() -> dict[str, dict[str, str]]:
    return load_logo_map()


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
    r_df, _, _ = cached_ratings(k_factor, home_adv, use_gd, draw_param, include_intl, cl_mult)
    r_lookup = r_df.set_index("team_name")["rating"].to_dict()
    st_df = cached_standings(league_code, season)
    fx_df = cached_upcoming_fixtures(league_code=league_code, limit=600)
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


# ---------------------------------------------------------------------------
# Yardımcı Fonksiyonlar
# ---------------------------------------------------------------------------
def _format_league_label(code: str, country: str | None = None, name: str | None = None) -> str:
    if code == "INTL":
        return "Diğer (Avrupa / Dünya Kupaları)"
    info = LEAGUE_BY_CODE.get(code)
    if info:
        if code in INTERNATIONAL_CODES:
            return f"{info['name']} ({code})"
        return f"{info['country']} — {info['name']} ({code})"
    if country and name:
        return f"{country} — {name} ({code})"
    return code


def _fair_odds(prob: float) -> str:
    if prob <= 0.002:
        return "—"
    return f"{1.0 / prob:.2f}"


def _build_fixture_odds_df(
    fx_df: pd.DataFrame,
    rating_lookup: dict[str, float],
    home_adv: float,
    draw_param: float,
    perspective_team: str | None = None,
) -> pd.DataFrame:
    rows: list[dict] = []
    for r in fx_df.itertuples(index=False):
        hr = rating_lookup.get(r.home_team)
        ar = rating_lookup.get(r.away_team)
        if hr is not None and ar is not None:
            pr = predict_match_probabilities(
                hr,
                ar,
                home_advantage=home_adv,
                neutral_ground=(r.league_code == "CWC"),
                draw_param=draw_param,
            )
            p1 = f"%{pr['home_win'] * 100:.0f}"
            px_s = f"%{pr['draw'] * 100:.0f}"
            p2 = f"%{pr['away_win'] * 100:.0f}"
            odds_str = f"{_fair_odds(pr['home_win'])} / {_fair_odds(pr['draw'])} / {_fair_odds(pr['away_win'])}"
        else:
            p1 = px_s = p2 = "—"
            odds_str = "—"

        if perspective_team:
            is_home = r.home_team == perspective_team
            opponent = r.away_team if is_home else r.home_team
            venue = "Ev" if is_home else "Dep"
            rows.append(
                {
                    "Tarih": r.match_date,
                    "Saat": r.match_time or "—",
                    "Turnuva": r.league_code,
                    "Saha": venue,
                    "Rakip": opponent,
                    "%1": p1,
                    "%X": px_s,
                    "%2": p2,
                    "Adil Oran (1/X/2)": odds_str,
                }
            )
        else:
            rows.append(
                {
                    "Tarih": r.match_date,
                    "Saat": r.match_time or "—",
                    "Lig": r.league_code,
                    "Ev Sahibi": r.home_team,
                    "Deplasman": r.away_team,
                    "%1": p1,
                    "%X": px_s,
                    "%2": p2,
                    "Adil Oran (1/X/2)": odds_str,
                }
            )
    return pd.DataFrame(rows)


def _merge_standings_and_sim(st_df: pd.DataFrame, sim_df: pd.DataFrame) -> pd.DataFrame:
    if st_df.empty:
        return pd.DataFrame()
    if sim_df.empty:
        return st_df.copy()

    prob_cols = [c for c in sim_df.columns if c.startswith("% ")]
    extra_cols = ["Takım", "Kalan", "Elo", "Bekl. Sıra", "Ort. Puan", *prob_cols]
    merged = st_df.merge(sim_df[extra_cols], on="Takım", how="left")
    ordered = [
        "Sıra",
        "Takım",
        "O",
        "Kalan",
        "G",
        "B",
        "M",
        "AV",
        "P",
        "Son 5",
        "Elo",
        "Bekl. Sıra",
        "Ort. Puan",
        *prob_cols,
    ]
    return merged[[c for c in ordered if c in merged.columns]]


def _get_team_active_competitions(matches_df: pd.DataFrame, team_name: str) -> list[tuple[str, str]]:
    sub = matches_df[
        (matches_df["home_team"] == team_name) | (matches_df["away_team"] == team_name)
    ]
    if sub.empty:
        return []
    found: list[tuple[str, str]] = []
    for lg in sub["league_code"].unique().tolist():
        seasons = get_available_seasons(matches_df, lg)
        if not seasons:
            continue
        latest_season = seasons[0]
        in_latest = not sub[
            (sub["league_code"] == lg) & (sub["season"].astype(str) == str(latest_season))
        ].empty
        if in_latest:
            found.append((lg, latest_season))
    found.sort(key=lambda item: (LEAGUE_BY_CODE.get(item[0], {}).get("uefa_rank", 999), item[0]))
    return found


def _apply_fixture_to_simulator(home_team: str, away_team: str, ratings_df: pd.DataFrame, comp_code: str) -> None:
    h_match = ratings_df[ratings_df["team_name"] == home_team]
    a_match = ratings_df[ratings_df["team_name"] == away_team]
    if not h_match.empty and not a_match.empty:
        st.session_state["sim_home_league"] = str(h_match.iloc[0]["league_code"])
        st.session_state["sim_home_team"] = home_team
        st.session_state["sim_away_league"] = str(a_match.iloc[0]["league_code"])
        st.session_state["sim_away_team"] = away_team
        st.session_state["sim_neutral"] = comp_code == "CWC"


def _navigate_to_team(team_name: str) -> None:
    st.session_state["selected_team_profile"] = team_name
    st.session_state["active_page"] = "team"


def _navigate_to_league(league_code: str) -> None:
    st.session_state["unified_league_code"] = league_code
    st.session_state["active_page"] = "leagues"


# ---------------------------------------------------------------------------
# Veri Yükleme
# ---------------------------------------------------------------------------
matches_df = cached_load_matches()
if matches_df.empty:
    st.warning("Veritabanı dosyası var ancak içi boş. Veri indirme araçlarını çalıştırın.")
    st.stop()

# ---------------------------------------------------------------------------
# SOL NAVİGASYON BARI (Özel SVG İkonlu 5 Ana Menü Öğesi + Model Ayarları)
# ---------------------------------------------------------------------------
NAV_PAGES = [
    ("home", "Ana Sayfa", "nav_home", "home", "Takım veya turnuva seçerek hızlıca analiz sayfasına geçin"),
    ("match", "Maç Merkezi", "nav_match", "match_center", "Karşılaşma simülasyonu, yakın fikstür ve son sonuçlar"),
    ("leagues", "Ligler & Sezon", "nav_leagues", "leagues", "Turnuva puan durumu, sezon pota ihtimalleri ve ısı haritası"),
    ("power", "Güç Analizi", "nav_power", "power", "Küresel Elo güç sıralaması ve 2010–günümüz gelişim eğrileri"),
    ("data", "Veri Yönetimi", "nav_data", "data", "Eksik veri analizi, elle maç girişi ve veritabanı özeti"),
]
VALID_PAGES = {p[0] for p in NAV_PAGES} | {"team"}

if "active_page" not in st.session_state or st.session_state["active_page"] not in VALID_PAGES:
    st.session_state["active_page"] = "home"

render_sidebar_brand()

for page_id, page_label, btn_key, _icon, _desc in NAV_PAGES:
    is_active = st.session_state["active_page"] == page_id
    if st.sidebar.button(
        page_label,
        key=btn_key,
        type="primary" if is_active else "secondary",
        width="stretch",
    ):
        if st.session_state["active_page"] != page_id:
            st.session_state["active_page"] = page_id
            st.rerun()

st.sidebar.divider()
include_intl = st.sidebar.checkbox(
    "Avrupa & Dünya kupalarını dahil et",
    value=True,
    help="UCL, UEL, Konferans Ligi ve Dünya Kulüpler Kupası maçları ligler arası güç puanı aktarır.",
)
with st.sidebar.expander("Model Parametreleri", expanded=False):
    k_factor = st.slider("K Katsayısı", 5, 50, 20, step=1)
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
    default_n_sims = st.select_slider(
        "Sezon Simülasyonu Turu",
        options=[1000, 2500, 5000, 10000],
        value=5000,
    )

ratings_df, history_df, metrics = cached_ratings(
    k_factor, home_adv, use_gd, draw_param, include_intl, cl_mult
)
all_upcoming_df = cached_upcoming_fixtures(league_code=None, limit=400)
logo_map = cached_logo_map()

if metrics:
    render_sidebar_accuracy_box(
        accuracy=metrics["accuracy"],
        brier=metrics["brier_score"],
        log_loss=metrics["log_loss"],
        n_matches=metrics["backtest_matches"],
    )

# Ortak sözlükler ve sıralamalar
rating_lookup = ratings_df.set_index("team_name")["rating"].to_dict()
global_rank_lookup = {
    row.team_name: idx + 1 for idx, row in enumerate(ratings_df.itertuples(index=False))
}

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

recent_cutoff = (pd.to_datetime(matches_df["match_date"]).max() - pd.Timedelta(days=180)).strftime("%Y-%m-%d")
active_teams_set = set(
    matches_df.loc[matches_df["match_date"] >= recent_cutoff, "home_team"]
) | set(
    matches_df.loc[matches_df["match_date"] >= recent_cutoff, "away_team"]
)
ordered_all_teams = (
    ratings_df.assign(_active=ratings_df["team_name"].isin(active_teams_set).astype(int))
    .sort_values(["_active", "rating"], ascending=[False, False])["team_name"]
    .tolist()
)

if "selected_team_profile" not in st.session_state or st.session_state["selected_team_profile"] not in ordered_all_teams:
    st.session_state["selected_team_profile"] = (
        "Galatasaray" if "Galatasaray" in ordered_all_teams else ordered_all_teams[0]
    )
if "unified_league_code" not in st.session_state or st.session_state["unified_league_code"] not in all_comp_codes:
    st.session_state["unified_league_code"] = "T1" if "T1" in all_comp_codes else all_comp_codes[0]

# Üst bilgi çubuğu
active_page = st.session_state["active_page"]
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

if active_page == "team":
    _tb_title = f"Takım Profili · {st.session_state['selected_team_profile']}"
    _tb_sub = "Aktif turnuva sıralamaları, sezon pota ihtimalleri, sıradaki maç ve Elo geçmişi"
    _tb_icon = "shield"
else:
    active_meta = next(p for p in NAV_PAGES if p[0] == active_page)
    _tb_title, _tb_sub, _tb_icon = active_meta[1], active_meta[4], active_meta[3]

render_topbar(
    brand=_tb_title,
    subtitle=_tb_sub,
    pills=topbar_pills,
    icon_name=_tb_icon,
)


# ===========================================================================
# SAYFA 0: ANA SAYFA (BÜYÜK TAKIM / TURNUVA SEÇİM EKRANI)
# ===========================================================================
if active_page == "home":
    render_landing_header(
        title="Takım veya Turnuva Seçin",
        subtitle=(
            "İncelemek istediğiniz kulübü veya lig/kupayı aşağıdan seçin — "
            "seçtiğiniz anda ilgili profil ve canlı analiz sayfasına yönlendirilirsiniz."
        ),
    )

    col_team, col_comp = st.columns(2, gap="large")

    # SOL BÜYÜK KART: TAKIM SEÇ
    with col_team:
        render_choice_banner(
            title="Takım Analizi",
            description="Kulüp logosu, güncel Elo gücü, oynadığı tüm turnuvalardaki sırası, sezon pota ihtimalleri ve sıradaki maç tahminleri.",
            icon_name="shield",
            accent=PALETTE["primary"],
        )
        picked_team = st.selectbox(
            "Takım ara ve seç",
            options=ordered_all_teams,
            index=None,
            placeholder="Takım adı yazın... (Örn. Galatasaray, Real Madrid, Liverpool)",
            key="landing_team_picker",
        )
        if picked_team:
            st.session_state["selected_team_profile"] = picked_team
            st.session_state["active_page"] = "team"
            st.rerun()

        render_sub_heading("Hızlı Takım Seçimi", icon_name="bolt")
        popular_teams = [
            t for t in ["Galatasaray", "Fenerbahce", "Besiktas", "Real Madrid", "Liverpool", "Bayern Munich"]
            if t in ordered_all_teams
        ]
        pt_cols = st.columns(3)
        for idx, pt in enumerate(popular_teams):
            with pt_cols[idx % 3]:
                st.button(
                    pt,
                    key=f"quick_team_{pt}",
                    on_click=_navigate_to_team,
                    args=(pt,),
                    width="stretch",
                )

    # SAĞ BÜYÜK KART: TURNUVA / LİG SEÇ
    with col_comp:
        render_choice_banner(
            title="Turnuva & Lig Analizi",
            description="Puan durumu ve Monte Carlo sezon ihtimalleri tek tabloda, yaklaşan fikstür oranları, yumuşak bölge dağılımı ve ısı haritası.",
            icon_name="leagues",
            accent=PALETTE["secondary"],
        )
        picked_comp = st.selectbox(
            "Lig veya turnuva ara ve seç",
            options=all_comp_codes,
            index=None,
            format_func=lambda c: comp_labels[c],
            placeholder="Turnuva seçin... (Örn. Süper Lig, Premier League, Şampiyonlar Ligi)",
            key="landing_comp_picker",
        )
        if picked_comp:
            st.session_state["unified_league_code"] = picked_comp
            st.session_state["active_page"] = "leagues"
            st.rerun()

        render_sub_heading("Öne Çıkan Turnuvalar", icon_name="leagues")
        popular_comps = [
            (c, LEAGUE_BY_CODE[c]["name"])
            for c in ["T1", "E0", "SP1", "I1", "D1", "CL"]
            if c in all_comp_codes and c in LEAGUE_BY_CODE
        ]
        pc_cols = st.columns(3)
        for idx, (cc, cname) in enumerate(popular_comps):
            with pc_cols[idx % 3]:
                st.button(
                    cname,
                    key=f"quick_comp_{cc}",
                    on_click=_navigate_to_league,
                    args=(cc,),
                    width="stretch",
                )


# ===========================================================================
# TAKIM PROFİL SAYFASI (Takım Seçilince Yönlendirilen Logolu Özel Sayfa)
# ===========================================================================
elif active_page == "team":
    nav_c1, nav_c2 = st.columns([1.0, 2.8])
    with nav_c1:
        if st.button("← Ana Sayfaya Dön", key="back_to_home_from_team", width="stretch"):
            st.session_state["active_page"] = "home"
            st.rerun()
    with nav_c2:
        cur_team = st.session_state["selected_team_profile"]
        switched_team = st.selectbox(
            "Takım Değiştir",
            options=ordered_all_teams,
            index=ordered_all_teams.index(cur_team),
            label_visibility="collapsed",
            key="team_page_switcher",
        )
        if switched_team != cur_team:
            st.session_state["selected_team_profile"] = switched_team
            st.rerun()

    team = st.session_state["selected_team_profile"]
    t_row = ratings_df[ratings_df["team_name"] == team].iloc[0]
    g_rank = global_rank_lookup.get(team, 0)
    team_comps = _get_team_active_competitions(matches_df, team)
    team_upcoming = cached_upcoming_fixtures(team_name=team, limit=8)
    team_recent = get_recent_results(matches_df, team_name=team, limit=8)

    # Logolu Kulüp Profil Kartı
    render_team_profile_header(
        team_name=team,
        country=str(t_row["country"]),
        league_name=str(t_row["league_name"]),
        rating=float(t_row["rating"]),
        global_rank=g_rank,
        total_teams=len(ratings_df),
        form_str=str(t_row["form_last5"]),
        logo_src=get_team_logo_src(team, logo_map),
        active_comps=[lg for lg, _ in team_comps],
    )

    # 1) Oynadığı Turnuvalar: Güncel Sıra & Sezon Pota İhtimalleri
    render_section_header(
        "Oynadığı Turnuvalar — Güncel Sıra & İhtimaller",
        "Takımın bu sezon mücadele ettiği her lig ve kupadaki konumu ile Monte Carlo sezon sonu olasılıkları.",
        icon_name="leagues",
    )

    if team_comps:
        for lg_code, lg_season in team_comps:
            st_df = cached_standings(lg_code, lg_season)
            sim_df, _, _sim_meta = cached_season_sim(
                lg_code,
                lg_season,
                int(default_n_sims),
                k_factor,
                home_adv,
                use_gd,
                draw_param,
                include_intl,
                cl_mult,
            )
            team_st = st_df[st_df["Takım"] == team]
            if team_st.empty:
                continue
            sr = team_st.iloc[0]
            comp_title = _format_league_label(lg_code)

            team_sim = sim_df[sim_df["Takım"] == team] if not sim_df.empty else pd.DataFrame()
            prob_items: list[tuple[str, float, str]] = []
            sim_note = ""
            if not team_sim.empty:
                ts = team_sim.iloc[0]
                sim_note = (
                    f"Bekl. Sıra: <strong>{ts['Bekl. Sıra']:.1f}</strong> · "
                    f"Ort. Puan: <strong>{ts['Ort. Puan']:.1f}</strong> (P10–P90: {ts['P10–P90']})"
                )
                for pc in [c for c in team_sim.columns if c.startswith("% ")]:
                    lbl = pc.replace("% ", "")
                    val = float(ts[pc])
                    low_lbl = lbl.lower()
                    if any(k in low_lbl for k in ("düşme", "elendi")):
                        accent = PALETTE["danger"]
                    elif lbl in ("Şampiyon", "Lider (1)"):
                        accent = PALETTE["draw"]
                    elif lbl == "Final":
                        accent = "#FB923C"
                    elif lbl == "Yarı Final":
                        accent = PALETTE["secondary"]
                    elif lbl in ("Çeyrek Final", "Son 16"):
                        accent = "#2DD4BF"
                    elif "play-off" in low_lbl:
                        accent = "#A78BFA"
                    else:
                        accent = PALETTE["primary"]
                    prob_items.append((lbl, val, accent))

            c_card, c_btn = st.columns([5.2, 1.1])
            with c_card:
                render_team_comp_card(
                    comp_title=comp_title,
                    season=str(lg_season),
                    rank=int(sr["Sıra"]),
                    n_teams=len(st_df),
                    played=int(sr["O"]),
                    wins=int(sr["G"]),
                    draws=int(sr["B"]),
                    losses=int(sr["M"]),
                    gd=int(sr["AV"]),
                    points=int(sr["P"]),
                    form_str=str(sr["Son 5"]),
                    sim_note=sim_note,
                    prob_items=prob_items,
                )
            with c_btn:
                st.markdown("<div style='height: 0.45rem;'></div>", unsafe_allow_html=True)
                st.button(
                    "Tabloyu Gör →",
                    key=f"team_open_comp_{lg_code}",
                    on_click=_navigate_to_league,
                    args=(lg_code,),
                    width="stretch",
                )
    else:
        st.info("Bu takım için 2026/27 sezonuna ait aktif turnuva kaydı bulunamadı.")

    # 2) Yaklaşan En Yakın Maç & Logolu VS Skorboard + Yumuşak Olasılık Grafiği
    render_section_header(
        "Sıradaki En Yakın Maç & Model Tahmini",
        "Elo güçlerine göre hesaplanan 1 / X / 2 kazanma olasılıkları ve yumuşak geçişli dağılım grafiği.",
        icon_name="match_center",
    )

    if not team_upcoming.empty:
        nxt = team_upcoming.iloc[0]
        h_tm = str(nxt["home_team"])
        a_tm = str(nxt["away_team"])
        hr = float(rating_lookup.get(h_tm, 1500.0))
        ar = float(rating_lookup.get(a_tm, 1500.0))
        h_form = str(ratings_df.loc[ratings_df["team_name"] == h_tm, "form_last5"].iloc[0]) if h_tm in rating_lookup else ""
        a_form = str(ratings_df.loc[ratings_df["team_name"] == a_tm, "form_last5"].iloc[0]) if a_tm in rating_lookup else ""
        nxt_probs = predict_match_probabilities(
            hr,
            ar,
            home_advantage=home_adv,
            neutral_ground=(nxt["league_code"] == "CWC"),
            draw_param=draw_param,
        )
        time_str = f" · {nxt['match_time']}" if nxt["match_time"] else ""
        render_match_scoreboard(
            home_team=h_tm,
            away_team=a_tm,
            probs=nxt_probs,
            home_rating=hr,
            away_rating=ar,
            home_form=h_form,
            away_form=a_form,
            context_label=f"{nxt['match_date']}{time_str} · {_format_league_label(str(nxt['league_code']))}",
            neutral_ground=(nxt["league_code"] == "CWC"),
            home_logo=get_team_logo_src(h_tm, logo_map),
            away_logo=get_team_logo_src(a_tm, logo_map),
        )
        st.plotly_chart(build_probability_bar_fig(h_tm, a_tm, nxt_probs), width="stretch")
    else:
        st.info("Bu takım için kayıtlı yaklaşan maç bulunamadı.")

    # 3) Takım Alt Sekmeleri: Yaklaşan Maçlar / Son Sonuçlar / Elo Gelişimi
    tm_sub = (
        st.segmented_control(
            "Takım Detay",
            options=["Yaklaşan Fikstür", "Son Sonuçlar", "Elo Gelişimi"],
            default="Yaklaşan Fikstür",
            label_visibility="collapsed",
            key="team_profile_subview",
        )
        or "Yaklaşan Fikstür"
    )

    if tm_sub == "Yaklaşan Fikstür":
        if not team_upcoming.empty:
            render_sub_heading("Önümüzdeki Maçlar & Adil Oranlar", icon_name="calendar")
            next_df = _build_fixture_odds_df(
                team_upcoming,
                rating_lookup,
                home_adv=home_adv,
                draw_param=draw_param,
                perspective_team=team,
            )
            st.dataframe(next_df, width="stretch", hide_index=True)
        else:
            st.info("Yaklaşan fikstür kaydı bulunamadı.")
    elif tm_sub == "Son Sonuçlar":
        if not team_recent.empty:
            render_sub_heading("Son Oynanan Maçlar", icon_name="results")
            st.dataframe(
                team_recent[["match_date", "league_code", "home_team", "score", "away_team"]].rename(
                    columns={
                        "match_date": "Tarih",
                        "league_code": "Turnuva",
                        "home_team": "Ev Sahibi",
                        "score": "Skor",
                        "away_team": "Deplasman",
                    }
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Son maç kaydı bulunamadı.")
    else:
        render_sub_heading("2010–Günümüz Elo Güç Gelişimi", icon_name="power")
        sub_hist = history_df[history_df["team_name"] == team].copy()
        if not sub_hist.empty:
            st.plotly_chart(build_smooth_elo_fig(sub_hist, [team]), width="stretch")
        else:
            st.info("Tarihsel Elo kaydı bulunamadı.")


# ===========================================================================
# SAYFA 1: MAÇ MERKEZİ (İki Takım Simülatörü + Fikstür & Sonuçlar)
# ===========================================================================
elif active_page == "match":
    league_keys = list(league_labels.keys())
    default_t1_idx = league_keys.index("T1") if "T1" in league_keys else 0

    if "sim_home_league" not in st.session_state or st.session_state["sim_home_league"] not in league_keys:
        st.session_state["sim_home_league"] = league_keys[default_t1_idx]
    if "sim_away_league" not in st.session_state or st.session_state["sim_away_league"] not in league_keys:
        st.session_state["sim_away_league"] = league_keys[default_t1_idx]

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

    tool_c1, tool_c2 = st.columns(2)
    with tool_c1:
        with st.expander("Yaklaşan Fikstürden Hızlı Maç Yükle", expanded=False):
            valid_fix = (
                all_upcoming_df[
                    all_upcoming_df["home_team"].isin(rating_lookup)
                    & all_upcoming_df["away_team"].isin(rating_lookup)
                ].head(100)
                if not all_upcoming_df.empty
                else pd.DataFrame()
            )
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
        with st.expander("Senaryo Güç Ayarı & Tarafsız Saha", expanded=False):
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
        home_logo=get_team_logo_src(home_team, logo_map),
        away_logo=get_team_logo_src(away_team, logo_map),
    )

    # İki takımın profil sayfalarına tek tıkla geçiş
    prof_c1, prof_c2 = st.columns(2)
    with prof_c1:
        st.button(
            f"{home_team} Sayfasına Git →",
            key="sim_goto_home",
            on_click=_navigate_to_team,
            args=(home_team,),
            width="stretch",
        )
    with prof_c2:
        st.button(
            f"{away_team} Sayfasına Git →",
            key="sim_goto_away",
            on_click=_navigate_to_team,
            args=(away_team,),
            width="stretch",
        )

    mc_view = (
        st.segmented_control(
            "Alt Görünüm",
            options=["Olasılık Grafiği", "Yaklaşan Fikstür", "Son Sonuçlar"],
            default="Olasılık Grafiği",
            label_visibility="collapsed",
            key="match_center_subview",
        )
        or "Olasılık Grafiği"
    )

    if mc_view == "Olasılık Grafiği":
        render_sub_heading("Yumuşak Geçişli Maç Olasılık Dağılımı", icon_name="chart")
        st.plotly_chart(build_probability_bar_fig(home_team, away_team, probs), width="stretch")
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

        if mc_view == "Yaklaşan Fikstür":
            render_sub_heading("Yaklaşan Karşılaşmalar & Model Ön Tahminleri", icon_name="calendar")
            upcoming_df = cached_upcoming_fixtures(league_code=sel_code, limit=fx_limit)
            if not upcoming_df.empty:
                odds_df = _build_fixture_odds_df(upcoming_df, rating_lookup, home_adv=home_adv, draw_param=draw_param)
                st.dataframe(odds_df, width="stretch", hide_index=True, height=430)
            else:
                st.info("Bu filtre için kayıtlı gelecek fikstür bulunamadı.")
        else:
            render_sub_heading("Yakın Dönem Maç Sonuçları", icon_name="results")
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
# SAYFA 2: LİGLER & SEZON (Turnuva Sayfası — Birleşik Puan Durumu & Simülasyon)
# ===========================================================================
elif active_page == "leagues":
    lg_c1, lg_c2 = st.columns([2.4, 1.0])
    with lg_c1:
        active_league = st.selectbox(
            "Lig / Turnuva",
            options=all_comp_codes,
            format_func=lambda c: comp_labels[c],
            key="unified_league_code",
        )
    seasons = get_available_seasons(matches_df, active_league)
    if not seasons:
        st.info("Seçili turnuva için sezon verisi bulunamadı.")
        st.stop()

    with lg_c2:
        active_season = st.selectbox("Sezon", options=seasons, index=0, key="standings_season")

    is_latest_season = active_season == seasons[0]
    sim_supported = set(get_supported_sim_leagues())

    rule = get_league_rule(active_league)
    render_league_rule_box(rule.title, active_season, rule.format_note, rule.zones)

    st_df = cached_standings(active_league, active_season)
    if st_df.empty:
        st.info("Bu lig/sezon için puan durumu bulunamadı.")
        st.stop()

    sim_df = pd.DataFrame()
    sim_rank_mat = pd.DataFrame()
    sim_meta: dict = {}
    if is_latest_season and active_league in sim_supported:
        sim_df, sim_rank_mat, sim_meta = cached_season_sim(
            active_league,
            active_season,
            int(default_n_sims),
            k_factor,
            home_adv,
            use_gd,
            draw_param,
            include_intl,
            cl_mult,
        )
        for w_msg in sim_meta.get("warnings", []):
            st.info(w_msg)

    # Özet KPI Kartları
    leader = st_df.iloc[0]
    is_uefa_ko = bool(sim_meta.get("has_uefa_ko"))
    kpi_comp = [("Lig Lideri" if is_uefa_ko else "Lider", str(leader["Takım"]), f"{int(leader['P'])} P · AV {int(leader['AV']):+d}")]
    if not sim_df.empty:
        champ_col = (
            "% Şampiyon"
            if "% Şampiyon" in sim_df.columns
            else ("% Lider (1)" if "% Lider (1)" in sim_df.columns else None)
        )
        if champ_col:
            champ_sorted = sim_df.sort_values(champ_col, ascending=False)
            fav = champ_sorted.iloc[0]
            kpi_comp.append(("Şampiyon Favorisi", str(fav["Takım"]), f"%{fav[champ_col]:.1f} ihtimal"))
            if is_uefa_ko and "% Final" in sim_df.columns:
                fin_sorted = sim_df.sort_values("% Final", ascending=False)
                fin_fav = (
                    fin_sorted.iloc[1]
                    if len(fin_sorted) > 1 and str(fin_sorted.iloc[0]["Takım"]) == str(fav["Takım"])
                    else fin_sorted.iloc[0]
                )
                kpi_comp.append((
                    "2. Final Adayı" if str(fin_fav["Takım"]) != str(fav["Takım"]) else "Final Favorisi",
                    str(fin_fav["Takım"]),
                    f"%{fin_fav['% Final']:.1f} final",
                ))
        if not is_uefa_ko:
            risk_col = next(
                (c for c in sim_df.columns if any(k in c for k in ("Küme Düşme", "Doğr. Düşme", "Elendi"))),
                None,
            )
            if risk_col:
                rk = sim_df.sort_values(risk_col, ascending=False).iloc[0]
                kpi_comp.append((risk_col.replace("% ", ""), str(rk["Takım"]), f"%{rk[risk_col]:.1f} ihtimal"))
        kpi_comp.append(("Kalan Maç", f"{sim_meta.get('n_fixtures', 0)}", f"{default_n_sims:,} simülasyon".replace(",", ".")))
    else:
        top_scorer = st_df.sort_values("AG", ascending=False).iloc[0]
        kpi_comp.append(("En Golcü", str(top_scorer["Takım"]), f"{int(top_scorer['AG'])} gol"))
        kpi_comp.append(("Takım Sayısı", f"{len(st_df)}", f"{active_season}"))
    render_kpi_row(kpi_comp)

    lg_sub_opts = (
        ["Puan Durumu & İhtimaller", "Eleme Turları", "Yaklaşan Maçlar", "Bölge Dağılımı", "Sıra Isı Haritası"]
        if is_uefa_ko
        else ["Puan Durumu & İhtimaller", "Yaklaşan Maçlar", "Bölge Dağılımı", "Sıra Isı Haritası"]
    )
    lg_sub = (
        st.segmented_control(
            "Turnuva Görünümü",
            options=lg_sub_opts,
            default="Puan Durumu & İhtimaller",
            label_visibility="collapsed",
            key=f"league_subview_mode_{'uefa' if is_uefa_ko else 'dom'}",
        )
        or "Puan Durumu & İhtimaller"
    )

    if lg_sub == "Puan Durumu & İhtimaller":
        combined_df = _merge_standings_and_sim(st_df, sim_df) if (is_latest_season and not sim_df.empty) else st_df.copy()
        if is_uefa_ko and "% Şampiyon" in combined_df.columns:
            uefa_sort = st.radio(
                "Sıralama",
                options=["Şampiyonluk İhtimali", "Mevcut Lig Sırası"],
                horizontal=True,
                key=f"uefa_sort_{active_league}",
            )
            if uefa_sort == "Şampiyonluk İhtimali":
                combined_df = combined_df.sort_values(
                    ["% Şampiyon", "% Final", "% Yarı Final", "% Çeyrek Final", "P"],
                    ascending=[False, False, False, False, False],
                )
        col_cfg: dict = {
            "Sıra": st.column_config.NumberColumn("Lig Sıra" if is_uefa_ko else "Sıra", width="small"),
            "Takım": st.column_config.TextColumn("Takım", width="medium"),
            "Elo": st.column_config.NumberColumn("Elo", format="%.1f", width="small"),
            "Bekl. Sıra": st.column_config.NumberColumn("Bekl.", format="%.1f", width="small"),
            "Ort. Puan": st.column_config.NumberColumn("Ort. P", format="%.1f", width="small"),
        }
        if logo_map:
            combined_df.insert(1, "Logo", combined_df["Takım"].map(lambda t: get_team_logo_src(str(t), logo_map)))
            col_cfg["Logo"] = st.column_config.ImageColumn("", width=36)
        for c in combined_df.columns:
            if c.startswith("% "):
                col_cfg[c] = st.column_config.ProgressColumn(
                    c, format="%.1f%%", min_value=0.0, max_value=100.0, width="small"
                )
        st.dataframe(
            combined_df,
            column_config=col_cfg,
            width="stretch",
            hide_index=True,
            row_height=30,
            height=min(620, 56 + len(combined_df) * 30),
        )
        if is_uefa_ko:
            st.caption(
                "Resmi UEFA 2024/25+ formatı: İlk 8 doğrudan Son 16'ya, 9–24 çift maçlı play-off'a gider; "
                "Son 16 → Çeyrek Final → Yarı Final sabit tenis tipi eleme ağacıyla (çift maç), Final tek maç tarafsız sahada simüle edilir."
            )

        # Takım profiline hızlı geçiş
        tp_c1, tp_c2 = st.columns([2.2, 1.0])
        with tp_c1:
            team_jump = st.selectbox(
                "Bu ligden bir takımın sayfasını aç",
                options=st_df["Takım"].tolist(),
                index=None,
                placeholder="Takım sayfasına gitmek için seçin...",
                key="league_team_jump",
            )
            if team_jump:
                st.session_state["selected_team_profile"] = team_jump
                st.session_state["active_page"] = "team"
                st.rerun()

        render_sub_heading("İlk 4 Takım Form Şeridi", icon_name="form")
        top4_cols = st.columns(min(4, len(st_df)))
        for col, row in zip(top4_cols, st_df.head(4).to_dict(orient="records")):
            with col:
                render_team_form_card(
                    row["Sıra"],
                    row["Takım"],
                    row["P"],
                    row["Son 5"],
                    logo_src=get_team_logo_src(str(row["Takım"]), logo_map),
                )

    elif lg_sub == "Eleme Turları":
        if is_uefa_ko and not sim_df.empty and "% Çeyrek Final" in sim_df.columns:
            render_sub_heading("UEFA Eleme Turları İhtimalleri (İlk 16 Favori)", icon_name="leagues")
            ko_top = sim_df.head(16).iloc[::-1]
            fig_ko = go.Figure()
            ko_specs = [
                ("% Son 16", "Son 16", "#2DD4BF"),
                ("% Çeyrek Final", "Çeyrek Final", "#10B981"),
                ("% Yarı Final", "Yarı Final", "#38BDF8"),
                ("% Final", "Final", "#FB923C"),
                ("% Şampiyon", "Şampiyon", "#FACC15"),
            ]
            for col_name, lbl, clr in ko_specs:
                if col_name not in ko_top.columns:
                    continue
                fig_ko.add_trace(
                    go.Bar(
                        y=ko_top["Takım"].tolist(),
                        x=ko_top[col_name].tolist(),
                        name=lbl,
                        orientation="h",
                        marker=dict(color=clr),
                        hovertemplate=f"<b>%{{y}}</b><br>{lbl}: %{{x:.1f}}%<extra></extra>",
                    )
                )
            fig_ko.update_layout(barmode="group")
            fig_ko.update_xaxes(range=[0, 100], title="Olasılık (%)", ticksuffix="%")
            fig_ko.update_yaxes(title="")
            style_plotly_fig(fig_ko, height=max(560, len(ko_top) * 34 + 100))
            st.plotly_chart(fig_ko, width="stretch")
        else:
            st.info("Eleme turları grafiği yalnızca güncel UEFA turnuvaları için üretilir.")

    elif lg_sub == "Yaklaşan Maçlar":
        render_sub_heading("Yaklaşan Karşılaşmalar & Adil Oranlar", icon_name="calendar")
        up_df = cached_upcoming_fixtures(league_code=active_league, limit=30)
        if not up_df.empty:
            odds_df = _build_fixture_odds_df(up_df, rating_lookup, home_adv=home_adv, draw_param=draw_param)
            st.dataframe(odds_df, width="stretch", hide_index=True, height=460)
        else:
            st.info("Bu turnuva için kayıtlı yaklaşan fikstür bulunamadı.")

        rec_df = get_recent_results(matches_df, league_code=active_league, season=active_season, limit=15)
        if not rec_df.empty:
            render_sub_heading("Son Oynanan Maçlar", icon_name="results")
            st.dataframe(
                rec_df[["match_date", "home_team", "score", "away_team"]].rename(
                    columns={"match_date": "Tarih", "home_team": "Ev Sahibi", "score": "Skor", "away_team": "Deplasman"}
                ),
                width="stretch",
                hide_index=True,
            )

    elif lg_sub == "Bölge Dağılımı":
        zone_df = sim_meta.get("zone_probs_df", pd.DataFrame())
        if not zone_df.empty:
            render_sub_heading("Yumuşak Geçişli Sezon Bölge Olasılıkları", icon_name="chart")
            st.plotly_chart(build_smooth_zone_fig(zone_df, rule.zones), width="stretch")
        else:
            st.info("Bölge dağılımı yalnızca güncel sezon simülasyonu desteklenen turnuvalar için üretilir.")

    else:
        if not sim_rank_mat.empty:
            render_sub_heading("Yumuşak Geçişli Sezon Sonu Sıra Isı Haritası", icon_name="sim")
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
                    zsmooth="best",
                    colorscale=[
                        [0.0, "#07090F"],
                        [0.06, "#112437"],
                        [0.28, "#0284C7"],
                        [0.58, "#22C55E"],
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
            st.info("Isı haritası yalnızca güncel sezon simülasyonu için üretilir.")


# ===========================================================================
# SAYFA 3: GÜÇ ANALİZİ (Küresel Elo Sıralaması + Yumuşak Gelişim Grafiği)
# ===========================================================================
elif active_page == "power":
    power_mode = (
        st.segmented_control(
            "Güç Analizi Görünümü",
            options=["Küresel Elo Sıralaması", "Güç Gelişimi (2010–Günümüz)"],
            default="Küresel Elo Sıralaması",
            label_visibility="collapsed",
            key="power_view_mode",
        )
        or "Küresel Elo Sıralaması"
    )

    if power_mode == "Küresel Elo Sıralaması":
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
            (
                "Zirvedeki Takım",
                str(view.iloc[0]["team_name"]) if not view.empty else "—",
                f"Elo: {view.iloc[0]['rating']:.1f}" if not view.empty else None,
            ),
            ("Ortalama Güç", f"{view['rating'].mean():.1f}" if not view.empty else "—", "Filtre ortalaması"),
            ("Lig Dışı Kulüp", f"{int((view['league_code'] == 'INTL').sum()):,}" if not view.empty else "0", "Avrupa / Dünya ≥1 maç"),
        ])

        rank_disp = view[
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
        )
        if logo_map:
            rank_disp.insert(0, "Logo", rank_disp["Takım"].map(lambda t: get_team_logo_src(str(t), logo_map)))
            st.dataframe(
                rank_disp,
                column_config={"Logo": st.column_config.ImageColumn("", width=36)},
                width="stretch",
                row_height=30,
                height=540,
            )
        else:
            st.dataframe(rank_disp, width="stretch", height=540)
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
        available_teams = (
            ratings_df.sort_values("rating", ascending=False)["team_name"].tolist()
            if hist_league == "ALL_POOL"
            else ratings_df.loc[ratings_df["league_code"] == hist_league]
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
            render_sub_heading("Yumuşak Geçişli Elo Güç Eğrileri", icon_name="power")
            sub = history_df[history_df["team_name"].isin(selected_teams)].copy()
            st.plotly_chart(build_smooth_elo_fig(sub, selected_teams), width="stretch")


# ===========================================================================
# SAYFA 4: VERİ YÖNETİMİ
# ===========================================================================
else:
    render_section_header(
        "Veri Kalitesi & Manuel Maç Girişi",
        "Lig/sezon boşluklarını inceleyin, doğrudan tablodan maç ekleyin veya manual_matches.csv ile aktarın.",
        icon_name="data",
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

    data_mode = (
        st.segmented_control(
            "Veri Bölümü",
            options=["Eksik Raporu", "Elle Maç Gir / CSV", "Sezon Matrisi & DB"],
            default="Eksik Raporu",
            label_visibility="collapsed",
            key="data_tab_subview",
        )
        or "Eksik Raporu"
    )

    if data_mode == "Eksik Raporu":
        render_sub_heading("Lig / Turnuva Bazlı Eksik Özeti", icon_name="search")
        st.dataframe(gaps_df, width="stretch", hide_index=True)

        c_stat, c_susp = st.columns(2)
        with c_stat:
            render_sub_heading("İstatistik Kolon Doluluk Oranları", icon_name="table")
            st.dataframe(missing_stats_df, width="stretch", hide_index=True)
        with c_susp:
            render_sub_heading("Şüpheli Tarih / Boşluk Uyarıları", icon_name="shield")
            st.dataframe(susp_dates_df, width="stretch", hide_index=True)

    elif data_mode == "Elle Maç Gir / CSV":
        ensure_manual_csv()
        st.info(
            "Zorunlu sütunlar: **`league_code`**, **`season`**, **`match_date`** (`YYYY-MM-DD`), "
            "**`home_team`**, **`away_team`**, **`home_goals`**, **`away_goals`**. "
            "Diğer 9 sütun isteğe bağlıdır."
        )

        render_sub_heading("Doğrudan Maç Ekle", icon_name="edit")
        edited_df = st.data_editor(
            pd.DataFrame(columns=MANUAL_COLUMNS),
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
            render_sub_heading("manual_matches.csv Yükle", icon_name="upload")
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
            render_sub_heading("Şablon ve Örnek Dosyalar", icon_name="download")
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
            render_sub_heading("Veritabanındaki Manuel Eklenmiş Maçlar", icon_name="data")
            st.dataframe(manual_db_df, width="stretch", hide_index=True)

    else:
        render_sub_heading("Lig × Sezon Maç Sayıları Matrisi (0 = Eksik Sezon)", icon_name="table")
        st.dataframe(season_matrix_df, width="stretch", height=520)
        render_sub_heading("Genel Veritabanı Özeti", icon_name="data")
        st.dataframe(db_summary_df, width="stretch", hide_index=True)
