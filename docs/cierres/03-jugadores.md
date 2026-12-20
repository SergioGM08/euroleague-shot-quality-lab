# Cierre 03: jugadores (PAx, shrinkage y test de suerte)

## Método

- **xP fuera de temporada:** el xP de cada temporada lo calcula un modelo que no la ha visto (`scripts/compute_xp.py`, que genera `data/processed/shots_xp.parquet`).
- **D11, ajuste por temporada:** se suma una constante c_s en escala logit para que la suma de xP iguale a lo anotado. c_s va de −0,044 (2019) a +0,057 (2024).
- **PAx** = puntos − xP. PAx_100 es lo mismo por cada 100 tiros.
- **Modelo jerárquico en PyMC:** α_j = τ·z_j, con τ ~ HalfNormal(0,5). NUTS con 4 cadenas (`src/elsq/players.py`, `scripts/player_metrics.py`).
  - τ sale entre 0,12 y 0,16.
  - Todas las temporadas convergen con r_hat ≤ 1,010 y ESS ≥ 3.759.
  - La 2023 necesitó 2000+2000 muestras (r_hat bajó de 1,013 a 1,004).
- **Ranking (D7):** por media posterior, no por p-valor. Por defecto se muestran los jugadores con 100 tiros o más, pero el cálculo usa a todos.

## Estabilidad (983 pares de temporadas consecutivas)

- Selección de tiro: r = 0,83.
- Conversión: r = 0,36, tanto en bruto como con Bayes.

Error al predecir la temporada siguiente:

| Predicción | RMSE |
|---|---|
| PAx bruto | 11,8 |
| Cero | 10,7 |
| **Bayes** | **9,9** |

## Talento o suerte (Monte Carlo, D9)

- 10.000 simulaciones bajo la hipótesis nula y corrección de Benjamini-Hochberg al 10 % de FDR.
- Jugadores significativos por temporada: entre 0 y 14 (3 en 2025 y 1 en 2026).
- Con p < 0,05 salen entre 10 y 28 por temporada. Es entre 2 y 3 veces lo esperado por azar. Una versión anterior decía "cercana al azar" y se corrigió.

## Top de la 2025-26 (PAx_100 bayesiano)

Peters +13,2, Bryant +12,1 [4,8; 19,7], Deck +11,2 y Motley +11,1.

## Requisitos de Sergio para la app

- Previsión guardada antes de cada jornada de la 2026-27 y comparada después.
- Comparación del jugador consigo mismo: un rango antes del partido y el percentil en que cayó después.
- Estudio de la "mano caliente" (pendiente).

## Ficheros

- `reports/players/players_E*.parquet`.
- `reports/jugadores_resumen.json`.
- `reports/ranking_jugadores_E2025.csv`.
- `reports/figures/jugadores_2x2_E2025.png`.
