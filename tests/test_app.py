"""Tests de la app.  Uso (desde un directorio local): pytest <ruta>/tests -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import core  # noqa: E402
from i18n import ROLE_DESC, ROLES, T  # noqa: E402


def test_traducciones_completas():
    assert set(T["es"]) == set(T["en"])
    assert all(T[l][k].strip() for l in T for k in T[l])
    for d in (ROLES, ROLE_DESC):
        assert set(d["es"]) == set(d["en"]) == set(core.ROLE_IDS)


def test_nombres_de_roles_coinciden_con_d16():
    prof = core.load_roles()
    for k in core.ROLE_IDS:
        assert prof.loc[k, "rol_es"] == ROLES["es"][k]
        assert prof.loc[k, "rol_en"] == ROLES["en"][k]


def test_datos_app():
    sh, pl = core.load_shots(), core.load_players()
    # temporadas cerradas: fijas; la 2026-27 crece con la tarea diaria (D27) y debe coincidir con shots_xp
    assert (sh.Season < core.FC_SEASON).sum() == 407_345
    xp = pd.read_parquet(core.APP.parent / "data" / "processed" / "shots_xp.parquet", columns=["Season", "Gamecode"])
    assert set(sh.loc[sh.Season == core.FC_SEASON, "Gamecode"]) == set(xp.loc[xp.Season == core.FC_SEASON, "Gamecode"])
    assert not pl.duplicated(["Season", "ID_PLAYER"]).any()
    assert pl.loc[pl.rol.notna(), "tiros"].min() >= core.MIN_ROLE_SHOTS
    # p_xp de la app ya está ajustada a su temporada (D11): suma de probabilidades = canastas
    g = sh.assign(p=sh.p_xp.astype(float)).groupby("Season")[["p", "made"]].sum()
    assert np.allclose(g.p, g.made, rtol=1e-4)


def test_oficial_y_aproximado():
    inc = {f: True for f in core.FLAGS}
    off = core.player_table(2025, inc)
    assert not off.aproximado.any()
    ap = core.player_table(2025, {**inc, "is_heave": False})
    assert ap.aproximado.all() and len(ap) <= len(off)
    m = off.merge(ap, on="ID_PLAYER", suffixes=("", "_ap")).query("tiros >= 100")
    assert np.corrcoef(m.PAx_100_bayes, m.PAx_100_bayes_ap)[0, 1] > 0.99


def test_percentiles_en_rango():
    tab = core.player_table(2025, {f: True for f in core.FLAGS})
    pid = tab[tab.rol.notna()].iloc[0].ID_PLAYER
    for by_role in (True, False):
        pc, n = core.percentiles(tab, pid, 100, by_role)
        assert n > 0 and ((pc >= 0) & (pc <= 100)).all()


def test_hexbin_conserva_tiros():
    sh = core.load_shots().query("Season == 2024")
    hb = core.hexbin(sh, size=60)
    assert hb.n.sum() == len(sh)
    # cada tiro está a menos de un lado de hexágono de su centro
    assert hb.x.abs().max() < 800


@pytest.mark.parametrize("lang", ["Español", "English"])
def test_app_arranca(lang):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception
    at.sidebar.radio[0].set_value("es" if lang == "Español" else "en").run()
    assert not at.exception
    at.sidebar.checkbox[1].uncheck().run()          # sin tiros de medio campo -> aproximado
    assert not at.exception
    from i18n import T as TXT
    lang_code = "es" if lang == "Español" else "en"
    assert any(i.value == TXT[lang_code]["approx_badge"] for i in at.info)   # aviso de "aproximado"



def test_selector_de_tema_nativo():
    # D19: con los dos temas definidos (y sin [theme] base) Streamlit muestra su selector de tema
    import tomllib
    cfg = tomllib.loads((APP.parent / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["light"]["base"] == "light" and cfg["theme"]["dark"]["base"] == "dark"
    assert "base" not in cfg["theme"]


def test_sin_jerga_interna_en_la_interfaz():
    # D20: los códigos D-n y "Laplace" solo aparecen en los textos de la pestaña Metodología
    import re
    for lang in T:
        for k, v in T[lang].items():
            if k.startswith("method"):
                continue
            assert not re.search(r"\bD\d+\b|Laplace|bayesian", v, re.I), (lang, k)


def test_controles_de_la_v2_no_rompen():
    # v2 del diseño: vista de equipo, margen de duda, orden de la tabla y comparación con toda la liga
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception
    bg = {b.key: b for b in at.get("button_group")}
    assert {"map_view", "rank_sort", "pct_vs"} <= set(bg)
    bg["map_view"].set_value("team").run()
    assert not at.exception
    at.toggle[0].set_value(True).run()
    assert not at.exception
    {b.key: b for b in at.get("button_group")}["rank_sort"].set_value("xP_por_tiro").run()
    assert not at.exception
    {b.key: b for b in at.get("button_group")}["pct_vs"].set_value("league").run()
    assert not at.exception


def test_previsiones_coherentes():
    # D23: cada pmf suma 1, el rango contiene la mediana y el percentil está entre 0 y 100
    fc, ev = core.load_forecasts(), core.load_evaluation()
    assert len(fc) and len(ev)
    assert not fc.duplicated(["Round", "ID_PLAYER"]).any()
    s = fc.pmf.map(lambda a: float(np.sum(a)))
    assert np.allclose(s, 1, atol=1e-4)
    assert ((fc.lo <= fc.mediana) & (fc.mediana <= fc.hi)).all()
    assert ev.percentil.between(0, 100).all()
    assert set(core.forecast_rounds().tipo) <= {"congelada", "reconstruida"}
    # un jugador que no jugó no se evalúa
    assert ev.merge(fc[["Round", "ID_PLAYER"]], on=["Round", "ID_PLAYER"]).shape[0] == len(ev)


def test_manifiesto_huellas():
    # la huella guardada coincide con el fichero de cada jornada (nadie lo ha cambiado después)
    import hashlib
    for k, v in core.load_manifest().items():
        f = core.FORECASTS / f"E{core.FC_SEASON}" / f"R{k.split('_R')[1]}.parquet"
        assert hashlib.sha256(f.read_bytes()).hexdigest() == v["sha256"], k


def test_pestana_previsiones_no_rompe():
    from streamlit.testing.v1 import AppTest
    for lang in ("es", "en"):
        at = AppTest.from_file(str(APP / "app.py"), default_timeout=120)
        at.query_params["lang"] = lang
        at.run()
        assert not at.exception
        bg = {b.key: b for b in at.get("button_group")}
        assert "fc_view" in bg
        for v in ("player", "check", "round"):
            {b.key: b for b in at.get("button_group")}["fc_view"].set_value(v).run()
            assert not at.exception, (lang, v)
        at.selectbox(key="fc_round").set_value(int(core.forecast_rounds().Round.iloc[-1])).run()
        assert not at.exception


@pytest.fixture
def jornada_a_medias(monkeypatch):
    """La jornada 19 (congelada y completa) como si solo hubieran terminado los partidos del martes."""
    from functools import lru_cache
    ev, g = core.load_evaluation(), core.load_games()
    g19 = g[g.Round == 19]
    done = g19[g19.homecode.isin(["BES", "HTA", "ASV", "MUN", "VIR"])]
    teams = set(done.homecode) | set(done.awaycode)
    assert len(teams) == 10
    # un jugador de un equipo que aún no ha jugado ya tiene resultado (cambió de equipo tras congelar)
    fichado = ev[(ev.Round == 19) & (ev.TEAM == "RED")].ID_PLAYER.iloc[0]
    ev2 = ev[(ev.Round < 19) | ((ev.Round == 19) & (ev.TEAM.isin(teams) | (ev.ID_PLAYER == fichado)))]
    g2 = pd.concat([g[g.Round < 19], done])
    monkeypatch.setattr(core, "load_evaluation", lru_cache(lambda: ev2))
    monkeypatch.setattr(core, "load_games", lru_cache(lambda: g2))
    return teams, fichado


def test_jornada_a_medias_por_equipo(jornada_a_medias):
    # D32: quien no tiene resultado porque su equipo no ha terminado está pendiente, no "no jugó"
    teams, fichado = jornada_a_medias
    est = core.forecast_rounds().set_index("Round").estado
    assert est[19] == "en_juego" and est[18] == "jugada"
    assert core.finished_teams(19) == teams
    d = core.round_table(19)
    assert (d[d.TEAM.isin(teams)].estado != "pendiente").all()
    rest = d[~d.TEAM.isin(teams)]
    assert (rest[rest.ID_PLAYER != fichado].estado == "pendiente").all()
    assert (rest[rest.ID_PLAYER == fichado].estado == "jugado").all()


@pytest.mark.parametrize("lang", ["es", "en"])
def test_app_con_jornada_a_medias(jornada_a_medias, lang):
    # D32: con todos, con un equipo que ha terminado, uno pendiente y el del jugador que cambió de equipo
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=120)
    at.query_params["lang"] = lang
    at.run()
    at.selectbox(key="fc_round").set_value(19).run()
    assert not at.exception
    assert any(T[lang]["fc_live"] in o for o in at.selectbox(key="fc_round").options)
    n_kpi = lambda: [m.value for m in at.metric if m.label == T[lang]["fc_kpi_n"]]  # noqa: E731
    for team, n in (("all", None), ("MAD", None), ("RED", "1"), ("PAN", "")):
        at.selectbox(key="fc_team").set_value(team).run()
        assert not at.exception, team
        assert not any("nan" in str(m.value).lower() for m in at.metric), team
        if n is not None:
            assert n_kpi() == ([n] if n else []), team
        assert len(at.selectbox(key="fc_pick").options) > 5, team      # se ve la previsión


def test_cache_se_refresca_con_datos_nuevos(tmp_path, monkeypatch):
    """D27: si cambian los ficheros de datos (push de la tarea diaria), la app vacía sus cachés."""
    import os
    core.refresh_if_changed()
    core.load_teams()
    assert core.load_teams.cache_info().currsize == 1
    assert core.refresh_if_changed() is False
    f = core.DATA / "teams.parquet"
    st = f.stat()
    try:
        os.utime(f, (st.st_atime, core.data_version() + 10))   # más nuevo que cualquier otro fichero de datos
        assert core.refresh_if_changed() is True
        assert core.load_teams.cache_info().currsize == 0
    finally:
        os.utime(f, (st.st_atime, st.st_mtime))
        core.refresh_if_changed()
