"""Asistente de scouting (D25): un modelo de lenguaje traduce la pregunta a búsquedas sobre los datos de la app.

El modelo no ve las tablas ni calcula nada. Solo elige herramientas (funciones de este fichero) y sus
parámetros; Python las ejecuta sobre los mismos datos que el resto de la app y el modelo redacta la
respuesta con lo que devuelven. Así cada cifra de la respuesta sale de nuestros datos.

Sin Streamlit: se puede testear con un cliente simulado (tests/test_scout.py).
"""
from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd

import core
from i18n import ROLE_DESC, ROLES

MODEL = "claude-opus-5-5"            # D25: elegido por Sergio. Cambiar aquí si se quiere otro modelo.
EFFORT = "low"                       # las búsquedas son sencillas: esfuerzo bajo = más rápido y barato
PRICE_IN, PRICE_OUT = 4.0, 20.0      # dólares por millón de tokens de Opus 5.5 (dic 2026), para el coste estimado
MAX_ROUNDS = 6                       # tope de idas y vueltas con herramientas por pregunta
MAX_ROWS = 15                        # filas máximas que devuelve una herramienta
SEASONS = sorted(int(s) for s in core.load_players().Season.unique())
LAST_SEASON = max(SEASONS)           # la temporada en curso
ZONES = ["todos", "aro", "pintura", "media", "dobles", "triple", "esquina", "triple_45", "triple_frontal"]
ROLE_NAMES = [ROLES["es"][k] for k in core.ROLE_IDS]


# ---------- datos: zonas de tiro (mismas fronteras que los roles, src/elsq/style.py) ----------
@lru_cache(maxsize=1)
def shots_zoned() -> pd.DataFrame:
    sh = core.load_shots()
    x, y = sh.COORD_X.to_numpy(float), sh.COORD_Y.to_numpy(float)
    d, ang = np.hypot(x, y), np.abs(np.degrees(np.arctan2(x, y)))
    three = sh.value.to_numpy() == 3
    z = np.where(three, np.where(ang >= 67.5, "esquina", np.where(ang >= 22.5, "triple_45", "triple_frontal")),
                 np.where(d < 125, "aro", np.where((np.abs(x) < 245) & (y < 422.5), "zona", "media")))
    return sh.assign(zona=z, ID_PLAYER=sh.ID_PLAYER.astype(str), p=sh.p_xp.astype(float))


def _in_zone(sh: pd.DataFrame, zona: str) -> pd.Series:
    z = sh.zona
    return {"todos": pd.Series(True, index=sh.index), "aro": z == "aro", "pintura": z.isin(["aro", "zona"]),
            "media": z == "media", "dobles": sh.value == 2, "triple": sh.value == 3,
            "esquina": z == "esquina", "triple_45": z == "triple_45", "triple_frontal": z == "triple_frontal"}[zona]


def zone_stats(season: int, zona: str, by: str = "ID_PLAYER") -> pd.DataFrame:
    """Por jugador (o equipo) en una zona: tiros, canastas, canastas normales con esos tiros (suma de
    probabilidades), puntos de más por cada 100 tiros, el mismo número ajustado por la muestra y el peso
    de la zona en sus tiros.

    Ajuste por la muestra (D25): bayes empírico normal-normal sobre la diferencia por tiro
    r_i = (canastas − normales)/n_i. Varianza de muestreo s_i² = Σ p(1−p)/n_i²; varianza real entre
    jugadores τ² = max(var(r) − media(s²), 0) (momentos); valor ajustado = r_i · τ²/(τ² + s_i²)."""
    sh = shots_zoned()
    sh = sh[sh.Season == season]
    tot = sh.groupby(by).size()
    s = sh[_in_zone(sh, zona)]
    if s.empty:
        return pd.DataFrame()
    g = s.assign(v=s.p * (1 - s.p)).groupby(by).agg(n=("made", "size"), m=("made", "sum"), xp=("p", "sum"),
                                                   var=("v", "sum"), val=("value", "mean"))
    r = (g.m - g.xp) / g.n
    s2 = g["var"] / g.n ** 2
    big = g.n >= 20                                   # τ² se estima con muestras razonables
    tau2 = max(float(r[big].var() - s2[big].mean()), 0.0) if big.sum() > 5 else 0.0
    g["de_mas_100"] = 100 * g.val * r
    g["de_mas_100_ajustado"] = 100 * g.val * r * (tau2 / (tau2 + s2) if tau2 > 0 else 0.0)
    g["peso_pct"] = 100 * g.n / tot.reindex(g.index)
    return g


