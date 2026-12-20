"""Actualización incremental de la temporada en curso (para las previsiones, D23).

1. Pide a la API el calendario de la temporada y guarda games_E<S>.parquet (solo los jugados).
2. Descarga solo los partidos jugados que faltan en shots_E<S> y pbp_E<S> (reintentos; reanudable:
   cada partido se añade al fichero en cuanto llega).
3. Reconstruye las variables de la temporada y calcula su xP con el GAM entrenado con TODAS las
   temporadas de entrenamiento (el mismo de compute_xp.py; se guarda en models/gam_full.pkl la
   primera vez). Sustituye las filas de esa temporada en shots_xp.parquet.

Uso: python scripts/update_season.py [--season 2026]
"""
import argparse
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from euroleague_api.play_by_play_data import PlayByPlay  # noqa: E402
from euroleague_api.shot_data import ShotData  # noqa: E402
from elsq.features import build_features  # noqa: E402
from elsq.gam import PSplineGAM  # noqa: E402
from elsq.models import TRAIN_SEASONS, prepare  # noqa: E402

RAW, PROC, MOD = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "models"
PHASE = {"RS": "regular", "TS": "regular", "PO": "playoff", "PI": "playoff", "FF": "final_four"}


def fetch(fn, season, game, retries=5):
    for k in range(retries):
        try:
            return fn(season, game)
        except Exception as e:  # noqa: BLE001
            print(f"  partido {game}: {type(e).__name__}, reintento", flush=True)
            time.sleep(2 ** k)
    raise RuntimeError(f"no se pudo bajar el partido {game}")


def as_string(df):
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype("string")
    return df


def sync_raw(season: int) -> int:
    meta = ShotData("E").get_gamecodes_season(season)
    played = meta[meta["played"]].copy()
    played["Season"] = season
    as_string(played).to_parquet(RAW / f"games_E{season}.parquet", index=False)
    new = 0
    for kind, client, fn in [("shots", ShotData("E"), "get_game_shot_data"),
                             ("pbp", PlayByPlay("E"), "get_game_play_by_play_data")]:
        f = RAW / f"{kind}_E{season}.parquet"
        cur = pd.read_parquet(f) if f.exists() else pd.DataFrame()
        have = set(cur["Gamecode"].astype(int)) if len(cur) else set()
        todo = sorted(set(played["gameCode"].astype(int)) - have)
        print(f"{kind} {season}: {len(played)} jugados, {len(todo)} por bajar", flush=True)
        for g in todo:
            df = as_string(fetch(getattr(client, fn), season, g))
            cur = as_string(pd.concat([cur, df], ignore_index=True))
            cur.to_parquet(f, index=False)                     # se guarda partido a partido
            new += 1
    return new


def full_gam() -> PSplineGAM:
    f = MOD / "gam_full.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    feats = prepare(pd.read_parquet(PROC / "features.parquet"))
    tr = feats[feats.Season.isin(TRAIN_SEASONS)]
    m = PSplineGAM().fit(tr, tr.made.to_numpy(float))
    MOD.mkdir(exist_ok=True)
    f.write_bytes(pickle.dumps(m))
    return m


def rebuild_xp(season: int) -> None:
    df = build_features(pd.read_parquet(RAW / f"shots_E{season}.parquet"), pd.read_parquet(RAW / f"pbp_E{season}.parquet"))
    games = pd.read_parquet(RAW / f"games_E{season}.parquet")[["gameCode", "Phase"]]
    games["gameCode"] = games["gameCode"].astype(int)
    df = df.drop(columns=["Phase"], errors="ignore").merge(
        games.rename(columns={"gameCode": "Gamecode"}), on="Gamecode", how="left")
    df["Phase"] = df["Phase"].map(PHASE)
    df = df.dropna(subset=["sec_in_poss", "Phase"])
    xp = pd.read_parquet(PROC / "shots_xp.parquet")
    df = prepare(df[[c for c in xp.columns if c in df.columns]])
    df["p_xp"] = full_gam().predict_proba(df)
    df["value"] = 2 + df["is_three"]
    df["xP"], df["pts"] = df["p_xp"] * df["value"], df["made"] * df["value"]
    old = xp[xp.Season == season]
    if len(old):                                            # control: los tiros ya calculados no cambian
        k = ["Gamecode", "NUM_ANOT"]
        chk = old[k + ["p_xp"]].merge(df[k + ["p_xp"]], on=k, suffixes=("_old", "_new"))
        print(f"control: {len(chk)} tiros comunes, diferencia máxima de p_xp = "
              f"{np.abs(chk.p_xp_old - chk.p_xp_new).max():.2e}", flush=True)
    xp = pd.concat([xp[xp.Season != season], df[xp.columns]], ignore_index=True)
    xp.to_parquet(PROC / "shots_xp.parquet", index=False)
    print(f"shots_xp: temporada {season} con {len(df)} tiros", flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--season", type=int, default=2026)
    s = a.parse_args().season
    n = sync_raw(s)
    if n or not (MOD / "gam_full.pkl").exists():
        rebuild_xp(s)
    else:
        print("sin partidos nuevos", flush=True)
