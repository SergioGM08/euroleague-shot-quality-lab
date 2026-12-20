"""Variables de contexto de cada tiro, reconstruidas desde el play-by-play.

Idea: se recorre cada partido en orden y se mantiene, para cada equipo, el último
evento que le dio (o renovó) la posesión y el segundo en que ocurrió. Cuando ese equipo
tira, el contexto del tiro sale de ese evento. Solo se usa información anterior al tiro.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .quality import field_goals

TRANSITION_S = 8          # D5
BUZZER_S = 3              # D3
GARBAGE_MIN_LEFT = 5 * 60  # D4
GARBAGE_MARGIN = 20        # D4
HALF_COURT_Y = 1242.5     # D3: más allá del medio campo (cm desde el aro)

MADE = {"2FGM", "3FGM"}
MISSED = {"2FGA", "3FGA", "2FGAB", "3FGAB"}


PBP_NUM = ["Season", "Gamecode", "NUMBEROFPLAY", "TRUE_NUMBEROFPLAY", "PERIOD", "MINUTE", "POINTS_A", "POINTS_B"]
SHOT_NUM = ["Season", "Gamecode", "NUM_ANOT", "POINTS", "COORD_X", "COORD_Y", "MINUTE", "POINTS_A", "POINTS_B"]


def normalize(df: pd.DataFrame, numeric: list[str]) -> pd.DataFrame:
    """Algunas temporadas llegan con números guardados como texto: se convierten."""
    df = df.copy()
    for c in numeric:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("PLAYTYPE", "ID_ACTION", "CODETEAM", "TEAM", "ZONE"):
        if c in df:
            df[c] = df[c].astype("string").str.strip()
    return df


def period_length(period: int) -> int:
    return 600 if period <= 4 else 300


def game_clock(pbp: pd.DataFrame) -> pd.DataFrame:
    """Añade segundos transcurridos en el partido y segundos que quedan en el periodo."""
    pbp = pbp.copy()
    mt = pbp["MARKERTIME"].astype("string").str.strip().replace("", pd.NA)
    mm = pd.to_numeric(mt.str.split(":").str[0], errors="coerce")
    ss = pd.to_numeric(mt.str.split(":").str[1], errors="coerce")
    left = mm * 60 + ss
    plen = pbp["PERIOD"].map(period_length)
    # BP (inicio de periodo) no trae reloj: queda el periodo entero
    left = left.where(left.notna(), np.where(pbp["PLAYTYPE"] == "BP", plen, np.nan))
    left = left.groupby([pbp["Gamecode"], pbp["PERIOD"]]).ffill()
    start = pbp["PERIOD"].map(lambda q: 600 * min(q - 1, 4) + 300 * max(q - 5, 0))
    pbp["sec_left_period"] = left
    pbp["t_game"] = start + plen - left
    return pbp


def possession_context(pbp: pd.DataFrame) -> pd.DataFrame:
    """Para cada evento de tiro de campo: tipo y segundo del inicio de la posesión."""
    pbp = game_clock(pbp).sort_values(["Gamecode", "TRUE_NUMBEROFPLAY"])
    rows = []
    for game, g in pbp.groupby("Gamecode", sort=False):
        teams = [t for t in g["CODETEAM"].dropna().astype(str).str.strip().unique() if t]
        other = {a: b for a, b in zip(teams, teams[::-1])} if len(teams) == 2 else {}
        last = {}  # equipo -> (tipo de inicio, segundo)
        for r in g.itertuples(index=False):
            pt, team, t = r.PLAYTYPE, str(r.CODETEAM or "").strip(), r.t_game
            opp = other.get(team)
            if pt == "BP":
                for k in teams:
                    last[k] = ("PERIOD", t)
            elif pt == "D" and team:
                last[team] = ("DREB", t)
            elif pt == "O" and team:
                last[team] = ("OREB", t)
            elif pt == "ST" and team:
                last[team] = ("STEAL", t)
            elif pt == "TO" and opp:
                # si no hay robo justo después, el rival saca de banda
                last.setdefault(opp, ("TO", t))
                last[opp] = ("TO", t)
            elif pt in MADE and opp:
                rows.append((game, r.NUMBEROFPLAY, *last.get(team, ("UNK", np.nan))))
                last[opp] = ("MADE", t)
            elif pt == "FTM" and opp:
                last[opp] = ("FT", t)
            elif pt in MISSED and team:
                rows.append((game, r.NUMBEROFPLAY, *last.get(team, ("UNK", np.nan))))
        # nota: ST llega después de TO, así que sobrescribe "TO" por "STEAL"
    return pd.DataFrame(rows, columns=["Gamecode", "NUMBEROFPLAY", "poss_start", "t_poss_start"])


def build_features(shots: pd.DataFrame, pbp: pd.DataFrame) -> pd.DataFrame:
    """Tabla de modelado: un tiro de campo por fila, con geometría, contexto y marcas."""
    shots, pbp = normalize(shots, SHOT_NUM), normalize(pbp, PBP_NUM)
    fg = field_goals(shots)
    clk = game_clock(pbp)[["Gamecode", "NUMBEROFPLAY", "t_game", "sec_left_period", "PERIOD",
                            "POINTS_A", "POINTS_B", "CODETEAM", "TRUE_NUMBEROFPLAY"]]
    ctx = possession_context(pbp)
    df = (fg.merge(clk, left_on=["Gamecode", "NUM_ANOT"], right_on=["Gamecode", "NUMBEROFPLAY"],
                   how="left", suffixes=("", "_pbp"))
            .merge(ctx, on=["Gamecode", "NUMBEROFPLAY"], how="left"))

    df["sec_in_poss"] = (df["t_game"] - df["t_poss_start"]).clip(lower=0)
    df["is_second_chance"] = (df["poss_start"] == "OREB").astype(int)
    df["is_transition"] = (df["poss_start"].isin(["DREB", "STEAL", "MADE", "FT"])
                           & (df["sec_in_poss"] < TRANSITION_S)).astype(int)
    df["is_off_turnover"] = df["poss_start"].isin(["STEAL", "TO"]).astype(int)

    # marcador ANTES del tiro, desde el punto de vista del equipo que tira
    team_a = home_team(pbp)
    pts_shot = df["made"] * (2 + df["is_three"])
    a = df["POINTS_A_pbp"] if "POINTS_A_pbp" in df else df["POINTS_A"]
    b = df["POINTS_B_pbp"] if "POINTS_B_pbp" in df else df["POINTS_B"]
    shooter_is_a = df["TEAM"].astype(str).str.strip() == df["Gamecode"].map(team_a)
    sa, sb = df["POINTS_A"].astype(float), df["POINTS_B"].astype(float)  # de shot data, tras el tiro
    sa = sa - np.where(shooter_is_a, pts_shot, 0)
    sb = sb - np.where(~shooter_is_a, pts_shot, 0)
    df["score_diff"] = np.where(shooter_is_a, sa - sb, sb - sa)

    df["is_buzzer"] = (df["sec_left_period"] <= BUZZER_S).astype(int)
    df["is_heave"] = ((df["COORD_Y"] > HALF_COURT_Y) | (df["ZONE"] == "J")).astype(int)
    game_left = np.where(df["PERIOD"] >= 4, df["sec_left_period"], np.inf)
    df["is_garbage"] = ((game_left < GARBAGE_MIN_LEFT)
                        & (df["score_diff"].abs() > GARBAGE_MARGIN)).astype(int)
    return df


def home_team(pbp: pd.DataFrame) -> pd.Series:
    """Equipo cuyo marcador es POINTS_A en cada partido (el que anota cuando sube A)."""
    p = pbp[pbp["PLAYTYPE"].isin(["2FGM", "3FGM", "FTM"])].copy()
    p = p.sort_values(["Gamecode", "TRUE_NUMBEROFPLAY"])
    p["dA"] = p.groupby("Gamecode")["POINTS_A"].transform(lambda s: s.ffill().fillna(0).diff().fillna(s.fillna(0)))
    sc = p[p["dA"] > 0]
    return sc.groupby("Gamecode")["CODETEAM"].agg(lambda s: s.astype(str).str.strip().mode().iat[0])
