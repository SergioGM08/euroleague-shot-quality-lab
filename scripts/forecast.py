"""Previsiones por jornada (D23). Cada previsión se guarda en forecasts/E<S>/R<nn>.parquet con un
manifiesto (fecha UTC, huella SHA-256, si es reconstruida o congelada) en forecasts/manifest.json.

  python scripts/forecast.py reconstruct --season 2026 --rounds 1-18   # jornadas ya jugadas
  python scripts/forecast.py freeze --season 2026 --round 19           # antes de la jornada
  python scripts/forecast.py evaluate --season 2026                    # tras los partidos

Una previsión congelada nunca se sobrescribe: si el fichero existe, el script se detiene.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq import forecast as F  # noqa: E402

RAW, PROC, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "forecasts"
API = "https://api-live.euroleague.net/v2/competitions/E/seasons/E{s}/games?roundNumber={r}"


def load():
    dates = F.game_dates(pd.concat([pd.read_parquet(f) for f in sorted(RAW.glob("games_E*.parquet"))]))
    shots = pd.read_parquet(PROC / "shots_xp.parquet",
                            columns=["Season", "Gamecode", "NUM_ANOT", "ID_PLAYER", "made", "value", "pts", "p_xp"])
    shots["ID_PLAYER"] = shots["ID_PLAYER"].astype(str).str.strip()
    shots = shots.merge(dates, on=["Season", "Gamecode"], how="left")
    shots = shots.sort_values(["fecha", "Season", "Gamecode", "NUM_ANOT"]).reset_index(drop=True)
    app = pd.concat([F.appearances(pd.read_parquet(f, columns=["Season", "Gamecode", "PLAYER_ID", "CODETEAM", "PLAYER"]))
                     for f in sorted(RAW.glob("pbp_E*.parquet"))])
    pg = F.player_games(app, shots, dates)
    return shots, pg


def tau_for(season: int) -> float:
    f = ROOT / "reports" / "players" / f"players_E{season - 1}.parquet"
    return float(pd.read_parquet(f, columns=["tau"])["tau"].iloc[0])


def fixtures(season: int, rnd: int) -> pd.DataFrame:
    d = requests.get(API.format(s=season, r=rnd), timeout=30).json()["data"]
    return pd.DataFrame([{"Gamecode": g["gameCode"], "local": g["local"]["club"]["code"],
                          "visitante": g["road"]["club"]["code"], "utc": g["utcDate"], "played": g["played"]}
                         for g in d])


def save(fc: pd.DataFrame, season: int, rnd: int, tipo: str, fx: pd.DataFrame | None):
    d = OUT / f"E{season}"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"R{rnd:02d}.parquet"
    man_f = OUT / "manifest.json"
    man = json.loads(man_f.read_text()) if man_f.exists() else {}
    key = f"E{season}_R{rnd:02d}"
    if key in man and man[key]["tipo"] == "congelada":
        raise SystemExit(f"{key} ya está congelada: no se sobrescribe")
    fc = fc.assign(tipo=tipo)
    fc["pmf"] = fc["pmf"].map(lambda a: np.asarray(a, "float32").tolist())
    fc.to_parquet(f, index=False)
    if fx is not None:
        fx.to_parquet(d / f"R{rnd:02d}_partidos.parquet", index=False)
    man[key] = {"tipo": tipo, "creada_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "jugadores": len(fc),
                "primer_partido_utc": None if fx is None else str(fx.utc.min())}
    man_f.write_text(json.dumps(dict(sorted(man.items())), indent=1, ensure_ascii=False))
    print(key, tipo, len(fc), "jugadores", flush=True)


def rounds_arg(s: str) -> list[int]:
    a, _, b = s.partition("-")
    return list(range(int(a), int(b or a) + 1))


def actual(pg: pd.DataFrame, season: int) -> pd.DataFrame:
    g = pg[pg.Season == season]
    return g.groupby(["Season", "Round", "ID_PLAYER"], as_index=False).agg(pts_real=("pts", "sum"), fga_real=("fga", "sum"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["reconstruct", "freeze", "evaluate"])
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--round", "--rounds", dest="rounds", default=None)
    a = p.parse_args()
    shots, pg = load()
    tau = tau_for(a.season)
    if a.cmd == "reconstruct":
        for r in rounds_arg(a.rounds):
            g = pg[(pg.Season == a.season) & (pg.Round == r)]
            teams = set(g.TEAM)
            fc = F.forecast_round(a.season, r, shots, pg, tau, teams)
            save(fc, a.season, r, "reconstruida", None)
    elif a.cmd == "freeze":
        r = int(a.rounds)
        fx = fixtures(a.season, r)
        if fx.played.any():
            raise SystemExit(f"la jornada {r} ya ha empezado: no se puede congelar")
        if pd.Timestamp(fx.utc.min()) <= pd.Timestamp.now(tz="UTC"):
            raise SystemExit("el primer partido ya ha empezado")
        # la historia debe tener todas las jornadas anteriores
        last = pg[pg.Season == a.season].Round.max()
        if last != r - 1:
            raise SystemExit(f"faltan datos: última jornada en los datos = {last}")
        fc = F.forecast_round(a.season, r, shots, pg, tau, set(fx.local) | set(fx.visitante))
        save(fc, a.season, r, "congelada", fx)
    else:
        fcs = [pd.read_parquet(f) for f in sorted((OUT / f"E{a.season}").glob("R??.parquet"))]
        fc = pd.concat(fcs, ignore_index=True)
        ev = F.evaluate(fc, actual(pg, a.season))
        ev = ev.merge(F.given_shots(fc, shots[shots.Season == a.season]), on=["Season", "Round", "ID_PLAYER"], how="left")
        ev.to_parquet(OUT / f"E{a.season}" / "evaluacion.parquet", index=False)
        s = ev.groupby("tipo").agg(n=("dentro", "size"), cobertura=("dentro", "mean"), crps=("crps", "mean"),
                                   ref_cobertura=("ref_dentro", "mean"), ref_crps=("ref_crps", "mean"),
                                   ancho=("hi", lambda x: (x - ev.loc[x.index, "lo"]).mean()),
                                   ref_ancho=("ref_hi", lambda x: (x - ev.loc[x.index, "ref_lo"]).mean()))
        print(s.round(3).to_string())
