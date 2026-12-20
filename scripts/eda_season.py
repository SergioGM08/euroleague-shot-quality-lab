"""EDA de una temporada: informe de calidad y mapa de puntos por tiro."""
import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from elsq.court import draw_court  # noqa: E402
from elsq.quality import field_goals, quality_report  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("parquet", type=Path)
p.add_argument("--out", type=Path, default=Path("reports"))
a = p.parse_args()

df = pd.read_parquet(a.parquet)
season = int(df["Season"].iloc[0])
rep = quality_report(df)
fg = field_goals(df)
fg = fg[(fg.ZONE.str.strip() != "") & (fg.COORD_Y < 900)]
fg["pts"] = fg["made"] * (2 + fg["is_three"])
rep["pct_dobles"] = round(float(fg.loc[fg.is_three == 0, "made"].mean()), 3)
rep["pct_triples"] = round(float(fg.loc[fg.is_three == 1, "made"].mean()), 3)
rep["puntos_por_tiro"] = (fg.groupby("ZONE")
                          .agg(tiros=("pts", "size"), pts_por_tiro=("pts", "mean"))
                          .round(3).reset_index().to_dict("records"))
a.out.mkdir(parents=True, exist_ok=True)
(a.out / f"calidad_E{season}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2))

cmap = LinearSegmentedColormap.from_list("seq_blue", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be"])
fig, ax = plt.subplots(figsize=(8, 6.6), dpi=200)
hb = ax.hexbin(fg.COORD_X, fg.COORD_Y, C=fg.pts, reduce_C_function=np.mean,
               gridsize=(20, 14), extent=(-750, 750, -157.5, 900), mincnt=60,
               cmap=cmap, vmin=0.7, vmax=1.3, linewidths=0.6, edgecolors="white")
draw_court(ax)
cb = fig.colorbar(hb, ax=ax, shrink=0.7, pad=0.02)
cb.set_label("Puntos por tiro", color="#444")
cb.outline.set_visible(False)
ax.set_title(f"Euroliga {season}-{str(season + 1)[-2:]}: puntos por tiro de campo según la posición",
             loc="left", fontsize=11, color="#222")
ax.text(-750, -235, f"{len(fg):,} tiros de campo · hexágonos con al menos 60 tiros · "
        "Fuente: euroleague-api".replace(",", "."), fontsize=7, color="#666")
fig.tight_layout()
fig.savefig(a.out / "figures" / f"pps_hexbin_E{season}.png", facecolor="white")
print(json.dumps(rep, ensure_ascii=False, indent=2))
