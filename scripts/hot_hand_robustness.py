"""Mano caliente: revisión crítica de la medida directa (D29), sin simulaciones.

La referencia "sin racha" sale de los propios datos: se mira si venir caliente en OTRO partido del
mismo jugador y temporada predice el acierto en este. Eso recoge el nivel mal estimado, pero no
una racha. Además: tiros de dos y triples por separado, y ajuste por el partido (lo que comparten todos
los demás jugadores de los dos equipos, por tipo de tiro).

Uso, después de hot_hand.py: python scripts/hot_hand_robustness.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hot_hand as H  # noqa: E402
from elsq import hothand as hh  # noqa: E402
from elsq.players import season_offset  # noqa: E402

LAGS = 15    # partidos de distancia, hacia atrás y hacia delante, para la referencia
CHUNK = 40000


def by_code(code, *cols):
    return [np.bincount(code, c) for c in cols]


def season_adjusted(d: pd.DataFrame) -> np.ndarray:
    """p ajustada a la media de su temporada (D11)."""
    out, p = np.empty(len(d)), d.p_xp.clip(1e-4, 1 - 1e-4).to_numpy()
    for s in d.Season.unique():
        i = (d.Season == s).to_numpy()
        out[i] = hh.expit(hh.logit(p[i]) + season_offset(p[i], d.made.to_numpy(float)[i]))
    return out


def match_adjusted(y, p, kind, player, game, match, tau):
    """Suma a p el nivel del partido en cada tipo de tiro, estimado con los demás jugadores."""
    q = hh.level_without_game(y, p, kind, player, game, tau)
    e, v = y - q, q * (1 - q)
    a, b = match * 3 + kind, game * 3 + kind
    (ea, va), (eb, vb) = by_code(a, e, v), by_code(b, e, v)
    ka, kb, var = np.arange(len(ea)) % 3, np.arange(len(eb)) % 3, np.full(3, 1e-6)
    for j in np.unique(kind):  # covarianza entre jugadores distintos del mismo partido
        num = (ea[ka == j] ** 2).sum() - (eb[kb == j] ** 2).sum()
        var[j] = max(num / ((va[ka == j] ** 2).sum() - (vb[kb == j] ** 2).sum()), 1e-6)
    shift = (ea[a] - eb[b]) / (va[a] - vb[b] + 1 / var[kind])
    return hh.expit(hh.logit(p) + shift), np.sqrt(var)


def reference(y, p, kind, player, game, tau) -> np.ndarray:
    """Sumas por partido con S tomada de otro partido del jugador; ninguno de los dos entra en su nivel."""
    g = hh.Games(game, p)
    of = player[g.col == 0]
    n, m = len(of), of.max() + 1
    e, v = y - p, p * (1 - p)
    eg, vg = (np.bincount(game * 3 + kind, x, n * 3).reshape(-1, 3) for x in (e, v))
    ep, vp = (np.stack([np.bincount(of, x[:, j], m) for j in range(3)], 1) for x in (eg, vg))
    lo, k, z = hh.logit(np.where(g.mask, g.p, 0.5)), g.to_matrix(kind).astype(int), g.to_matrix(y)
    use = g.mask & (np.arange(g.shape[1]) >= 3)
    order, out = np.argsort(of, kind="stable"), np.zeros((n, 5))
    for lag in range(1, LAGS + 1):
        a, b = order[:-lag], order[lag:]
        same = of[a] == of[b]
        this, other = np.r_[a[same], b[same]], np.r_[b[same], a[same]]
        for i in range(0, len(this), CHUNK):
            t, o = this[i:i + CHUNK], other[i:i + CHUNK]
            level = (ep[of[t]] - eg[t] - eg[o]) / (vp[of[t]] - vg[t] - vg[o] + 1 / tau**2)
            q = lambda x: np.where(g.mask[x], hh.expit(lo[x] + np.take_along_axis(level, k[x], 1)), 0)
            s = hh.slope_sums(hh.heat(z[o], q(o), 3), z[t] - q(t), use[t] & use[o])
            for j in range(5):
                out[:, j] += np.bincount(t, s[:, j], n)
    return out


def measure(d: pd.DataFrame, p: np.ndarray, tau: np.ndarray, rng, match=False) -> dict:
    y = d.made.to_numpy(float)
    kind = np.where(d.is_three == 1, 2, np.where(d.dist_cm < 125, 0, 1))
    game = d.groupby(hh.GAME, sort=False).ngroup().to_numpy()
    player = d.groupby(["Season", "ID_PLAYER"]).ngroup().to_numpy()
    sd = None
    if match:
        p, sd = match_adjusted(y, p, kind, player, game, d.groupby(["Season", "Gamecode"]).ngroup().to_numpy(), tau)
    g = hh.Games(game, hh.level_without_game(y, p, kind, player, game, tau))
    z = g.to_matrix(y)
    use = g.mask & (np.arange(g.shape[1]) >= 3)
    obs = hh.slope_sums(hh.heat(z, g.p, 3), z - g.p, use)
    ref = reference(y, p, kind, player, game, tau)
    who = pd.factorize(d.ID_PLAYER.to_numpy()[g.col == 0])[0]
    se = 100 * hh.bootstrap(obs, ref, who, hh.slope, rng).std()
    o, r = 100 * float(hh.slope(obs.sum(0))), 100 * float(hh.slope(ref.sum(0)))
    out = {"observado_pp": o, "sin_racha_pp": r, "diferencia_pp": o - r, "error_pp": float(se), "z": (o - r) / float(se)}
    if match:
        out["sigma_partido_logit"] = [float(x) for x in sd]
    return out


def share_by_shot(d: pd.DataFrame, p: np.ndarray, tau: np.ndarray, rng) -> dict:
    """Reparto de tiros tras el último tiro, el anterior y el de antes, por separado."""
    y = d.made.to_numpy(float)
    kind = np.where(d.is_three == 1, 2, np.where(d.dist_cm < 125, 0, 1))
    game = d.groupby(hh.GAME, sort=False).ngroup().to_numpy()
    player = d.groupby(["Season", "ID_PLAYER"]).ngroup().to_numpy()
    e = pd.Series(y - hh.level_without_game(y, p, kind, player, game, tau))
    x = np.stack([e.groupby(game).shift(k).to_numpy() for k in range(3)], 1)
    use = np.isfinite(x).all(1) & d.share.notna().to_numpy()
    t = pd.DataFrame(np.c_[x[use], d.share.to_numpy()[use]])
    t = (t - t.groupby(player[use]).transform("mean")).to_numpy()
    who = pd.factorize(d.ID_PLAYER)[0][use]
    xx = np.stack([[np.bincount(who, t[:, i] * t[:, j]) for j in range(4)] for i in range(3)])
    fit = lambda w: np.linalg.solve(np.einsum("ijc,c->ij", xx[:, :3], w), np.einsum("ic,c->i", xx[:, 3], w))
    m = xx.shape[2]
    boot = np.array([fit(w) for w in rng.multinomial(m, np.full(m, 1 / m), size=500)])
    return {n: [100 * float(b), 100 * float(s)] for n, b, s in
            zip(("ultimo_tiro", "el_anterior", "dos_antes"), fit(np.ones(m)), boot.std(0))}


def main():
    raw = pd.read_parquet(H.ROOT / "data" / "processed" / "shots_xp.parquet")
    raw["share"] = H.next_share(raw)
    d = hh.study_shots(raw)
    t = json.loads((H.OUT / "resultados.json").read_text())["tau_por_tipo"]
    tau, rng = np.array([t["aro"], t["dos"], t["triple"]]), np.random.default_rng(H.SEED)
    res = {}
    three = (d.is_three == 1).to_numpy()
    for name, sel in (("todos", np.ones(len(d), bool)), ("tiros_de_dos", ~three), ("triples", three)):
        x = d[sel].reset_index(drop=True)
        raw_p, p = x.p_xp.clip(1e-4, 1 - 1e-4).to_numpy(), season_adjusted(d)[sel]
        res[name] = {"sin_ajuste_de_temporada": measure(x, raw_p, tau, rng), "con_ajuste_de_temporada": measure(x, p, tau, rng),
                     "con_ajuste_de_temporada_y_partido": measure(x, p, tau, rng, match=True)}
    res["reparto_por_tiro_pp"] = share_by_shot(d, season_adjusted(d), tau, rng)
    (H.OUT / "robustez.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
