"""Tarea diaria de las previsiones (la ejecuta la tarea programada en la nube, D23).

1. Descarga los partidos nuevos de la temporada y recalcula su xP (update_season.py).
2. Si la jornada siguiente empieza en menos de 36 h, la anterior está completa y aún no está
   congelada, congela su previsión (forecast.py freeze).
3. Recalcula la evaluación de todas las previsiones con los resultados disponibles.

Escribe un resumen en forecasts/ultima_ejecucion.json. El commit y el push los hace la tarea.
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
API = "https://api-live.euroleague.net/v2/competitions/E/seasons/E{s}/games?roundNumber={r}"
SEASON, HORIZON_H = 2026, 36


def run(*args):
    print("$", " ".join(args), flush=True)
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-3000:], flush=True)
    return r


def round_games(r):
    return requests.get(API.format(s=SEASON, r=r), timeout=30).json()["data"]


log = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
u = run("scripts/update_season.py", "--season", str(SEASON))
log["update_ok"] = u.returncode == 0

games = pd.read_parquet(ROOT / "data" / "raw" / f"games_E{SEASON}.parquet")
last = int(games.loc[games.Phase == "RS", "Round"].max())
done = all(g["played"] for g in round_games(last))
nxt = last + 1 if done else last
log.update({"ultima_jornada_con_datos": last, "completa": done, "siguiente": nxt})
man_f = ROOT / "forecasts" / "manifest.json"
man = json.loads(man_f.read_text()) if man_f.exists() else {}
key = f"E{SEASON}_R{nxt:02d}"
fx = round_games(nxt) if done else []
if fx and key not in man:
    first = min(pd.Timestamp(g["utcDate"]) for g in fx)
    hours = (first - pd.Timestamp.now(tz="UTC")).total_seconds() / 3600
    log["horas_hasta_siguiente"] = round(hours, 1)
    if 0 < hours <= HORIZON_H and not any(g["played"] for g in fx):
        f = run("scripts/forecast.py", "freeze", "--season", str(SEASON), "--round", str(nxt))
        log["congelada"] = key if f.returncode == 0 else f"ERROR: {f.stderr[-500:]}"
e = run("scripts/forecast.py", "evaluate", "--season", str(SEASON))
log["evaluacion_ok"] = e.returncode == 0
(ROOT / "forecasts" / "ultima_ejecucion.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
print(json.dumps(log, indent=1, ensure_ascii=False))
sys.exit(0 if log["update_ok"] and log["evaluacion_ok"] else 1)
