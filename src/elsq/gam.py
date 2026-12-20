"""GAM logístico con P-splines, ajustado por IRLS penalizado (implementación propia).

Modelo:
    logit p = b0 + f(d, |theta|) + g1(sec_in_poss) + g2(sec_left_period) + g3(score_diff) + beta' z

- f es una superficie: producto tensorial de B-splines en distancia y ángulo.
- g_k son curvas: B-splines en una variable.
- z son variables binarias y categóricas (efectos lineales).

Suavidad (P-splines de Eilers y Marx): se penaliza la segunda diferencia de los
coeficientes vecinos, lam * ||D2 beta||^2. Con lam = 0 la curva es libre; con lam -> inf
tiende a una recta. Se ajusta minimizando
    -loglik(beta) + 1/2 beta' S beta,   S = suma de lam_k D_k' D_k
con Newton-Raphson (IRLS):  beta <- (X'WX + S)^-1 X'W z,  W = p(1-p),  z = eta + (y-p)/W.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.interpolate import BSpline


def bspline_basis(x: np.ndarray, lo: float, hi: float, n_basis: int, degree: int = 3) -> np.ndarray:
    n_inner = n_basis - degree + 1
    inner = np.linspace(lo, hi, n_inner)
    step = inner[1] - inner[0]
    knots = np.r_[lo - step * np.arange(degree, 0, -1), inner, hi + step * np.arange(1, degree + 1)]
    xc = np.clip(x, lo, hi - 1e-9)
    return BSpline.design_matrix(xc, knots, degree).toarray()[:, :n_basis]


def diff_penalty(k: int, order: int = 2) -> np.ndarray:
    D = np.diff(np.eye(k), n=order, axis=0)
    return D.T @ D


SMOOTH_1D = {  # variable: (mín, máx, nº de bases)
    "sec_in_poss": (0, 35, 8),
    "sec_left_period": (0, 600, 8),
    "score_diff_c": (-25, 25, 6),
}
SURFACE = {"dist_cm": (0, 1000, 20), "abs_angle": (0, 180, 8)}  # 20 bases: ~50 cm por nodo cerca del aro
LINEAR = ["is_three", "is_transition", "is_buzzer", "is_heave", "is_garbage"]
CATEG = {"poss_start": ["DREB", "OREB", "STEAL", "TO", "FT", "PERIOD"],   # base: MADE
         "Phase": ["playoff", "final_four"]}                             # base: regular


class PSplineGAM:
    def __init__(self, lam_surface: float = 3.0, lam_curve: float = 100.0, max_iter: int = 30):
        self.lam_surface, self.lam_curve, self.max_iter = lam_surface, lam_curve, max_iter

    # --- matriz de diseño y penalización -------------------------------------------------
    def _design(self, df: pd.DataFrame):
        # sin columna de intercepto: las bases del producto tensorial suman 1 en cada fila,
        # así que la superficie ya contiene la constante (incluirla haría X singular)
        blocks, pens, self.slices_ = [], [], {}
        col = 0
        (dn, (dlo, dhi, dk)), (an, (alo, ahi, ak)) = SURFACE.items()
        Bd = bspline_basis(df[dn].to_numpy(float), dlo, dhi, dk)
        Ba = bspline_basis(df[an].to_numpy(float), alo, ahi, ak)
        T = (Bd[:, :, None] * Ba[:, None, :]).reshape(len(df), dk * ak)    # producto tensorial
        Pd, Pa = diff_penalty(dk), diff_penalty(ak)
        P2 = np.kron(Pd, np.eye(ak)) + np.kron(np.eye(dk), Pa)              # suavidad en ambas direcciones
        blocks.append(T); pens.append(self.lam_surface * P2)
        self.slices_["surface"] = slice(col, col + dk * ak); col += dk * ak
        for v, (lo, hi, k) in SMOOTH_1D.items():
            B = bspline_basis(df[v].to_numpy(float), lo, hi, k)
            B = B - self.center_.get(v, B.mean(0)) if hasattr(self, "center_") else B
            blocks.append(B); pens.append(self.lam_curve * diff_penalty(k))
            self.slices_[v] = slice(col, col + k); col += k
        Z = [df[LINEAR].to_numpy(float)]
        for c, levels in CATEG.items():
            Z.append(np.column_stack([(df[c] == l).to_numpy(float) for l in levels]))
        Z = np.column_stack(Z)
        blocks.append(Z); pens.append(np.eye(Z.shape[1]) * 1e-4)   # casi sin penalizar
        self.slices_["linear"] = slice(col, col + Z.shape[1])
        X = np.column_stack(blocks)
        # las curvas centradas tienen una dirección redundante (sus columnas suman 0);
        # un ridge mínimo la fija sin afectar a las predicciones
        S = sparse.block_diag(pens).toarray() + 1e-4 * np.eye(X.shape[1])
        return X, S

    def fit(self, df: pd.DataFrame, y: np.ndarray):
        # centrado de las curvas 1D para que el intercepto sea identificable
        self.center_ = {}
        for v, (lo, hi, k) in SMOOTH_1D.items():
            self.center_[v] = bspline_basis(df[v].to_numpy(float), lo, hi, k).mean(0)
        X, S = self._design(df)
        beta = np.zeros(X.shape[1])
        beta[self.slices_["surface"]] = np.log(y.mean() / (1 - y.mean()))
        for it in range(self.max_iter):
            eta = X @ beta
            p = 1 / (1 + np.exp(-eta))
            w = np.clip(p * (1 - p), 1e-6, None)
            H = X.T @ (X * w[:, None]) + S
            g = X.T @ (y - p) - S @ beta
            step = np.linalg.solve(H, g)
            beta += step
            if np.max(np.abs(step)) < 1e-5:
                break
        self.beta_, self.n_iter_ = beta, it + 1
        # grados de libertad efectivos: traza de (X'WX + S)^-1 X'WX
        XtWX = H - S
        self.edf_ = float(np.trace(np.linalg.solve(H, XtWX)))
        return self

    def decision_function(self, df):
        X, _ = self._design(df)
        return X @ self.beta_

    def predict_proba(self, df):
        return 1 / (1 + np.exp(-self.decision_function(df)))