# ---------- utilidades ----------
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace(",", " ").split())


def _season(t) -> int:
    """Acepta 2025, '2025', '2025-26'. Por defecto, la temporada pasada completa (2025-26)."""
    if t is None or t == "":
        return 2025
    t = int(str(t)[:4])
    if t not in SEASONS:
        raise ValueError(f"Temporada {t} sin datos. Hay de {SEASONS[0]} a {SEASONS[-1]} .")
    return t


def _role_id(rol):
    if rol in (None, "", "todos"):
        return None
    for k in core.ROLE_IDS:
        if _norm(rol) in (_norm(ROLES["es"][k]), _norm(ROLES["en"][k])):
            return k
    raise ValueError(f"Rol desconocido: {rol}. Roles: {', '.join(ROLE_NAMES)}.")


def _beats(x: pd.Series) -> pd.Series:
    """% de los demás jugadores del grupo a los que supera (0-100), como en el ranking de la app (D24)."""
    return 100 * (x.rank(method="min") - 1) / max(len(x) - 1, 1)


def _role_txt(r) -> str | None:
    return ROLES["es"][int(r)] if pd.notna(r) else None


def _pool(season: int, min_tiros: int) -> pd.DataFrame:
    p = core.load_players()
    p = p[(p.Season == season) & (p.tiros >= min_tiros)].copy()
    p["mejor_que_el_pct"] = _beats(p.PAx_100_bayes)
    p["calidad_mejor_que_el_pct"] = _beats(p.xP_por_tiro)
    return p


def _rows(df: pd.DataFrame, cols: dict, n: int) -> list[dict]:
    out = df[list(cols)].head(min(int(n or 10), MAX_ROWS)).rename(columns=cols)
    out = out.astype(object).where(out.notna(), None)
    return [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for r in out.to_dict("records")]


def _team_name(season: int, code: str) -> str:
    t = core.load_teams()
    m = t[(t.Season == season) & (t.code == code)]
    return m.name.iat[0].title() if len(m) else code


# ---------- herramientas ----------
def buscar_jugadores(temporada=None, rol=None, zona="todos", equipo=None, min_tiros=100, min_tiros_zona=30,
                     orden="mas_de_lo_esperado", max_resultados=10, **_):
    season, rid = _season(temporada), _role_id(rol)
    p = _pool(season, int(min_tiros))
    if rid is not None:
        p = p[p.rol == rid]
    if equipo:
        p = p[p.equipo.str.upper() == str(equipo).upper()]
    p = p.assign(rol_txt=p.rol.map(_role_txt))
    cols = {"nombre": "jugador", "equipo": "equipo", "rol_txt": "rol", "tiros": "tiros",
            "PAx_100_bayes": "puntos_de_mas_100_tiros", "mejor_que_el_pct": "mejor_que_el_pct",
            "xP_por_tiro": "calidad_de_sus_tiros", "calidad_mejor_que_el_pct": "calidad_mejor_que_el_pct"}
    if zona != "todos":
        z = zone_stats(season, zona)
        p = p.merge(z, left_on="ID_PLAYER", right_index=True, how="inner")
        p = p[p.n >= int(min_tiros_zona)]
        p["lo_normal"] = p.xp
        # primero lo de la zona (lo que se ha preguntado), después el total de sus tiros
        cols = {"nombre": "jugador", "equipo": "equipo", "rol_txt": "rol", "n": "tiros_zona", "m": "metidos_zona",
                "lo_normal": "lo_normal_zona", "de_mas_100_ajustado": "puntos_de_mas_100_tiros_zona_ajustado",
                "de_mas_100": "puntos_de_mas_100_tiros_zona", "peso_pct": "peso_zona_pct", "tiros": "tiros",
                "PAx_100_bayes": "puntos_de_mas_100_tiros", "mejor_que_el_pct": "mejor_que_el_pct"}
    key = {"mas_de_lo_esperado": "de_mas_100_ajustado" if zona != "todos" else "PAx_100_bayes",
           "menos_de_lo_esperado": "de_mas_100_ajustado" if zona != "todos" else "PAx_100_bayes",
           "calidad_de_tiros": "xP_por_tiro", "volumen": "n" if zona != "todos" else "tiros",
           "peso_de_la_zona": "peso_pct" if zona != "todos" else "tiros"}[orden]
    p = p.sort_values(key, ascending=orden == "menos_de_lo_esperado")
    return {"temporada": core.season_label(season), "zona": zona, "rol": _role_txt(rid),
            "jugadores_que_cumplen": int(len(p)), "filas": _rows(p, cols, max_resultados)}


