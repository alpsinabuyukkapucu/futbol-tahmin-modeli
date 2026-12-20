"""Birleşik (çapraz lig) takım gücü ve maç olasılık modeli (başlangıç Elo iskeleti).

Yerel lig maçları ile Şampiyonlar Ligi (CL), UEFA Avrupa Ligi (EL),
Konferans Ligi (CONF) ve FIFA Dünya Kulüpler Kupası (CWC) maçları tek bir
ortak küresel Elo havuzunda işlenir. Böylece takımların farklı ülkelerden
rakiplerle oynadığı maçlar güç puanlarını doğrudan birbirine bağlar.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from src.config import DOMESTIC_LEAGUE_CODES


@dataclass
class EloParams:
    base_rating: float = 1500.0
    k_factor: float = 20.0
    home_advantage: float = 65.0
    use_goal_diff: bool = True
    draw_param: float = 0.75  # Davidson beraberlik katsayısı (>0)
    include_international: bool = True
    comp_multipliers: dict[str, float] = field(
        default_factory=lambda: {
            "CL": 1.25,    # Şampiyonlar Ligi
            "EL": 1.10,    # UEFA Avrupa Ligi
            "CONF": 1.00,  # Konferans Ligi
            "CWC": 1.10,   # Dünya Kulüpler Kupası (tarafsız saha)
        }
    )


def _expected_score(rating_a: float, rating_b: float) -> float:
    return 1.0 / (1.0 + 10.0 ** ((rating_b - rating_a) / 400.0))


def _goal_diff_factor(goal_diff: int) -> float:
    gd = abs(goal_diff)
    if gd <= 1:
        return 1.0
    if gd == 2:
        return 1.5
    return (11.0 + gd) / 8.0


def predict_match_probabilities(
    home_rating: float,
    away_rating: float,
    home_advantage: float = 65.0,
    neutral_ground: bool = False,
    draw_param: float = 0.75,
) -> dict[str, float]:
    """Davidson tabanlı 3 yollu (Ev / Beraberlik / Deplasman) olasılık tahmini."""
    adv = 0.0 if neutral_ground else home_advantage
    diff = (home_rating + adv) - away_rating
    ratio = 10.0 ** max(min(diff / 400.0, 4.0), -4.0)
    sqrt_ratio = math.sqrt(ratio)
    draw_term = draw_param * sqrt_ratio

    denom = ratio + 1.0 + draw_term
    p_home = ratio / denom
    p_draw = draw_term / denom
    p_away = 1.0 / denom

    return {
        "home_win": p_home,
        "draw": p_draw,
        "away_win": p_away,
        "expected_diff": diff,
    }


def calculate_ratings(
    matches_df: pd.DataFrame,
    params: EloParams | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Tüm seçili lig + uluslararası maçlar üzerinde kronolojik birleşik Elo hesaplar.

    Döndürür:
        - ratings_df: Takım bazlı güncel küresel güç ve istatistik tablosu
        - history_df: Maç sonrası rating zaman serisi (grafik için)
        - metrics: İleriye dönük doğruluk testi (son %20 maç üzerinde)
    """
    if params is None:
        params = EloParams()

    if matches_df.empty:
        return pd.DataFrame(), pd.DataFrame(), {}

    df = matches_df.copy()
    if not params.include_international:
        df = df[df["league_code"].isin(DOMESTIC_LEAGUE_CODES)]

    df = df.sort_values(["match_date"]).reset_index(drop=True)

    # Küresel Elo puanları (tek kimlik: team_name)
    ratings: dict[str, float] = {}
    stats: dict[str, dict] = {}
    history_rows: list[dict] = []

    n_total = len(df)
    backtest_start = int(n_total * 0.8)
    bt_total = 0
    bt_correct = 0
    bt_brier_sum = 0.0
    bt_logloss_sum = 0.0

    for idx, row in enumerate(df.itertuples(index=False)):
        comp = row.league_code
        is_intl = comp not in DOMESTIC_LEAGUE_CODES
        home = row.home_team
        away = row.away_team
        hg = int(row.home_goals)
        ag = int(row.away_goals)

        rh = ratings.get(home, params.base_rating)
        ra = ratings.get(away, params.base_rating)

        for team_name in (home, away):
            if team_name not in stats:
                stats[team_name] = {
                    "team_name": team_name,
                    "league_code": comp if not is_intl else "INTL",
                    "country": row.country if not is_intl else "Diğer",
                    "league_name": row.league_name if not is_intl else "Uluslararası",
                    "is_domestic": not is_intl,
                    "matches_played": 0,
                    "intl_matches": 0,
                    "wins": 0,
                    "draws": 0,
                    "losses": 0,
                    "goals_for": 0,
                    "goals_against": 0,
                    "recent_form": [],
                    "last_match_date": "",
                }
            elif not is_intl and not stats[team_name]["is_domestic"]:
                # İlk kez yerel lig maçında görülen takımın ana ligini güncelle
                stats[team_name]["league_code"] = comp
                stats[team_name]["country"] = row.country
                stats[team_name]["league_name"] = row.league_name
                stats[team_name]["is_domestic"] = True

        # Dünya Kulüpler Kupası tarafsız saha kabul edilir
        eff_home_adv = 0.0 if comp == "CWC" else params.home_advantage
        comp_mult = params.comp_multipliers.get(comp, 1.0) if is_intl else 1.0

        # Son %20 maç üzerinde ileriye dönük tahmin testi (sızıntısız)
        if idx >= backtest_start:
            probs = predict_match_probabilities(
                rh, ra, home_advantage=eff_home_adv, draw_param=params.draw_param
            )
            actual = "H" if hg > ag else ("A" if ag > hg else "D")
            pred_label = max(
                (("H", probs["home_win"]), ("D", probs["draw"]), ("A", probs["away_win"])),
                key=lambda x: x[1],
            )[0]
            if pred_label == actual:
                bt_correct += 1
            y_h = 1.0 if actual == "H" else 0.0
            y_d = 1.0 if actual == "D" else 0.0
            y_a = 1.0 if actual == "A" else 0.0
            bt_brier_sum += (
                (probs["home_win"] - y_h) ** 2
                + (probs["draw"] - y_d) ** 2
                + (probs["away_win"] - y_a) ** 2
            )
            p_actual = max(
                probs["home_win"] if actual == "H" else (probs["draw"] if actual == "D" else probs["away_win"]),
                1e-9,
            )
            bt_logloss_sum += -math.log(p_actual)
            bt_total += 1

        # Gerçekleşen skor değeri (1 = Galibiyet, 0.5 = Beraberlik, 0 = Mağlubiyet)
        if hg > ag:
            sh, sa = 1.0, 0.0
            fh, fa = "G", "M"
            stats[home]["wins"] += 1
            stats[away]["losses"] += 1
        elif hg < ag:
            sh, sa = 0.0, 1.0
            fh, fa = "M", "G"
            stats[home]["losses"] += 1
            stats[away]["wins"] += 1
        else:
            sh, sa = 0.5, 0.5
            fh, fa = "B", "B"
            stats[home]["draws"] += 1
            stats[away]["draws"] += 1

        eh = _expected_score(rh + eff_home_adv, ra)
        ea = 1.0 - eh
        gd_mult = _goal_diff_factor(hg - ag) if params.use_goal_diff else 1.0
        effective_k = params.k_factor * comp_mult * gd_mult

        new_rh = rh + effective_k * (sh - eh)
        new_ra = ra + effective_k * (sa - ea)
        ratings[home] = new_rh
        ratings[away] = new_ra

        stats[home]["matches_played"] += 1
        stats[home]["goals_for"] += hg
        stats[home]["goals_against"] += ag
        stats[home]["recent_form"].append(fh)
        stats[home]["last_match_date"] = row.match_date
        if is_intl:
            stats[home]["intl_matches"] += 1

        stats[away]["matches_played"] += 1
        stats[away]["goals_for"] += ag
        stats[away]["goals_against"] += hg
        stats[away]["recent_form"].append(fa)
        stats[away]["last_match_date"] = row.match_date
        if is_intl:
            stats[away]["intl_matches"] += 1

        history_rows.append(
            {
                "match_date": row.match_date,
                "league_code": stats[home]["league_code"],
                "competition": comp,
                "team_name": home,
                "rating": new_rh,
            }
        )
        history_rows.append(
            {
                "match_date": row.match_date,
                "league_code": stats[away]["league_code"],
                "competition": comp,
                "team_name": away,
                "rating": new_ra,
            }
        )

    rating_records = []
    for team_name, st in stats.items():
        rating_records.append(
            {
                "team_name": st["team_name"],
                "league_code": st["league_code"],
                "country": st["country"],
                "league_name": st["league_name"],
                "rating": round(ratings[team_name], 1),
                "matches_played": st["matches_played"],
                "intl_matches": st["intl_matches"],
                "wins": st["wins"],
                "draws": st["draws"],
                "losses": st["losses"],
                "goals_for": st["goals_for"],
                "goals_against": st["goals_against"],
                "goal_diff": st["goals_for"] - st["goals_against"],
                "form_last5": "".join(st["recent_form"][-5:]),
                "last_match_date": st["last_match_date"],
            }
        )

    ratings_df = (
        pd.DataFrame(rating_records)
        .sort_values("rating", ascending=False)
        .reset_index(drop=True)
    )
    history_df = pd.DataFrame(history_rows)

    metrics = {}
    if bt_total > 0:
        metrics = {
            "backtest_matches": bt_total,
            "accuracy": bt_correct / bt_total,
            "brier_score": bt_brier_sum / bt_total,
            "log_loss": bt_logloss_sum / bt_total,
        }

    return ratings_df, history_df, metrics
