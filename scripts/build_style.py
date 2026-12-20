"""Construye reports/roles/style_table.parquet."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.style import style_table  # noqa: E402

shots = pd.read_parquet(ROOT / "data" / "processed" / "shots_xp.parquet")
pbp = {s: pd.read_parquet(ROOT / "data" / "raw" / f"pbp_E{s}.parquet") for s in sorted(shots.Season.unique())}
t = style_table(shots, pbp)
out = ROOT / "reports" / "roles"; out.mkdir(parents=True, exist_ok=True)
t.to_parquet(out / "style_table.parquet", index=False)
print(t.shape); print(t.describe().T.round(3).to_string())
