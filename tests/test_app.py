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
    assert len(sh) == 430_263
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
