"""Métricas por jugador: xP medio, PAx y modelo jerárquico bayesiano (shrinkage)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.special import expit, logit


def season_offset(p: np.ndarray, y: np.ndarray, iters: int = 20) -> float:
    """c tal que sum expit(logit p + c) = sum y (calibración global de la temporada, D11)."""
    z, c = logit(np.clip(p, 1e-6, 1 - 1e-6)), 0.0
    for _ in range(iters):
        q = expit(z + c)
        c += (y.sum() - q.sum()) / (q * (1 - q)).sum()   # Newton en una dimensión
    return c


def add_season_adjusted_xp(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["p_adj"] = np.nan
    for s, g in df.groupby("Season"):
        c = season_offset(g["p_xp"].to_numpy(), g["made"].to_numpy(float))
        df.loc[g.index, "p_adj"] = expit(logit(g["p_xp"].clip(1e-6, 1 - 1e-6)) + c)
        df.loc[g.index, "season_offset"] = c
    df["xP_adj"] = df["p_adj"] * df["value"]
    return df


def player_table(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["Season", "ID_PLAYER"])
    t = g.agg(jugador=("PLAYER", "first"), equipo=("TEAM", lambda s: "/".join(sorted(set(s)))),
              tiros=("made", "size"), pts=("pts", "sum"), xP=("xP_adj", "sum"),
              triples=("is_three", "mean")).reset_index()
    t["xP_por_tiro"] = t["xP"] / t["tiros"]              # calidad media de sus tiros (selección)
    t["PAx"] = t["pts"] - t["xP"]                        # puntos sobre lo esperado (bruto)
    t["PAx_100"] = 100 * t["PAx"] / t["tiros"]           # por cada 100 tiros
    return t


def fit_hierarchical(g: pd.DataFrame, draws: int = 1000, tune: int = 1000, chains: int = 4, seed: int = 0):
    """logit q_i = logit p_i + alpha_j,  alpha_j ~ N(0, tau^2),  tau ~ HalfNormal(0.5)."""
    import pymc as pm
    players, idx = np.unique(g["ID_PLAYER"].to_numpy(), return_inverse=True)
    off = logit(g["p_adj"].clip(1e-6, 1 - 1e-6).to_numpy())
    with pm.Model() as model:
        tau = pm.HalfNormal("tau", 0.5)
        z = pm.Normal("z", 0, 1, shape=len(players))        # parametrización no centrada
        alpha = pm.Deterministic("alpha", z * tau)
        pm.Bernoulli("y", logit_p=off + alpha[idx], observed=g["made"].to_numpy())
        idata = pm.sample(draws=draws, tune=tune, chains=chains, random_seed=seed,
                          progressbar=False, compute_convergence_checks=True)
    return players, idx, idata


def summarize_alpha(g, players, idx, idata) -> pd.DataFrame:
    import arviz as az
    a = idata.posterior["alpha"].stack(s=("chain", "draw")).values      # (jugadores, muestras)
    summ = az.summary(idata, var_names=["alpha"])
    off = logit(g["p_adj"].clip(1e-6, 1 - 1e-6).to_numpy())
    v = g["value"].to_numpy()
    # PAx por 100 tiros implícito en cada muestra posterior: media de v*(q - p) en sus tiros
    base = expit(off)
    rows = []
    for j, pid in enumerate(players):
        m = idx == j
        q = expit(off[m][:, None] + a[j][None, :])
        pax100 = 100 * (v[m][:, None] * (q - base[m][:, None])).mean(0)
        rows.append({"ID_PLAYER": pid, "alpha_media": a[j].mean(), "PAx_100_bayes": pax100.mean(),
                     "PAx_100_lo90": np.percentile(pax100, 5), "PAx_100_hi90": np.percentile(pax100, 95),
                     "prob_positivo": (a[j] > 0).mean(),
                     "r_hat": summ["r_hat"].iloc[j], "ess_bulk": summ["ess_bulk"].iloc[j]})
    return pd.DataFrame(rows)
