"""Fase de jugadores: PAx bruto, shrinkage bayesiano por temporada (MCMC) y test de suerte.

Guarda un fichero por temporada en reports/players/ (reanudable) y un resumen conjunto.
"""
import json
import os
import sys
from pathlib import Path

import arviz as az
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.players import (add_season_adjusted_xp, fit_hierarchical, player_table,  # noqa: E402
                          summarize_alpha)

OUT = ROOT / "reports" / "players"
OUT.mkdir(parents=True, exist_ok=True)
B = 10_000
rng = np.random.default_rng(2026)

df = add_season_adjusted_xp(pd.read_parquet(ROOT / "data" / "processed" / "shots_xp.parquet"))
seasons = [int(s) for s in sys.argv[1:]] or sorted(df.Season.unique())
for s in seasons:
    f = OUT / f"players_E{s}.parquet"
    if f.exists():
        continue
    g = df[df.Season == s].reset_index(drop=True)
    pl, idx, idata = fit_hierarchical(g, draws=int(os.environ.get("DRAWS", 1000)), tune=int(os.environ.get("TUNE", 1000)))
    t = player_table(g).merge(summarize_alpha(g, pl, idx, idata), on="ID_PLAYER")
    # test de talento o suerte (sección 5.1): nula Y_i ~ Bernoulli(p_i) con el xP ajustado
    pv = {}
    for pid, h in g.groupby("ID_PLAYER"):
        p, v = h["p_adj"].to_numpy(), h["value"].to_numpy()
        obs = (h["pts"] - h["xP_adj"]).sum()
        sims = ((rng.random((B, len(p))) < p) * v).sum(1) - (p * v).sum()
        pv[pid] = (1 + (sims >= obs).sum()) / (B + 1)
    t["p_valor_suerte"] = t["ID_PLAYER"].map(pv)
    # Benjamini-Hochberg (FDR 10 %) entre jugadores con al menos 100 tiros
    q = t.loc[t.tiros >= 100, "p_valor_suerte"].sort_values()
    m = len(q)
    thr = (np.arange(1, m + 1) / m) * 0.10
    ok = q.to_numpy() <= thr
    k = np.max(np.where(ok)[0]) + 1 if ok.any() else 0
    t["talento_BH10"] = t["ID_PLAYER"].isin(q.index[:k].map(t["ID_PLAYER"]))
    t["tau"] = float(idata.posterior["tau"].mean())
    t["tau_rhat"] = float(az.summary(idata, var_names=["tau"])["r_hat"].iloc[0])
    t.to_parquet(f, index=False)
    print(s, "jugadores", len(t), "tau", round(t.tau.iat[0], 3), "rhat_max", t.r_hat.max(),
          "ess_min", int(t.ess_bulk.min()), "talento_BH", int(t.talento_BH10.sum()), flush=True)
