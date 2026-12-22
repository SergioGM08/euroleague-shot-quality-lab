"""Pruebas del estudio de la mano caliente (D28), con datos simulados."""
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from elsq import hothand as hh  # noqa: E402


def fake(seed=0, g=6000, n=12):
    rng = np.random.default_rng(seed)
    size = rng.integers(4, n + 1, g)
    group = np.repeat(np.arange(g), size)
    return rng, hh.Games(group, rng.uniform(0.25, 0.75, len(group)))


def corrected(games, y, rng, sims=60):
    use = games.mask & (np.arange(games.shape[1]) >= 3)
    f = lambda z: hh.slope(hh.slope_sums(hh.heat(z, games.p, 3), z - games.p, use).sum(0))
    sh = hh.ConditionalShuffle(games, y.sum(1))
    null = np.array([f(sh.draw(rng)) for _ in range(sims)])
    return f(y), null


def test_barajado_exacto():
    """Las frecuencias coinciden con la distribución condicionada, enumerada a mano."""
    p = np.array([0.2, 0.5, 0.7, 0.4])
    reps = 40000
    games = hh.Games(np.repeat(np.arange(reps), 4), np.tile(p, reps))
    y = hh.ConditionalShuffle(games, np.full(reps, 2)).draw(np.random.default_rng(1))
    assert (y.sum(1) == 2).all()
    w = p / (1 - p)
    combos = list(itertools.combinations(range(4), 2))
    exact = np.array([w[list(c)].prod() for c in combos])
    exact /= exact.sum()
    freq = np.array([(y[:, list(c)].sum(1) == 2).mean() for c in combos])
    assert np.abs(freq - exact).max() < 0.012


def test_barajado_respeta_casillas_vacias():
    rng, games = fake()
    y = hh.simulate_hot(games.p, games.mask, 0.0, rng)
    z = hh.ConditionalShuffle(games, y.sum(1)).draw(rng)
    assert (z.sum(1) == y.sum(1)).all() and not z[~games.mask].any()


def test_heat_a_mano():
    y, p = np.array([[1.0, 0, 1, 1, 0]]), np.full((1, 5), 0.5)
    assert np.allclose(hh.heat(y, p, 3), [[0, 0.5, 0, 0.5, 0.5]])
    assert np.allclose(hh.heat(y, p, 3, include_current=True), [[0.5, 0, 0.5, 0.5, 0.5]])


def test_sin_racha_no_la_inventa_y_corrige_el_sesgo():
    """Con talento distinto por partido y sin racha, el valor observado cae dentro de la nula."""
    rng, games = fake(2)
    y = hh.simulate_hot(games.p, games.mask, 0.0, rng, level=rng.normal(0, 0.5, games.shape[0]))
    obs, null = corrected(games, y, rng)
    assert null.mean() > 0.02  # mezclar buenos y malos días simula una racha que no existe
    assert abs(obs - null.mean()) < 3.5 * null.std()


def test_sesgo_de_miller_y_sanjurjo():
    """Sin diferencias entre partidos, la comparación tras acierto - tras fallo sale negativa."""
    rng, games = fake(5)
    y = hh.simulate_hot(games.p, games.mask, 0.0, rng)
    prev, now = y[:, :-1], y[:, 1:]
    use = games.mask[:, 1:]
    rate = lambda m: (now * m).sum(1) / np.where(m.sum(1) > 0, m.sum(1), np.nan)
    assert np.nanmean(rate(use & (prev == 1)) - rate(use & (prev == 0))) < -0.05


def test_con_racha_la_detecta():
    rng, games = fake(3)
    y = hh.simulate_hot(games.p, games.mask, 0.3, rng)
    obs, null = corrected(games, y, rng)
    assert obs - null.mean() > 5 * null.std()


def test_shrink():
    rng = np.random.default_rng(4)
    se = np.full(4000, 1.0)
    mu, tau, post, _ = hh.shrink(rng.normal(2, 1, 4000) + rng.normal(0, 1, 4000), se)
    assert abs(mu - 2) < 0.1 and abs(tau - 1) < 0.1 and post.std() < 1
    assert hh.shrink(rng.normal(0, 0.5, 4000), se)[1] == 0


def test_si_el_acierto_alarga_la_serie_el_barajado_falla_y_la_medida_directa_no():
    """Sin racha, pero quien viene de meter sigue tirando: por eso existe D29."""
    rng = np.random.default_rng(6)
    g, n = 40000, 14
    p, y, mask = np.zeros((g, n)), np.zeros((g, n)), np.zeros((g, n), bool)
    alive = np.ones(g, bool)
    for i in range(n):
        mask[:, i], p[:, i] = alive, 0.45 * alive
        y[:, i] = (rng.random(g) < 0.45) & alive
        s = hh.heat(y[:, : i + 1], p[:, : i + 1], 3, include_current=True)[:, -1]
        alive = alive & (rng.random(g) > hh.expit(-1.8 - 0.8 * s))
    row = np.nonzero(mask)[0]
    games = hh.Games(row, p[mask])
    z = games.to_matrix(y[mask])
    sh = hh.ConditionalShuffle(games, z.sum(1))
    obs = hh.direct_slope(games, z)
    null = np.array([hh.direct_slope(games, sh.draw(rng)) for _ in range(20)])
    assert abs(obs) < 0.012
    assert obs - null.mean() > 5 * null.std()


def test_referencia_con_otros_partidos():
    """La referencia de otros partidos iguala lo observado sin racha, aunque el nivel varíe, y no la tapa si existe."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import hot_hand_robustness as hr
    tau = np.array([0.3, 0.3, 0.3])
    diff = {}
    for beta in (0.0, 0.3):
        rng = np.random.default_rng(7)
        g, n = 24000, 9
        of = np.repeat(np.arange(g // 30), 30)
        p, mask = rng.uniform(0.3, 0.7, (g, n)), np.ones((g, n), bool)
        y = hh.simulate_hot(p, mask, beta, rng, level=rng.normal(0, 0.3, g // 30)[of]).ravel()
        game, kind, p = np.repeat(np.arange(g), n), np.full(g * n, 2), p.ravel()
        player = of[game]
        q = hh.Games(game, hh.level_without_game(y, p, kind, player, game, tau))
        diff[beta] = hh.direct_slope(q, q.to_matrix(y)) - hh.slope(hr.reference(y, p, kind, player, game, tau).sum(0))
    assert abs(diff[0.0]) < 0.012
    assert diff[0.3] > 0.05