def ficha_jugador(nombre, temporada=None, **_):
    p = core.load_players()
    q = _norm(nombre)
    names = p.nombre.map(_norm)
    hit = p[names == q]
    if hit.empty:
        hit = p[names.str.contains(q, regex=False)]
    if hit.empty:
        toks = q.split()
        hit = p[names.map(lambda s: all(t in s for t in toks))]
    if hit.empty:
        return {"error": f"No encuentro a «{nombre}». Prueba con nombre y apellido."}
    ids = hit.ID_PLAYER.unique()
    if len(ids) > 1:
        cand = hit.sort_values("Season").groupby("ID_PLAYER").tail(1)
        return {"varios_posibles": [f"{r.nombre} ({r.equipo}, {core.season_label(r.Season)})" for r in cand.itertuples()][:10]}
    pid = ids[0]
    seasons = []
    for s in sorted(p[p.ID_PLAYER == pid].Season):
        pool = _pool(s, 0)
        pool100 = pool[pool.tiros >= 100].copy()
        me = pool[pool.ID_PLAYER == pid].iloc[0]
        pct = float(_beats(pool100.PAx_100_bayes)[pool100.ID_PLAYER == pid].iat[0]) if me.tiros >= 100 else None
        seasons.append({"temporada": core.season_label(s), "equipo": me.equipo, "tiros": int(me.tiros),
                        "rol": _role_txt(me.rol), "seguridad_del_rol_pct": None if pd.isna(me.prob_rol) else round(100 * me.prob_rol),
                        "puntos_de_mas_100_tiros": round(me.PAx_100_bayes, 2),
                        "minimo_probable": round(me.PAx_100_lo90, 2), "maximo_probable": round(me.PAx_100_hi90, 2),
                        "mejor_que_el_pct_de_la_liga": None if pct is None else round(pct),
                        "calidad_de_sus_tiros": round(me.xP_por_tiro, 3)})
    s = _season(temporada) if temporada else int(p[p.ID_PLAYER == pid].Season.max())
    zonas = []
    for z in ["aro", "pintura", "media", "triple", "esquina", "triple_45", "triple_frontal"]:
        zs = zone_stats(s, z)
        if pid in zs.index:
            r = zs.loc[pid]
            zonas.append({"zona": z, "tiros": int(r.n), "metidos": int(r.m), "lo_normal": round(r.xp, 1),
                          "peso_pct": round(r.peso_pct, 1), "puntos_de_mas_100_tiros": round(r.de_mas_100, 1),
                          "ajustado": round(r.de_mas_100_ajustado, 1)})
    return {"jugador": hit.nombre.iat[-1], "temporadas": seasons,
            "zonas_temporada": core.season_label(s), "zonas": zonas}


def cambios_entre_temporadas(desde, hasta, rol=None, min_tiros=100, sentido="mejora", max_resultados=10, **_):
    a, b = _season(desde), _season(hasta)
    pa, pb = _pool(a, int(min_tiros)), _pool(b, int(min_tiros))
    m = pb.merge(pa[["ID_PLAYER", "PAx_100_bayes", "equipo", "rol"]], on="ID_PLAYER", suffixes=("", "_antes"))
    rid = _role_id(rol)
    if rid is not None:
        m = m[m.rol == rid]
    m["cambio"] = m.PAx_100_bayes - m.PAx_100_bayes_antes
    m["rol_txt"] = m.rol.map(_role_txt)
    m = m.sort_values("cambio", ascending=sentido != "mejora")
    cols = {"nombre": "jugador", "equipo_antes": "equipo_antes", "equipo": "equipo_despues", "rol_txt": "rol_despues",
            "PAx_100_bayes_antes": "puntos_de_mas_100_antes", "PAx_100_bayes": "puntos_de_mas_100_despues",
            "cambio": "cambio"}
    return {"desde": core.season_label(a), "hasta": core.season_label(b), "jugadores_en_ambas": int(len(m)),
            "filas": _rows(m, cols, max_resultados)}


