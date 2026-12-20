"""xP de cada tiro calculado "fuera de temporada" (sin que el modelo haya visto esa temporada).

- Temporadas de entrenamiento (2015-16 a 2024-25, sin 2019-20): para cada una, un GAM
  entrenado con las demás (leave-one-season-out).
- 2019-20, 2025-26 y 2026-27: el GAM entrenado con todas las de entrenamiento (nunca las ha visto).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.gam import PSplineGAM  # noqa: E402
from elsq.models import TRAIN_SEASONS, prepare  # noqa: E402

df = prepare(pd.read_parquet(ROOT / "data" / "processed" / "features.parquet"))
df["p_xp"] = np.nan
for s in TRAIN_SEASONS:
    tr = df[df.Season.isin([t for t in TRAIN_SEASONS if t != s])]
    m = PSplineGAM().fit(tr, tr.made.to_numpy(float))
    idx = df.Season == s
    df.loc[idx, "p_xp"] = m.predict_proba(df[idx])
    print("LOSO", s, flush=True)
full = PSplineGAM().fit(df[df.Season.isin(TRAIN_SEASONS)], df.loc[df.Season.isin(TRAIN_SEASONS), "made"].to_numpy(float))
rest = ~df.Season.isin(TRAIN_SEASONS)
df.loc[rest, "p_xp"] = full.predict_proba(df[rest])
df["value"] = 2 + df["is_three"]
df["xP"] = df["p_xp"] * df["value"]
df["pts"] = df["made"] * df["value"]
df.to_parquet(ROOT / "data" / "processed" / "shots_xp.parquet", index=False)
print(df.groupby("Season").agg(tiros=("pts", "size"), pts=("pts", "mean"), xP=("xP", "mean")).round(4))
