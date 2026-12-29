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


# ---------- previsiones por jornada (D23) ----------
FORECASTS = APP.parent / "forecasts"
FC_SEASON = 2026


def nice_name(s: str) -> str:
    """'NUNN, KENDRICK' -> 'Kendrick Nunn'."""
    s = str(s)
    if "," in s:
        ap, no = s.split(",", 1)
        s = f"{no.strip()} {ap.strip()}"
    return s.title()


@lru_cache(maxsize=1)
def load_manifest() -> dict:
    import json
    f = FORECASTS / "manifest.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


@lru_cache(maxsize=1)
def load_forecasts() -> pd.DataFrame:
    """Todas las previsiones de la temporada (una fila por jugador y jornada), con su pmf."""
    files = sorted((FORECASTS / f"E{FC_SEASON}").glob("R??.parquet"))
    if not files:
        return pd.DataFrame()
    fc = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    fc["nombre"] = fc["PLAYER"].map(nice_name)
    return fc


@lru_cache(maxsize=1)
def load_evaluation() -> pd.DataFrame:
    f = FORECASTS / f"E{FC_SEASON}" / "evaluacion.parquet"
    if not f.exists():
        return pd.DataFrame()
    ev = pd.read_parquet(f)
    ev["nombre"] = ev["PLAYER"].map(nice_name)
    return ev


GAMES = APP.parent / "data" / "raw" / f"games_E{FC_SEASON}.parquet"


@lru_cache(maxsize=1)
def load_games() -> pd.DataFrame:
    """Partidos terminados de la temporada (la tarea diaria solo guarda los jugados)."""
    cols = ["Round", "homecode", "awaycode"]
    return pd.read_parquet(GAMES, columns=cols) if GAMES.exists() else pd.DataFrame(columns=cols)


def finished_teams(rnd: int) -> set:
    """Equipos cuyo partido de la jornada ha terminado y ya tiene resultados (D32). No basta con mirar los
    resultados: un jugador que cambió de equipo tras congelar puede tenerlos sin que su equipo haya jugado."""
    ev, g = load_evaluation(), load_games()
    if not len(ev):
        return set()
    g = g[g.Round == rnd]
    return (set(g.homecode) | set(g.awaycode)) & set(ev.loc[ev.Round == rnd, "TEAM"])


def round_status(rnd: int) -> str:
    """"jugada" si han terminado todos los equipos con previsión, "en_juego" si solo algunos, o "por_jugar"."""
    fc = load_forecasts()
    teams, done = set(fc.loc[fc.Round == rnd, "TEAM"]), finished_teams(rnd)
    return "por_jugar" if not done else "jugada" if teams <= done else "en_juego"


def forecast_rounds() -> pd.DataFrame:
    """Jornadas con previsión: tipo (congelada / reconstruida), fecha de creación y estado (round_status)."""
    man = load_manifest()
    rows = []
    for k, v in man.items():
        if not k.startswith(f"E{FC_SEASON}_R"):
            continue
        r = int(k.split("_R")[1])
        rows.append({"Round": r, "tipo": v["tipo"], "creada_utc": v["creada_utc"], "sha256": v["sha256"],
                     "jugadores": v["jugadores"], "estado": round_status(r)})
    return pd.DataFrame(rows).sort_values("Round", ascending=False).reset_index(drop=True) if rows else pd.DataFrame()


def round_table(rnd: int) -> pd.DataFrame:
    """Previsión de una jornada con el resultado de quien ya jugó. `estado`: "jugado", "pendiente" (su equipo
    aún no tiene resultado) o "no_jugo" (su equipo terminó y él no jugó)."""
    fc = load_forecasts()
    fc = fc[fc.Round == rnd].drop(columns="pmf")
    ev = load_evaluation()
    if len(ev):
        cols = ["ID_PLAYER", "pts_real", "fga_real", "percentil", "dentro", "xP_tiros_reales", "percentil_acierto"]
        fc = fc.merge(ev.loc[ev.Round == rnd, cols], on="ID_PLAYER", how="left")
    else:
        fc["pts_real"] = np.nan
    fc["estado"] = np.where(fc.pts_real.notna(), "jugado",
                            np.where(fc.TEAM.isin(finished_teams(rnd)), "no_jugo", "pendiente"))
    return fc.reset_index(drop=True)


