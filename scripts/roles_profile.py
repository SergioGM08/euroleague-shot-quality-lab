"""Ajusta el GMM final y describe cada rol (perfil medio y jugadores más típicos)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import os
from elsq.style import ZONES, clr_league, estimate_strength  # noqa: E402

K = int(sys.argv[1]) if len(sys.argv) > 1 else 5
OUT = ROOT / "reports" / "roles"
t = pd.read_parquet(OUT / "style_table.parquet")
OTHER = ["pct_asistidas", "ft_por_tiro", "pct_transicion", "pct_segunda", "seg_posesion"]
CNT = t[[f"n_{z}" for z in ZONES]].to_numpy(float)
PRIOR = os.environ.get("PRIOR", "eb")  # "eb" = Bayes empírico (D14) o un número fijo
A = estimate_strength(CNT) if PRIOR == "eb" else float(PRIOR)
TAG = "" if PRIOR == "eb" else f"_a{PRIOR}"
print(f"Fuerza del prior a = {A:.1f}")
Z = clr_league(CNT, A)
O = t[OTHER].to_numpy(float).copy(); O[:, 1] = np.log1p(O[:, 1])
X = StandardScaler().fit_transform(np.column_stack([Z, O]))
pca = PCA(7).fit(X); P = pca.transform(X)
g = GaussianMixture(K, covariance_type="full", n_init=10, random_state=0).fit(P)
R = g.predict_proba(P)
t["rol"] = R.argmax(1)
t["prob_rol"] = R.max(1)
for k in range(K):
    t[f"p_rol_{k}"] = R[:, k]
t["PC1"], t["PC2"], t["PC3"] = P[:, 0], P[:, 1], P[:, 2]
sh = t[[f"n_{z}" for z in ZONES]].div(t.tiros, axis=0)
sh.columns = ZONES
sh["triple_esq"] = sh.triple_esq_der + sh.triple_esq_izq
sh["triple_45"] = sh.triple_45_der + sh.triple_45_izq
prof = pd.concat([sh[["aro", "zona", "media", "triple_esq", "triple_45", "triple_frontal"]], t[OTHER]], axis=1)
prof["rol"] = t.rol
summary = prof.groupby("rol").mean().round(3)
summary["n"] = t.groupby("rol").size()
summary["prob_media"] = t.groupby("rol").prob_rol.mean().round(2)
print(summary.T.to_string())
print("\nLiga:", prof.drop(columns="rol").mean().round(3).to_dict())
for k in range(K):
    tip = t[(t.rol == k) & (t.Season >= 2023)].sort_values(["prob_rol", "tiros"], ascending=False).head(8)
    print(f"\nRol {k}:", ", ".join(f"{r.jugador.split(',')[0].title()} ({r.Season % 100}/{(r.Season + 1) % 100}, {r.prob_rol:.2f})" for r in tip.itertuples()))
t.to_parquet(OUT / f"roles_k{K}{TAG}.parquet", index=False)
summary.to_csv(OUT / f"perfil_roles_k{K}{TAG}.csv")
