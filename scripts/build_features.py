"""Construye data/processed/features.parquet con todas las temporadas."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.features import build_features  # noqa: E402

raw, out = ROOT / "data" / "raw", ROOT / "data" / "processed"
out.mkdir(parents=True, exist_ok=True)
parts = []
for s in range(2015, 2027):  # 2026-27 en curso: test (D6)
    df = build_features(pd.read_parquet(raw / f"shots_E{s}.parquet"), pd.read_parquet(raw / f"pbp_E{s}.parquet"))
    games = pd.read_parquet(raw / f"games_E{s}.parquet")[["gameCode", "Phase"]]
    df = df.drop(columns=["Phase"], errors="ignore").merge(
        games.rename(columns={"gameCode": "Gamecode"}), on="Gamecode", how="left")
    # fase agrupada: liga regular (RS, y TS = Top 16 de 2015-16), eliminatorias (PO, PI = play-in) y Final Four
    df["Phase"] = df["Phase"].map({"RS": "regular", "TS": "regular", "PO": "playoff",
                                   "PI": "playoff", "FF": "final_four"})
    print(s, len(df), "sin contexto:", int(df["poss_start"].isna().sum()), flush=True)
    parts.append(df)
cols = ["Season", "Phase", "Gamecode", "NUM_ANOT", "TEAM", "ID_PLAYER", "PLAYER", "ID_ACTION", "made",
        "is_three", "COORD_X", "COORD_Y", "ZONE", "dist_cm", "angle_deg", "PERIOD", "sec_left_period",
        "t_game", "poss_start", "sec_in_poss", "is_transition", "is_second_chance", "is_off_turnover",
        "score_diff", "is_buzzer", "is_heave", "is_garbage", "FASTBREAK", "SECOND_CHANCE", "POINTS_OFF_TURNOVER"]
full = pd.concat(parts, ignore_index=True)[cols]
n0 = len(full)
full = full.dropna(subset=["sec_in_poss", "Phase"])  # 8 tiros sin reloj reconstruible
print("descartados por datos incompletos:", n0 - len(full))
full.to_parquet(out / "features.parquet", index=False)
print("total", len(full))