def trayectoria(desde, hasta, min_temporadas=3, rol=None, min_tiros=100, max_resultados=10, **_):
    a, b = _season(desde), _season(hasta)
    p = core.load_players()
    p = p[(p.Season >= a) & (p.Season <= b) & (p.tiros >= int(min_tiros))]
    rid = _role_id(rol)
    g = p.sort_values("Season").groupby("ID_PLAYER").agg(
        jugador=("nombre", "last"), equipo_ultimo=("equipo", "last"), temporadas=("Season", "size"),
        media=("PAx_100_bayes", "mean"), por_encima=("PAx_100_bayes", lambda x: int((x > 0).sum())),
        peor=("PAx_100_bayes", "min"), rol_ultimo=("rol", "last"), tiros=("tiros", "sum"))
    g = g[g.temporadas >= int(min_temporadas)]
    if rid is not None:
        g = g[g.rol_ultimo == rid]
    g["rol_ultimo"] = g.rol_ultimo.map(_role_txt)
    g = g.sort_values("media", ascending=False)
    cols = {"jugador": "jugador", "equipo_ultimo": "equipo_ultimo", "rol_ultimo": "rol_ultimo",
            "temporadas": "temporadas", "tiros": "tiros", "media": "puntos_de_mas_100_media",
            "por_encima": "temporadas_por_encima", "peor": "peor_temporada"}
    return {"desde": core.season_label(a), "hasta": core.season_label(b), "jugadores_que_cumplen": int(len(g)),
            "filas": _rows(g, cols, max_resultados)}


def equipos(temporada=None, zona="todos", orden="mas_de_lo_esperado", max_resultados=18, **_):
    season = _season(temporada)
    sh = shots_zoned()
    sh = sh[sh.Season == season]
    g = zone_stats(season, zona, by="TEAM")
    allq = sh.assign(xpv=sh.p * sh.value).groupby("TEAM").agg(xq=("xpv", "mean"))
    zq = sh[_in_zone(sh, zona)].assign(xpv=lambda d: d.p * d.value, pv=lambda d: d.made * d.value) \
        .groupby("TEAM").agg(calidad=("xpv", "mean"), pps=("pv", "mean"))
    g = g.join(zq).join(allq)
    g["equipo"] = [_team_name(season, c) for c in g.index]
    key = {"mas_de_lo_esperado": "de_mas_100", "menos_de_lo_esperado": "de_mas_100", "calidad_de_tiros": "calidad",
           "volumen": "n", "peso_de_la_zona": "peso_pct"}[orden]
    g = g.sort_values(key, ascending=orden == "menos_de_lo_esperado")
    cols = {"equipo": "equipo", "n": "tiros", "calidad": "calidad_de_sus_tiros", "pps": "puntos_por_tiro",
            "de_mas_100": "puntos_de_mas_100_tiros"}
    if zona != "todos":
        cols["peso_pct"] = "peso_zona_pct"
    return {"temporada": core.season_label(season), "zona": zona, "filas": _rows(g, cols, max_resultados)}


def previsiones_temporada(orden="por_encima", min_jornadas=8, jugador=None, max_resultados=10, **_):
    ev = core.load_evaluation()
    if not len(ev):
        return {"error": "Todavía no hay previsiones evaluadas."}
    if jugador:
        ev = ev[ev.nombre.map(_norm).str.contains(_norm(jugador), regex=False)]
        if ev.empty:
            return {"error": f"No encuentro a «{jugador}» en las previsiones de la {core.season_label(core.FC_SEASON)}."}
    g = ev.groupby("ID_PLAYER").agg(jugador=("nombre", "last"), equipo=("TEAM", "last"), jornadas=("Round", "size"),
                                   por_encima=("pts_real", lambda x: (x > ev.loc[x.index, "hi"]).mean()),
                                   por_debajo=("pts_real", lambda x: (x < ev.loc[x.index, "lo"]).mean()),
                                   percentil_medio=("percentil", "mean"),
                                   punteria_media=("percentil_acierto", "mean"),
                                   ultima_jornada=("Round", "max"))
    g = g[g.jornadas >= (1 if jugador else int(min_jornadas))]
    g[["por_encima", "por_debajo"]] *= 100
    key = {"por_encima": "por_encima", "por_debajo": "por_debajo", "percentil": "percentil_medio",
           "punteria": "punteria_media"}[orden]
    g = g.sort_values(key, ascending=False)
    cols = {"jugador": "jugador", "equipo": "equipo", "jornadas": "jornadas", "por_encima": "pct_jornadas_por_encima",
            "por_debajo": "pct_jornadas_por_debajo", "percentil_medio": "percentil_medio_puntos",
            "punteria_media": "percentil_medio_punteria", "ultima_jornada": "ultima_jornada"}
    return {"temporada": core.season_label(core.FC_SEASON), "filas": _rows(g, cols, max_resultados)}