def pmf_of(rnd: int, pid: str) -> np.ndarray:
    fc = load_forecasts()
    r = fc[(fc.Round == rnd) & (fc.ID_PLAYER == pid)]
    return np.asarray(r.pmf.iloc[0], float) if len(r) else np.array([])


def verdict(pct: float) -> str:
    """Clave de texto para un percentil: por encima del rango (>90), por debajo (<10) o normal."""
    if pd.isna(pct):
        return "fc_dnp"
    return "fc_above" if pct > 90 else "fc_below" if pct < 10 else "fc_normal"


def range_side(pts, lo, hi):
    """Vista de una jornada: "above", "below" o "in". Caer justo en un extremo del rango cuenta como fuera
    (verde o rojo), salvo hacer 0 cuando el rango empieza en 0, que es lo normal (decidido por Sergio, 23 dic).
    La cobertura de «¿Nos podemos fiar?» sigue contando los extremos como dentro."""
    pts, lo, hi = np.asarray(pts, float), np.asarray(lo, float), np.asarray(hi, float)
    below = (pts < lo) | ((pts == lo) & (lo > 0) & (lo < hi))
    above = ~below & ((pts > hi) | ((pts == hi) & (lo < hi)))
    return np.where(above, "above", np.where(below, "below", "in"))


def level(pct: float) -> str:
    """Clave de texto de 5 niveles para un percentil frente a sí mismo (50 = su partido típico)."""
    return ("lv_much_better" if pct >= 90 else "lv_better" if pct >= 65 else "lv_normal" if pct > 35
            else "lv_worse" if pct > 10 else "lv_much_worse")


def gauge_svg(pct: float, label: str = "", w: int = 220) -> str:
    """Imagen pequeña (data URI SVG) para una celda de tabla: barra de rojo a gris a verde con un marcador
    en el percentil (0 = peor partido posible, 50 = su partido típico, 100 = el mejor) y la palabra al lado."""
    import base64
    from html import escape
    if pd.isna(pct):
        return ""
    x = 12 + float(pct)                                 # barra de 100 px, de x = 12 a x = 112
    svg = f"""<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='28' viewBox='0 0 {w} 28'>
<defs><linearGradient id='g' x1='0' x2='1'><stop offset='0' stop-color='#d6453d'/>
<stop offset='0.5' stop-color='#b4b4b4'/><stop offset='1' stop-color='#1a9e4b'/></linearGradient></defs>
<rect x='12' y='10' width='100' height='8' rx='4' fill='url(#g)'/>
<line x1='62' x2='62' y1='6' y2='22' stroke='#888' stroke-width='1' stroke-dasharray='2,2'/>
<circle cx='{x:.1f}' cy='14' r='6' fill='white' stroke='#222' stroke-width='2'/>
<text x='122' y='18.5' font-family='sans-serif' font-size='12' fill='#888'>{escape(label)}</text></svg>"""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def calibration() -> pd.DataFrame:
    """Por jornada: actuaciones, % dentro del rango del modelo y de la referencia."""
    ev = load_evaluation()
    if not len(ev):
        return pd.DataFrame()
    return ev.groupby(["Round", "tipo"], as_index=False).agg(
        n=("dentro", "size"), dentro=("dentro", "mean"), ref_dentro=("ref_dentro", "mean"),
        encima=("pts_real", lambda x: (x > ev.loc[x.index, "hi"]).mean()),
        debajo=("pts_real", lambda x: (x < ev.loc[x.index, "lo"]).mean()))


# ---------- datos que cambian con la tarea diaria (D27) ----------
_SEEN: list = [None]


def data_version() -> float:
    """Última modificación de los datos que lee la app. La tarea diaria los cambia en el repositorio, y
    en Streamlit Community Cloud un push actualiza los ficheros sin reiniciar el proceso."""
    files = [*DATA.glob("*"), *FORECASTS.rglob("*"), GAMES]
    return max((f.stat().st_mtime for f in files if f.is_file()), default=0.0)


def refresh_if_changed(*extra_caches) -> bool:
    """Vacía las cachés si los datos han cambiado desde la última vez. Devuelve True si las vació."""
    v, changed = data_version(), False
    if _SEEN[0] is not None and v != _SEEN[0]:
        for fn in (load_shots, load_players, load_teams, load_roles, _player_table,
                   load_manifest, load_forecasts, load_evaluation, load_games, *extra_caches):
            fn.cache_clear()
        changed = True
    _SEEN[0] = v
    return changed
