"""Prueba D16: roles con mezcla de recuentos (Dirichlet-multinomial + beta-binomiales + BN + normal).
Elige k con BIC, verosimilitud fuera de muestra (5 bloques) y estabilidad bootstrap; compara con el GMM."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import adjusted_rand_score as ari

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
from elsq.dmm import CountMixture, data_from_style, subset, comp_ll  # noqa: E402
from scipy.special import logsumexp  # noqa: E402

OUT = ROOT / "reports" / "roles"
t = pd.read_parquet(OUT / "style_table.parquet"); d = data_from_style(t); n = len(t)
gmm4 = pd.read_parquet(OUT / "gmm" / "roles_k4.parquet").rol.to_numpy()
KS = range(2, 10)
res = {"bic": {}, "cv_loglik_por_jugador": {}, "estabilidad_ARI": {}, "ARI_vs_GMM_k4": {}}

def heldout(m, dv):
    L = np.column_stack([comp_ll(dv, m.params_[j]) for j in range(m.k)]) + np.log(m.weights_)
    from elsq.dmm import const_terms
    return (logsumexp(L, axis=1) + const_terms(dv)).sum()

# Bloques por temporada-jugador mezclados al azar
fold = np.random.default_rng(1).integers(0, 5, n)
models = {}
for k in KS:
    m = CountMixture(k, n_init=8, random_state=0).fit(d, init_labels=gmm4 if k == 4 else None)
    models[k] = m
    res["bic"][k] = float(m.bic_)
    res["ARI_vs_GMM_k4"][k] = float(ari(gmm4, m.predict(d)))
    cv = 0.0
    for f in range(5):
        tr, va = np.where(fold != f)[0], np.where(fold == f)[0]
        mf = CountMixture(k, n_init=3, random_state=f).fit(subset(d, tr))
        cv += heldout(mf, subset(d, va))
    res["cv_loglik_por_jugador"][k] = float(cv / n)
    print(k, round(m.bic_), round(cv / n, 3), round(res["ARI_vs_GMM_k4"][k], 2), flush=True)

from concurrent.futures import ProcessPoolExecutor


def _boot(args):
    k, b, base = args
    i = np.random.default_rng(1000 + b).choice(n, n)
    mb = CountMixture(k, n_init=2, random_state=b).fit(subset(d, i))
    return ari(base, mb.predict(d))


with ProcessPoolExecutor() as ex:
    for k in range(3, 8):
        base = models[k].predict(d)
        a = list(ex.map(_boot, [(k, b, base) for b in range(30)]))
        res["estabilidad_ARI"][k] = {"ARI_media": float(np.mean(a)), "ARI_p10": float(np.percentile(a, 10))}
        print("estab", k, res["estabilidad_ARI"][k], flush=True)

(OUT / "seleccion_k_dmm.json").write_text(json.dumps(res, indent=2))
import pickle; pickle.dump(models, open(OUT / "dmm_models.pkl", "wb"))