FUNCS = {f.__name__: f for f in (buscar_jugadores, ficha_jugador, cambios_entre_temporadas, trayectoria,
                                  equipos, previsiones_temporada)}

_SEASON = {"type": ["integer", "string"], "description": "Año de inicio: 2025 = temporada 2025-26."}
_ROLE = {"type": "string", "enum": ROLE_NAMES, "description": "Rol de juego (opcional)."}
_ZONE = {"type": "string", "enum": ZONES,
         "description": "aro (< 1,25 m), pintura (aro y resto de la zona), media (dobles fuera de la pintura), "
                        "dobles, triple, esquina (triples de esquina), triple_45, triple_frontal, todos."}
_N = {"type": "integer", "minimum": 1, "maximum": MAX_ROWS}
TOOLS = [
    {"name": "buscar_jugadores",
     "description": "Lista jugadores de una temporada con filtros y orden. Con zona distinta de 'todos' añade sus "
                    "tiros en esa zona: metidos, lo normal con esos tiros, puntos de más por cada 100 tiros "
                    "(en bruto y ajustado por la muestra; ordena por el ajustado) y peso de la zona en sus tiros.",
     "input_schema": {"type": "object", "additionalProperties": False, "properties": {
         "temporada": _SEASON, "rol": _ROLE, "zona": _ZONE,
         "equipo": {"type": "string", "description": "Código de equipo de 3 letras (ej. RMB, PAN)."},
         "min_tiros": {"type": "integer", "description": "Mínimo de tiros de campo en la temporada (por defecto 100)."},
         "min_tiros_zona": {"type": "integer", "description": "Mínimo de tiros en la zona (por defecto 30)."},
         "orden": {"type": "string", "enum": ["mas_de_lo_esperado", "menos_de_lo_esperado", "calidad_de_tiros",
                                              "volumen", "peso_de_la_zona"]},
         "max_resultados": _N}}},
    {"name": "ficha_jugador",
     "description": "Todo de un jugador: por temporada (equipo, tiros, rol, puntos de más por cada 100 tiros con "
                    "mínimo y máximo probable, % de la liga al que supera, calidad de sus tiros) y su reparto por "
                    "zonas en una temporada (la última por defecto). Busca por nombre aproximado.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["nombre"], "properties": {
         "nombre": {"type": "string"}, "temporada": _SEASON}}},
    {"name": "cambios_entre_temporadas",
     "description": "Quién ha mejorado o empeorado más en puntos de más por cada 100 tiros entre dos temporadas.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["desde", "hasta"], "properties": {
         "desde": _SEASON, "hasta": _SEASON, "rol": _ROLE, "min_tiros": {"type": "integer"},
         "sentido": {"type": "string", "enum": ["mejora", "empeora"]}, "max_resultados": _N}}},
    {"name": "trayectoria",
     "description": "Jugadores con varias temporadas en un periodo: media de puntos de más por cada 100 tiros, "
                    "cuántas temporadas por encima de lo normal y la peor.",
     "input_schema": {"type": "object", "additionalProperties": False, "required": ["desde", "hasta"], "properties": {
         "desde": _SEASON, "hasta": _SEASON, "min_temporadas": {"type": "integer"}, "rol": _ROLE,
         "min_tiros": {"type": "integer"}, "max_resultados": _N}}},
    {"name": "equipos",
     "description": "Equipos de una temporada, en total o en una zona: tiros, calidad de sus tiros (puntos que "
                    "vale de media cada tiro), puntos por tiro, puntos de más por cada 100 tiros y peso de la zona.",
     "input_schema": {"type": "object", "additionalProperties": False, "properties": {
         "temporada": _SEASON, "zona": _ZONE,
         "orden": {"type": "string", "enum": ["mas_de_lo_esperado", "menos_de_lo_esperado", "calidad_de_tiros",
                                              "volumen", "peso_de_la_zona"]},
         "max_resultados": {"type": "integer", "minimum": 1, "maximum": 20}}}},
    {"name": "previsiones_temporada",
     "description": f"Previsiones por jornada de la {core.season_label(core.FC_SEASON)}: por jugador, % de jornadas "
                    "por encima y por debajo de su rango previsto de puntos en tiros de campo, percentil medio de "
                    "puntos y de puntería frente a su partido típico (50 = lo normal en él).",
     "input_schema": {"type": "object", "additionalProperties": False, "properties": {
         "orden": {"type": "string", "enum": ["por_encima", "por_debajo", "percentil", "punteria"]},
         "min_jornadas": {"type": "integer"}, "jugador": {"type": "string"}, "max_resultados": _N}}},
]


