"""Mano caliente, corrección D29: medida directa, simulaciones sin racha y gráficos.

El barajado de D28 toma como fijo el número de tiros del partido, pero quien viene de meter sigue
tirando más. Aquí se mide sin barajar y se compara con partidos simulados sin racha que sí
imitan esa conducta. Uso, después de hot_hand.py: python scripts/hot_hand_checks.py
"""
import json
import sys
from multiprocessing import get_context
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hot_hand as H  # noqa: E402
from elsq import hothand as hh  # noqa: E402

MEMORIES = (3, 1, 2, 5)
MAX_SHOTS = 30
HARDER = {"todos": 0.04, "triples": 0.0}  # respuesta de la dificultad a la racha (logit), imita lo observado
GOOD_DAY = 0.09                           # sigma de "tener el día" estimada en hot_hand.py (logit)
# (tener el día, efecto de la racha en logit, repeticiones)
SCENARIOS = [(0.0, 0.0, 60), (GOOD_DAY, 0.0, 20), (0.0, 0.1, 12)]
B: dict[str, dict] = {}


def measures(y, p, kind, player, game, tau, shuffles, rng):
    """Medidas directas (4 memorias), curva según los 3 anteriores y, si se pide, la del barajado."""
    q = hh.level_without_game(y, p, kind, player, game, tau)
    g = hh.Games(game, q)
    z = g.to_matrix(y)
    prev = sum(np.pad(z, ((0, 0), (k, 0)))[:, :-k] for k in (1, 2, 3))
    use = g.mask & (np.arange(g.shape[1]) >= 3)
    out = [hh.direct_slope(g, z, k) for k in MEMORIES] + [(z - g.p)[use & (prev == m)].mean() for m in range(4)]
    if shuffles:
        g0 = hh.Games(game, p)
        sh = hh.ConditionalShuffle(g0, z.sum(1))
        out.append(hh.direct_slope(g0, z) - np.mean([hh.direct_slope(g0, sh.draw(rng)) for _ in range(shuffles)]))
    return 100 * np.array(out)


def prepare(d: pd.DataFrame, tau: list[float]) -> dict:
    p, y = d.p_xp.clip(1e-4, 1 - 1e-4).to_numpy(), d.made.to_numpy(float)
    game = d.groupby(hh.GAME, sort=False).ngroup().to_numpy()
    player = d.groupby(["Season", "ID_PLAYER"]).ngroup().to_numpy()
    kind = np.where(d.is_three == 1, 2, np.where(d.dist_cm < 125, 0, 1))
    # probabilidad de que un tiro sea el último del jugador en el partido (logística)
    g = hh.Games(game, p)
    s = hh.heat(g.to_matrix(y), g.p, 3, include_current=True)[g.row, g.col]
    last = (g.col == g.size[g.row] - 1).astype(float)
    of_game = player[g.col == 0]
    volume = np.log(np.bincount(of_game, g.size) / np.bincount(of_game))
    x, w = np.c_[s, volume[player], np.eye(16)[np.minimum(g.col, 15)]], np.zeros(18)
    for _ in range(12):
        q = hh.expit(x @ w)
        w += np.linalg.solve(x.T @ (x * (q * (1 - q))[:, None]) + 1e-6 * np.eye(18), x.T @ (last - q))
    order = np.argsort(player, kind="stable")
    return dict(p=p, y=y, kind=kind, player=player, game=game, of_game=of_game, volume=volume, w=w, order=order,
                start=np.r_[0, np.cumsum(np.bincount(player))], tau=np.array(tau))


def simulate(args):
    name, day, beta, seed = args
    b, rng = B[name], np.random.default_rng([H.SEED, 7, seed])
    who, w, g = b["of_game"], b["w"], len(b["of_game"])
    level = rng.normal(0, 1, (who.max() + 1, 3)) * b["tau"]
    today = rng.normal(0, day, g) if day else np.zeros(g)
    count = np.diff(b["start"])[who]
    y, p, kind = np.zeros((g, MAX_SHOTS)), np.zeros((g, MAX_SHOTS)), np.zeros((g, MAX_SHOTS), int)
    mask, alive = np.zeros((g, MAX_SHOTS), bool), np.ones(g, bool)
    for i in range(MAX_SHOTS):
        pick = b["order"][b["start"][who] + (rng.random(g) * count).astype(int)]
        j = max(i - 3, 0)
        s = (y[:, j:i] - p[:, j:i]).sum(1)
        z = hh.logit(b["p"][pick]) - HARDER[name] * s
        kind[:, i], mask[:, i], p[:, i] = b["kind"][pick], alive, hh.expit(z) * alive
        y[:, i] = (rng.random(g) < hh.expit(z + level[who, kind[:, i]] + today + beta * s * (i >= 3))) & alive
        j = max(i - 2, 0)
        s = (y[:, j:i + 1] - p[:, j:i + 1]).sum(1)
        alive = alive & (rng.random(g) > hh.expit(w[0] * s + w[1] * b["volume"][who] + w[2 + min(i, 15)]))
    row = np.nonzero(mask)[0]
    return name, day, beta, measures(y[mask], p[mask], kind[mask], who[row], row, b["tau"], 5, rng)


