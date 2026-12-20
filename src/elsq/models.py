"""Modelos de probabilidad de acierto: referencia por zonas y baseline logístico."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer, StandardScaler

TRAIN_SEASONS = [s for s in range(2015, 2025) if s != 2019]  # D1, D6
TEST_SEASON = 2025

SPLINE_COLS = ["dist_cm", "abs_angle", "sec_in_poss", "sec_left_period"]
# is_second_chance no entra: es idéntica a poss_start == "OREB" (colinealidad perfecta)
LINEAR_COLS = ["is_three", "is_transition", "is_buzzer", "is_heave",
               "is_garbage", "score_diff_c"]
CAT_COLS = ["poss_start", "Phase"]


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["abs_angle"] = df["angle_deg"].abs()                     # simetría izquierda/derecha
    df["sec_in_poss"] = df["sec_in_poss"].clip(upper=35)
    df["dist_cm"] = df["dist_cm"].clip(upper=1500)
    df["score_diff_c"] = df["score_diff"].clip(-25, 25)
    return df


class ZoneModel:
    """Referencia ingenua: p = % de acierto histórico de la zona (y tipo de tiro)."""

    def fit(self, df):
        g = df.groupby(["ZONE", "is_three"])["made"]
        self.table_ = (g.sum() + 1) / (g.count() + 2)   # suavizado de Laplace
        self.default_ = df["made"].mean()
        return self

    def predict_proba(self, df):
        idx = pd.MultiIndex.from_frame(df[["ZONE", "is_three"]])
        return self.table_.reindex(idx).fillna(self.default_).to_numpy()


def logistic_baseline() -> Pipeline:
    pre = ColumnTransformer([
        ("spl", SplineTransformer(n_knots=8, degree=3), SPLINE_COLS),
        ("lin", StandardScaler(), LINEAR_COLS),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_COLS),
    ])
    return Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=2000))])


def metrics(y: np.ndarray, p: np.ndarray) -> dict:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    ll = -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
    return {"log_loss": float(ll), "brier": float(np.mean((p - y) ** 2))}


def calibration_table(y, p, bins=np.linspace(0, 1, 21)) -> pd.DataFrame:
    b = pd.cut(p, bins, include_lowest=True)
    t = pd.DataFrame({"y": y, "p": p, "b": b}).groupby("b", observed=True)
    return t.agg(p_media=("p", "mean"), acierto_real=("y", "mean"), n=("y", "size")).reset_index()
