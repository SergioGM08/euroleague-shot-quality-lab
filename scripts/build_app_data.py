"""Prepara los ficheros pequeños que lee la app (app/data/). La app no entrena ningún modelo.

- shots.parquet: un tiro por fila, solo las columnas que usa la app.
- players.parquet: PAx bayesiano oficial (PyMC) + rol (D16) + variables de estilo por jugador-temporada.
- teams.parquet: código -> nombre de equipo por temporada.
- roles.csv: perfil de los 5 roles.
"""
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "data"
OUT.mkdir(parents=True, exist_ok=True)


def nombre(s: str) -> str:
    """'AYON, GUSTAVO' -> 'Gustavo Ayon'."""
    if "," in s:
        ap, no = s.split(",", 1)
        s = f"{no.strip()} {ap.strip()}"
    return s.title()


cols = ["Season", "Phase", "Gamecode", "TEAM", "ID_PLAYER", "COORD_X", "COORD_Y", "made", "value",
        "p_xp", "is_buzzer", "is_heave", "is_garbage"]
sys.path.insert(0, str(ROOT / "src"))
from elsq.players import add_season_adjusted_xp  # noqa: E402

# p_xp de la app = probabilidad ya ajustada a su temporada (D11), la misma que usa el PAx oficial
sh = add_season_adjusted_xp(pd.read_parquet(ROOT / "data" / "processed" / "shots_xp.parquet"))
sh = sh.assign(p_xp=sh["p_adj"])[cols]
for c in ["Season", "Gamecode", "COORD_X", "COORD_Y"]:
    sh[c] = sh[c].astype("int16")
for c in ["made", "value", "is_buzzer", "is_heave", "is_garbage"]:
    sh[c] = sh[c].astype("int8")
for c in ["Phase", "TEAM", "ID_PLAYER"]:
    sh[c] = sh[c].astype(str).astype("category")
sh["p_xp"] = sh["p_xp"].astype("float32")
sh.to_parquet(OUT / "shots.parquet", index=False, compression="zstd")

pl = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "reports" / "players").glob("players_E*.parquet"))])
pl = pl[["Season", "ID_PLAYER", "jugador", "equipo", "tiros", "pts", "xP", "triples", "xP_por_tiro", "PAx",
         "PAx_100", "PAx_100_bayes", "PAx_100_lo90", "PAx_100_hi90", "prob_positivo", "tau"]]
pl["nombre"] = pl["jugador"].map(nombre)
ro = pd.read_parquet(ROOT / "reports" / "roles" / "roles_oficial.parquet")
ro = ro[["Season", "ID_PLAYER", "rol", "prob_rol"] + [f"p_rol_{k}" for k in range(5)]]
st = pd.read_parquet(ROOT / "reports" / "roles" / "style_table.parquet")
n3 = [c for c in st.columns if c.startswith("n_triple")]
st = st.assign(pct_aro=st.n_aro / st.tiros, pct_zona=st.n_zona / st.tiros, pct_media=st.n_media / st.tiros,
               pct_triple=st[n3].sum(axis=1) / st.tiros,
               pct_esquina=(st.n_triple_esq_der + st.n_triple_esq_izq) / st.tiros)
st = st[["Season", "ID_PLAYER", "pct_aro", "pct_zona", "pct_media", "pct_triple", "pct_esquina",
         "pct_asistidas", "ft_por_tiro", "pct_transicion", "pct_segunda", "seg_posesion"]]
pl = pl.merge(ro, on=["Season", "ID_PLAYER"], how="left").merge(st, on=["Season", "ID_PLAYER"], how="left")
pl.to_parquet(OUT / "players.parquet", index=False)

g = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "data" / "raw").glob("games_E*.parquet"))])
t = pd.concat([g[["Season", "homecode", "hometeam"]].set_axis(["Season", "code", "name"], axis=1),
               g[["Season", "awaycode", "awayteam"]].set_axis(["Season", "code", "name"], axis=1)])
t = t.dropna().drop_duplicates(["Season", "code"])
t["Season"] = t["Season"].astype(str).str.extract(r"(\d{4})")[0].astype(int)
t.to_parquet(OUT / "teams.parquet", index=False)

shutil.copy(ROOT / "reports" / "roles" / "perfil_roles_oficial.csv", OUT / "roles.csv")
print("tiros", len(sh), "| jugador-temporada", len(pl), "con rol", pl.rol.notna().sum(), "| equipos", len(t))
for f in sorted(OUT.iterdir()):
    print(f.name, round(f.stat().st_size / 1e6, 2), "MB")
