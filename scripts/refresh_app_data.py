"""Refresco de los datos de la app con los partidos nuevos de la temporada en curso (D27).

Lo ejecuta el workflow diario después de scripts/daily_update.py, solo si la app tiene menos partidos
de la temporada que data/processed/shots_xp.parquet. Las temporadas cerradas no se tocan.

1. Tabla de estilo de la temporada (src/elsq/style.py) -> sustituye sus filas en style_table.parquet.
2. Roles de la temporada con el modelo de roles CONGELADO (models/roles_dmm.pkl): no se reajusta la
   mezcla, solo se calcula la probabilidad de cada rol con sus parámetros. Así los roles de las demás
   temporadas y los perfiles no cambian con cada jornada.
3. PAx bayesiano oficial de la temporada con PyMC (scripts/player_metrics.py), el mismo método que
   el resto de temporadas.
4. app/data con scripts/build_app_data.py.

Uso:
  python scripts/refresh_app_data.py [--season 2026]       refresco (no hace nada si ya está al día)
  python scripts/refresh_app_data.py --freeze-roles        guarda models/roles_dmm.pkl (una sola vez)
"""
import argparse
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq.dmm import CountMixture, data_from_style  # noqa: E402
from elsq.style import style_table  # noqa: E402

ROLES_DIR, MODEL_F = ROOT / "reports" / "roles", ROOT / "models" / "roles_dmm.pkl"
ORDER = ["Exterior autocreador", "Especialista del triple", "Tirador de triple y aro", "Interior con tiro",
         "Pívot finalizador"]
ORDER_EN = ["Self-creator", "Three-point specialist", "3-and-rim", "Stretch big", "Rim finisher"]


def freeze_roles() -> None:
    """Reajusta la mezcla exactamente como scripts/roles_final.py (k = 5, n_init = 8, semilla 0) sobre la
    tabla de estilo con la que se calcularon los roles oficiales, comprueba que da la misma asignación y
    guarda el modelo con la correspondencia componente -> rol."""
    t = pd.read_parquet(ROLES_DIR / "style_table.parquet")
    ro = pd.read_parquet(ROLES_DIR / "roles_oficial.parquet")
    m = CountMixture(5, n_init=8, random_state=0).fit(data_from_style(t))
    R = m.predict_proba(data_from_style(t))
    lab = R.argmax(1)
    key = t[["Season", "ID_PLAYER"]].merge(ro[["Season", "ID_PLAYER", "rol", "prob_rol"]], how="left")
    comp_to_rol = {}
    for c in range(5):
        vals = key.loc[lab == c, "rol"]
        comp_to_rol[c] = int(vals.mode().iat[0])
    agree = float(np.mean([comp_to_rol[c] for c in lab] == key["rol"].to_numpy()))
    dprob = float(np.abs(R.max(1) - key["prob_rol"].to_numpy()).max())
    print(f"misma asignación que roles_oficial: {agree:.4%}; diferencia máxima de prob_rol: {dprob:.2e}")
    if agree < 1 or dprob > 1e-6 or len(set(comp_to_rol.values())) != 5:
        sys.exit("el reajuste no reproduce los roles oficiales: no se congela")
    MODEL_F.write_bytes(pickle.dumps({"model": m, "comp_to_rol": comp_to_rol}))
    print("guardado", MODEL_F.relative_to(ROOT))


def games_in(df: pd.DataFrame, season: int) -> set:
    return set(df.loc[df.Season == season, "Gamecode"].astype(int))


def refresh(season: int) -> bool:
    xp = pd.read_parquet(ROOT / "data" / "processed" / "shots_xp.parquet")
    app_games = games_in(pd.read_parquet(ROOT / "app" / "data" / "shots.parquet", columns=["Season", "Gamecode"]),
                         season)
    if games_in(xp, season) == app_games:
        print(f"app/data ya tiene los {len(app_games)} partidos de la temporada {season}: nada que hacer")
        return False
    print(f"app/data: {len(app_games)} partidos; shots_xp: {len(games_in(xp, season))}. Refrescando.", flush=True)

    # 1. estilo
    pbp = pd.read_parquet(ROOT / "data" / "raw" / f"pbp_E{season}.parquet")
    st_new = style_table(xp[xp.Season == season], {season: pbp})
    st_f = ROLES_DIR / "style_table.parquet"
    st = pd.read_parquet(st_f)
    st = pd.concat([st[st.Season != season], st_new[st.columns]], ignore_index=True)
    st.to_parquet(st_f, index=False)

    # 2. roles con el modelo congelado
    fz = pickle.loads(MODEL_F.read_bytes())
    R = fz["model"].predict_proba(data_from_style(st_new))
    ids = np.array([fz["comp_to_rol"][c] for c in R.argmax(1)])
    out = st_new[["Season", "ID_PLAYER", "jugador", "equipo", "tiros"]].copy()
    out["rol"], out["rol_es"], out["rol_en"] = ids, [ORDER[i] for i in ids], [ORDER_EN[i] for i in ids]
    out["prob_rol"] = R.max(1)
    for c, r in fz["comp_to_rol"].items():
        out[f"p_rol_{r}"] = R[:, c]
    ro_f = ROLES_DIR / "roles_oficial.parquet"
    ro = pd.read_parquet(ro_f)
    ro = pd.concat([ro[ro.Season != season], out[ro.columns]], ignore_index=True)
    ro.to_parquet(ro_f, index=False)
    print(f"roles {season}: {len(out)} jugadores con 100 tiros o más", flush=True)

    # 3. PAx bayesiano oficial (PyMC) y 4. datos de la app
    (ROOT / "reports" / "players" / f"players_E{season}.parquet").unlink(missing_ok=True)
    for args in (["scripts/player_metrics.py", str(season)], ["scripts/build_app_data.py"]):
        r = subprocess.run([sys.executable, *args], cwd=ROOT)
        if r.returncode:
            sys.exit(f"falló {args[0]}")
    return True


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--season", type=int, default=2026)
    a.add_argument("--freeze-roles", action="store_true")
    a = a.parse_args()
    freeze_roles() if a.freeze_roles else refresh(a.season)
