# EuroLeague Shot Quality Lab

Modelo de puntos esperados (xP) para cada tiro de la Euroliga, con métricas de selección y acierto de tiro por jugador.

**Estado:** datos, modelo xP (GAM), métricas de jugador y 5 roles de juego (mezcla de recuentos Dirichlet-multinomial) terminados, y app bilingüe ES/EN v1 (mapas, ranking, ficha, roles; D17-D18). Sigue la minifase de previsiones antes de cada jornada de la 2026-27. 12 temporadas (2015-16 a la 2026-27 en curso), 430.263 tiros de campo. Ver la [metodología con fórmulas](docs/metodologia.md) y el [proyecto explicado en sencillo](docs/explicado.md).

![Puntos por tiro según la posición](reports/figures/pps_hexbin_E2024.png)

## Uso

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
# descarga por partidos, reanudable; monta data/raw/<tipo>_E<temporada>.parquet
PYTHONPATH=src python -m elsq.ingest_chunked 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025
PYTHONPATH=src python -m elsq.ingest_chunked 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 --kind pbp
python scripts/eda_season.py data/raw/shots_E2024.parquet
# app (lee app/data/, que se genera con scripts/build_app_data.py)
streamlit run app/app.py
# en Windows, también con doble clic en abrir_app.bat (instala lo necesario)
```

## Datos (2024-25)

- 330 partidos, 41.533 tiros de campo, 0 duplicados.
- Coordenadas en cm con el aro en el origen; la línea de triple está a 675 cm.
- Solo 46 tiros (0,1 %) tienen un tipo (doble o triple) incoherente con su distancia, y 9 no tienen zona.

## Hallazgos de calidad que condicionan el modelo

- **Fuga de información:** los flags `FASTBREAK`, `SECOND_CHANCE` y `POINTS_OFF_TURNOVER` solo se marcan en canastas (acierto del 99,9–100 % cuando valen 1). No pueden usarse como features; hay que reconstruir el contexto desde el play-by-play.
- Los tiros libres fallados no aparecen en este endpoint, solo los anotados.

## Estructura

```
src/elsq/      ingesta (ingest.py), calidad (quality.py), pista (court.py)
app/           app Streamlit (app.py), lógica testeable (core.py), textos ES/EN (i18n.py), datos (data/)
scripts/       EDA reproducible
reports/       informe de calidad (JSON) y figuras
```

Fuente de datos: [euroleague-api](https://pypi.org/project/euroleague-api/).
