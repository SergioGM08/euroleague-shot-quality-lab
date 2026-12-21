"""Tests del asistente de scouting (D25), sin clave ni red: el modelo se sustituye por un cliente simulado."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import scout  # noqa: E402
from i18n import T  # noqa: E402


class FakeClient:
    """Devuelve las respuestas guionizadas en orden y guarda cada petición."""

    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw)
        return self.script.pop(0)


def tool_turn(name, args, id_="t1"):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", id=id_, name=name, input=args)],
              usage=NS(input_tokens=1000, output_tokens=50, cache_read_input_tokens=0))


def text_turn(text):
    return NS(stop_reason="end_turn", content=[NS(type="text", text=text)],
              usage=NS(input_tokens=1500, output_tokens=200, cache_read_input_tokens=0))


def test_bucle_con_herramienta():
    c = FakeClient([tool_turn("buscar_jugadores", {"zona": "esquina", "max_resultados": 3}), text_turn("Respuesta")])
    ans = scout.ask(c, "tirador de esquina", "es")
    assert ans.text == "Respuesta"
    assert len(ans.calls) == 1 and len(ans.calls[0][2]["filas"]) == 3
    # el resultado vuelve al modelo como tool_result con el mismo id
    last = c.requests[1]["messages"][-1]["content"][0]
    assert last["type"] == "tool_result" and last["tool_use_id"] == "t1"
    assert json.loads(last["content"])["zona"] == "esquina"
    assert c.requests[0]["model"] == scout.MODEL
    assert ans.input_tokens == 2500 and ans.output_tokens == 250
    assert abs(ans.cost_usd - (2500 * 4 + 250 * 20) / 1e6) < 1e-12


def test_error_de_herramienta_vuelve_al_modelo():
    c = FakeClient([tool_turn("buscar_jugadores", {"rol": "Inventado"}), text_turn("No existe ese rol")])
    ans = scout.ask(c, "x")
    res = c.requests[1]["messages"][-1]["content"][0]
    assert res.get("is_error") is True and "Rol desconocido" in res["content"]
    assert ans.text == "No existe ese rol"


def test_tope_de_rondas():
    c = FakeClient([tool_turn("equipos", {}, id_=f"t{i}") for i in range(scout.MAX_ROUNDS)])
    assert scout.ask(c, "x").text == "too_many_rounds"


def test_historial_y_rechazo():
    c = FakeClient([NS(stop_reason="refusal", content=[], usage=NS(input_tokens=10, output_tokens=0))])
    ans = scout.ask(c, "y", history=[("a", "b")])
    assert ans.text == "refusal"
    assert [m["role"] for m in c.requests[0]["messages"]] == ["user", "assistant", "user"]


@pytest.mark.parametrize("name", list(scout.FUNCS))
def test_herramientas_sin_argumentos_opcionales(name):
    req = {t["name"]: t["input_schema"].get("required", []) for t in scout.TOOLS}[name]
    args = {"nombre": "Vezenkov", "desde": 2023, "hasta": 2025}
    res = scout.run_tool(name, {k: args[k] for k in req})
    assert "error" not in res, res
    json.dumps(res)                                    # todo es serializable


def test_esquemas_coinciden_con_las_funciones():
    import inspect
    assert {t["name"] for t in scout.TOOLS} == set(scout.FUNCS)
    for t in scout.TOOLS:
        params = set(inspect.signature(scout.FUNCS[t["name"]]).parameters) - {"_"}
        assert set(t["input_schema"]["properties"]) <= params, t["name"]


def test_zona_cuadra_con_el_total():
    """Canastas normales con esos tiros: la suma por zonas de un jugador es su total."""
    zs = {z: scout.zone_stats(2025, z) for z in ["aro", "pintura", "media", "triple", "dobles", "todos"]}
    pid = zs["todos"].n.idxmax()
    assert zs["aro"].n.get(pid, 0) <= zs["pintura"].n[pid]
    assert zs["pintura"].n[pid] + zs["media"].n.get(pid, 0) == zs["dobles"].n[pid]
    assert zs["dobles"].n[pid] + zs["triple"].n[pid] == zs["todos"].n[pid]
    # el ajuste por la muestra nunca cambia el signo ni agranda la diferencia
    z = zs["triple"]
    assert ((z.de_mas_100_ajustado * z.de_mas_100) >= 0).all()
    assert (z.de_mas_100_ajustado.abs() <= z.de_mas_100.abs() + 1e-9).all()


def test_prompt_sin_siglas_para_el_usuario():
    for lang in ("es", "en"):
        p = scout.system_prompt(lang)
        assert "Nunca uses siglas" in p
    for k, q_es, q_en in scout.EXAMPLES:
        assert q_es and q_en
    for lang in T:
        for k, v in T[lang].items():
            if k.startswith(("as_", "ac_", "at_")):
                assert "xP" not in v and "PAx" not in v, (lang, k)


def test_columnas_traducidas():
    """Cada columna que puede devolver una herramienta tiene su nombre en la app (ES y EN)."""
    cols = set()
    for name in scout.FUNCS:
        req = {t["name"]: t["input_schema"].get("required", []) for t in scout.TOOLS}[name]
        args = {"nombre": "Vezenkov", "desde": 2023, "hasta": 2025}
        res = scout.run_tool(name, {k: args[k] for k in req} | ({"zona": "esquina"} if name == "buscar_jugadores" else {}))
        for key in ("filas", "temporadas", "zonas"):
            for r in res.get(key, []):
                cols |= set(r)
    for lang in T:
        assert all(f"ac_{c}" in T[lang] for c in cols), sorted(c for c in cols if f"ac_{c}" not in T[lang])


def test_pestana_asistente_con_cliente_simulado(monkeypatch):
    from streamlit.testing.v1 import AppTest
    fake = FakeClient([tool_turn("buscar_jugadores", {"zona": "esquina"}), text_turn("Sterling Brown (PAR) destaca.")])
    monkeypatch.setattr(scout, "make_client", lambda key: fake)
    at = AppTest.from_file(str(APP / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception
    at.text_input(key="as_key").input("sk-ant-prueba").run()
    at.chat_input(key="as_input").set_value("Búscame un tirador de esquina").run()
    assert not at.exception
    assert any("Sterling Brown" in m.value for m in at.markdown)
    assert at.session_state["as_hist"][0]["ans"].calls[0][0] == "buscar_jugadores"


def test_respuestas_de_ejemplo():
    """Las 10 preguntas tienen su respuesta guardada en ES y EN, con las búsquedas que se enseñan debajo."""
    ex = scout.load_examples()
    for k, _q_es, _q_en in scout.EXAMPLES:
        for lang in ("es", "en"):
            a = scout.answer_from_dict(ex[k][lang])
            assert a.text and scout.tables(a), (k, lang)
            assert "xP" not in a.text and "PAx" not in a.text
            for name, args, res in a.calls:        # lo guardado coincide con lo que dan hoy las búsquedas
                if name != "previsiones_temporada" and "2026" not in str(args.get("temporada", "")):
                    assert scout.run_tool(name, args) == res, (k, name)