def run_tool(name: str, args: dict) -> dict:
    if name not in FUNCS:
        return {"error": f"Herramienta desconocida: {name}"}
    try:
        return FUNCS[name](**(args or {}))
    except (ValueError, KeyError, TypeError) as e:
        return {"error": str(e)}


def system_prompt(lang: str) -> str:
    roles = "\n".join(f"- {ROLES['es'][k]} (en inglés: {ROLES['en'][k]}): {ROLE_DESC['es'][k]}" for k in core.ROLE_IDS)
    language = "español" if lang == "es" else "inglés (English)"
    return f"""Eres el asistente de scouting del EuroLeague Shot Quality Lab: datos de tiros de la Euroliga \
de la 2015-16 a la {core.season_label(LAST_SEASON)}, que está en curso. La 2019-20 se cortó por la COVID y tiene menos partidos.

Cómo trabajas:
- Toda cifra que des sale de las herramientas. Nunca inventes ni estimes números, nombres ni equipos. Si las \
herramientas no tienen el dato (edad, salario, defensa, rebotes, lesiones, tiros libres fallados...), dilo con \
claridad y ofrece lo más parecido que sí hay.
- Si la pregunta no va de estos datos, di en una frase que solo respondes sobre ellos.
- Si no dicen temporada, usa la 2025-26 (la última completa) y dilo. "Esta temporada" es la \
{core.season_label(LAST_SEASON)}, que va por la mitad: avisa de que hay menos tiros.
- Haz las búsquedas necesarias y nada más (normalmente una o dos).

Qué significan los datos (explícalo así, sin siglas):
- "Calidad de sus tiros": puntos que vale de media cada tiro que elige, según desde dónde y en qué situación \
tira. No depende de si los mete.
- "Puntos de más por cada 100 tiros": cuánto anota por encima (o por debajo) de lo normal con esos mismos \
tiros. Ya viene ajustado por la muestra: con pocos tiros se acerca a 0 para no premiar una racha.
- "Mejor que el X %": a qué porcentaje de los jugadores de su temporada (100 tiros o más) supera.
- En una zona: "metidos" frente a "lo normal" con esos tiros. Usa el valor ajustado para ordenar y avisa \
cuando haya menos de 50 tiros: la diferencia puede ser suerte.
- Roles (cómo tira, no lo bueno que es):
{roles}

Cómo respondes:
- En {language}, en 3 a 6 frases, como un analista hablando con un entrenador. Empieza por la respuesta.
- Nombra a cada jugador como "Nombre Apellido (EQUIPO)". Da 2 o 3 cifras clave, no todas: la tabla con los \
datos se muestra debajo de tu respuesta.
- Nunca uses siglas ni términos técnicos (nada de xP, PAx, bayesiano, percentil, shrinkage, modelo): di \
"lo normal con esos tiros", "ajustado por la muestra", "mejor que el X %".
- Usa coma decimal en español y punto en inglés. Sin tablas ni listas largas en el texto."""


# ---------- bucle con el modelo ----------
@dataclass
class Answer:
    text: str
    calls: list = field(default_factory=list)      # [(nombre, argumentos, resultado)]
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def cost_usd(self) -> float:
        return (self.input_tokens * PRICE_IN + self.output_tokens * PRICE_OUT) / 1e6


