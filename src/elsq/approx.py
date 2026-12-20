"""Aproximación rápida del PAx bayesiano (D17), para la app cuando se cambian los filtros D3.

Mismo modelo que players.fit_hierarchical, pero con tau fijo (la media posterior de PyMC en
esa temporada) y la posterior de cada alpha_j aproximada por Laplace:

    alpha_j | datos ~ N(m_j, s_j^2),  m_j = moda,  1/s_j^2 = sum_i q_i(1 - q_i) + 1/tau^2

PAx_100(alpha) = 100 * media_i v_i (expit(z_i + alpha) - p_i) es creciente en alpha, así que
sus cuantiles son PAx_100(m ± 1,645 s) y su media se integra con Gauss-Hermite.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.special import expit, logit

Z90 = 1.6448536269514722
GH_X, GH_W = np.polynomial.hermite_e.hermegauss(21)      # nodos para E[f(X)], X ~ N(0,1)
GH_W = GH_W / GH_W.sum()


def season_offset(z: np.ndarray, y: np.ndarray, iters: int = 30) -> float:
    """c tal que sum expit(z + c) = sum y (D11)."""
    c = 0.0
    for _ in range(iters):
        q = expit(z + c)
        c += (y.sum() - q.sum()) / max((q * (1 - q)).sum(), 1e-12)
    return c


def laplace_pax(shots: pd.DataFrame, tau: float, recalibrate: bool = True) -> pd.DataFrame:
    """shots de UNA temporada con columnas ID_PLAYER, p_xp, made, value."""
    z = logit(shots["p_xp"].clip(1e-6, 1 - 1e-6).to_numpy())
    y = shots["made"].to_numpy(float)
    v = shots["value"].to_numpy(float)
    if recalibrate:
        z = z + season_offset(z, y)
    players, idx = np.unique(shots["ID_PLAYER"].to_numpy(), return_inverse=True)
    n = np.bincount(idx)
    a = np.zeros(len(players))
    for _ in range(30):                                       # Newton por jugador, vectorizado
        q = expit(z + a[idx])
        grad = np.bincount(idx, y - q) - a / tau**2
        hess = np.bincount(idx, q * (1 - q)) + 1 / tau**2
        step = grad / hess
        a += step
        if np.abs(step).max() < 1e-10:
            break
    q = expit(z + a[idx])
    s = 1 / np.sqrt(np.bincount(idx, q * (1 - q)) + 1 / tau**2)
    p = expit(z)

    def pax100(alpha):                                        # alpha: (jugadores,) o (jugadores, K)
        al = alpha[idx] if alpha.ndim == 1 else alpha[idx, :]
        pi, vi = (p, v) if alpha.ndim == 1 else (p[:, None], v[:, None])
        d = vi * (expit((z if alpha.ndim == 1 else z[:, None]) + al) - pi)
        if alpha.ndim == 1:
            return 100 * np.bincount(idx, d) / n
        return 100 * np.stack([np.bincount(idx, d[:, k]) for k in range(d.shape[1])], 1) / n[:, None]

    nodes = a[:, None] + s[:, None] * GH_X[None, :]
    out = pd.DataFrame({
        "ID_PLAYER": players, "tiros": n,
        "pts": np.bincount(idx, y * v), "xP": np.bincount(idx, p * v),
        "alpha_media": a, "alpha_sd": s,
        "PAx_100_bayes": pax100(nodes) @ GH_W,
        "PAx_100_lo90": pax100(a - Z90 * s), "PAx_100_hi90": pax100(a + Z90 * s),
    })
    out["PAx_100"] = 100 * (out.pts - out.xP) / out.tiros
    out["xP_por_tiro"] = out.xP / out.tiros
    return out
