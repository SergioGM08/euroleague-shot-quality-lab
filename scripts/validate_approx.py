"""Compara la aproximación de Laplace (D17) con el PAx bayesiano oficial de PyMC, con todos los tiros.

Salida: reports/app/validacion_aproximacion.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.approx import laplace_pax  # noqa: E402

shots = pd.read_parquet(ROOT / "data" / "processed" / "shots_xp.parquet",
                        columns=["Season", "ID_PLAYER", "p_xp", "made", "value"])
res, allrows = {}, []
for s, g in shots.groupby("Season"):
    off = pd.read_parquet(ROOT / "reports" / "players" / f"players_E{s}.parquet")
    ap = laplace_pax(g, float(off.tau.iat[0])).merge(off, on="ID_PLAYER", suffixes=("_ap", ""))
    m = ap[ap.tiros >= 100]
    d = {k: float(np.abs(m[f"{k}_ap"] - m[k]).max()) for k in ["PAx_100_bayes", "PAx_100_lo90", "PAx_100_hi90"]}
    d["corr_media"] = float(np.corrcoef(m["PAx_100_bayes_ap"], m["PAx_100_bayes"])[0, 1])
    d["dif_media_abs_media"] = float(np.abs(m["PAx_100_bayes_ap"] - m["PAx_100_bayes"]).mean())
    res[int(s)] = {k: round(v, 4) for k, v in d.items()}
    allrows.append(m)
a = pd.concat(allrows)
res["global_100_tiros"] = {
    "n": int(len(a)),
    "dif_abs_media_PAx100": round(float(np.abs(a.PAx_100_bayes_ap - a.PAx_100_bayes).mean()), 4),
    "dif_abs_p99_PAx100": round(float(np.abs(a.PAx_100_bayes_ap - a.PAx_100_bayes).quantile(.99)), 4),
    "dif_abs_max_PAx100": round(float(np.abs(a.PAx_100_bayes_ap - a.PAx_100_bayes).max()), 4),
    "dif_abs_media_lo90": round(float(np.abs(a.PAx_100_lo90_ap - a.PAx_100_lo90).mean()), 4),
    "dif_abs_media_hi90": round(float(np.abs(a.PAx_100_hi90_ap - a.PAx_100_hi90).mean()), 4),
    "spearman_ranking": round(float(a.groupby("Season").apply(
        lambda g: g.PAx_100_bayes_ap.rank().corr(g.PAx_100_bayes.rank())).min()), 4),
}
(ROOT / "reports" / "app").mkdir(parents=True, exist_ok=True)
(ROOT / "reports" / "app" / "validacion_aproximacion.json").write_text(json.dumps(res, indent=2))
print(json.dumps(res["global_100_tiros"], indent=2))
