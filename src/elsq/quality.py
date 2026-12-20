"""Limpieza y chequeos de calidad de los datos de tiro."""
import numpy as np
import pandas as pd

# 2FGAB/3FGAB = tiro taponado (código propio hasta ~2016); cuentan como fallo (D2)
FG = ["2FGA", "2FGM", "3FGA", "3FGM", "2FGAB", "3FGAB"]
CONTEXT_FLAGS = ["FASTBREAK", "SECOND_CHANCE", "POINTS_OFF_TURNOVER"]


def field_goals(df: pd.DataFrame) -> pd.DataFrame:
    """Solo tiros de campo, con objetivo y geometría básica."""
    fg = df[df["ID_ACTION"].isin(FG)].copy()
    fg["made"] = fg["ID_ACTION"].str.endswith("M").astype(int)  # AB (taponado) -> 0
    fg["is_three"] = fg["ID_ACTION"].str.startswith("3").astype(int)
    fg["dist_cm"] = np.hypot(fg["COORD_X"], fg["COORD_Y"])
    fg["angle_deg"] = np.degrees(np.arctan2(fg["COORD_X"], fg["COORD_Y"]))
    return fg


def quality_report(df: pd.DataFrame) -> dict:
    fg = field_goals(df)
    rep = {
        "filas": len(df),
        "partidos": int(df["Gamecode"].nunique()),
        "tiros_de_campo": len(fg),
        "duplicados": int(df.duplicated(["Gamecode", "NUM_ANOT"]).sum()),
        "zona_vacia": int((fg["ZONE"].str.strip() == "").sum()),
        "dobles_mas_alla_de_6_80m": int(((fg.is_three == 0) & (fg.dist_cm > 680)).sum()),
        "triples_dentro_de_6_50m": int(((fg.is_three == 1) & (fg.dist_cm < 650)).sum()),
        "tiros_libres_fallados_presentes": bool((df["ID_ACTION"] == "FTA").any()),
    }
    # Fuga de información: ¿los flags de contexto solo aparecen en canastas?
    for c in CONTEXT_FLAGS:
        on = fg[fg[c].astype(str) == "1"]
        rep[f"pct_acierto_con_{c}"] = round(float(on["made"].mean()), 3) if len(on) else None
    return rep
