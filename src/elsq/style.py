"""Rasgos de estilo de juego por jugador y temporada (para el clustering de roles, D12)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import PBP_NUM, game_clock, normalize

# Lados desde el punto de vista del atacante, mirando a la canasta (convención "de médico", D13):
# en los mapas, con el aro abajo, la derecha del lector es la izquierda del atacante.
# COORD_X > 0 (derecha del gráfico) = izquierda (izq); COORD_X < 0 = derecha (der).
ZONES = ["aro", "zona", "media", "triple_esq_der", "triple_45_der", "triple_frontal",
         "triple_45_izq", "triple_esq_izq"]
FG_EVENTS = {"2FGM", "3FGM", "2FGA", "3FGA", "2FGAB", "3FGAB"}
STOP_EVENTS = {"D", "O", "TO", "ST", "JB", "BP", "EP"}


def shot_zone(df: pd.DataFrame) -> pd.Series:
    """8 zonas geométricas. Aro: < 1,25 m. Zona: pintura. Media: resto de dobles.
    Triples por ángulo: esquina |theta| >= 67,5°, 45° entre 22,5° y 67,5°, frontal < 22,5°."""
    x, y, d, ang = df.COORD_X, df.COORD_Y, df.dist_cm, df.angle_deg
    side = np.where(x < 0, "der", "izq")
    z = np.where(df.is_three == 1,
                 np.where(ang.abs() >= 67.5, "triple_esq_", np.where(ang.abs() >= 22.5, "triple_45_", "triple_frontal")),
                 np.where(d < 125, "aro", np.where((x.abs() < 245) & (y < 422.5), "zona", "media")))
    z = pd.Series(z, index=df.index)
    lateral = z.isin(["triple_esq_", "triple_45_"])
    z[lateral] = z[lateral] + pd.Series(side, index=df.index)[lateral]
    return z


def assisted_flags(pbp: pd.DataFrame) -> pd.DataFrame:
    """Canasta asistida = hay un 'AS' del mismo equipo después de la canasta y antes del siguiente
    tiro de campo o cambio de posesión. El 'AS' puede llegar 1-3 s después en el reloj, y en el
    2+1 aparece tras el tiro libre, así que no se exige el mismo instante."""
    pbp = normalize(pbp, PBP_NUM).sort_values(["Gamecode", "TRUE_NUMBEROFPLAY"])
    out = []
    for game, g in pbp.groupby("Gamecode", sort=False):
        pt, tm, mk, nb = (g[c].to_numpy() for c in ("PLAYTYPE", "CODETEAM", "MARKERTIME", "NUMBEROFPLAY"))
        for i in np.where(np.isin(pt, ["2FGM", "3FGM"]))[0]:
            a = False
            for j in range(i + 1, min(i + 8, len(pt))):
                if pt[j] in FG_EVENTS or pt[j] in STOP_EVENTS:
                    break
                if pt[j] == "AS" and tm[j] == tm[i]:
                    a = True
                    break
            out.append((game, nb[i], a))
    return pd.DataFrame(out, columns=["Gamecode", "NUMBEROFPLAY", "assisted"])


def free_throws(pbp: pd.DataFrame) -> pd.DataFrame:
    p = normalize(pbp, PBP_NUM)
    ft = p[p.PLAYTYPE.isin(["FTM", "FTA"])]
    return ft.groupby("PLAYER_ID").size().rename("tiros_libres").reset_index().rename(columns={"PLAYER_ID": "ID_PLAYER"})


def style_table(shots_xp: pd.DataFrame, pbp_by_season: dict, min_shots: int = 100) -> pd.DataFrame:
    rows = []
    for s, g in shots_xp.groupby("Season"):
        g = g.copy()
        g["zone"] = shot_zone(g)
        ast = assisted_flags(pbp_by_season[s])
        g = g.merge(ast, left_on=["Gamecode", "NUM_ANOT"], right_on=["Gamecode", "NUMBEROFPLAY"], how="left")
        shares = pd.crosstab(g.ID_PLAYER, g.zone).reindex(columns=ZONES, fill_value=0)
        n = shares.sum(1)
        t = pd.DataFrame({"Season": s, "ID_PLAYER": shares.index, "tiros": n.values})
        for z in ZONES:
            t[f"n_{z}"] = shares[z].values
        made = g[g.made == 1]
        t["pct_asistidas"] = t.ID_PLAYER.map(made.groupby("ID_PLAYER").assisted.mean())
        t["canastas"] = t.ID_PLAYER.map(made.groupby("ID_PLAYER").size()).fillna(0)
        t = t.merge(free_throws(pbp_by_season[s]), on="ID_PLAYER", how="left").fillna({"tiros_libres": 0})
        t["ft_por_tiro"] = t.tiros_libres / t.tiros
        agg = g.groupby("ID_PLAYER").agg(pct_transicion=("is_transition", "mean"),
                                         pct_segunda=("is_second_chance", "mean"),
                                         seg_posesion=("sec_in_poss", "median"),
                                         jugador=("PLAYER", "first"),
                                         equipo=("TEAM", lambda x: "/".join(sorted(set(x)))))
        rows.append(t.merge(agg, left_on="ID_PLAYER", right_index=True))
    out = pd.concat(rows, ignore_index=True)
    return out[out.tiros >= min_shots].reset_index(drop=True)


def clr(counts: np.ndarray, prior: float = 0.5) -> np.ndarray:
    """Log-cociente centrado de Aitchison sobre proporciones suavizadas (prior de Jeffreys, 0,5 por zona)."""
    p = (counts + prior) / (counts + prior).sum(1, keepdims=True)
    lp = np.log(p)
    return lp - lp.mean(1, keepdims=True)


def clr_league(counts: np.ndarray, strength: float = 8.0) -> np.ndarray:
    """CLR con prior proporcional a la liga (D14): suma a cada jugador `strength` tiros
    repartidos como el reparto medio de la liga, p = (n + a·q) / (N + a). Evita que la
    diferencia entre 0 y 3 tiros en una zona se convierta en un salto grande en escala log."""
    q = counts.sum(0) / counts.sum()
    p = (counts + strength * q) / (counts + strength * q).sum(1, keepdims=True)
    lp = np.log(p)
    return lp - lp.mean(1, keepdims=True)


def estimate_strength(counts: np.ndarray) -> float:
    """Bayes empírico: fuerza a del prior Dirichlet(a·q) que maximiza la verosimilitud marginal
    Dirichlet-multinomial de los recuentos por zona, con q = reparto medio de la liga."""
    from scipy.optimize import minimize_scalar
    from scipy.special import gammaln
    q = counts.sum(0) / counts.sum()
    n = counts.sum(1)

    def nll(log_a):
        a = np.exp(log_a)
        return -(gammaln(a) - gammaln(n + a) + (gammaln(counts + a * q) - gammaln(a * q)).sum(1)).sum()

    return float(np.exp(minimize_scalar(nll, bounds=(-3, 8), method="bounded").x))
