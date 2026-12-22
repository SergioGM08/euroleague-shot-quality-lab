"""Estudio de la mano caliente (D28). Fórmulas y protocolo: docs/metodologia.md, 6.8.

Uso: python scripts/hot_hand.py   ->  reports/hot_hand/resultados.json y jugadores.csv
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsq import hothand as hh  # noqa: E402

OUT = ROOT / "reports" / "hot_hand"
WORKERS = 4
SIMS_MAIN, SIMS_REST = 2000, 600  # barajados: medida principal y resto
MIN_PLAYER = 300                  # tiros analizables para mirar a un jugador
NEXT_TEAM_SHOTS = 5
BETAS = [-0.10, -0.05, 0.0, 0.05, 0.10, 0.15]
SEED = 28


def next_share(all_shots: pd.DataFrame) -> pd.Series:
    """Parte de los 5 siguientes tiros del equipo que lanza el mismo jugador (sin segundas oportunidades)."""
    d = all_shots.sort_values(["Season", "Gamecode", "TEAM", "t_game", "NUM_ANOT"])
    out = np.full(len(d), np.nan)
    who = pd.factorize(d.ID_PLAYER)[0]
    fresh = d.is_second_chance.to_numpy() == 0
    team_game = d.groupby(["Season", "Gamecode", "TEAM"], sort=False).ngroup().to_numpy()
    edges = np.r_[0, np.flatnonzero(np.diff(team_game)) + 1, len(d)]
    for a, b in zip(edges[:-1], edges[1:]):
        nxt = np.flatnonzero(fresh[a:b]) + a
        pos = np.searchsorted(nxt, np.arange(a, b), side="right")
        ok = pos + NEXT_TEAM_SHOTS <= len(nxt)
        take = nxt[pos[ok, None] + np.arange(NEXT_TEAM_SHOTS)]
        out[np.arange(a, b)[ok]] = (who[take] == who[a:b][ok, None]).mean(1)
    return pd.Series(out, index=d.index)


def player_shift(d: pd.DataFrame, keys: list[str], tau: float | None = None, leave_game_out=False) -> np.ndarray:
    """Nivel del jugador en logit (un paso de Newton), con shrinkage si se da tau."""
    e, v = d.made - d.p_xp, d.p_xp * (1 - d.p_xp)
    k = [d[c] for c in keys]
    a, b = e.groupby(k).transform("sum"), v.groupby(k).transform("sum")
    if leave_game_out:
        kg = [d[c] for c in dict.fromkeys(keys + ["Gamecode"])]
        a, b = a - e.groupby(kg).transform("sum"), b - v.groupby(kg).transform("sum")
    return (a / (b + (0 if tau is None else 1 / tau**2))).to_numpy()


def expit(x):
    return 1 / (1 + np.exp(-x))


def skill_p(d: pd.DataFrame) -> tuple[np.ndarray, dict]:
    """p corregida por lo bueno que es el jugador esa temporada en cada tipo de tiro, sin ese partido."""
    d = d.assign(tipo=np.where(d.is_three == 1, "triple", np.where(d.dist_cm < 125, "aro", "dos")))
    lo, out, taus = np.log(d.p_xp / (1 - d.p_xp)).to_numpy(), np.zeros(len(d)), {}
    for tipo, x in d.groupby("tipo"):
        g = x.assign(e=x.made - x.p_xp, v=x.p_xp * (1 - x.p_xp)).groupby(["Season", "ID_PLAYER"])[["e", "v"]].sum()
        tau = np.sqrt(max((g.e**2 - g.v).sum() / (g.v**2).sum(), 1e-6))  # momentos
        taus[tipo] = round(float(tau), 3)
        out[d.index.get_indexer(x.index)] = player_shift(x, ["Season", "ID_PLAYER"], tau, leave_game_out=True)
    return expit(lo + out), taus


def fold(sums: np.ndarray, code: np.ndarray, m: int) -> np.ndarray:
    return np.stack([np.bincount(code, sums[:, j], m) for j in range(sums.shape[1])], 1)


class Block:
    """Un conjunto de partidos y las medidas que se calculan sobre él."""

    def __init__(self, d: pd.DataFrame, p: np.ndarray, full: bool):
        size = d.groupby(hh.GAME).made.transform("size").to_numpy()
        d, p = d[size >= 2], p[size >= 2]
        self.g = hh.Games(d.groupby(hh.GAME, sort=False).ngroup().to_numpy(), p)
        m = self.g.to_matrix
        self.y = m(d.made.to_numpy(float))
        self.second = m(d.is_second_chance.to_numpy(float)) > 0
        self.share = m(d.share.fillna(-1).to_numpy())
        first = np.flatnonzero(self.g.col == 0)
        self.player, self.pname = pd.factorize(d.ID_PLAYER.to_numpy()[first])
        self.season, self.sname = pd.factorize(d.Season.to_numpy()[first])
        self.full, self.n = full, len(d)
        self.shuffle = hh.ConditionalShuffle(self.g, self.y.sum(1))

    def sums(self, y: np.ndarray, only_main=False) -> dict:
        p, mask, col = self.g.p, self.g.mask, np.arange(self.g.shape[1])
        e = y - p
        use = mask & (col >= 3)
        s3 = hh.heat(y, p, 3)
        out = {"principal": hh.slope_sums(s3, e, use)}
        if only_main or not self.full:
            return out
        for k in (1, 2, 5):
            out[f"memoria_{k}"] = hh.slope_sums(hh.heat(y, p, k), e, mask & (col >= k))
        out["sin_segunda_oportunidad"] = hh.slope_sums(s3, e, use & ~self.second)
        out["dificultad"] = hh.slope_sums(s3, p, use)
        out["dificultad_sin_segunda_oportunidad"] = hh.slope_sums(s3, p, use & ~self.second)
        now = hh.heat(y, p, 3, include_current=True)
        out["reparto"] = hh.slope_sums(now, self.share, mask & (col >= 2) & (self.share >= 0))
        out["tres_seguidos"] = hh.streak_sums(y, p, use)
        return out


def stat_of(name):
    return hh.streak_diff if name == "tres_seguidos" else hh.slope


BLOCKS: dict[str, Block] = {}
LEVEL = None


def null_worker(args):
    """Barajados de un bloque: valor global de cada medida y acumulados para medias y errores."""
    name, sims, full, seed = args
    b, rng = BLOCKS[name], np.random.default_rng([SEED, seed])
    vals, tot, seas, pl = {}, {}, [], np.zeros((2, len(b.pname)))
    for _ in range(sims):
        t = b.sums(b.shuffle.draw(rng), only_main=not full)
        for k, x in t.items():
            vals.setdefault(k, []).append(stat_of(k)(x.sum(0)))
            tot[k] = tot.get(k, 0) + x
        if name == "todo":
            seas.append(hh.slope(fold(t["principal"], b.season, len(b.sname))))
            with np.errstate(divide="ignore", invalid="ignore"):
                z = hh.slope(fold(t["principal"], b.player, len(b.pname)))
            pl += np.stack([z, z**2])
    return name, sims, vals, tot, seas, pl


def calib_worker(args):
    """Efecto conocido -> medida corregida."""
    beta, seed = args
    b, rng = BLOCKS["todo"], np.random.default_rng([SEED, 999, seed])
    y = hh.simulate_hot(b.g.p, b.g.mask, beta, rng, level=LEVEL)
    sh = hh.ConditionalShuffle.__new__(hh.ConditionalShuffle)
    sh.__dict__ = {**b.shuffle.__dict__, "k": y.sum(1).astype(int)}
    f = lambda z: hh.slope(b.sums(z, only_main=True)["principal"].sum(0))
    return beta, f(y) - np.mean([f(sh.draw(rng)) for _ in range(12)])


def summary(obs, null, boot) -> dict:
    null = np.asarray(null)
    dev = null - null.mean()
    return {"observado_pp": 100 * obs, "nula_media_pp": 100 * null.mean(), "corregido_pp": 100 * (obs - null.mean()),
            "ic95_pp": [100 * float(q) for q in np.quantile(boot, [0.025, 0.975])],
            "error_nula_pp": 100 * null.std(ddof=1),
            "p_valor": (1 + int((np.abs(dev) >= abs(obs - null.mean())).sum())) / (1 + len(null)), "barajados": len(null)}


def good_day(d: pd.DataFrame, rng) -> dict:
    """¿Varían los partidos de un jugador más de lo que explica el azar? sigma en logit."""
    d = d[d.groupby(["Season", "ID_PLAYER"]).made.transform("size") >= 100]
    lo = np.log(d.p_xp / (1 - d.p_xp)).to_numpy()
    ps = d.groupby(["Season", "ID_PLAYER"]).ngroup().to_numpy()
    pg = d.groupby(hh.GAME).ngroup().to_numpy()
    of_game = np.zeros(pg.max() + 1, int)
    of_game[pg] = ps

    def parts(y):
        a = np.zeros(ps.max() + 1)
        for _ in range(6):  # nivel del jugador-temporada
            q = expit(lo + a[ps])
            a += np.bincount(ps, y - q) / np.bincount(ps, q * (1 - q))
        q = expit(lo + a[ps])
        v, e = np.bincount(pg, q * (1 - q)), np.bincount(pg, y - q)
        vt = np.bincount(ps, q * (1 - q))
        return q, e**2 - v * (1 - v / vt[of_game]), v**2, v, e**2

    q, num, den, v, e2 = parts(d.made.to_numpy(float))
    obs = num.sum() / den.sum()
    null = [(lambda r: r[1].sum() / r[2].sum())(parts((rng.random(len(q)) < q).astype(float))) for _ in range(200)]
    pj = pd.factorize(d.ID_PLAYER)[0]
    of = np.zeros(pg.max() + 1, int)
    of[pg] = pj
    A, B = np.bincount(of, num), np.bincount(of, den)
    w = rng.multinomial(len(A), np.full(len(A), 1 / len(A)), size=2000)
    ci = np.quantile((w @ A) / (w @ B), [0.025, 0.975])
    sd = lambda x: float(np.sign(x) * np.sqrt(abs(x)))
    return {"jugador_temporada": int(ps.max() + 1), "partidos": int(pg.max() + 1), "varianza_logit": obs,
            "sigma_logit": sd(obs), "sigma_ic95": [sd(x) for x in ci], "sigma_pp": 25 * sd(obs),
            "nula_media": float(np.mean(null)), "nula_sd": float(np.std(null)),
            "z": float((obs - np.mean(null)) / np.std(null))}


def main():
    global LEVEL
    raw = pd.read_parquet(ROOT / "data" / "processed" / "shots_xp.parquet")
    raw["share"] = next_share(raw)
    d = hh.study_shots(raw)
    p2, taus = skill_p(d)
    three = d[d.is_three == 1]
    BLOCKS["todo"] = b = Block(d, d.p_xp.to_numpy(), full=True)
    BLOCKS["solo_triples"] = Block(three, three.p_xp.to_numpy(), full=False)
    BLOCKS["nivel_por_tipo_de_tiro"] = Block(d, p2, full=False)
    ps = pd.Series(player_shift(d, ["Season", "ID_PLAYER"], 0.15), index=pd.MultiIndex.from_frame(d[hh.GAME]))
    ps = ps[~ps.index.duplicated()]
    keep = d.groupby(hh.GAME, sort=False).size() >= 2
    LEVEL = ps[keep.to_numpy()].to_numpy()

    step = 50
    jobs = [("todo", step, i < SIMS_REST // step, i) for i in range(SIMS_MAIN // step)]
    jobs += [(n, step, True, 1000 * j + i) for j, n in enumerate(["solo_triples", "nivel_por_tipo_de_tiro"], 1)
             for i in range(SIMS_REST // step)]
    with ProcessPoolExecutor(WORKERS, mp_context=get_context("fork")) as ex:
        got = list(ex.map(null_worker, jobs))
        cal = list(ex.map(calib_worker, [(x, 100 * i + r) for i, x in enumerate(BETAS) for r in range(8)]))

    rng = np.random.default_rng(SEED)
    res = {"muestra": {"tiros": len(d), "jugador_partido": int(len(keep)), "jugadores": int(d.ID_PLAYER.nunique()),
                       "tiros_analizados": int((b.g.mask & (np.arange(b.g.shape[1]) >= 3)).sum()),
                       "ultima_temporada": int(raw.Season.max())}, "tau_por_tipo": taus, "medidas": {}}
    for name, blk in BLOCKS.items():
        part = [g for g in got if g[0] == name]
        obs = blk.sums(blk.y)
        for k, x in obs.items():
            vals = np.concatenate([g[2][k] for g in part if k in g[2]])
            mean = sum(g[3][k] for g in part if k in g[3]) / len(vals)
            boot = hh.bootstrap(x, mean, blk.player, stat_of(k), rng)
            label = k if name == "todo" else name
            res["medidas"][label] = {**summary(float(stat_of(k)(x.sum(0))), vals, boot), "n": int(x.sum(0)[0])}
            if label == "tres_seguidos":
                res["medidas"][label]["n_tras_3_fallos"] = int(x.sum(0)[2])

    part = [g for g in got if g[0] == "todo"]
    obs = b.sums(b.y, only_main=True)["principal"]
    # por temporada
    ns = np.concatenate([g[4] for g in part])
    o = hh.slope(fold(obs, b.season, len(b.sname)))
    res["por_temporada"] = [{"temporada": int(s), "corregido_pp": 100 * float(o[i] - ns[:, i].mean()),
                             "error_pp": 100 * float(ns[:, i].std(ddof=1))} for i, s in enumerate(b.sname)]
    # por jugador
    sims = sum(g[1] for g in part)
    m1, m2 = sum(g[5] for g in part) / sims
    t = fold(obs, b.player, len(b.pname))
    with np.errstate(divide="ignore", invalid="ignore"):
        bj = hh.slope(t) - m1
    se = np.sqrt(np.maximum(m2 - m1**2, 0))
    ok = t[:, 0] >= MIN_PLAYER
    mu, tau, post, psd = hh.shrink(bj[ok], se[ok])
    names = d.drop_duplicates("ID_PLAYER", keep="last").set_index("ID_PLAYER").PLAYER
    j = pd.DataFrame({"ID_PLAYER": b.pname[ok], "jugador": names.reindex(b.pname[ok]).to_numpy(),
                      "tiros_analizados": t[ok, 0].astype(int), "bruto_pp": 100 * bj[ok], "error_pp": 100 * se[ok],
                      "ajustado_pp": 100 * post, "ajustado_sd_pp": 100 * psd}).sort_values("bruto_pp", ascending=False)
    z = j.bruto_pp / j.error_pp
    res["por_jugador"] = {"jugadores": len(j), "media_pp": 100 * mu, "tau_pp": 100 * tau, "sd_z": float(z.std()),
                          "z_mayor_1.96": int((z > 1.96).sum()), "z_menor_-1.96": int((z < -1.96).sum()),
                          "esperado_por_lado": 0.025 * len(j)}
    # calibración
    c = pd.DataFrame(cal, columns=["beta", "medida"])
    k1, k0 = np.polyfit(c.beta, c.medida, 1)
    main_ = res["medidas"]["principal"]
    inv = lambda x: float((x / 100 - k0) / k1)
    pq = float((b.g.p * (1 - b.g.p))[b.g.mask].mean())
    res["calibracion"] = {"puntos_pp": {str(x): [100 * g.medida.mean(), 100 * g.medida.std()] for x, g in c.groupby("beta")},
                          "pendiente": float(k1), "beta": inv(main_["corregido_pp"]),
                          "beta_ic95": [inv(x) for x in main_["ic95_pp"]], "pq": pq,
                          "efecto_pp": 100 * pq * inv(main_["corregido_pp"]),
                          "efecto_ic95_pp": [100 * pq * inv(x) for x in main_["ic95_pp"]],
                          "minimo_detectable_pp": 100 * pq * 2.8 * main_["error_nula_pp"] / 100 / float(k1)}
    res["tener_el_dia"] = good_day(d, rng)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    j.round(3).to_csv(OUT / "jugadores.csv", index=False)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
