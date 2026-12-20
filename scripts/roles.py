"""Clustering de roles por estilo: CLR + estandarización + PCA + GMM; k por BIC y estabilidad."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.style import ZONES, clr_league, estimate_strength  # noqa: E402

OUT = ROOT / "reports" / "roles"
t = pd.read_parquet(OUT / "style_table.parquet")
OTHER = ["pct_asistidas", "ft_por_tiro", "pct_transicion", "pct_segunda", "seg_posesion"]
CNT = t[[f"n_{z}" for z in ZONES]].to_numpy(float)
A = estimate_strength(CNT)
Z = clr_league(CNT, A)
O = t[OTHER].to_numpy(float).copy()
O[:, 1] = np.log1p(O[:, 1])
X = StandardScaler().fit_transform(np.column_stack([Z, O]))
names = [f"clr_{z}" for z in ZONES] + OTHER

pca = PCA().fit(X)
res = {"fuerza_prior_a": round(A, 2), "n_jugador_temporada": len(t), "varianza_explicada": pca.explained_variance_ratio_.round(3).tolist()}
k_pca = int(np.searchsorted(np.cumsum(pca.explained_variance_ratio_), 0.90) + 1)
res["componentes_90pct"] = k_pca
load = pd.DataFrame(pca.components_[:3].T, index=names, columns=["PC1", "PC2", "PC3"]).round(2)
res["cargas"] = load.to_dict()
P = PCA(k_pca).fit_transform(X)

bic = {}
for cov in ("full", "diag"):
    for k in range(2, 13):
        g = GaussianMixture(k, covariance_type=cov, n_init=5, random_state=0).fit(P)
        bic[f"{cov}_{k}"] = float(g.bic(P))
res["bic"] = bic

rng = np.random.default_rng(0)
stab = {}
for k in range(4, 11):
    base = GaussianMixture(k, covariance_type="full", n_init=5, random_state=0).fit(P).predict(P)
    aris = []
    for b in range(30):
        i = rng.choice(len(P), len(P), replace=True)
        g = GaussianMixture(k, covariance_type="full", n_init=2, random_state=b).fit(P[i])
        aris.append(adjusted_rand_score(base, g.predict(P)))
    stab[k] = {"ARI_media": float(np.mean(aris)), "ARI_p10": float(np.percentile(aris, 10))}
res["estabilidad_ARI"] = stab
(OUT / "seleccion_k.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
print(json.dumps({k: v for k, v in res.items() if k != "cargas"}, indent=1))
print(load)
