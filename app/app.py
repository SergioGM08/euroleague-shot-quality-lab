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
from i18n import LANGS, ROLE_DESC, ROLES, t  # noqa: E402

st.set_page_config(page_title="EuroLeague Shot Quality Lab", layout="wide")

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
    c[1].metric(_("xp_shot"), f"{s['xp_tiro']:.2f}", delta=f"{s['xp_tiro'] - league['xp_tiro']:+.2f}",
                delta_description=_("vs_league"), help=_("h_xp"), border=True)
    c[2].metric(_("pps"), f"{s['pps']:.2f}", delta=f"{s['pps'] - league['pps']:+.2f}",
                delta_description=_("vs_league"), help=_("h_pps"), border=True)
    pax = s["pax100"] if pax_adj is None else pax_adj
    good = pax >= 0
    c[3].metric(_("pax100") if pax_adj is None else _("pax100_adj"), f"{pax:+.1f}",
                delta=_("above") if good else _("below"), delta_arrow="up" if good else "down",
                delta_color="normal" if good else "inverse", help=_("h_pax") if pax_adj is None else _("h_pax_adj"),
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


tabs = st.tabs([_("tab_map"), _("tab_rank"), _("tab_player"), _("tab_roles"), _("tab_method"), _("tab_forecast")])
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
        table = r[["nombre", "equipo", "rol_txt", "tiros", "xP_por_tiro", "PAx_100", "PAx_100_bayes",
                   "PAx_100_lo90", "PAx_100_hi90"]].rename(columns={
            "nombre": _("col_name"), "equipo": _("col_team"), "rol_txt": _("col_role"), "tiros": _("col_shots"),
            "xP_por_tiro": _("col_xp"), "PAx_100": _("col_pax_raw"), "PAx_100_bayes": _("col_pax"),
            "PAx_100_lo90": _("col_lo"), "PAx_100_hi90": _("col_hi")})
        st.dataframe(table, hide_index=True, width="stretch", height=420, column_config={
            _("col_name"): st.column_config.TextColumn(pinned=True),
            _("col_shots"): st.column_config.NumberColumn(help=_("h_shots")),
            _("col_xp"): st.column_config.NumberColumn(help=_("h_xp"), format="%.2f"),
            _("col_pax_raw"): st.column_config.NumberColumn(help=_("h_pax"), format="%+.1f"),
            _("col_pax"): st.column_config.NumberColumn(help=_("h_pax_adj"), format="%+.1f"),
            _("col_lo"): st.column_config.NumberColumn(help=_("h_interval"), format="%+.1f"),
            _("col_hi"): st.column_config.NumberColumn(help=_("h_interval"), format="%+.1f")})
        st.caption(_("rank_help"))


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
        st.markdown(_("method_md"))
        st.caption(_("method_links"))

# ---------- 6. previsiones (minifase posterior) ----------
with tabs[5]:
    st.info(_("forecast_soon"))
