"""Mano caliente (D28): ¿acierta más un jugador que viene de meter más de lo esperado?

La hipótesis nula baraja los aciertos de cada jugador dentro de cada partido, dado cuántos
metió y según la dificultad de cada tiro (Bernoulli condicionada). Así se descuentan su
talento, cómo tiene el día y el sesgo de Miller y Sanjurjo. Fórmulas: docs/metodologia.md, 6.8.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GAME = ["Season", "Gamecode", "ID_PLAYER"]


def study_shots(d: pd.DataFrame) -> pd.DataFrame:
    """Tiros del estudio, en orden dentro de cada jugador-partido."""
    keep = (d.Season != 2019) & (d.is_buzzer == 0) & (d.is_heave == 0) & (d.is_garbage == 0)
    return d[keep].sort_values(GAME + ["t_game", "NUM_ANOT"]).reset_index(drop=True)


class Games:
    """Tiros en matrices (jugador-partido x orden). `y` vale 0 en las casillas vacías."""

    def __init__(self, group: np.ndarray, p: np.ndarray):
        # `group` debe venir ordenado: los tiros de un jugador-partido, seguidos
        start = np.r_[True, group[1:] != group[:-1]]
        self.row = np.cumsum(start) - 1
        first = np.flatnonzero(start)
        self.col = np.arange(len(group)) - first[self.row]
        self.size = np.diff(np.r_[first, len(group)])
        self.shape = (len(first), int(self.size.max()))
        self.mask = self.to_matrix(np.ones(len(group))) > 0
        self.p = self.to_matrix(p)

    def to_matrix(self, x: np.ndarray) -> np.ndarray:
        m = np.zeros(self.shape)
        m[self.row, self.col] = x
        return m


def suffix_esf(w: np.ndarray) -> np.ndarray:
    """R[i, g, k] = e_k(w_i, ..., w_N) en cada partido; con w = 0 en las casillas vacías."""
    g, n = w.shape
    r = np.zeros((n + 1, g, n + 1))
    r[n, :, 0] = 1
    for i in range(n - 1, -1, -1):
        r[i] = r[i + 1]
        r[i, :, 1:] += w[:, i, None] * r[i + 1, :, :-1]
    return r


class ConditionalShuffle:
    """Muestrea aciertos dado el total de canastas de cada partido, con P proporcional a los odds."""

    def __init__(self, games: Games, k: np.ndarray):
        w = np.where(games.mask, games.p / (1 - games.p), 0.0)
        self.w, self.k, self.mask = w, k.astype(int), games.mask
        # probabilidad de meter el tiro i si quedan k canastas por repartir desde i
        r = suffix_esf(w)
        with np.errstate(divide="ignore", invalid="ignore"):
            pr = w.T[:, :, None] * np.concatenate([np.zeros_like(r[1:, :, :1]), r[1:, :, :-1]], 2) / r[:-1]
        self.pr = np.nan_to_num(pr).astype(np.float32)

    def draw(self, rng: np.random.Generator) -> np.ndarray:
        g, n = self.w.shape
        left, idx, y = self.k.copy(), np.arange(g), np.zeros((g, n))
        u = rng.random((n, g), dtype=np.float32)
        for i in range(n):
            hit = u[i] < self.pr[i, idx, left]
            y[:, i] = hit
            left -= hit
        return y


def heat(y: np.ndarray, p: np.ndarray, memory: int, include_current: bool = False) -> np.ndarray:
    """Canastas de más sobre lo esperado en los `memory` tiros anteriores (o incluido el actual)."""
    c = np.cumsum(np.pad(y - p, ((0, 0), (1, 0))), axis=1)  # c[:, i] = suma de los i primeros
    n = y.shape[1]
    end = np.arange(n) + int(include_current)
    return c[:, end] - c[:, np.maximum(end - memory, 0)]


def slope_sums(s: np.ndarray, r: np.ndarray, use: np.ndarray) -> np.ndarray:
    """Sumas por partido (n, S, r, S*r, S^2), suficientes para la pendiente de r sobre S."""
    s, r = np.where(use, s, 0.0), np.where(use, r, 0.0)
    return np.stack([use.sum(1), s.sum(1), r.sum(1), (s * r).sum(1), (s * s).sum(1)], 1)


def slope(t: np.ndarray) -> np.ndarray:
    """Pendiente de mínimos cuadrados a partir de las sumas (última dimensión)."""
    n, s, r, sr, ss = np.moveaxis(np.asarray(t, float), -1, 0)
    return (sr - s * r / n) / (ss - s * s / n)


def streak_sums(y: np.ndarray, p: np.ndarray, use: np.ndarray) -> np.ndarray:
    """Sumas por partido para comparar tras 3 aciertos y tras 3 fallos: (n1, r1, n0, r0)."""
    prev = np.zeros_like(y)
    for k in (1, 2, 3):
        prev[:, k:] += y[:, :-k]
    e = y - p
    hot, cold = use & (prev == 3), use & (prev == 0)
    return np.stack([hot.sum(1), (e * hot).sum(1), cold.sum(1), (e * cold).sum(1)], 1)


def streak_diff(t: np.ndarray) -> np.ndarray:
    n1, r1, n0, r0 = np.moveaxis(np.asarray(t, float), -1, 0)
    return r1 / n1 - r0 / n0


def simulate_hot(p: np.ndarray, mask: np.ndarray, beta: float, rng: np.random.Generator,
                 level: np.ndarray | float = 0.0, memory: int = 3) -> np.ndarray:
    """Partidos con mano caliente conocida: logit P = nivel + logit p + beta * S (desde el 4.º tiro)."""
    g, n = p.shape
    q = np.clip(p, 1e-6, 1 - 1e-6)
    lo, y = np.log(q / (1 - q)) + np.reshape(level, (-1, 1)), np.zeros((g, n))
    for i in range(n):
        s = (y[:, i - memory:i] - p[:, i - memory:i]).sum(1) if i >= memory else 0.0
        y[:, i] = (rng.random(g) < 1 / (1 + np.exp(-(lo[:, i] + beta * s)))) & mask[:, i]
    return y


def bootstrap(sums: np.ndarray, null_mean: np.ndarray, cluster: np.ndarray, stat, rng, reps: int = 2000):
    """Bootstrap por jugadores de stat(observado) - stat(media bajo la nula)."""
    c = pd.factorize(cluster)[0]
    m = c.max() + 1
    agg = lambda t: np.stack([np.bincount(c, t[:, j], m) for j in range(t.shape[1])], 1)
    a, b = agg(sums), agg(null_mean)
    w = rng.multinomial(m, np.full(m, 1 / m), size=reps).astype(float)
    return stat(w @ a) - stat(w @ b)


def shrink(b: np.ndarray, se: np.ndarray):
    """Normal-normal: b_j ~ N(theta_j, se_j^2), theta_j ~ N(mu, tau^2), con tau por máxima verosimilitud."""
    from scipy.optimize import minimize_scalar

    def fit(tau):
        v = se**2 + tau**2
        mu = np.sum(b / v) / np.sum(1 / v)
        return mu, 0.5 * np.sum(np.log(v) + (b - mu) ** 2 / v)

    hi = float(np.std(b)) * 2 + 1e-9
    tau = minimize_scalar(lambda t: fit(t)[1], bounds=(0, hi), method="bounded").x
    if fit(0.0)[1] <= fit(tau)[1]:
        tau = 0.0
    mu = fit(tau)[0]
    f = tau**2 / (tau**2 + se**2)
    return mu, tau, mu + f * (b - mu), np.sqrt(f) * se


def expit(x):
    return 1 / (1 + np.exp(-x))


def logit(p):
    return np.log(p / (1 - p))


def level_without_game(y, p, kind, player, game, tau) -> np.ndarray:
    """p con el nivel del jugador en cada tipo de tiro, estimado sin ese partido y con shrinkage (tau en logit)."""
    m = int(kind.max()) + 1
    a, b = player * m + kind, game * m + kind
    e, v = y - p, p * (1 - p)
    ea, va, eb, vb = (np.bincount(i, x) for i, x in ((a, e), (a, v), (b, e), (b, v)))
    return expit(logit(p) + (ea[a] - eb[b]) / (va[a] - vb[b] + 1 / np.asarray(tau)[kind] ** 2))


def direct_slope(games: Games, y: np.ndarray, memory: int = 3) -> float:
    """Medida directa (D29): pendiente de Y - p sobre S sin barajar. No depende de cuántos tiros acaba lanzando."""
    use = games.mask & (np.arange(games.shape[1]) >= memory)
    return float(slope(slope_sums(heat(y, games.p, memory), y - games.p, use).sum(0)))
