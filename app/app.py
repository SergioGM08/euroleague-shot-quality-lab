"""App bilingüe del EuroLeague Shot Quality Lab.  Uso: streamlit run app/app.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402
import scout  # noqa: E402
from i18n import LANGS, ROLE_DESC, ROLES, t  # noqa: E402

st.set_page_config(page_title="EuroLeague Shot Quality Lab", layout="wide")
core.refresh_if_changed(scout.shots_zoned)   # datos nuevos de la tarea diaria sin reiniciar la app (D27)

# Solo espaciado y tamaños: menos aire arriba y un ancho máximo cómodo. Ningún color fijo (sirve en claro y oscuro).
st.markdown("""<style>
[data-testid="stMainBlockContainer"] {padding-top: 2.2rem; max-width: 1400px;}
[data-testid="stMetricValue"] {font-size: 1.9rem;}
</style>""", unsafe_allow_html=True)

# ---------- barra lateral común ----------
# el idioma se guarda en la URL: un enlace compartido abre la app en ese idioma
qlang = st.query_params.get("lang", "es")
lang = st.sidebar.radio("Idioma / Language", list(LANGS), format_func=LANGS.get, horizontal=True,
                        index=list(LANGS).index(qlang) if qlang in LANGS else 0)
st.query_params["lang"] = lang
_ = lambda k, **kw: t(lang, k, **kw)  # noqa: E731
role_name = lambda r: ROLES[lang][int(r)] if pd.notna(r) else _("no_role")  # noqa: E731

players_all = core.load_players()
seasons = sorted(players_all.Season.unique(), reverse=True)
season = st.sidebar.selectbox(_("season"), seasons, index=seasons.index(2025), format_func=core.season_label)
if season == 2019:
    st.sidebar.caption(_("season_note_2019"))
if season == 2026:
    st.sidebar.caption(_("season_note_2026"))
role_opts = ["all"] + core.ROLE_IDS
role_sel = st.sidebar.selectbox(_("role"), role_opts,
                                format_func=lambda r: _("all_roles") if r == "all" else role_name(r),
                                help="\n\n".join(f"**{ROLES[lang][r]}**: {ROLE_DESC[lang][r]}" for r in core.ROLE_IDS))
min_shots = st.sidebar.number_input(_("min_shots"), 0, 1000, 100, step=25)
st.sidebar.divider()
st.sidebar.markdown(f"**{_('d3_header')}**")
st.sidebar.caption(_("d3_help"))
include = {"is_buzzer": st.sidebar.checkbox(_("inc_buzzer"), True),
           "is_heave": st.sidebar.checkbox(_("inc_heave"), True),
           "is_garbage": st.sidebar.checkbox(_("inc_garbage"), True)}
official = core.is_official(include)
st.sidebar.divider()
st.sidebar.caption(_("theme_hint"))
st.sidebar.caption(_("source"))

st.title(_("title"))
st.caption(_("subtitle"))
with st.expander(_("guide_title")):
    st.markdown(_("guide_md"))
if not official:
    st.info(_("approx_badge"))

tab = core.player_table(season, include)
tab["rol_txt"] = tab["rol"].map(role_name)
teams = core.load_teams().query("Season == @season").set_index("code")["name"].to_dict()
shots_season = core.filter_shots(core.load_shots().query("Season == @season"), include)
league = core.summary(shots_season)

# ---------- estilo común de los gráficos ----------
# Verde = mejor de lo normal, rojo = peor; gris pizarra = rasgo de estilo (ni bueno ni malo).
GREEN, RED, NEUTRAL = "#1a9e4b", "#d6453d", "#6f7d91"
TRACK = "rgba(128,128,128,0.16)"
GRID = "rgba(128,128,128,0.18)"
MIDLINE = "rgba(128,128,128,0.75)"
ZONE_COLORS = ["#0f4a96", "#2370cd", "#6aabf1"]          # pintura -> media -> triple: una sola tonalidad, de cerca a lejos
PLOT_CFG = {"displayModeBar": False}


def style(fig, height, **kw):
    """Mismo aspecto para todos los gráficos salvo los mapas: fondo transparente (sirve en claro y oscuro)."""
    base = dict(height=height, margin=dict(l=4, r=12, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)", font=dict(size=13), showlegend=False,
                hoverlabel=dict(font_size=13), bargap=0.35)
    fig.update_layout(**{**base, **kw})
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def show(fig, where=st):
    where.plotly_chart(fig, width="stretch", config=PLOT_CFG)


def card_title(q, how=None):
    """Título de cada gráfico: una pregunta de baloncesto y, debajo, cómo leerlo."""
    st.markdown(f"#### {q}")
    if how:
        st.caption(how)


def court_shapes(color="#9a9a9a"):
    L = dict(color=color, width=1)
    sh = [dict(type="circle", x0=-22.5, y0=-22.5, x1=22.5, y1=22.5, line=L),
          dict(type="line", x0=-90, y0=-37.5, x1=90, y1=-37.5, line=L),
          dict(type="rect", x0=-245, y0=-157.5, x1=245, y1=422.5, line=L),
          dict(type="circle", x0=-180, y0=242.5, x1=180, y1=602.5, line=L),
          dict(type="rect", x0=-750, y0=-157.5, x1=750, y1=1242.5, line=L),
          dict(type="line", x0=-660, y0=-157.5, x1=-660, y1=141.7, line=L),
          dict(type="line", x0=660, y0=-157.5, x1=660, y1=141.7, line=L)]
    a = np.linspace(np.arcsin(141.7 / 675), np.pi - np.arcsin(141.7 / 675), 60)
    sh.append(dict(type="path", path="M " + " L ".join(f"{675*np.cos(x):.1f},{675*np.sin(x):.1f}" for x in a), line=L))
    a = np.linspace(0, np.pi, 30)
    sh.append(dict(type="path", path="M " + " L ".join(f"{125*np.cos(x):.1f},{125*np.sin(x):.1f}" for x in a), line=L))
    return sh


# rojo -> gris claro -> azul: el centro gris se ve sobre la pista blanca (con RdBu el "normal" desaparecía)
DIV_SCALE = [[0, "#b2182b"], [0.25, "#ef8a62"], [0.5, "#d4d4d4"], [0.75, "#67a9cf"], [1, "#2166ac"]]


def shot_map(sh, metric, size=60.0, height=430):
    """Pista sobre fondo blanco; tamaño del hexágono = tiros, color = valor. Leyenda en horizontal debajo."""
    hb = core.hexbin(sh, size=size)
    fig = go.Figure()
    top, bottom = 4, 64
    if not hb.empty:
        diverging = metric == "dif"
        hb = hb[hb.n >= (3 if diverging else 1)]
        cell = np.sqrt(3) * size * (height - top - bottom) / 1070          # ancho del hexágono en píxeles
        msize = cell * (0.35 + 0.65 * np.sqrt(hb.n / hb.n.max()))
        fig.add_trace(go.Scatter(
            x=hb.x, y=hb.y, mode="markers",
            marker=dict(symbol="hexagon", size=msize, color=hb[metric],
                        colorscale=DIV_SCALE if diverging else "Viridis",
                        cmin=-0.6 if diverging else 0.6, cmax=0.6 if diverging else 1.6, line=dict(width=0),
                        colorbar=dict(orientation="h", thickness=9, len=0.86, x=0.5, xanchor="center",
                                      y=-0.03, yanchor="top", outlinewidth=0,
                                      title=dict(text=_("cb_dif") if diverging else _("cb_xp"), side="top"),
                                      tickvals=[-0.6, 0, 0.6] if diverging else [0.6, 1.1, 1.6],
                                      ticktext=[_("cb_less"), _("normal"), _("cb_more")] if diverging
                                      else [_("cb_lo"), _("cb_mid"), _("cb_hi")])),
            customdata=np.c_[hb.n, hb.xp, hb.pps],
            hovertemplate=f"{_('shots')}: %{{customdata[0]}}<br>{_('xp_shot')}: %{{customdata[1]:.2f}}"
                          f"<br>{_('pps')}: %{{customdata[2]:.2f}}<extra></extra>"))
    fig.update_layout(shapes=court_shapes(), height=height, margin=dict(l=0, r=0, t=top, b=bottom),
                      xaxis=dict(range=[-760, 760], visible=False, fixedrange=True),
                      yaxis=dict(range=[-170, 900], visible=False, scaleanchor="x", fixedrange=True),
                      plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)", font=dict(size=12))
    return fig


def kpis(sh, pax_adj=None):
    """Fila de 4 tarjetas. xP y puntos por tiro se comparan con la media de la liga de esa temporada."""
    s = core.summary(sh)
    c = st.columns(4)
    c[0].metric(_("shots"), f"{s['n']:,}".replace(",", "." if lang == "es" else ","), help=_("h_shots"), border=True)
    dc = (lambda x: x.replace(".", ",")) if lang == "es" else (lambda x: x)
    c[1].metric(_("xp_shot"), dc(f"{s['xp_tiro']:.2f}"), delta=dc(f"{s['xp_tiro'] - league['xp_tiro']:+.2f}"),
                delta_description=_("vs_league"), help=_("h_xp_val"), border=True)
    c[2].metric(_("pps"), dc(f"{s['pps']:.2f}"), delta=dc(f"{s['pps'] - league['pps']:+.2f}"),
                delta_description=_("vs_league"), help=_("h_pps"), border=True)
    pax = s["pax100"] if pax_adj is None else pax_adj
    good = pax >= 0
    c[3].metric(_("pax100") if pax_adj is None else _("pax100_adj"), dc(f"{pax:+.1f}"),
                delta=_("above") if good else _("below"), delta_arrow="up" if good else "down",
                delta_color="normal" if good else "inverse", help=_("h_pax") if pax_adj is None else _("h_pax_val"),
                border=True)


def player_label(pid):
    r = tab.loc[tab.ID_PLAYER == pid].iloc[0]
    return f"{r.nombre} ({r.equipo}, {core.season_label(season)})"


def map_pair(sel, size):
    """Los dos mapas, lado a lado, cada uno en su tarjeta con su pregunta y su forma de leerlo."""
    c1, c2 = st.columns(2)
    with c1.container(border=True, height="stretch"):
        card_title(_("q_map_xp"), _("how_map_xp"))
        show(shot_map(sel, "xp", size))
    with c2.container(border=True, height="stretch"):
        card_title(_("q_map_dif"), _("how_map_dif"))
        show(shot_map(sel, "dif", size))
    st.caption(_("how_map_sides"))
    help_maps()


def help_maps():
    """Detalle de los colores de los mapas, plegado para no cargar las tarjetas."""
    with st.expander(_("help_maps")):
        st.markdown(_("help_maps_md"))


tabs = st.tabs([_("tab_map"), _("tab_rank"), _("tab_player"), _("tab_roles"), _("tab_method"), _("tab_forecast"),
                _("tab_scout")])
pool = tab[tab.tiros >= min_shots]
if role_sel != "all":
    pool = pool[pool.rol == role_sel]

# ---------- 1. mapa de tiros ----------
with tabs[0]:
    c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
    view = c1.segmented_control(_("view"), ["player", "team"], format_func=lambda v: _(v), default="player",
                                key="map_view") or "player"
    if view == "player":
        opts = pool.sort_values("tiros", ascending=False).ID_PLAYER.tolist()
        pid = c2.selectbox(_("search_player"), opts, format_func=player_label, key="map_p") if opts else None
        sel = shots_season[shots_season.ID_PLAYER.astype(str) == pid] if pid else shots_season.iloc[:0]
        size = 75.0
    else:
        code = c2.selectbox(_("search_team"), sorted(teams), format_func=lambda c: teams.get(c, c))
        sel = shots_season[shots_season.TEAM.astype(str) == code]
        size = 50.0
    if sel.empty:
        st.warning(_("no_data"))
    else:
        kpis(sel)
        map_pair(sel, size)

# ---------- 2. ranking ----------
with tabs[1]:
    with st.container(border=True):
        h1, h2 = st.columns([3, 1], vertical_alignment="center")
        with h1:
            card_title(_("q_rank"))
        doubt = h2.toggle(_("show_doubt"), value=False)
        top = pool.sort_values("PAx_100_bayes", ascending=False).head(25).iloc[::-1]
        if len(top):
            b = top.iloc[-1]
            st.caption(_("how_rank", name=b.nombre, v=f"{abs(b.PAx_100_bayes):.0f}") + (" " + _("how_doubt") if doubt else ""))
        labels = [f"{n} · {e}" for n, e in zip(top.nombre, top.equipo)]
        fig = go.Figure()
        if doubt:                                   # franja suave detrás de cada barra: entre el mínimo y el máximo probable
            fig.add_trace(go.Bar(x=top.PAx_100_hi90 - top.PAx_100_lo90, base=top.PAx_100_lo90, y=labels,
                                 orientation="h", marker_color="rgba(128,128,128,0.22)", width=0.8,
                                 customdata=np.c_[top.PAx_100_lo90, top.PAx_100_hi90],
                                 hovertemplate=f"{_('col_lo')}: %{{customdata[0]:+.1f}}<br>{_('col_hi')}: "
                                               f"%{{customdata[1]:+.1f}}<extra></extra>"))
        fig.add_trace(go.Bar(
            x=top.PAx_100_bayes, y=labels, orientation="h", width=0.55,
            marker=dict(color=np.where(top.PAx_100_bayes >= 0, GREEN, RED), cornerradius=4),
            text=[f"{v:+.1f}" for v in top.PAx_100_bayes], textposition="outside", cliponaxis=False,
            hovertemplate="%{y}: %{x:+.1f}<extra></extra>"))
        style(fig, 680, barmode="overlay", xaxis=dict(title=_("ax_rank"), zeroline=True, zerolinecolor=MIDLINE))
        show(fig)

    with st.container(border=True):
        h1, h2 = st.columns([1, 2], vertical_alignment="bottom")
        with h1:
            card_title(_("rank_table"))
        sort = h2.segmented_control(_("rank_sort"), ["PAx_100_bayes", "xP_por_tiro", "tiros"], default="PAx_100_bayes",
                                    format_func=lambda k: {"PAx_100_bayes": _("rank_sort_pax"), "xP_por_tiro": _("rank_sort_xp"),
                                                           "tiros": _("rank_sort_n")}[k], key="rank_sort") or "PAx_100_bayes"
        r = pool.sort_values(sort, ascending=False)
        # barras de rojo a verde: el marcador es el % de jugadores de la tabla a los que supera (centro = la mitad)
        def beats(x):
            return 100 * (x.rank(method="min") - 1) / max(len(x) - 1, 1)
        rk_xp, rk_pax = beats(r.xP_por_tiro), beats(r.PAx_100_bayes)
        r = r.assign(bar_xp=[core.gauge_svg(p, _("better_than", v=round(p)), 250) for p in rk_xp],
                     bar_pax=[core.gauge_svg(p, _("better_than", v=round(p)), 250) for p in rk_pax])
        cols = {"nombre": _("col_name"), "equipo": _("col_team"), "rol_txt": _("col_role"), "tiros": _("col_shots"),
                "bar_xp": _("col_xp"), "bar_pax": _("col_pax")}
        if doubt:
            cols.update({"xP_por_tiro": _("col_xp_val"), "PAx_100_bayes": _("col_pax_val"), "PAx_100": _("col_pax_raw"),
                         "PAx_100_lo90": _("col_lo"), "PAx_100_hi90": _("col_hi")})
        table = r[list(cols)].rename(columns=cols)
        st.dataframe(table, hide_index=True, width="stretch", height=420, column_config={
            _("col_name"): st.column_config.TextColumn(pinned=True),
            _("col_shots"): st.column_config.NumberColumn(help=_("h_shots")),
            _("col_xp"): st.column_config.ImageColumn(help=_("h_xp"), width=265),
            _("col_pax"): st.column_config.ImageColumn(help=_("h_pax_adj"), width=265),
            _("col_xp_val"): st.column_config.NumberColumn(help=_("h_xp_val"), format="%.2f"),
            _("col_pax_val"): st.column_config.NumberColumn(help=_("h_pax_val"), format="%+.1f"),
            _("col_pax_raw"): st.column_config.NumberColumn(help=_("h_pax"), format="%+.1f"),
            _("col_lo"): st.column_config.NumberColumn(help=_("h_interval"), format="%+.1f"),
            _("col_hi"): st.column_config.NumberColumn(help=_("h_interval"), format="%+.1f")})
        if len(r):
            t0 = r.sort_values("PAx_100_bayes", ascending=False).iloc[0]
            st.caption(_("rank_help", name=t0.nombre, v=f"{t0.PAx_100_bayes:.0f}"))


# ---------- 3. ficha de jugador ----------
def percentile_chart(pc):
    """Cuentas sobre un carril de 0 a 100 con la media (50) marcada. Arriba, el estilo (gris: ni bueno ni malo);
    abajo, lo que sí es bueno o malo (verde por encima de la media, rojo por debajo)."""
    res_keys = [m for m in ("xP_por_tiro", "PAx_100_bayes") if m in pc.index]
    sty_keys = [m for m in pc.index if m not in res_keys]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[max(len(sty_keys), 1), max(len(res_keys), 1)],
                        vertical_spacing=0.14)
    for row, keys, good_bad in ((1, sty_keys, False), (2, res_keys, True)):
        if not keys:
            continue
        v = pc[keys].values
        y = [_(f"m_{m}") for m in keys]
        col = np.where(v >= 50, GREEN, RED) if good_bad else np.full(len(v), NEUTRAL)
        txt = [_("better_than" if good_bad else "more_than", v=f"{x:.0f}") for x in v]
        fig.add_trace(go.Bar(x=[100] * len(v), y=y, orientation="h", marker_color=TRACK, width=0.22,
                             hoverinfo="skip"), row=row, col=1)
        fig.add_trace(go.Scatter(x=v, y=y, mode="markers+text", text=[f"{x:.0f}" for x in v],
                                 textfont=dict(color="white", size=11),
                                 marker=dict(size=24, color=col, line=dict(width=0)), customdata=txt,
                                 hovertemplate="%{y}: %{customdata}<extra></extra>"), row=row, col=1)
        fig.update_yaxes(autorange="reversed", row=row, col=1, showgrid=False, showticklabels=False)
        yref = "y" if row == 1 else "y2"
        for lab in y:                               # nombre encima de cada carril: deja todo el ancho para el carril
            fig.add_annotation(text=lab, x=0, y=lab, xref="x", yref=yref, xanchor="left", yanchor="bottom",
                               yshift=11, showarrow=False, font=dict(size=12))
        fig.add_annotation(text=f"<b>{_('pct_style' if row == 1 else 'pct_result')}</b>", showarrow=False,
                           xref="paper", x=0, xanchor="left", yref=f"{yref} domain", y=1.0,
                           yanchor="bottom", yshift=22, font=dict(size=13))
    for row in (1, 2):
        fig.add_vline(x=50, line_dash="dot", line_color=MIDLINE, row=row, col=1)
    style(fig, 500, margin=dict(l=14, r=14, t=56, b=8))
    fig.update_xaxes(range=[-5, 105], tickvals=[0, 50, 100], ticktext=["0", _("avg"), "100"], showgrid=False)
    return fig


with tabs[2]:
    opts = pool.sort_values("tiros", ascending=False).ID_PLAYER.tolist() or tab.ID_PLAYER.tolist()
    pid = st.selectbox(_("search_player"), opts, format_func=player_label, key="ficha_p")
    me = tab[tab.ID_PLAYER == pid].iloc[0]
    sel = shots_season[shots_season.ID_PLAYER.astype(str) == pid]
    st.subheader(player_label(pid))
    if not sel.empty:
        kpis(sel, pax_adj=float(me.PAx_100_bayes))

    hist = players_all[players_all.ID_PLAYER == pid].sort_values("Season")
    c1, c2 = st.columns([5, 6])
    with c1.container(border=True, height="stretch"):
        card_title(_("q_role"))
        if pd.notna(me.rol):
            pr = pd.Series({k: me[f"p_rol_{k}"] for k in core.ROLE_IDS}).sort_values(ascending=False)
            st.markdown(f"**{role_name(me.rol)}**: {ROLE_DESC[lang][int(me.rol)]}")
            if me.prob_rol >= 0.6:
                st.success(_("role_clear", p=f"{me.prob_rol:.0%}"))
            else:                                  # caso frontera: se enseña el reparto entre los dos primeros
                k2 = pr.index[1]
                st.warning(_("role_mixed", a=role_name(pr.index[0]), pa=f"{pr.iloc[0]:.0%}",
                             b=role_name(k2), pb=f"{pr.iloc[1]:.0%}"))
        else:
            st.caption(_("no_role"))
        st.caption(_("see_roles"))
        # ¿Ha cambiado su forma de tirar? Línea de tiempo: una fila por rol, un punto por temporada
        hr = hist.dropna(subset=["rol"])
        card_title(_("q_evo_role"), _("how_evo_role"))
        if len(hr):
            clear = (hr.prob_rol >= 0.6).to_numpy()
            fig = go.Figure(go.Scatter(
                x=hr.Season.map(core.season_label), y=[role_name(k) for k in hr.rol], mode="lines+markers",
                line=dict(color="rgba(128,128,128,0.45)", width=2, shape="hv"),
                marker=dict(size=15, color=NEUTRAL, symbol=np.where(clear, "circle", "circle-open"),
                            line=dict(width=2.5, color=NEUTRAL)),
                customdata=np.c_[[_("clear_short") if c else _("mixed_short") for c in clear]],
                hovertemplate="%{x}: %{y} (%{customdata[0]})<extra></extra>"))
            style(fig, 250, yaxis=dict(categoryorder="array", categoryarray=[ROLES[lang][k] for k in core.ROLE_IDS][::-1],
                                       range=[-0.5, 4.5]), xaxis=dict(type="category", showgrid=False))
            show(fig)
        else:
            st.caption(_("no_role"))
    with c2.container(border=True, height="stretch"):
        card_title(_("q_map_xp"), _("how_map_xp"))
        show(shot_map(sel, "xp", 75.0, 470))
        help_maps()

    c1, c2 = st.columns([5, 6])
    with c1.container(border=True, height="stretch"):
        title_slot = st.empty()
        vs = st.segmented_control(_("pct_vs"), ["role", "league"], default="role", disabled=pd.isna(me.rol),
                                  format_func=lambda v: _("pct_role") if v == "role" else _("pct_league"),
                                  key="pct_vs") or "role"
        if pd.isna(me.rol):
            vs = "league"
        with title_slot.container():
            card_title(_("q_pct_role") if vs == "role" else _("q_pct_league"))
        st.caption(_("how_pct"))
        pc, ng = core.percentiles(tab, pid, max(min_shots, 1), by_role=(vs == "role"))
        show(percentile_chart(pc))
        if {"xP_por_tiro", "PAx_100_bayes"} <= set(pc.index):
            st.caption(_("pct_result_how", xp=f"{pc['xP_por_tiro']:.0f}", pax=f"{pc['PAx_100_bayes']:.0f}"))
        st.caption(_("pct_group", n=ng, m=max(min_shots, 1)))
    with c2.container(border=True, height="stretch"):
        card_title(_("q_evo"), _("how_evo"))
        lim = max(10.0, float(hist.PAx_100_bayes.abs().max()) * 1.35) if len(hist) else 10.0
        fig = go.Figure(go.Bar(
            x=hist.Season.map(core.season_label), y=hist.PAx_100_bayes, width=0.55,
            marker=dict(color=np.where(hist.PAx_100_bayes >= 0, GREEN, RED), cornerradius=4,
                        opacity=[1.0 if s == season else 0.55 for s in hist.Season]),
            text=[f"{v:+.1f}" for v in hist.PAx_100_bayes], textposition="outside", cliponaxis=False,
            hovertemplate="%{x}: %{y:+.1f}<extra></extra>"))
        fig.add_hline(y=0, line_color=MIDLINE, line_width=1)
        fig.add_annotation(xref="paper", x=0, y=lim, yanchor="top", xanchor="left", showarrow=False,
                           text=f"▲ {_('above')}", font=dict(size=12))
        fig.add_annotation(xref="paper", x=0, y=-lim, yanchor="bottom", xanchor="left", showarrow=False,
                           text=f"▼ {_('below')}", font=dict(size=12))
        style(fig, 560, yaxis=dict(range=[-lim, lim], title=_("ax_rank")), xaxis=dict(type="category", showgrid=False))
        show(fig)
        st.caption(_("evo_highlight", s=core.season_label(season)))
    st.caption(_("self_soon"))

# ---------- 4. roles ----------
with tabs[3]:
    prof = core.load_roles()
    st.markdown(_("roles_intro"))
    for k, c in zip(core.ROLE_IDS, st.columns(5)):
        with c.container(border=True, height="stretch"):
            st.markdown(f"**{ROLES[lang][k]}**")
            st.caption(ROLE_DESC[lang][k])
            st.caption(_("role_count", n=int(prof.loc[k, "n"])))

    with st.container(border=True):
        card_title(_("q_roles_zone"), _("how_roles_zone"))
        names = [ROLES[lang][k] for k in prof.index]
        fig = go.Figure()
        for key, vals, colr in zip(("z_paint", "z_mid", "z_three"),
                                   (100 * (prof.aro + prof.zona), 100 * prof.media, 100 * prof.triple), ZONE_COLORS):
            fig.add_trace(go.Bar(y=names, x=vals, name=_(key), orientation="h", marker_color=colr,
                                 text=[f"{v:.0f} %" if v >= 7 else "" for v in vals],
                                 textposition="inside", insidetextanchor="middle", textfont=dict(color="white"),
                                 hovertemplate="%{y}: %{x:.0f} %<extra>" + _(key) + "</extra>"))
        style(fig, 300, barmode="stack", showlegend=True, bargap=0.3,
              legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", title_text="", traceorder="normal"),
              xaxis=dict(range=[0, 100.5], ticksuffix=" %", showgrid=False), yaxis=dict(autorange="reversed"),
              margin=dict(l=4, r=12, t=36, b=8))
        show(fig)
        with st.expander(_("roles_table")):
            ptab = pd.DataFrame({
                _("col_role"): names, _("c_n"): prof.n,
                _("c_pintura"): 100 * (prof.aro + prof.zona), _("c_media"): 100 * prof.media,
                _("c_triple"): 100 * prof.triple, _("c_esq"): 100 * prof.triple_esq,
                _("c_asist"): 100 * prof.pct_asistidas, _("c_ft"): prof.ft_por_tiro, _("c_seg"): 100 * prof.pct_segunda})
            pct_fmt = st.column_config.NumberColumn(format="%.0f %%")
            st.dataframe(ptab, hide_index=True, width="stretch", column_config={
                **{_(c): pct_fmt for c in ("c_pintura", "c_media", "c_triple", "c_esq", "c_asist", "c_seg")},
                _("c_ft"): st.column_config.NumberColumn(format="%.2f")})

    with st.container(border=True):
        h1, h2 = st.columns([2, 1], vertical_alignment="bottom")
        rk = h2.selectbox(_("role"), core.ROLE_IDS, format_func=role_name, key="roles_k",
                          index=core.ROLE_IDS.index(role_sel) if role_sel != "all" else 0)
        with h1:
            card_title(_("q_roles_who", r=role_name(rk), s=core.season_label(season)))
        c1, c2 = st.columns(2)
        mem = tab[tab.rol == rk].sort_values("prob_rol", ascending=False)
        c1.caption(_("how_roles_members"))
        c1.dataframe(mem[["nombre", "equipo", "tiros", "prob_rol"]].rename(columns={
            "nombre": _("col_name"), "equipo": _("col_team"), "tiros": _("col_shots"), "prob_rol": _("c_prob")}),
            column_config={_("c_prob"): st.column_config.ProgressColumn(min_value=0, max_value=1, format="percent")},
            hide_index=True, width="stretch", height=430)
        sel = shots_season[shots_season.ID_PLAYER.astype(str).isin(mem.ID_PLAYER)]
        c2.caption(_("how_roles_map"))
        show(shot_map(sel, "xp", 50.0, 460), c2)

# ---------- 5. metodología ----------
with tabs[4]:
    with st.container(border=True):
        st.info(_("method_intro"))
        st.markdown(_("method_md"))
        st.caption(_("method_links"))

# ---------- 6. previsiones por jornada ----------
def madrid(ts: str) -> str:
    return pd.Timestamp(ts).tz_convert("Europe/Madrid").strftime("%d/%m/%Y %H:%M")


def range_chart(d):
    """Una fila por jugador: barra gris con su rango y punto con lo que hizo (o rombo con su media si no ha jugado)."""
    d = d.iloc[::-1]
    labels = [f"{n} · {e}" for n, e in zip(d.nombre, d.TEAM)]
    fig = go.Figure(go.Bar(x=d.hi - d.lo + 0.001, base=d.lo, y=labels, orientation="h", width=0.5,
                           marker=dict(color="rgba(128,128,128,0.35)", cornerradius=4),
                           customdata=np.c_[d.lo, d.hi, d.media],
                           hovertemplate=f"%{{y}}<br>{_('fc_col_range')}: %{{customdata[0]:.0f}}-%{{customdata[1]:.0f}}"
                                         f"<br>{_('fc_col_mean')}: %{{customdata[2]:.1f}}<extra></extra>"))
    j, p = d[d.estado == "jugado"], d[d.estado == "pendiente"]
    if len(j):
        side = core.range_side(j.pts_real, j.lo, j.hi)  # mismo criterio que las cifras de la jornada
        col = np.where(side == "above", GREEN, np.where(side == "below", RED, NEUTRAL))
        word = {"above": "fc_above", "below": "fc_below", "in": "fc_normal"}
        tips = [_("fc_tip", pts=f"{p:.0f}", m=f"{m:.1f}".replace(".", "," if lang == "es" else "."), lo=f"{a:.0f}",
                  hi=f"{b:.0f}", v=_(word[s]).lower()) for p, a, b, m, s in zip(j.pts_real, j.lo, j.hi, j.media, side)]
        fig.add_trace(go.Scatter(x=j.pts_real, y=[f"{n} · {e}" for n, e in zip(j.nombre, j.TEAM)], mode="markers",
                                 marker=dict(size=13, color=col, line=dict(width=1, color="white")),
                                 customdata=tips, hovertemplate="<b>%{y}</b><br>%{customdata}<extra></extra>"))
    if len(p):
        fig.add_trace(go.Scatter(x=p.media, y=[f"{n} · {e}" for n, e in zip(p.nombre, p.TEAM)], mode="markers", marker=dict(symbol="diamond", size=10, color=NEUTRAL),
                                 hovertemplate=f"%{{y}}<br>{_('fc_col_mean')}: %{{x:.1f}}<extra></extra>"))
    style(fig, max(260, 24 * len(d) + 60), xaxis=dict(title=_("ax_points"), range=[-1.5, max(d.hi.max(), d.pts_real.max()) + 2]),
          yaxis=dict(showgrid=False, categoryorder="array", categoryarray=labels))
    return fig


def dist_chart(pmf, lo, hi, real):
    x = np.arange(len(pmf))
    last = int(min(max(np.nonzero(pmf > 1e-4)[0].max() + 2, (real or 0) + 2), len(pmf)))
    x, pmf = x[:last], pmf[:last]
    inside = (x >= lo) & (x <= hi)
    # azul = su rango normal; gris = posible pero poco habitual (se lee igual en claro y en oscuro)
    fig = go.Figure(go.Bar(x=x, y=100 * pmf, marker_color=np.where(inside, "#2370cd", "rgba(150,150,150,0.55)"),
                           customdata=[_("fc_tip_bar_in" if i else "fc_tip_bar_out") for i in inside],
                           hovertemplate="%{x} pts: %{y:.1f} % · %{customdata}<extra></extra>"))
    if real is not None and not np.isnan(real):
        fig.add_vline(x=real, line_color=MIDLINE, line_width=3)
    style(fig, 300, bargap=0.15, xaxis=dict(title=_("ax_points")), yaxis=dict(ticksuffix=" %"))
    return fig


with tabs[5]:
    rounds = core.forecast_rounds()
    if not len(rounds):
        st.info(_("forecast_soon"))
    else:
        st.markdown(_("fc_intro"))
        view = st.segmented_control(_("fc_view"), ["round", "player", "check"], default="round", key="fc_view",
                                    format_func=lambda k: _(f"fc_view_{k}")) or "round"
        fc_all, ev_all = core.load_forecasts(), core.load_evaluation()

        if view == "round":
            c1, c2 = st.columns([2, 1])
            lbl = lambda r: _("fc_round_lbl", r=r, **{  # noqa: E731
                "tipo": _("fc_frozen" if rounds.set_index("Round").tipo[r] == "congelada" else "fc_rebuilt"),
                "estado": _({"jugada": "fc_played", "en_juego": "fc_live", "por_jugar": "fc_pending"}[
                    rounds.set_index("Round").estado[r]])})
            rnd = c1.selectbox(_("fc_round"), rounds.Round.tolist(), format_func=lbl, key="fc_round")
            info = rounds.set_index("Round").loc[rnd]
            d = core.round_table(rnd)
            tnames = core.load_teams().query("Season == @core.FC_SEASON").set_index("code")["name"].to_dict()
            team = c2.selectbox(_("fc_team"), ["all"] + sorted(d.TEAM.unique()), key="fc_team",
                                format_func=lambda c: _("fc_all_teams") if c == "all" else tnames.get(c, c))
            if team != "all":
                d = d[d.TEAM == team]
            if info.tipo == "congelada":
                st.success(_("fc_badge_frozen", d=madrid(info.creada_utc), h=info.sha256[:12]))
            else:
                st.caption(_("fc_badge_rebuilt"))
            d = d[d.estado != "no_jugo"]                  # quien no jugó no cuenta (la previsión se anula)
            j = d[d.estado == "jugado"]                   # el resto está pendiente: su equipo no ha terminado (D32)
            played, mixed = len(j) > 0, 0 < len(j) < len(d)
            if played:
                k = st.columns(4)
                k[0].metric(_("fc_kpi_n"), len(j))
                side = core.range_side(j.pts_real, j.lo, j.hi)
                k[1].metric(_("fc_kpi_in"), f"{100 * (side == 'in').mean():.0f} %", help=_("h_fc_kpi_in"))
                k[2].metric(_("fc_kpi_above"), f"{100 * (side == 'above').mean():.0f} %")
                k[3].metric(_("fc_kpi_below"), f"{100 * (side == 'below').mean():.0f} %")
            with st.container(border=True):
                card_title(_("fc_q_round" if played else "fc_q_round_pending"),
                           _("fc_how_round_live" if mixed else "fc_how_round" if played else "fc_how_round_pending"))
                sort = "mean"
                if played:
                    sort = st.segmented_control(_("fc_sort"), ["mean", "surprise"], default="mean", key="fc_sort",
                                                format_func=lambda k: _(f"fc_sort_{k}")) or "mean"
                if played and sort == "surprise":
                    d = d.assign(_s=(d.percentil - 50).abs().fillna(-1)).sort_values("_s", ascending=False)
                else:
                    d = d.sort_values("media", ascending=False)
                top = d.head(30) if team == "all" else d
                show(range_chart(top))
            with st.container(border=True):
                card_title(_("fc_table"))
                cols = {"nombre": _("col_name"), "TEAM": _("col_team"), "rango": _("fc_col_range")}
                if not played:
                    cols.update({"media": _("fc_col_mean"), "fga_media": _("fc_col_fga_usual")})
                d = d.assign(rango=[f"{a:.0f} – {b:.0f}" for a, b in zip(d.lo, d.hi)])
                if played:
                    lv = lambda p: core.gauge_svg(p, f"{_(core.level(p))[2:]} · {p:.0f}") if pd.notna(p) else None  # noqa: E731
                    d = d.assign(como=[lv(p) for p in d.percentil], punteria=[lv(p) for p in d.percentil_acierto])
                    cols.update({"media": _("fc_col_mean"), "pts_real": _("fc_col_pts"), "como": _("fc_col_pct"), "fga_real": _("fc_col_fga"),
                                 "punteria": _("fc_col_skill")})
                tb = d[list(cols)].rename(columns=cols)
                st.dataframe(tb, hide_index=True, width="stretch", height=420, column_config={
                    _("col_name"): st.column_config.TextColumn(pinned=True),
                    _("fc_col_range"): st.column_config.TextColumn(help=_("h_fc_range")),
                    _("fc_col_mean"): st.column_config.NumberColumn(format="%.1f"),
                    _("fc_col_fga_usual"): st.column_config.NumberColumn(format="%.1f"),
                    _("fc_col_pts"): st.column_config.NumberColumn(format="%.0f", help=_("h_fc_pts")),
                    _("fc_col_fga"): st.column_config.NumberColumn(format="%.0f", help=_("h_fc_fga")),
                    _("fc_col_pct"): st.column_config.ImageColumn(help=_("h_fc_pct"), width=235),
                    _("fc_col_skill"): st.column_config.ImageColumn(help=_("h_fc_skill"), width=235)})
                if played:
                    st.caption(_("fc_table_how"))
            with st.container(border=True):
                pid = st.selectbox(_("fc_pick"), d.ID_PLAYER.tolist(), key="fc_pick",
                                   format_func=lambda p: d.set_index("ID_PLAYER").nombre[p])
                r = d.set_index("ID_PLAYER").loc[pid]
                card_title(_("fc_q_dist", name=r.nombre), _("fc_how_dist"))
                real = float(r.pts_real) if played and pd.notna(r.get("pts_real")) else None
                show(dist_chart(core.pmf_of(rnd, pid), r.lo, r.hi, real))

        elif view == "player":
            ids = (fc_all.groupby("ID_PLAYER").media.mean().sort_values(ascending=False)).index.tolist()
            names = fc_all.drop_duplicates("ID_PLAYER", keep="last").set_index("ID_PLAYER")
            pid = st.selectbox(_("fc_pick"), ids, key="fc_player",
                               format_func=lambda p: f"{names.nombre[p]} ({names.TEAM[p]}, {core.season_label(core.FC_SEASON)})")
            f = fc_all[fc_all.ID_PLAYER == pid].drop(columns="pmf").sort_values("Round")
            e = ev_all[ev_all.ID_PLAYER == pid] if len(ev_all) else pd.DataFrame(columns=["Round"])
            f = f.merge(e[["Round", "pts_real", "percentil"]] if len(e) else e, on="Round", how="left") if len(e) else f
            with st.container(border=True):
                card_title(_("fc_q_player"), _("fc_how_player"))
                fig = go.Figure(go.Bar(x=f.Round, y=f.hi - f.lo + 0.001, base=f.lo, width=0.6,
                                       marker=dict(color="rgba(128,128,128,0.3)", cornerradius=4), customdata=np.c_[f.lo, f.hi],
                                       hovertemplate=f"{_('ax_round')} %{{x}}<br>{_('fc_col_range')}: "
                                                     f"%{{customdata[0]:.0f}}-%{{customdata[1]:.0f}}<extra></extra>"))
                if "pts_real" in f:
                    j = f[f.pts_real.notna()]
                    side = core.range_side(j.pts_real, j.lo, j.hi)  # mismo criterio que la vista de la jornada (D31)
                    col = np.where(side == "above", GREEN, np.where(side == "below", RED, NEUTRAL))
                    word = {"above": "fc_above", "below": "fc_below", "in": "fc_normal"}
                    tips = [_("fc_tip", pts=f"{p:.0f}", m=f"{m:.1f}".replace(".", "," if lang == "es" else "."), lo=f"{a:.0f}",
                              hi=f"{b:.0f}", v=_(word[w]).lower())
                            for p, a, b, m, w in zip(j.pts_real, j.lo, j.hi, j.media, side)]
                    fig.add_trace(go.Scatter(x=j.Round, y=j.pts_real, mode="markers+lines",
                                             line=dict(color="rgba(128,128,128,0.4)", width=1),
                                             marker=dict(size=12, color=col, line=dict(width=1, color="white")),
                                             customdata=tips,
                                             hovertemplate=f"<b>{_('ax_round')} %{{x}}</b><br>%{{customdata}}<extra></extra>"))
                style(fig, 380, xaxis=dict(title=_("ax_round"), dtick=1), yaxis=dict(title=_("ax_points"), rangemode="tozero"))
                show(fig)
            if "pts_real" in f and f.pts_real.notna().any():
                j = f[f.pts_real.notna()]
                k = st.columns(3)
                side = core.range_side(j.pts_real, j.lo, j.hi)
                k[0].metric(_("fc_p_above"), int((side == "above").sum()))
                k[1].metric(_("fc_p_inside"), int((side == "in").sum()))
                k[2].metric(_("fc_p_below"), int((side == "below").sum()))
                st.caption(_("fc_p_how", n=len(j)))

        else:
            cal = core.calibration()
            if not len(cal):
                st.info(_("forecast_soon"))
            else:
                n, inside = len(ev_all), 100 * ev_all.dentro.mean()
                st.markdown(_("fc_trust_md", n=f"{n:,}".replace(",", "." if lang == "es" else ","), v=f"{inside:.0f}",
                              ref=f"{100 * ev_all.ref_dentro.mean():.0f}"))
                st.caption(_("fc_trust_note"))
                with st.container(border=True):
                    card_title(_("fc_q_cover"), _("fc_how_cover"))
                    fig = go.Figure(go.Bar(x=cal.Round, y=100 * cal.dentro, width=0.6,
                                           marker=dict(color=np.where(cal.tipo == "congelada", "#2370cd", "rgba(128,128,128,0.45)"),
                                                       cornerradius=4),
                                           customdata=np.c_[cal.n],
                                           hovertemplate=f"{_('ax_round')} %{{x}}: %{{y:.0f}} % (%{{customdata[0]}})<extra></extra>"))
                    fig.add_hline(y=80, line_dash="dot", line_color=MIDLINE)
                    style(fig, 320, xaxis=dict(title=_("ax_round"), dtick=1), yaxis=dict(title=_("ax_pct_in"), range=[50, 100]))
                    show(fig)
                with st.expander(_("fc_tech")):
                    st.markdown(_("fc_tech_md", ref=f"{100 * ev_all.ref_dentro.mean():.1f}", v=f"{inside:.1f}",
                                  crps=f"{ev_all.crps.mean():.2f}", rcrps=f"{ev_all.ref_crps.mean():.2f}"))
                    h, _e = np.histogram(100 * ev_all.pit, bins=10, range=(0, 100))
                    fig = go.Figure(go.Bar(x=[f"{10 * i}-{10 * i + 10}" for i in range(10)], y=h,
                                           marker=dict(color=NEUTRAL, cornerradius=3),
                                           hovertemplate="%{x}: %{y}<extra></extra>"))
                    fig.add_hline(y=len(ev_all) / 10, line_dash="dot", line_color=MIDLINE)
                    style(fig, 260, bargap=0.1, yaxis=dict(title=_("ax_n")))
                    show(fig)


# ---------- 7. asistente de scouting (D25) ----------
def scout_table(df: pd.DataFrame):
    """Tabla de una búsqueda del asistente, con los nombres de columna de la app y las barras de rojo a verde."""
    df = df.copy()
    cfg = {}
    for c in df.columns:
        if c.endswith("mejor_que_el_pct") or c == "mejor_que_el_pct_de_la_liga":
            df[c] = [core.gauge_svg(v, _("better_than", v=round(v)), 250) if pd.notna(v) else None for v in df[c]]
            cfg[_(f"ac_{c}")] = st.column_config.ImageColumn(width=265)
        elif c == "zona":
            df[c] = df[c].map(lambda z: _(f"zn_{z}"))
        elif "puntos_de_mas" in c or c in ("cambio", "ajustado", "minimo_probable", "maximo_probable", "peor_temporada"):
            cfg[_(f"ac_{c}")] = st.column_config.NumberColumn(format="%+.1f")
        elif c.startswith("calidad") or c == "puntos_por_tiro":
            cfg[_(f"ac_{c}")] = st.column_config.NumberColumn(format="%.2f")
        elif df[c].dtype.kind == "f":
            cfg[_(f"ac_{c}")] = st.column_config.NumberColumn(format="%.1f")
    df.columns = [_(f"ac_{c}") if f"ac_{c}" in TXT_KEYS else c for c in df.columns]
    st.dataframe(df, hide_index=True, width="stretch", column_config=cfg)


def scout_answer(ans):
    """Texto de la respuesta, la tabla de la última búsqueda y, plegadas, las búsquedas anteriores."""
    st.markdown(ans.text)
    tbs = scout.tables(ans)
    if not tbs:
        return
    # a la vista: las tablas de las últimas búsquedas seguidas con la misma herramienta (p. ej. dos fichas al comparar)
    names = [c[0] for c in ans.calls]
    first = len(names) - 1
    while first > 0 and names[first - 1] == names[-1]:
        first -= 1
    for i, _n, df in tbs:
        if i >= first:
            scout_table(df)
    if any(i < first for i, _n, _d in tbs):
        with st.expander(_("as_data_used")):
            for i, name, df in tbs:
                if i < first:
                    st.caption(f"**{_(f'at_{name}')}**")
                    scout_table(df)


def scout_error(e) -> str:
    import anthropic
    if isinstance(e, anthropic.AuthenticationError):
        return _("as_err_auth")
    if isinstance(e, anthropic.RateLimitError):
        return _("as_err_rate")
    if isinstance(e, anthropic.APIConnectionError):
        return _("as_err_conn")
    return _("as_err_other", e=str(e)[:300])


from i18n import T as _T  # noqa: E402
TXT_KEYS = set(_T[lang])

with tabs[6]:
    card_title(_("as_q"), _("as_how"))
    examples = scout.load_examples()
    with st.container(border=True):
        st.markdown(f"**{_('as_examples')}**")
        ex_q = {k: (q_es if lang == "es" else q_en) for k, q_es, q_en in scout.EXAMPLES}
        pick = st.pills(_("as_examples"), list(ex_q), format_func=ex_q.get, key="as_ex", label_visibility="collapsed")
        if pick:
            saved = examples.get(pick, {}).get(lang)
            if saved:
                with st.chat_message("user"):
                    st.markdown(ex_q[pick])
                with st.chat_message("assistant"):
                    scout_answer(scout.answer_from_dict(saved))
                    st.caption(_("as_saved", d=saved.get("fecha", "")))
            else:
                st.info(_("as_no_examples"))

    with st.container(border=True):
        st.markdown(f"**{_('as_free')}**")
        key = st.text_input(_("as_key"), type="password", key="as_key")
        st.caption(_("as_key_note"))
        st.caption(_("as_scope"))
        hist = st.session_state.setdefault("as_hist", [])
        for h in hist:
            with st.chat_message("user"):
                st.markdown(h["q"])
            with st.chat_message("assistant"):
                if h.get("error"):
                    st.error(h["error"])
                else:
                    scout_answer(h["ans"])
                    st.caption(_("as_cost", c=f"{100 * h['ans'].cost_usd:.1f}".replace(".", "," if lang == "es" else ".")))
        q = st.chat_input(_("as_placeholder") if key else _("as_need_key"), disabled=not key, key="as_input")
        if q and key:
            with st.spinner(_("as_thinking")):
                try:
                    past = [(h["q"], h["ans"].text) for h in hist if not h.get("error")]
                    ans = scout.ask(scout.make_client(key.strip()), q, lang, past)
                    if ans.text in ("refusal", "too_many_rounds"):
                        hist.append({"q": q, "error": _("as_refusal" if ans.text == "refusal" else "as_too_many")})
                    else:
                        hist.append({"q": q, "ans": ans})
                except Exception as e:  # noqa: BLE001 (se enseña al usuario en lenguaje sencillo)
                    hist.append({"q": q, "error": scout_error(e)})
            st.rerun()
        if hist and st.button(_("as_clear"), key="as_clear"):
            st.session_state["as_hist"] = []
            st.rerun()
    with st.expander(_("as_inside")):
        st.markdown(_("as_inside_md"))
