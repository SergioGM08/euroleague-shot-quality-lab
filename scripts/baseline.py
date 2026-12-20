"""Entrena la referencia por zonas y la logística; evalúa en 2025-26."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.models import (TEST_SEASON, TRAIN_SEASONS, ZoneModel, calibration_table,  # noqa: E402
                         logistic_baseline, metrics, prepare)

df = prepare(pd.read_parquet(ROOT / "data" / "processed" / "features.parquet"))
tr, te = df[df.Season.isin(TRAIN_SEASONS)], df[df.Season == TEST_SEASON]
y_tr, y_te = tr["made"].to_numpy(), te["made"].to_numpy()

res = {"n_train": len(tr), "n_test": len(te), "acierto_medio_test": float(y_te.mean())}
const = np.full(len(te), y_tr.mean())
res["constante"] = metrics(y_te, const)
zone = ZoneModel().fit(tr)
p_zone = zone.predict_proba(te)
res["zonas"] = metrics(y_te, p_zone)
logit = logistic_baseline().fit(tr, y_tr)
p_log = logit.predict_proba(te)[:, 1]
res["logistica"] = metrics(y_te, p_log)
# ablación: solo geometría, para medir cuánto aporta el contexto del play-by-play
from sklearn.compose import ColumnTransformer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import SplineTransformer  # noqa: E402
geo = Pipeline([("pre", ColumnTransformer([("spl", SplineTransformer(n_knots=8), ["dist_cm", "abs_angle"]),
                                           ("lin", "passthrough", ["is_three"])])),
                ("clf", LogisticRegression(max_iter=2000))]).fit(tr, y_tr)
res["logistica_solo_geometria"] = metrics(y_te, geo.predict_proba(te)[:, 1])
# efecto de cada marca de contexto: cociente de odds (exp del coeficiente, variables estandarizadas)
names = logit.named_steps["pre"].get_feature_names_out()
coef = dict(zip(names, logit.named_steps["clf"].coef_[0]))
res["odds_ratio_por_1_desv_tipica"] = {k.split("__")[1]: round(float(np.exp(v)), 3)
                                       for k, v in coef.items() if k.startswith(("lin__", "cat__"))}
# misma comparación sin tiros de bocina ni de medio campo (interruptor D3)
mask = (te.is_buzzer == 0) & (te.is_heave == 0)
res["logistica_sin_bocina_ni_medio_campo"] = metrics(y_te[mask], p_log[mask])
res["zonas_sin_bocina_ni_medio_campo"] = metrics(y_te[mask], p_zone[mask])

out = ROOT / "reports"
cal = {k: calibration_table(y_te, p) for k, p in [("Zonas", p_zone), ("Logística", p_log)]}
for k, t in cal.items():
    res[f"calibracion_{k}"] = t.assign(b=t.b.astype(str)).round(4).to_dict("records")
(out / "baseline_E2025.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))

fig, ax = plt.subplots(figsize=(5.5, 5.5), dpi=200)
ax.plot([0, 1], [0, 1], color="#c2c2c2", lw=1.5, zorder=1)
for (k, t), c in zip(cal.items(), ["#84b9f3", "#1b64be"]):
    t = t[t.n >= 50]
    ax.plot(t.p_media, t.acierto_real, "-o", color=c, lw=2, ms=6, label=k, zorder=2,
            markeredgecolor="white", markeredgewidth=1.5)
ax.set_xlabel("Probabilidad que da el modelo"); ax.set_ylabel("Proporción de tiros que entran")
ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.grid(color="#eeeeee"); ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(frameon=False, loc="upper left")
n_txt = f"{len(te):,}".replace(",", ".")
ax.set_title(f"Calibración en el test: temporada 2025-26, {n_txt} tiros", loc="left", fontsize=10)
fig.tight_layout(); fig.savefig(out / "figures" / "calibracion_baseline_E2025.png", facecolor="white")
print(json.dumps({k: v for k, v in res.items() if not k.startswith("calibracion")}, indent=2, ensure_ascii=False))
