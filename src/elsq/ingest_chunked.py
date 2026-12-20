"""Descarga por partidos (chunks) reanudable, con reintentos y ensamblado final.

Cada partido se guarda como un Parquet propio en data/chunks/<tipo>/<temporada>/<partido>.parquet.
Si la descarga se corta, al relanzarla se saltan los partidos ya guardados y solo se
piden los que faltan. Al final se unen todos los chunks en un único fichero por temporada
y se comprueba que no falte ningún partido jugado.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd
from euroleague_api.play_by_play_data import PlayByPlay
from euroleague_api.shot_data import ShotData

CLIENTS = {"shots": ShotData, "pbp": PlayByPlay}


def _fetch(kind: str, client, season: int, game: int) -> pd.DataFrame:
    if kind == "shots":
        return client.get_game_shot_data(season, game)
    return client.get_game_play_by_play_data(season, game)


def played_games(season: int, competition: str = "E") -> list[int]:
    meta = ShotData(competition).get_gamecodes_season(season)
    return sorted(meta.loc[meta["played"], "gameCode"].astype(int).tolist())


def download(kind: str, season: int, root: Path, competition: str = "E",
             retries: int = 4) -> list[int]:
    """Descarga los partidos que falten. Devuelve los que no se pudieron bajar."""
    out = root / "chunks" / kind / f"{competition}{season}"
    out.mkdir(parents=True, exist_ok=True)
    client = CLIENTS[kind](competition)
    failed = []
    games = played_games(season, competition)
    todo = [g for g in games if not (out / f"{g:03d}.parquet").exists()]
    print(f"{kind} {season}: {len(games)} jugados, {len(todo)} pendientes", flush=True)
    for g in todo:
        for attempt in range(retries):
            try:
                df = _fetch(kind, client, season, g)
                for c in df.columns:
                    if df[c].dtype == object:
                        df[c] = df[c].astype("string")
                tmp = out / f"{g:03d}.tmp"
                df.to_parquet(tmp, index=False)
                tmp.rename(out / f"{g:03d}.parquet")  # escritura atómica
                break
            except Exception as e:  # noqa: BLE001
                wait = 2 ** attempt
                print(f"  partido {g}: error ({type(e).__name__}), reintento en {wait}s", flush=True)
                time.sleep(wait)
        else:
            failed.append(g)
    return failed


def assemble(kind: str, season: int, root: Path, competition: str = "E") -> Path:
    """Une los chunks de una temporada y verifica que están todos los partidos jugados."""
    src = root / "chunks" / kind / f"{competition}{season}"
    expected = set(played_games(season, competition))
    have = {int(p.stem) for p in src.glob("*.parquet")}
    missing = sorted(expected - have)
    if missing:
        raise RuntimeError(f"{kind} {season}: faltan {len(missing)} partidos: {missing[:10]}")
    parts = [pd.read_parquet(p) for p in sorted(src.glob("*.parquet"))]
    df = pd.concat([p for p in parts if len(p)], ignore_index=True)
    # Los partidos pueden traer la misma columna con tipos distintos (número en uno,
    # texto en otro); se unifica a texto y la conversión numérica se hace en la limpieza.
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype("string")
    dst = root / "raw" / f"{kind}_{competition}{season}.parquet"
    dst.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dst, index=False)
    print(f"{kind} {season}: {len(have)} partidos, {len(df)} filas -> {dst}", flush=True)
    return dst


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("seasons", type=int, nargs="+")
    p.add_argument("--kind", choices=list(CLIENTS), default="shots")
    p.add_argument("--competition", default="E")
    p.add_argument("--root", type=Path, default=Path("data"))
    a = p.parse_args()
    for s in a.seasons:
        failed = download(a.kind, s, a.root, a.competition)
        if failed:
            print(f"{a.kind} {s}: {len(failed)} partidos fallidos; relanza para reintentarlos", flush=True)
        else:
            assemble(a.kind, s, a.root, a.competition)


if __name__ == "__main__":
    main()