def conduct(b: dict, d: pd.DataFrame, rng) -> dict:
    """Dificultad y reparto tras la racha, frente a la media del propio jugador esa temporada."""
    q = hh.level_without_game(b["y"], b["p"], b["kind"], b["player"], b["game"], b["tau"])
    g = hh.Games(b["game"], q)
    z, n = g.to_matrix(b["y"]), b["player"].max() + 1
    out = {}
    who = pd.factorize(d.ID_PLAYER)[0]
    cases = {"dificultad": (b["p"], hh.heat(z, g.p, 3), g.col >= 3),
             "dificultad_sin_segunda_oportunidad": (b["p"], hh.heat(z, g.p, 3), (g.col >= 3) & (d.is_second_chance.to_numpy() == 0)),
             "reparto": (d.share.to_numpy(), hh.heat(z, g.p, 3, True), (g.col >= 2) & d.share.notna().to_numpy())}
    for k, (r, s, use) in cases.items():
        s, r, ps = s[g.row, g.col][use], r[use], b["player"][use]
        c = np.maximum(np.bincount(ps, minlength=n), 1)
        s, r2 = s - (np.bincount(ps, s, n) / c)[ps], r - (np.bincount(ps, r, n) / c)[ps]
        a, v = np.bincount(who[use], s * r2), np.bincount(who[use], s * s)
        m = rng.multinomial(len(a), np.full(len(a), 1 / len(a)), size=2000)
        out[k] = {"pp_por_canasta": 100 * a.sum() / v.sum(), "media": 100 * r.mean(), "n": int(use.sum()),
                  "ic95": [float(x) for x in 100 * np.quantile((m @ a) / (m @ v), [0.025, 0.975])]}
    return out


INK, MUTED, GRID, BLUE, GRAY = "#1f2328", "#5b6169", "#e4e6e9", "#257de0", "#8a9099"


def style(ax):
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.tick_params(length=0, colors=MUTED, labelsize=10)
    ax.set_axisbelow(True)


def comma(x, k=1):
    x = round(x, k)
    if x == 0:
        return "0"
    return f"{x:+.{k}f}".replace(".", ",").replace("-", "−")


def fig_makes(curves):
    fig, axes = plt.subplots(1, 2, figsize=(10, 5), dpi=200, sharey=True)
    for ax, name, title in zip(axes, ("todos", "triples"), ("Todos los tiros", "Solo triples")):
        c, x = curves[name], np.arange(4)
        obs, mean, sd = (np.array(c[k]) for k in ("real", "sin_racha", "sd"))
        ax.axhline(0, color=GRID, lw=1)
        ax.fill_between(x, mean - 1.96 * sd, mean + 1.96 * sd, color="#d9dce0", lw=0, label="Lo normal si no hay rachas (95 %)")
        ax.plot(x, obs, color=BLUE, lw=2, marker="o", ms=8, mec="white", mew=1.5, label="Lo que pasó")
        for i in x:
            ax.annotate(comma(obs[i]), (i, obs[i]), (0, 11), textcoords="offset points", ha="center", color=INK, fontsize=10)
        ax.set_title(title, loc="left", color=INK, fontsize=12)
        ax.set_xticks(x)
        ax.set_xlabel("Cuántos metió de sus 3 anteriores", color=MUTED)
        ax.set_xlim(-0.3, 3.3)
        ax.yaxis.grid(True, color=GRID, lw=0.8)
        ax.yaxis.set_major_formatter(lambda v, _: comma(v) if abs(v) > 1e-9 else "0")
        style(ax)
    axes[0].set_ylabel("Puntos de acierto sobre lo esperado", color=MUTED)
    axes[0].legend(frameon=False, loc="lower left", fontsize=10, labelcolor=INK)
    fig.suptitle("¿Acierta más quien viene de meter?", x=0.01, ha="left", color=INK, fontsize=15, weight="bold")
    fig.tight_layout()
    fig.savefig(H.ROOT / "reports" / "figures" / "mano_caliente_rachas.png")


