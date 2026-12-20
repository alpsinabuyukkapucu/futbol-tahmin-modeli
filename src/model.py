"""Modüler takım gücü ve maç olasılık modeli (başlangıç Elo iskeleti).

Kendi eski takım gücü formülünüzü eklemek için `calculate_ratings` ve
`predict_match` fonksiyonlarını doğrudan güncelleyebilir veya yeni bir sınıf
ekleyebilirsiniz.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd


@dataclass
class EloParams:
    base_rating: float = 1500.0
    k_factor: float = 20.0
    home_advantage: float = 65.0
    use_goal_diff: bool = True
    draw_param: float = 0.75  # Davidson beraberlik katsayısı (>0)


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
    # 10^(diff/400) oranını taşmaya karşı sınırla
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
    """Verilen maç DataFrame'i üzerinden kronolojik Elo gücü hesaplar.

    Döndürür:
        - ratings_df: Takım bazlı güncel güç ve istatistik tablosu
        - history_df: Maç sonrası rating zaman serisi (grafik için)
        - metrics: Basit backtest doğruluk özeti (son 20% maç üzerinde)
    """
    if params is None:
        params = EloParams()

    if matches_df.empty:
        return pd.DataFrame(), pd.DataFrame(), {}

    df = matches_df.sort_values(["match_date"]).reset_index(drop=True)

    ratings: dict[tuple[str, str], float] = {}
    stats: dict[tuple[str, str], dict] = {}
    history_rows: list[dict] = []

    n_total = len(df)
    backtest_start = int(n_total * 0.8)
    bt_total = 0
    bt_correct = 0
    bt_brier_sum = 0.0
    bt_logloss_sum = 0.0

    for idx, row in enumerate(df.itertuples(index=False)):
        lg = row.league_code
        home = row.home_team
        away = row.away_team
        hg = int(row.home_goals)
        ag = int(row.away_goals)

        hk = (lg, home)
        ak = (lg, away)

        rh = ratings.get(hk, params.base_rating)
        ra = ratings.get(ak, params.base_rating)

        for key, team_name in ((hk, home), (ak, away)):
            if key not in stats:
                stats[key] = {
                    "team_name": team_name,
                    "league_code": lg,
                    "country": row.country,
                    "league_name": row.league_name,
                    "matches_played": 0,
                    "wins": 0,
                    "draws": 0,
                    "losses": 0,
                    "goals_for": 0,
                    "goals_against": 0,
                    "recent_form": [],
                    "last_match_date": "",
                }

        # Son %20 maç üzerinde ileriye dönük tahmin testi (sızıntısız)
        if idx >= backtest_start:
            probs = predict_match_probabilities(
                rh, ra, home_advantage=params.home_advantage, draw_param=params.draw_param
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

        # Gerçekleşen skor değeri
        if hg > ag:
            sh, sa = 1.0, 0.0
            fh, fa = "G", "M"
            stats[hk]["wins"] += 1
            stats[ak]["losses"] += 1
        elif hg < ag:
            sh, sa = 0.0, 1.0
            fh, fa = "M", "G"
            stats[hk]["losses"] += 1
            stats[ak]["wins"] += 1
        else:
            sh, sa = 0.5, 0.5
            fh, fa = "B", "B"
            stats[hk]["draws"] += 1
            stats[ak]["draws"] += 1

        eh = _expected_score(rh + params.home_advantage, ra)
        ea = 1.0 - eh
        mult = _goal_diff_factor(hg - ag) if params.use_goal_diff else 1.0
        delta_h = params.k_factor * mult * (sh - eh)
        delta_a = params.k_factor * mult * (sa - ea)

        new_rh = rh + delta_h
        new_ra = ra + delta_a
        ratings[hk] = new_rh
        ratings[ak] = new_ra

        stats[hk]["matches_played"] += 1
        stats[hk]["goals_for"] += hg
        stats[hk]["goals_against"] += ag
        stats[hk]["recent_form"].append(fh)
        stats[hk]["last_match_date"] = row.match_date

        stats[ak]["matches_played"] += 1
        stats[ak]["goals_for"] += ag
        stats[ak]["goals_against"] += hg
        stats[ak]["recent_form"].append(fa)
        stats[ak]["last_match_date"] = row.match_date

        history_rows.append(
            {
                "match_date": row.match_date,
                "league_code": lg,
                "team_name": home,
                "rating": new_rh,
            }
        )
        history_rows.append(
            {
                "match_date": row.match_date,
                "league_code": lg,
                "team_name": away,
                "rating": new_ra,
            }
        )

    rating_records = []
    for key, st in stats.items():
        rating_records.append(
            {
                "team_name": st["team_name"],
                "league_code": st["league_code"],
                "country": st["country"],
                "league_name": st["league_name"],
                "rating": round(ratings[key], 1),
                "matches_played": st["matches_played"],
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
