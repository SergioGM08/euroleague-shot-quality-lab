"""Previsiones por jornada (criterios C1-C6, D23): rango de puntos en tiros de campo de cada jugador.

Para la jornada R de la temporada S solo se usa lo ocurrido ANTES de la jornada (historia H):

1. Volumen: n ~ uniforme sobre el nº de tiros de campo de sus últimos 15 partidos jugados (C3).
   Un partido "jugado" es cualquiera en que aparece en el play-by-play (también con 0 tiros).
2. Tiros: se remuestrean con reemplazo de sus últimos 300 tiros; cada uno conserva su
   logit del GAM, z_i (posición y contexto).
3. Acierto: P(anota) = expit(z_i + c + alpha), con
   - c: desajuste global de la liga (D11) estimado con los últimos 20.000 tiros de H;
   - alpha ~ N(m_j, s_j^2): talento del jugador por Laplace (como D17) con previa N(0, tau^2),
     usando sus tiros de la temporada anterior y de la actual hasta la jornada (C2).
4. Puntos = suma de valor x anotado. Se repite B = 10.000 veces -> distribución (pmf) de puntos.

Después del partido, el percentil de rango medio  P(X < x) + 1/2 P(X = x)  dice dónde cayó lo
ocurrido dentro de su propia distribución.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.special import expit, logit
from scipy.stats import norm

N_GAMES, N_SHOTS, N_LEAGUE = 15, 300, 20_000      # C3 y ventana de la calibración global
MIN_GAMES, MIN_SHOTS = 5, 30                       # C4
LEVEL = 0.80                                       # C6
B = 10_000
MAX_PTS = 90


def game_dates(games: pd.DataFrame) -> pd.DataFrame:
    """Season, Gamecode, Round, fecha (datetime) de cada partido."""
    g = games.rename(columns={"gameCode": "Gamecode"})[["Season", "Gamecode", "Round", "date"]].copy()
    g["Season"] = g["Season"].astype(str).str.extract(r"(\d{4})")[0].astype(int)
    g["fecha"] = pd.to_datetime(g["date"], format="%b %d, %Y", errors="coerce")
    return g.drop(columns="date")


def appearances(pbp: pd.DataFrame) -> pd.DataFrame:
    """Un registro por (Season, Gamecode, ID_PLAYER, TEAM) para cada jugador que aparece en el play-by-play."""
    b = pbp[pbp["PLAYER_ID"].notna()].copy()
    b["ID_PLAYER"] = b["PLAYER_ID"].astype(str).str.strip()
    b = b[b["ID_PLAYER"] != ""]
    b["TEAM"] = b["CODETEAM"].astype(str).str.strip()
    out = b.groupby(["Season", "Gamecode", "ID_PLAYER"], as_index=False).agg(
        TEAM=("TEAM", "first"), PLAYER=("PLAYER", "first"))
    out["Season"] = out["Season"].astype(int)
    out["Gamecode"] = out["Gamecode"].astype(int)
    return out


def player_games(app: pd.DataFrame, shots: pd.DataFrame, dates: pd.DataFrame) -> pd.DataFrame:
    """Partidos jugados por cada jugador con sus tiros de campo y puntos en ellos (0 si no tiró)."""
    s = shots.groupby(["Season", "Gamecode", "ID_PLAYER"], as_index=False).agg(
        fga=("made", "size"), pts=("pts", "sum"))
    g = app.merge(s, on=["Season", "Gamecode", "ID_PLAYER"], how="left").fillna({"fga": 0, "pts": 0})
    g = g.merge(dates, on=["Season", "Gamecode"], how="left")
    g[["fga", "pts"]] = g[["fga", "pts"]].astype(int)
    return g.sort_values(["fecha", "Season", "Gamecode"]).reset_index(drop=True)


def league_offset(z: np.ndarray, y: np.ndarray, iters: int = 30) -> float:
    c = 0.0
    for _ in range(iters):
        q = expit(z + c)
        c += (y.sum() - q.sum()) / max((q * (1 - q)).sum(), 1e-12)
    return c


def laplace_alpha(z: np.ndarray, y: np.ndarray, tau: float) -> tuple[float, float]:
    """Moda y desviación de la posterior de alpha (un jugador), previa N(0, tau^2)."""
    a = 0.0
    for _ in range(50):
        q = expit(z + a)
        step = ((y - q).sum() - a / tau**2) / ((q * (1 - q)).sum() + 1 / tau**2)
        a += step
        if abs(step) < 1e-10:
            break
    q = expit(z + a)
    return a, 1 / np.sqrt((q * (1 - q)).sum() + 1 / tau**2)


def simulate(n_hist: np.ndarray, z_pool: np.ndarray, v_pool: np.ndarray, c: float,
             m: float, s: float, rng: np.random.Generator, b: int = B) -> np.ndarray:
    """pmf de los puntos (longitud MAX_PTS + 1) por Monte Carlo."""
    n = rng.choice(n_hist, size=b)
    nmax = max(int(n.max()), 1)
    alpha = rng.normal(m, s, size=b)
    pick = rng.integers(0, len(z_pool), size=(b, nmax))
    p = expit(z_pool[pick] + c + alpha[:, None])
    made = rng.random((b, nmax)) < p
    mask = np.arange(nmax)[None, :] < n[:, None]
    pts = (made * mask * v_pool[pick]).sum(1).clip(0, MAX_PTS)
    return np.bincount(pts, minlength=MAX_PTS + 1) / b


def pmf_summary(pmf: np.ndarray, level: float = LEVEL) -> dict:
    cdf = np.cumsum(pmf)
    lo_q, hi_q = (1 - level) / 2, 1 - (1 - level) / 2
    x = np.arange(len(pmf))
    return {"media": float((x * pmf).sum()), "lo": int(np.searchsorted(cdf, lo_q - 1e-12)),
            "hi": int(np.searchsorted(cdf, hi_q - 1e-12)), "mediana": int(np.searchsorted(cdf, 0.5 - 1e-12))}


def percentile_mid(pmf: np.ndarray, x: int) -> float:
    """Percentil de rango medio de x en la pmf (0-100)."""
    x = int(min(max(x, 0), len(pmf) - 1))
    return float(min(100.0, 100 * (pmf[:x].sum() + 0.5 * pmf[x])))


def crps_pmf(pmf: np.ndarray, x: int) -> float:
    """CRPS de una distribución discreta en los enteros: sum_k (F(k) - 1{k >= x})^2."""
    F = np.cumsum(pmf)
    k = np.arange(len(pmf))
    return float(((F - (k >= x)) ** 2).sum())


def crps_normal(mu: float, sd: float, x: float) -> float:
    sd = max(sd, 1e-6)
    w = (x - mu) / sd
    return float(sd * (w * (2 * norm.cdf(w) - 1) + 2 * norm.pdf(w) - 1 / np.sqrt(np.pi)))


def forecast_round(season: int, rnd: int, shots: pd.DataFrame, pg: pd.DataFrame, tau: float,
                   teams_playing: set[str] | None = None, seed: int = 0) -> pd.DataFrame:
    """Previsión de la jornada `rnd` con la historia anterior a ella.

    shots: tiros con Season, Gamecode, ID_PLAYER, made, value, p_xp (GAM sin ajustar) y Round/fecha.
    pg: salida de player_games (con Round). teams_playing: equipos de la jornada (None = todos).
    """
    before = lambda d: (d.Season < season) | ((d.Season == season) & (d.Round < rnd))   # noqa: E731
    H = shots[before(shots) & (shots.Season != 2019)]                                    # D1
    G = pg[before(pg) & (pg.Season != 2019)]
    z_all = logit(H["p_xp"].clip(1e-6, 1 - 1e-6).to_numpy())
    last = slice(-N_LEAGUE, None)
    c = league_offset(z_all[last], H["made"].to_numpy(float)[last])

    # equipo actual: el de su último partido; en la temporada en curso si ya ha jugado en ella
    cur = G.groupby("ID_PLAYER").tail(1).set_index("ID_PLAYER")
    rng = np.random.default_rng([seed, season, rnd])
    Hs = H.assign(z=z_all).groupby("ID_PLAYER")
    rows = []
    for pid, gl in G.groupby("ID_PLAYER"):
        gl = gl.tail(N_GAMES)
        info = cur.loc[pid]
        if rnd > 1 and info.Season != season:          # ya no juega en la liga (o aún no ha debutado)
            continue
        if rnd == 1 and info.Season != season - 1:
            continue
        if teams_playing is not None and info.TEAM not in teams_playing:
            continue
        if pid not in Hs.groups:
            continue
        hp = Hs.get_group(pid)
        pool = hp.tail(N_SHOTS)
        if len(gl) < MIN_GAMES or len(pool) < MIN_SHOTS:
            continue
        lvl = hp[hp.Season >= season - 1]                # C2: temporada anterior + actual hasta R
        if len(lvl) == 0:
            lvl = pool
        m, s = laplace_alpha(lvl.z.to_numpy() + c, lvl.made.to_numpy(float), tau)
        pmf = simulate(gl.fga.to_numpy(), pool.z.to_numpy(), pool.value.to_numpy(int), c, m, s, rng)
        r = {"Season": season, "Round": rnd, "ID_PLAYER": pid, "PLAYER": info.PLAYER, "TEAM": info.TEAM,
             "n_partidos": len(gl), "n_tiros_pool": len(pool), "fga_media": gl.fga.mean(),
             "alpha_media": m, "alpha_sd": s, "c_liga": c,
             # referencia sencilla: media y desviación de sus puntos en esos mismos 15 partidos
             "ref_media": gl.pts.mean(), "ref_sd": gl.pts.std(ddof=1)}
        r.update(pmf_summary(pmf))
        r["pmf"] = pmf.astype("float32")
        rows.append(r)
    return pd.DataFrame(rows)


def given_shots(fc: pd.DataFrame, shots: pd.DataFrame, b: int = 4000, seed: int = 0) -> pd.DataFrame:
    """Después del partido: con los tiros que REALMENTE hizo, cuántos puntos eran de esperar con su
    nivel previo (m_j, s_j y c de la previsión) y en qué percentil cayó lo que anotó.
    Separa el acierto (¿metió más de lo normal?) del volumen (¿tiró más o menos?)."""
    sh = shots.merge(fc[["Season", "Round", "ID_PLAYER", "alpha_media", "alpha_sd", "c_liga"]],
                     on=["Season", "Round", "ID_PLAYER"])
    sh = sh.assign(z=logit(sh["p_xp"].clip(1e-6, 1 - 1e-6)))
    rng = np.random.default_rng(seed)
    rows = []
    for (s, r, pid), g in sh.groupby(["Season", "Round", "ID_PLAYER"]):
        alpha = rng.normal(g.alpha_media.iloc[0], g.alpha_sd.iloc[0], size=b)
        p = expit(g.z.to_numpy()[None, :] + g.c_liga.iloc[0] + alpha[:, None])
        pts = ((rng.random(p.shape) < p) * g.value.to_numpy()[None, :]).sum(1)
        x = int(g.pts.sum())
        rows.append({"Season": s, "Round": r, "ID_PLAYER": pid, "xP_tiros_reales": float(p.mean(0) @ g.value),
                     "percentil_acierto": float(100 * ((pts < x).mean() + 0.5 * (pts == x).mean()))})
    return pd.DataFrame(rows, columns=["Season", "Round", "ID_PLAYER", "xP_tiros_reales", "percentil_acierto"])


def evaluate(fc: pd.DataFrame, actual: pd.DataFrame, rng_seed: int = 0) -> pd.DataFrame:
    """Une previsión y resultado (solo jugadores que jugaron, C4) y calcula percentil, cobertura y CRPS."""
    d = fc.merge(actual, on=["Season", "Round", "ID_PLAYER"], how="inner")
    rng = np.random.default_rng(rng_seed)
    z = norm.ppf(1 - (1 - LEVEL) / 2)
    out = []
    for r in d.itertuples(index=False):
        pmf = np.asarray(r.pmf, float)
        x = int(r.pts_real)
        F_lo = pmf[:min(x, len(pmf))].sum()
        out.append({
            "percentil": percentile_mid(pmf, x),
            "pit": F_lo + rng.random() * pmf[min(x, len(pmf) - 1)],        # PIT aleatorizado (discreto)
            "dentro": r.lo <= x <= r.hi,
            "crps": crps_pmf(pmf, x),
            "ref_lo": max(r.ref_media - z * r.ref_sd, 0), "ref_hi": r.ref_media + z * r.ref_sd,
            "ref_dentro": max(r.ref_media - z * r.ref_sd, 0) <= x <= r.ref_media + z * r.ref_sd,
            "ref_crps": crps_normal(r.ref_media, r.ref_sd, x),
            "ref_pit": norm.cdf((x - r.ref_media) / max(r.ref_sd, 1e-6)),
        })
    return pd.concat([d.drop(columns="pmf").reset_index(drop=True), pd.DataFrame(out)], axis=1)
