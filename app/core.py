"""Lógica de la app sin Streamlit (se puede testear): carga, filtros D3, PAx, percentiles y hexágonos."""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

APP = Path(__file__).resolve().parent
DATA = APP / "data"
sys.path.insert(0, str(APP.parent / "src"))
from elsq.approx import laplace_pax  # noqa: E402

FLAGS = ["is_buzzer", "is_heave", "is_garbage"]
ROLE_IDS = [0, 1, 2, 3, 4]
MIN_ROLE_SHOTS = 100                       # los roles se calcularon con 100 tiros o más (cierre 04)
PCT_METRICS = ["pct_triple", "pct_pintura", "pct_media", "pct_esquina", "pct_asistidas",
               "ft_por_tiro", "xP_por_tiro", "PAx_100_bayes"]


def season_label(s: int) -> str:
    return f"{s}-{str(s + 1)[-2:]}"


@lru_cache(maxsize=1)
def load_shots() -> pd.DataFrame:
    return pd.read_parquet(DATA / "shots.parquet")


@lru_cache(maxsize=1)
def load_players() -> pd.DataFrame:
    p = pd.read_parquet(DATA / "players.parquet")
    p["pct_pintura"] = p["pct_aro"] + p["pct_zona"]
    return p


@lru_cache(maxsize=1)
def load_teams() -> pd.DataFrame:
    return pd.read_parquet(DATA / "teams.parquet")


@lru_cache(maxsize=1)
def load_roles() -> pd.DataFrame:
    return pd.read_csv(DATA / "roles.csv", index_col=0)


def filter_shots(sh: pd.DataFrame, include: dict[str, bool]) -> pd.DataFrame:
    """include = {'is_buzzer': True, ...}. True = el tiro marcado se incluye."""
    m = np.ones(len(sh), bool)
    for f in FLAGS:
        if not include.get(f, True):
            m &= sh[f].to_numpy() == 0
    return sh[m]


def is_official(include: dict[str, bool]) -> bool:
    return all(include.get(f, True) for f in FLAGS)


@lru_cache(maxsize=128)
def _player_table(season: int, inc_key: tuple) -> pd.DataFrame:
    include = dict(zip(FLAGS, inc_key))
    p = load_players()
    p = p[p.Season == season].copy()
    if is_official(include):
        p["aproximado"] = False
        return p
    sh = filter_shots(load_shots().query("Season == @season"), include)
    ap = laplace_pax(sh.assign(ID_PLAYER=sh.ID_PLAYER.astype(str)), float(p.tau.iat[0]))
    keep = [c for c in p.columns if c not in ap.columns or c == "ID_PLAYER"]
    out = p[keep].merge(ap, on="ID_PLAYER", how="inner")
    out["PAx"] = out.pts - out.xP
    out["aproximado"] = True
    return out


def player_table(season: int, include: dict[str, bool]) -> pd.DataFrame:
    """Una fila por jugador de la temporada: PAx oficial (PyMC) o aproximado (Laplace, D17)."""
    return _player_table(season, tuple(include.get(f, True) for f in FLAGS)).copy()


def percentiles(tab: pd.DataFrame, pid: str, min_shots: int, by_role: bool) -> tuple[pd.Series, int]:
    """Percentil (0-100) de cada métrica del jugador frente a su rol o a la liga.
    Devuelve (percentiles, tamaño del grupo de comparación)."""
    me = tab[tab.ID_PLAYER == pid].iloc[0]
    ref = tab[tab.tiros >= min_shots]
    if by_role and pd.notna(me.get("rol")):
        ref = ref[ref.rol == me.rol]
    out = {}
    for m in PCT_METRICS:
        x = ref[m].dropna()
        if pd.isna(me.get(m)) or x.empty:
            continue
        out[m] = 100 * ((x < me[m]).mean() + 0.5 * (x == me[m]).mean())   # percentil de rango medio
    return pd.Series(out), len(ref)


def hexbin(sh: pd.DataFrame, size: float = 60.0, min_n: int = 1) -> pd.DataFrame:
    """Agrega tiros en hexágonos de lado `size` cm (orientación con vértice arriba).
    Devuelve centro (x, y), n, xP por tiro, puntos por tiro y diferencia."""
    if sh.empty:
        return pd.DataFrame(columns=["x", "y", "n", "xp", "pps", "dif"])
    x, y = sh.COORD_X.to_numpy(float), sh.COORD_Y.to_numpy(float)
    w, h = np.sqrt(3) * size, 1.5 * size
    # dos retículas rectangulares de periodo (w, 2h), la segunda desplazada (w/2, h);
    # cada tiro va al centro más cercano de las dos (es exactamente su hexágono)
    cx1, cy1 = np.round(x / w) * w, np.round(y / (2 * h)) * 2 * h
    cx2 = (np.round(x / w - 0.5) + 0.5) * w
    cy2 = (np.round(y / (2 * h) - 0.5) + 0.5) * 2 * h
    use1 = (x - cx1) ** 2 + (y - cy1) ** 2 <= (x - cx2) ** 2 + (y - cy2) ** 2
    d = pd.DataFrame({"x": np.where(use1, cx1, cx2).round(1), "y": np.where(use1, cy1, cy2).round(1),
                      "xp": sh.p_xp.to_numpy(float) * sh.value.to_numpy(),
                      "pts": sh.made.to_numpy() * sh.value.to_numpy()})
    g = d.groupby(["x", "y"]).agg(n=("xp", "size"), xp=("xp", "mean"), pps=("pts", "mean")).reset_index()
    g["dif"] = g.pps - g.xp
    return g[g.n >= min_n]


def summary(sh: pd.DataFrame) -> dict:
    n = len(sh)
    xp = float((sh.p_xp * sh.value).sum())
    pts = float((sh.made * sh.value).sum())
    return {"n": n, "xp_tiro": xp / n if n else np.nan, "pps": pts / n if n else np.nan,
            "pax100": 100 * (pts - xp) / n if n else np.nan}
