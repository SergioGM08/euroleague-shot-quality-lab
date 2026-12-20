"""Ajuste de hiperparámetros con prueba interna: entrena 2015-2023 (sin 2019), evalúa 2024-25.

La temporada 2025-26 (validación) y la 2026-27 (test) no se tocan aquí.
"""
import itertools
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.gam import PSplineGAM  # noqa: E402
from elsq.models import metrics, prepare  # noqa: E402

LGB_FEATS = ["dist_cm", "abs_angle", "COORD_X", "COORD_Y", "is_three", "sec_in_poss", "sec_left_period",
             "score_diff_c", "is_transition", "is_buzzer", "is_heave", "is_garbage", "poss_start", "Phase", "PERIOD"]

df = prepare(pd.read_parquet(ROOT / "data" / "processed" / "features.parquet"))
for c in ("poss_start", "Phase"):
    df[c] = df[c].astype("category")
tr = df[df.Season.isin([s for s in range(2015, 2024) if s != 2019])]
ho = df[df.Season == 2024]
ytr, yho = tr.made.to_numpy(float), ho.made.to_numpy(float)
out = {"gam": [], "lgb": {}}

for ls, lc in itertools.product([0.1, 1, 10, 100, 1000], [1, 10, 100, 1000]):
    m = PSplineGAM(ls, lc).fit(tr, ytr)
    r = {"lam_surface": ls, "lam_curve": lc, "edf": round(m.edf_, 1), **metrics(yho, m.predict_proba(ho))}
    out["gam"].append(r); print("GAM", r, flush=True)
best_gam = min(out["gam"], key=lambda r: r["log_loss"])

grid = []
for nl, lr, mcs in itertools.product([15, 31, 63], [0.05], [50, 200]):
    params = dict(objective="binary", num_leaves=nl, learning_rate=lr, min_child_samples=mcs,
                  feature_fraction=0.9, bagging_fraction=0.8, bagging_freq=1, verbose=-1, seed=0)
    dtr = lgb.Dataset(tr[LGB_FEATS], ytr)
    dho = lgb.Dataset(ho[LGB_FEATS], yho, reference=dtr)
    b = lgb.train(params, dtr, 3000, valid_sets=[dho], callbacks=[lgb.early_stopping(100, verbose=False)])
    r = {"num_leaves": nl, "learning_rate": lr, "min_child_samples": mcs, "n_trees": b.best_iteration,
         **metrics(yho, b.predict(ho[LGB_FEATS], num_iteration=b.best_iteration))}
    grid.append(r); print("LGB", r, flush=True)
out["lgb"]["grid"] = grid
out["best_gam"], out["best_lgb"] = best_gam, min(grid, key=lambda r: r["log_loss"])
(ROOT / "reports" / "tuning_holdout_E2024.json").write_text(json.dumps(out, indent=2))
print("MEJOR GAM", out["best_gam"]); print("MEJOR LGB", out["best_lgb"])
