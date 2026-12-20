"""Descarga de datos de tiro de la Euroliga con euroleague-api y guardado en Parquet."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from euroleague_api.play_by_play_data import PlayByPlay
from euroleague_api.shot_data import ShotData

FIELD_GOALS = {"2FGA", "2FGM", "3FGA", "3FGM"}


def download_season(season: int, competition: str = "E") -> pd.DataFrame:
    """Todos los lanzamientos (incluidos tiros libres) de una temporada."""
    return ShotData(competition).get_game_shot_data_single_season(season)


def download_pbp_season(season: int, competition: str = "E") -> pd.DataFrame:
    """Play-by-play completo de una temporada."""
    return PlayByPlay(competition).get_game_play_by_play_data_single_season(season)


def save_season(season: int, out_dir: Path, competition: str = "E", kind: str = "shots") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{kind}_{competition}{season}.parquet"
    if path.exists():  # permite reanudar una descarga interrumpida
        return path
    fetch = download_season if kind == "shots" else download_pbp_season
    df = fetch(season, competition)
    for c in df.columns:  # tipos mixtos en algunas columnas del play-by-play
        if df[c].dtype == object:
            df[c] = df[c].astype("string")
    df.to_parquet(path, index=False)
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("seasons", type=int, nargs="+", help="Año de inicio de temporada, p. ej. 2024")
    p.add_argument("--competition", default="E", help="E = Euroliga, U = EuroCup")
    p.add_argument("--out", type=Path, default=Path("data/raw"))
    p.add_argument("--kind", choices=["shots", "pbp"], default="shots")
    a = p.parse_args()
    for s in a.seasons:
        print("Guardado:", save_season(s, a.out, a.competition, a.kind))


if __name__ == "__main__":
    main()