def make_client(api_key: str):
    import anthropic
    return anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=90.0)


def ask(client, question: str, lang: str = "es", history: list | None = None) -> Answer:
    """Responde una pregunta. history = [(pregunta, respuesta), ...] de la misma conversación (solo texto)."""
    messages = []
    for q, a in (history or [])[-4:]:
        messages += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    messages.append({"role": "user", "content": question})
    ans = Answer(text="")
    for _ in range(MAX_ROUNDS):
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=4000, system=system_prompt(lang), tools=TOOLS, messages=messages,
            output_config={"effort": EFFORT}, cache_control={"type": "ephemeral"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        ans.input_tokens += getattr(resp.usage, "input_tokens", 0) or 0
        ans.input_tokens += getattr(resp.usage, "cache_read_input_tokens", 0) or 0
        ans.output_tokens += getattr(resp.usage, "output_tokens", 0) or 0
        if resp.stop_reason == "refusal":
            ans.text = "refusal"
            return ans
        uses = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not uses:
            ans.text = "\n\n".join(b.text for b in resp.content if b.type == "text").strip()
            return ans
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in uses:
            out = run_tool(b.name, b.input if isinstance(b.input, dict) else json.loads(b.input))
            ans.calls.append((b.name, b.input, out))
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": json.dumps(out, ensure_ascii=False),
                            **({"is_error": True} if "error" in out else {})})
        messages.append({"role": "user", "content": results})
    ans.text = "too_many_rounds"
    return ans


def tables(ans: Answer) -> list[tuple[int, str, pd.DataFrame]]:
    """Las tablas que ha consultado, para enseñarlas debajo de la respuesta: (nº de búsqueda, herramienta, tabla)."""
    out = []
    for i, (name, _args, res) in enumerate(ans.calls):
        if res.get("filas"):
            out.append((i, name, pd.DataFrame(res["filas"])))
        if res.get("temporadas"):
            out.append((i, name, pd.DataFrame(res["temporadas"])))
        if res.get("zonas"):
            out.append((i, name, pd.DataFrame(res["zonas"])))
    return out


# ---------- preguntas de ejemplo (respuestas guardadas en app/data/asistente_ejemplos.json) ----------
EXAMPLES = [
    ("esquina", "Búscame un tirador de esquina que meta más de lo esperado",
     "Find me a corner shooter who makes more than expected"),
    ("aro", "¿Quién es el mejor finalizador cerca del aro esta temporada?",
     "Who is the best finisher at the rim this season?"),
    ("pivot_triple", "Pívots que abren el campo con el triple y aciertan más de lo normal",
     "Big men who stretch the floor with the three and make more than normal"),
    ("dificiles", "¿Quién mete tiros difíciles y aun así anota más de lo esperado?",
     "Who takes difficult shots and still scores more than expected?"),
    ("mejora", "¿Qué especialistas del triple han mejorado más respecto al año pasado?",
     "Which three-point specialists have improved the most from last year?"),
    ("cinco", "¿Quién ha estado por encima de lo esperado en las últimas cinco temporadas?",
     "Who has been above expectations over the last five seasons?"),
    ("equipo", "¿Qué equipo consigue los tiros de más calidad?",
     "Which team creates the highest-quality shots?"),
    ("previsiones", "¿Quién supera su rango previsto más a menudo esta temporada?",
     "Who beats their forecast range most often this season?"),
    ("autocreador", "Un exterior que se crea su tiro y no dependa de asistencias",
     "A perimeter player who creates his own shot and doesn't rely on assists"),
    ("media", "Compárame a los dos mejores anotadores de media distancia de la 2025-26",
     "Compare the two best mid-range scorers of 2025-26"),
]
EXAMPLES_FILE = core.DATA / "asistente_ejemplos.json"


def load_examples() -> dict:
    """{id: {"es": {...}, "en": {...}}} con text, calls, input_tokens, output_tokens; vacío si aún no existen."""
    if not EXAMPLES_FILE.exists():
        return {}
    return json.loads(EXAMPLES_FILE.read_text(encoding="utf-8")).get("respuestas", {})


def answer_from_dict(d: dict) -> Answer:
    return Answer(text=d["text"], calls=[tuple(c) for c in d.get("calls", [])],
                  input_tokens=d.get("input_tokens", 0), output_tokens=d.get("output_tokens", 0))
