"""Comparación final en la validación (2025-26): logística, GAM y LightGBM (D8, D9).

Entrena con 2015-16 a 2024-25 (sin 2019-20) usando los hiperparámetros elegidos en
scripts/tune.py, evalúa en 2025-26 y estima con bootstrap por partidos el intervalo
de la diferencia relativa de log-loss.
"""
import json
import sys
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.court import draw_court  # noqa: E402
from elsq.gam import PSplineGAM  # noqa: E402
from elsq.models import (TEST_SEASON, TRAIN_SEASONS, calibration_table, logistic_baseline,  # noqa: E402
                         metrics, prepare)

LGB_FEATS = ["dist_cm", "abs_angle", "COORD_X", "COORD_Y", "is_three", "sec_in_poss", "sec_left_period",
             "score_diff_c", "is_transition", "is_buzzer", "is_heave", "is_garbage", "poss_start", "Phase", "PERIOD"]
LGB_PARAMS = dict(objective="binary", num_leaves=15, learning_rate=0.05, min_child_samples=50,
                  feature_fraction=0.9, bagging_fraction=0.8, bagging_freq=1, verbose=-1, seed=0)
LGB_TREES = 166
B = 1000
rng = np.random.default_rng(2026)

df = prepare(pd.read_parquet(ROOT / "data" / "processed" / "features.parquet"))
for c in ("poss_start", "Phase"):
    df[c] = df[c].astype("category")
tr, va = df[df.Season.isin(TRAIN_SEASONS)], df[df.Season == TEST_SEASON]
ytr, yva = tr.made.to_numpy(float), va.made.to_numpy(float)

P = {}
P["Logística"] = logistic_baseline().fit(tr.astype({"poss_start": str, "Phase": str}), ytr).predict_proba(
    va.astype({"poss_start": str, "Phase": str}))[:, 1]
gam = PSplineGAM().fit(tr, ytr)
P["GAM"] = gam.predict_proba(va)
booster = lgb.train(LGB_PARAMS, lgb.Dataset(tr[LGB_FEATS], ytr), LGB_TREES)
P["LightGBM"] = booster.predict(va[LGB_FEATS])

res = {"n_train": len(tr), "n_val": len(va), "gam_edf": gam.edf_}
for k, p in P.items():
    res[k] = metrics(yva, p)

# bootstrap por partidos (D9, sección 5.2 de la metodología)
def game_losses(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    ll = -(yva * np.log(p) + (1 - yva) * np.log(1 - p))
    return pd.Series(ll).groupby(va.Gamecode.to_numpy()).sum()

L = {k: game_losses(p) for k, p in P.items()}
games = L["GAM"].index.to_numpy()
boot = {"GAM_vs_LightGBM": [], "GAM_vs_Logistica": []}
for _ in range(B):
    g = rng.choice(games, size=len(games), replace=True)
    lg, lb, ll = L["GAM"].loc[g].sum(), L["LightGBM"].loc[g].sum(), L["Logística"].loc[g].sum()
    boot["GAM_vs_LightGBM"].append((lg - lb) / lb)
    boot["GAM_vs_Logistica"].append((lg - ll) / ll)
for k, v in boot.items():
    v = np.array(v)
    res[f"boot_{k}"] = {"media_%": 100 * v.mean(), "ic95_%": [100 * np.percentile(v, 2.5), 100 * np.percentile(v, 97.5)]}
ub = res["boot_GAM_vs_LightGBM"]["ic95_%"][1]
res["regla_D8"] = ("GAM" if ub < 1.0 else "LightGBM") + f" (extremo superior del IC95 = {ub:.2f} %, umbral 1 %)"

cal = {k: calibration_table(yva, p) for k, p in P.items()}
for k, t in cal.items():
    res[f"calibracion_{k}"] = t.assign(b=t.b.astype(str)).round(4).to_dict("records")
(ROOT / "reports" / "comparacion_modelos_E2025.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))

# figura 1: calibración de los tres modelos
fig, ax = plt.subplots(figsize=(5.8, 5.8), dpi=200)
ax.plot([0, 1], [0, 1], color="#c2c2c2", lw=1.5, zorder=1)
for (k, t), c in zip(cal.items(), ["#84b9f3", "#1b64be", "#f2a600"]):
    t = t[t.n >= 50]
    ax.plot(t.p_media, t.acierto_real, "-o", color=c, lw=2, ms=6, label=k, markeredgecolor="white", markeredgewidth=1.5)
ax.set_xlabel("Probabilidad que da el modelo"); ax.set_ylabel("Proporción de tiros que entran")
ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.grid(color="#eeeeee"); ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.legend(frameon=False, loc="upper left")
n_txt = f"{len(va):,}".replace(",", ".")
ax.set_title(f"Calibración en la validación: 2025-26, {n_txt} tiros", loc="left", fontsize=10)
fig.tight_layout(); fig.savefig(ROOT / "reports" / "figures" / "calibracion_modelos_E2025.png", facecolor="white")

# figura 2: mapa de puntos esperados del GAM (contexto neutro: posesión media, sin marcas)
xs, ys = np.meshgrid(np.arange(-740, 741, 10), np.arange(-150, 900, 10))
grid = pd.DataFrame({"COORD_X": xs.ravel(), "COORD_Y": ys.ravel()})
grid["dist_cm"] = np.hypot(grid.COORD_X, grid.COORD_Y)
grid["abs_angle"] = np.degrees(np.abs(np.arctan2(grid.COORD_X, grid.COORD_Y)))
corner = (grid.COORD_X.abs() >= 660) & (grid.COORD_Y <= 141.7)
grid["is_three"] = ((grid.dist_cm >= 675) | corner).astype(int)
for c, v in {"sec_in_poss": 14, "sec_left_period": 300, "score_diff_c": 0, "is_transition": 0, "is_buzzer": 0,
             "is_heave": 0, "is_garbage": 0}.items():
    grid[c] = v
grid["poss_start"], grid["Phase"] = "DREB", "regular"
xp = (gam.predict_proba(grid) * (2 + grid.is_three)).to_numpy().reshape(xs.shape)
# solo se pinta donde hay datos: hasta 8,5 m del aro y por delante de la línea de fondo
xp = np.ma.masked_where((np.hypot(xs, ys) > 850) | (ys < -100), xp)
cmap = LinearSegmentedColormap.from_list("seq_blue", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0d3f80"])
fig, ax = plt.subplots(figsize=(8, 6.6), dpi=200)
im = ax.pcolormesh(xs, ys, np.clip(xp, 0.6, 1.4), cmap=cmap, shading="auto", vmin=0.6, vmax=1.4, rasterized=True)
draw_court(ax, color="#555555", lw=1.2)
cb = fig.colorbar(im, ax=ax, shrink=0.7, pad=0.02); cb.set_label("Puntos esperados por tiro (xP)"); cb.outline.set_visible(False)
ax.set_title("Euroliga: puntos esperados según la posición del tiro (modelo GAM)", loc="left", fontsize=11)
ax.text(-750, -235, "Tiro tras rebote defensivo, a los 14 s de posesión, marcador igualado · "
        "Entrenado con 2015-16 a 2024-25 · Fuente: euroleague-api", fontsize=7, color="#666")
fig.tight_layout(); fig.savefig(ROOT / "reports" / "figures" / "mapa_xp_gam.png", facecolor="white")

print(json.dumps({k: v for k, v in res.items() if not k.startswith("calibracion")}, ensure_ascii=False, indent=2))
