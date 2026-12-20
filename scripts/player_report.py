"""Informe de jugadores: estabilidad entre temporadas, ranking y gráfico 2x2."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "reports" / "players"
MIN_SHOTS = 100  # D7
t = pd.concat([pd.read_parquet(f) for f in sorted(P.glob("players_E*.parquet"))], ignore_index=True)
res = {"temporadas": sorted(int(s) for s in t.Season.unique()),
       "r_hat_max": float(t.r_hat.max()), "ess_min": int(t.ess_bulk.min()),
       "tau_por_temporada": t.groupby("Season").tau.first().round(3).to_dict()}

# 1) estabilidad: ¿el PAx de la temporada t anticipa el de la t+1?
a = t[t.tiros >= MIN_SHOTS]
pairs = a.merge(a.assign(Season=a.Season - 1), on=["Season", "ID_PLAYER"], suffixes=("", "_sig"))
w = pairs["tiros_sig"]
def wrmse(pred):
    return float(np.sqrt(np.average((pairs["PAx_100_sig"] - pred) ** 2, weights=w)))
res["estabilidad"] = {
    "pares_jugador_temporada": len(pairs),
    "corr_PAx_bruto": float(pairs.PAx_100.corr(pairs.PAx_100_sig)),
    "corr_PAx_bayes": float(pairs.PAx_100_bayes.corr(pairs.PAx_100_sig)),
    "corr_xP_por_tiro (seleccion)": float(pairs.xP_por_tiro.corr(pairs.xP_por_tiro_sig)),
    "RMSE_predecir_cero": wrmse(0.0),
    "RMSE_predecir_bruto": wrmse(pairs.PAx_100),
    "RMSE_predecir_bayes": wrmse(pairs.PAx_100_bayes),
}

# 2) test de suerte
res["talento_BH10_por_temporada"] = t.groupby("Season").talento_BH10.sum().astype(int).to_dict()
res["p_menor_005_sin_corregir"] = t[t.tiros >= MIN_SHOTS].groupby("Season").apply(
    lambda g: int((g.p_valor_suerte < 0.05).sum()), include_groups=False).to_dict()
res["jugadores_con_100_tiros"] = t[t.tiros >= MIN_SHOTS].groupby("Season").size().to_dict()

# 3) ranking 2025-26
s = 2025
r = t[(t.Season == s) & (t.tiros >= MIN_SHOTS)].sort_values("PAx_100_bayes", ascending=False)
cols = ["jugador", "equipo", "tiros", "xP_por_tiro", "PAx_100", "PAx_100_bayes", "PAx_100_lo90",
        "PAx_100_hi90", "prob_positivo", "p_valor_suerte", "talento_BH10"]
r[cols].round(3).to_csv(ROOT / "reports" / f"ranking_jugadores_E{s}.csv", index=False)
res["top10_2025"] = r[cols].head(10).round(2).to_dict("records")
res["bottom5_2025"] = r[cols].tail(5).round(2).to_dict("records")
(ROOT / "reports" / "jugadores_resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str))

# 4) gráfico 2x2: selección de tiro (x) frente a conversión (y)
d = t[(t.Season == s) & (t.tiros >= 150)]
fig, ax = plt.subplots(figsize=(8, 6.5), dpi=200)
xm = np.average(d.xP_por_tiro, weights=d.tiros)
ax.axvline(xm, color="#c2c2c2", lw=1); ax.axhline(0, color="#c2c2c2", lw=1)
ax.errorbar(d.xP_por_tiro, d.PAx_100_bayes, yerr=[d.PAx_100_bayes - d.PAx_100_lo90, d.PAx_100_hi90 - d.PAx_100_bayes],
            fmt="none", ecolor="#cce3fd", elinewidth=1, zorder=1)
ax.scatter(d.xP_por_tiro, d.PAx_100_bayes, s=np.sqrt(d.tiros) * 2.2, color="#257de0",
           edgecolor="white", linewidth=1, zorder=2)
lab = pd.concat([d.nlargest(4, "PAx_100_bayes"), d.nsmallest(2, "PAx_100_bayes"),
                 d.nlargest(2, "xP_por_tiro"), d.nsmallest(2, "xP_por_tiro")]).drop_duplicates("ID_PLAYER")
for _, row in lab.iterrows():
    name = row.jugador.split(",")[0].title()
    ax.annotate(name, (row.xP_por_tiro, row.PAx_100_bayes), xytext=(5, 4), textcoords="offset points",
                fontsize=7, color="#333")
for (x, y, txt, ha) in [(0.02, 0.97, "Malos tiros, los convierte", "left"), (0.98, 0.97, "Buenos tiros, los convierte", "right"),
                        (0.02, 0.03, "Malos tiros, no los convierte", "left"), (0.98, 0.03, "Buenos tiros, no los convierte", "right")]:
    ax.text(x, y, txt, transform=ax.transAxes, ha=ha, va="top" if y > 0.5 else "bottom", fontsize=8, color="#888")
ax.set_xlabel("Calidad media de sus tiros (xP por tiro)")
ax.set_ylabel("Puntos sobre lo esperado por 100 tiros (con shrinkage)")
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
ax.set_title("Euroliga 2025-26: selección frente a conversión (jugadores con 150 tiros o más)", loc="left", fontsize=10)
ax.text(0, -0.13, "Barras: intervalo de credibilidad del 90 %. Tamaño del punto: número de tiros. Fuente: euroleague-api",
        transform=ax.transAxes, fontsize=7, color="#666")
fig.tight_layout(); fig.savefig(ROOT / "reports" / "figures" / "jugadores_2x2_E2025.png", facecolor="white")
print(json.dumps({k: v for k, v in res.items() if not k.startswith(("top", "bottom"))}, indent=2, ensure_ascii=False, default=str))