def fig_conduct(c):
    fig, ax = plt.subplots(figsize=(10, 3.4), dpi=200)
    rows = [("reparto", "Parte de los tiros de su equipo\nque lanza a continuación"), ("dificultad", "Acierto esperado de su\nsiguiente tiro")]
    for i, (k, _) in enumerate(rows):
        v, (lo, hi) = c[k]["pp_por_canasta"], c[k]["ic95"]
        ax.barh(i, v, height=0.4, color=BLUE)
        ax.plot([lo, hi], [i, i], color=INK, lw=1.5)
        ax.annotate(f"{comma(v)} puntos", (hi + 0.06 if v > 0 else lo - 0.06, i), ha="left" if v > 0 else "right",
                    va="center", color=INK, fontsize=12)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(range(len(rows)), [r[1] for r in rows])
    ax.invert_yaxis()
    ax.set_xlim(-2, 2.2)
    ax.set_xticks([-1, 0, 1], ["−1", "0", "+1"])
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    style(ax)
    ax.tick_params(axis="y", colors=INK)
    fig.suptitle("Tras cada canasta de más, el jugador tira más, y sus tiros son más difíciles", x=0.01, ha="left",
                 color=INK, fontsize=15, weight="bold")
    fig.text(0.01, 0.02, "Cambio medio por cada canasta de más en sus 3 últimos tiros. La línea negra es el margen del 95 %.", color=MUTED, fontsize=10)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(H.ROOT / "reports" / "figures" / "mano_caliente_conducta.png")


def main():
    raw = pd.read_parquet(H.ROOT / "data" / "processed" / "shots_xp.parquet")
    raw["share"] = H.next_share(raw)
    d = hh.study_shots(raw)
    t = json.loads((H.OUT / "resultados.json").read_text())["tau_por_tipo"]
    tau, three = [t["aro"], t["dos"], t["triple"]], d[d.is_three == 1]
    B["todos"], B["triples"] = prepare(d, tau), prepare(three, tau)
    jobs = [(n, day, beta, 100 * i + r) for n in B for i, (day, beta, reps) in enumerate(SCENARIOS) for r in range(reps)]
    with get_context("fork").Pool(H.WORKERS) as pool:
        sim = pool.map(simulate, jobs, chunksize=1)
    res, curves = {"conducta": conduct(B["todos"], d, np.random.default_rng(H.SEED))}, {}
    for n, b in B.items():
        obs = measures(b["y"], b["p"], b["kind"], b["player"], b["game"], b["tau"], 0, None)
        pick = lambda day, beta: np.array([m for a, x, y, m in sim if (a, x, y) == (n, day, beta)])
        none, day, hot = pick(0.0, 0.0), pick(GOOD_DAY, 0.0), pick(0.0, 0.1)
        mean, sd = none.mean(0), none.std(0, ddof=1)
        pq = float((b["p"] * (1 - b["p"])).mean())
        scale = 100 * pq * 0.1 / (hot[:, 0].mean() - mean[0])  # de la medida a puntos de acierto reales
        r = {"efecto_de_meter_en_ser_su_ultimo_tiro_logit": float(b["w"][0]), "directa": {}}
        for i, k in enumerate(MEMORIES):
            x = obs[i] - mean[i]
            r["directa"][f"memoria_{k}"] = {"observado_pp": obs[i], "sin_racha_pp": mean[i], "diferencia_pp": x,
                                            "error_pp": sd[i], "z": x / sd[i], "z_si_hay_dias_buenos": (obs[i] - day[:, i].mean()) / sd[i]}
        x = obs[0] - mean[0]
        r["efecto_real_pp"] = [scale * v for v in (x, x - 1.96 * sd[0], x + 1.96 * sd[0])]
        streak = none[:, 7] - none[:, 4]
        r["tras_3_aciertos_menos_tras_3_fallos_pp"] = {"observado": obs[7] - obs[4], "sin_racha": streak.mean(), "error": streak.std(ddof=1)}
        r["sesgo_del_barajado_pp"] = [none[:, 8].mean(), none[:, 8].std(ddof=1) / len(none) ** 0.5]
        res[n] = r
        curves[n] = {"real": obs[4:8].tolist(), "sin_racha": mean[4:8].tolist(), "sd": sd[4:8].tolist()}
    res["curvas"] = curves
    (H.OUT / "comprobaciones.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=float))
    fig_makes(curves)
    fig_conduct(res["conducta"])
    print(json.dumps(res, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
