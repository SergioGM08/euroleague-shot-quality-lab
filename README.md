# EuroLeague Shot Quality Lab · Python, GAM, PyMC y Streamlit

[Español](#español) · [English](#english)

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![GAM](https://img.shields.io/badge/GAM-P--splines-2E8B57)
![PyMC](https://img.shields.io/badge/PyMC-bayesiano-0F4C81)
![Streamlit](https://img.shields.io/badge/Streamlit-app%20ES%2FEN-FF4B4B?logo=streamlit&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)

[![Abrir la app / Open the app](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://euroleague-shot-quality-lab.streamlit.app/?lang=es) **[App en línea (ES)](https://euroleague-shot-quality-lab.streamlit.app/?lang=es) · [Live app (EN)](https://euroleague-shot-quality-lab.streamlit.app/?lang=en)**

![Ficha de jugador en la app](reports/figures/app_v2_ficha.png)

---

## Español

**¿Cuánto vale cada tiro de la Euroliga antes de saber si entra, y quién convierte
mejor de lo que dicen sus tiros?** Un modelo de puntos esperados (xP) para cada uno
de los más de 430.000 tiros de campo de 12 temporadas, un ranking de jugadores que
no se deja engañar por la poca muestra, 5 roles de juego sacados de los datos, una
app bilingüe y una previsión congelada antes de cada jornada de la 2026-27.

La idea: el porcentaje de tiro mezcla **qué tiros eliges** y **cuántos metes**. Un
pívot que solo machaca tira al 70 % y un escolta que tira triples, al 40 %, pero eso
no dice quién lo hace mejor. El xP separa las dos cosas: un triple de esquina entra
el 45 % de las veces y vale 0,45 × 3 = **1,35 puntos**; un tiro de 4,5 m vale
**0,77**.

**Estado:** fases de datos, xP, jugadores, roles y app terminadas. Minifase de previsiones terminada: motor, jornadas 1-18 reconstruidas y evaluadas, tarea diaria en GitHub Actions que congela cada jornada desde la 19 (D23) y pestaña de previsiones en la app, con todos los textos sin siglas (D24) y las jornadas a medias equipo por equipo (D32). Asistente de scouting con LLM terminado (D25): pestaña con 10 preguntas de ejemplo con la respuesta guardada y preguntas libres con la clave del visitante. Lanzamiento: aviso de datos y licencia MIT para el código (D26), y datos de la app al día cada jornada (D27). App publicada en Streamlit Community Cloud ([enlace](https://euroleague-shot-quality-lab.streamlit.app/?lang=es)). Estudio de la mano caliente terminado (D28, D29): no hay prueba de que las rachas suban el acierto. Post de LinkedIn programado para el 12 de enero de 2027. Siguiente: estudios de la bocina y la 2019-20.

---

### Resultados clave

Datos de la API pública de la Euroliga, de 2015-16 a la 2026-27 en curso.
Entrenamiento de 2015-16 a 2024-25 (sin la 2019-20, cortada por el COVID),
validación en la 2025-26 y test en la 2026-27, que no intervino en ninguna decisión.

| | Resultado |
|---|---|
| **Modelo de tiro (GAM)** | **2,5 % menos de error** (log-loss) que el acierto medio por zona en el test 2026-27; 2,1 % en la validación |
| **GAM frente a LightGBM** | LightGBM solo gana un 0,25 % [0,17; 0,33]: se elige el GAM, que se puede leer y dibujar |
| **Ranking de jugadores** | El ajuste bayesiano predice la temporada siguiente con un **16 % menos de error** que el dato bruto (RMSE 9,9 frente a 11,8) |
| **¿Talento o suerte?** | 28 jugadores con p < 0,05 en la 2025-26, donde el azar daría unos 10; tras corregir por comparaciones múltiples, solo 3 lo demuestran en una temporada |
| **Roles de juego** | 5 roles sacados del reparto de tiros, sin usar las posiciones oficiales |
| **Previsiones por jornada** | El rango del 80 % acierta en el **83,6 %** de 3.459 actuaciones (jornadas 1-18 reconstruidas), frente al 77,0 % de la referencia sencilla |

#### Qué significa para el baloncesto

1. **Elegir bien vale tanto como meter.** La selección de tiro de un jugador es muy
   estable de un año a otro (r = 0,83). La conversión por encima de lo esperado lo
   es mucho menos (r = 0,36): una gran temporada de acierto se repite solo en parte.
2. **Un ranking por p-valor premia la suerte.** Con cientos de jugadores, algunos
   salen "significativos" por azar. El ranking usa *shrinkage* bayesiano: a quien
   tira poco se le acerca a la media hasta que los datos demuestren lo contrario.
3. **El modelo complejo no siempre compensa.** LightGBM es mejor de verdad, pero
   por un 0,25 %. Con menos de un 1 % de diferencia (regla fijada antes de mirar),
   gana el modelo interpretable.
4. **Los roles salen de cómo tira cada uno, no de la posición.** Exterior
   autocreador, especialista del triple, tirador de triple y aro, interior con tiro
   y pívot finalizador. Los nombres solo afirman lo que miden los datos.

![Mapa de xP del GAM según la posición](reports/figures/mapa_xp_gam.png)

#### Cómo se ha medido (sin hacer trampa)

- **Sin fuga de información.** Los datos traen marcas de contraataque, segunda
  oportunidad y tras pérdida, pero **solo en las canastas** (cuando valen 1, el tiro
  entró el 99,9 % de las veces). No se usan: el contexto se reconstruye jugada a
  jugada desde el play-by-play y coincide con la marca oficial en el 92-99,7 % de
  las canastas.
- **xP fuera de temporada.** El xP de cada temporada lo calcula un modelo que no la
  ha visto (dejando fuera una temporada cada vez).
- **Diferencias con intervalo.** Las comparaciones entre modelos usan bootstrap por
  partidos, no por tiros, porque los tiros de un mismo partido no son independientes.
- **Previsiones congeladas.** Antes de cada jornada se guarda la previsión con su
  fecha y su huella SHA-256 en este repositorio. La fecha del commit prueba que es
  anterior al partido.

---

**¿Existe la mano caliente?** No hay prueba. Por cada canasta de más en sus 3 últimos
tiros, el acierto del siguiente cambia +0,19 puntos (IC 95 %: −0,06 a +0,43). Lo que sí
cambia es la conducta: tras meter, el jugador lanza más y sus tiros son más difíciles.
Método, corrección posterior y revisión crítica, en la sección 6.8 de la [metodología](docs/metodologia.md).

![Acierto según las canastas anteriores](reports/figures/mano_caliente_rachas.png)

### Los modelos

| Pieza | La idea | La matemática, en sencillo |
|---|---|---|
| **xP (GAM con P-splines)** | Probabilidad de que entre cada tiro según dónde, cuándo y cómo empezó la posesión | *logit p = f(distancia, ángulo) + g₁(seg. de posesión) + g₂(seg. del cuarto) + g₃(marcador) + β'z*. La superficie *f* es un producto de B-splines; la suavidad se controla penalizando la diferencia entre coeficientes vecinos (Eilers y Marx). Ajuste por IRLS propio |
| **PAx (puntos sobre lo esperado)** | Puntos reales menos xP, por cada 100 tiros | *PAx = Σ (puntos − xP)*, ajustado a la media de cada temporada |
| **Talento bayesiano (PyMC)** | No creerse un gran acierto con pocos tiros | *logit q = logit p + α_j*, *α_j ~ N(0, τ²)*, τ estimado por temporada (NUTS, 4 cadenas, r̂ ≤ 1,01) |
| **¿Talento o suerte?** | ¿Podría el azar explicar su PAx? | Monte Carlo con 10.000 simulaciones bajo la hipótesis nula y Benjamini-Hochberg al 10 % |
| **Roles (mezcla de recuentos)** | Agrupar por cómo tira, no por la posición | Mezcla de Dirichlet-multinomial (zonas), beta-binomial (asistidas, transición, segundas oportunidades) y binomial negativa (tiros libres), ajustada por EM. k = 5 por el codo del BIC y la estabilidad (ARI) |
| **Previsión por jornada** | Rango normal de puntos de cada jugador en su próximo partido | Monte Carlo con 10.000 partidos simulados: nº de tiros de uno de sus últimos 15 partidos, tiros remuestreados de sus últimos 300 y acierto del GAM corregido con su talento (aproximación de Laplace) |

#### Previsiones por jornada (2026-27)

Antes de cada jornada se calcula, para cada jugador, su rango normal de **puntos en
tiros de campo** (el 80 % central de las simulaciones). Después del partido se mira
en qué percentil de su propio rango cayó lo que hizo, y si acertó más o menos de lo
esperable con los tiros que hizo de verdad.

| Jornadas 1-18 (reconstruidas, 3.459 actuaciones) | Modelo | Referencia: su media ± variación |
|---|---|---|
| Dentro del rango del 80 % | **83,6 %** | 77,0 % |
| Por debajo / por encima del rango | 7,2 % / 9,2 % | 10,4 % / 12,6 % |
| Anchura media del rango | 10,7 puntos | 10,7 puntos |
| CRPS (error de la distribución, menos es mejor) | **2,55** | 2,61 |

Con la misma anchura, el modelo cubre más y reparte mejor los fallos. Como los puntos
son enteros, el rango incluye sus extremos y cubre algo más del 80 % nominal. Las
jornadas 1-18 se reconstruyeron usando solo los datos anteriores a cada una; desde la
19, se congelan de verdad antes del partido.

---

### La app

**Pruébala en [euroleague-shot-quality-lab.streamlit.app](https://euroleague-shot-quality-lab.streamlit.app/?lang=es)** (si lleva 12 horas sin visitas, tarda unos segundos en despertar).

App en Streamlit, en español e inglés, pensada para alguien que sabe de baloncesto
pero no de estadística: cada gráfico tiene una pregunta por título y una línea de
"cómo leerlo", verde es mejor de lo normal y rojo, peor.

| Pestaña | Qué responde |
|---|---|
| **Mapa de tiros** | Desde dónde tira un jugador o un equipo, cuánto vale cada zona y dónde anota más o menos de lo esperado |
| **Ranking** | Quién convierte por encima de lo que dicen sus tiros, con su margen de duda |
| **Ficha de jugador** | Su rol, sus percentiles frente a su rol, su evolución por temporada y su mapa |
| **Roles** | En qué consiste cada uno de los 5 roles y quién juega así |
| **Previsiones** | El rango normal de puntos de cada jugador antes de la jornada, cómo le fue después frente a su partido típico (puntos y puntería) y si el modelo es fiable |
| **Asistente** | Preguntas en lenguaje normal ("un tirador de esquina que meta más de lo esperado"): Claude elige la búsqueda, Python la hace y la tabla consultada se ve debajo. 10 ejemplos gratis; preguntas libres con tu propia clave de Anthropic |

![Mapa de tiros](reports/figures/app_v2_mapa.png)
![Ranking](reports/figures/app_v2_ranking.png)
![Roles](reports/figures/app_v2_roles.png)
![Previsiones](reports/figures/app_previsiones_jornada.png)

---

### Cómo funciona

```
API Euroliga ─► tiros + play-by-play ─► contexto ─► xP (GAM) ─► PAx + talento ─► roles ─► app
 ingest_chunked    data/raw/            features    compute_xp    players (PyMC)   dmm     app/
                                                         │
                                                         └─► previsión por jornada ─► forecasts/
                                                              (GitHub Actions, cada día)
```

1. **Datos** (`src/elsq/ingest_chunked.py`): descarga partido a partido, reanudable.
   Están 3.298 de 3.299 partidos hasta la 2025-26; el que falta viene vacío de la API.
2. **Contexto** (`src/elsq/features.py`): cómo empezó la posesión, segundos de
   posesión y del cuarto, marcador y tiros especiales (bocina, medio campo, basura).
3. **xP** (`src/elsq/gam.py`, `scripts/compute_xp.py`): GAM propio con P-splines.
4. **Jugadores** (`src/elsq/players.py`): PAx, modelo jerárquico en PyMC y test de suerte.
5. **Roles** (`src/elsq/style.py`, `src/elsq/dmm.py`): tabla de estilo y mezcla de recuentos.
6. **App** (`app/`): Streamlit y Plotly; `core.py` tiene la lógica sin Streamlit, para los tests.
7. **Previsiones** (`src/elsq/forecast.py`, `scripts/forecast.py`,
   `scripts/daily_update.py`): un workflow de GitHub Actions descarga cada día los partidos
   nuevos, congela la jornada siguiente cuando falta poco para que empiece, evalúa
   las anteriores y refresca los datos de la app (`scripts/refresh_app_data.py`).

### Puesta en marcha (Windows)

Doble clic en `abrir_app.bat`: crea el entorno `.venv`, instala lo necesario si ha
cambiado y abre la app. A mano:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app/app.py
```

### Ejecución

Los datos ya están en el repositorio. Para regenerarlo todo desde cero:

```powershell
$env:PYTHONPATH = "src"
python -m elsq.ingest_chunked 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026
python -m elsq.ingest_chunked 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 --kind pbp
python scripts/build_features.py      # contexto de cada tiro
python scripts/compare_models.py      # comparación de modelos en la validación
python scripts/compute_xp.py          # xP fuera de temporada
python scripts/player_metrics.py      # PAx bayesiano y test de suerte (PyMC, lento)
python scripts/roles_final.py         # roles oficiales
python scripts/build_app_data.py      # datos de la app
python scripts/forecast.py reconstruct --rounds 1-18   # previsiones reconstruidas
python scripts/forecast.py evaluate                    # evaluación
```

- Actualización diaria (lo que hace GitHub Actions): `python scripts/daily_update.py`
- Tests: `python -m pytest tests`

### Estructura

```
data/raw/          # tiros, play-by-play y calendario por temporada (Parquet)
data/processed/    # variables de contexto y xP de cada tiro
models/            # GAM entrenado con todas las temporadas de entrenamiento
src/elsq/          # ingesta, contexto, GAM, jugadores, roles, previsiones
scripts/           # cada paso del análisis, reproducible
reports/           # métricas (JSON), jugadores, roles y figuras
forecasts/         # previsiones por jornada, manifiesto con huellas y evaluación
app/               # app Streamlit (ES/EN) y sus datos
tests/             # tests de la app y de los datos
docs/              # metodología con fórmulas, explicación sencilla y cierres de fase
skills/            # skill de Claude Code para documentar cada paso
```

### Documentación

- [docs/metodologia.md](docs/metodologia.md): datos, fórmulas, resultados y registro de decisiones (D1-D27).
- [docs/explicado.md](docs/explicado.md): cada paso en sencillo (qué, por qué, qué esperábamos, qué salió y un ejemplo).
- [docs/cierres/](docs/cierres/): el detalle de cada fase, con lo probado y descartado.

### Limitaciones

- **El modelo no ve al defensor.** No hay datos de tracking: el PAx mide "conversión
  más todo lo que el modelo no ve", no talento puro.
- **Sin lesiones ni convocatorias.** La previsión supone que el jugador juega; si
  no juega, se anula.
- **Los tiros libres no entran en el xP**: los datos solo traen los anotados.
- La 2019-20 (COVID) queda fuera del entrenamiento y está pendiente de un estudio aparte.

### Datos

API pública de la Euroliga (`live.euroleague.net`, `api-live.euroleague.net`), a
través de [euroleague-api](https://pypi.org/project/euroleague-api/).

> **Aviso sobre los datos.** Los datos de partidos, tiros y play-by-play pertenecen a
> Euroleague Basketball. Este es un proyecto personal, sin ánimo de lucro y sin
> relación con la Euroliga. Los datos se incluyen solo para que el análisis se pueda
> reproducir, y **no** están cubiertos por la licencia del código (MIT, ver
> [LICENSE](LICENSE)). Si eres titular de los datos y quieres que se retiren, abre un
> *issue* y se quitarán. Para descargarlos tú mismo, usa `src/elsq/ingest_chunked.py`.

### Tecnologías

Python 3.12+ · pandas · NumPy · SciPy · PyMC · ArviZ · scikit-learn · LightGBM · Streamlit · Plotly · pytest

### Licencia

Código bajo licencia MIT ([LICENSE](LICENSE)). Los datos no están incluidos en la licencia (ver *Datos*).

---

## English

**How much is each EuroLeague shot worth before we know whether it goes in, and who
converts better than their shots suggest?** An expected points (xP) model for each
of the more than 430,000 field goal attempts over 12 seasons, a player ranking that
is not fooled by small samples, 5 playing roles learned from the data, a bilingual
app and a forecast frozen before every round of the 2026-27 season.

The idea: shooting percentage mixes **which shots you take** with **how many you
make**. A centre who only dunks shoots 70 % and a guard who shoots threes shoots
40 %, but that says nothing about who does it better. xP separates the two: a corner
three goes in 45 % of the time and is worth 0.45 × 3 = **1.35 points**; a 4.5 m jump
shot is worth **0.77**.

> Code, comments and detailed documentation are in Spanish.

---

### Key results

Data from the public EuroLeague API, from 2015-16 to the current 2026-27 season.
Training on 2015-16 to 2024-25 (without 2019-20, cut short by COVID), validation on
2025-26 and test on 2026-27, which played no part in any decision.

| | Result |
|---|---|
| **Shot model (GAM)** | **2.5 % lower error** (log-loss) than the average make rate by zone on the 2026-27 test; 2.1 % on validation |
| **GAM against LightGBM** | LightGBM only wins by 0.25 % [0.17; 0.33]: the GAM is chosen, because it can be read and plotted |
| **Player ranking** | The Bayesian adjustment predicts next season with **16 % less error** than the raw figure (RMSE 9.9 against 11.8) |
| **Talent or luck?** | 28 players with p < 0.05 in 2025-26, where chance alone would give about 10; after correcting for multiple comparisons, only 3 prove it in a single season |
| **Playing roles** | 5 roles learned from shot distribution, without using official positions |
| **Round-by-round forecasts** | The 80 % range covers **83.6 %** of 3,459 performances (rounds 1-18, reconstructed), against 77.0 % for the simple baseline |

#### What it means for basketball

1. **Choosing well is worth as much as making.** A player's shot selection is very
   stable from one year to the next (r = 0.83). Converting above expectation is much
   less so (r = 0.36): a great shooting season only partly repeats.
2. **A p-value ranking rewards luck.** With hundreds of players, some look
   "significant" by chance. The ranking uses Bayesian shrinkage: players with few
   shots are pulled towards the average until the data prove otherwise.
3. **The complex model does not always pay off.** LightGBM is genuinely better, but
   by 0.25 %. With less than a 1 % gap (a rule set before looking), the
   interpretable model wins.
4. **Roles come from how each player shoots, not from their position.** Self-creator,
   three-point specialist, 3-and-rim, stretch big and rim finisher. The names only
   claim what the data measure.

#### How it was measured (without cheating)

- **No data leakage.** The data include fast-break, second-chance and
  points-off-turnover flags, but **only on made shots** (when they equal 1, the shot
  went in 99.9 % of the time). They are not used: the context is rebuilt play by play
  from the play-by-play and matches the official flag on 92-99.7 % of made shots.
- **Out-of-season xP.** Each season's xP comes from a model that never saw it
  (leaving one season out at a time).
- **Differences with intervals.** Model comparisons use a bootstrap by game, not by
  shot, because shots in the same game are not independent.
- **Frozen forecasts.** Before each round the forecast is saved with its date and
  SHA-256 hash in this repository. The commit date proves it predates the game.

---

**Is the hot hand real?** There is no evidence for it. For each extra basket in a player's
last 3 shots, accuracy on the next one changes by +0.19 points (95% CI: −0.06 to +0.43).
Behaviour does change: after making shots, the player shoots more, and the shots are harder.
The method, a correction made after the first result and a critical review are in section 6.8 of the
[methodology](docs/metodologia.md) (in Spanish).

### The models

| Piece | The idea | The maths, simply put |
|---|---|---|
| **xP (GAM with P-splines)** | Probability that each shot goes in, given where, when and how the possession started | *logit p = f(distance, angle) + g₁(possession sec.) + g₂(period sec.) + g₃(score) + β'z*. The surface *f* is a tensor product of B-splines; smoothness is controlled by penalising differences between neighbouring coefficients (Eilers and Marx). Own IRLS fit |
| **PAx (points above expected)** | Actual points minus xP, per 100 shots | *PAx = Σ (points − xP)*, adjusted to each season's average |
| **Bayesian talent (PyMC)** | Don't trust great shooting on few attempts | *logit q = logit p + α_j*, *α_j ~ N(0, τ²)*, τ estimated per season (NUTS, 4 chains, r̂ ≤ 1.01) |
| **Talent or luck?** | Could chance explain their PAx? | Monte Carlo with 10,000 simulations under the null hypothesis and Benjamini-Hochberg at 10 % |
| **Roles (count mixture)** | Group players by how they shoot, not by position | Mixture of Dirichlet-multinomial (zones), beta-binomial (assisted, transition, second chance) and negative binomial (free throws), fitted by EM. k = 5 from the BIC elbow and stability (ARI) |
| **Round forecast** | Each player's normal range of points in their next game | Monte Carlo with 10,000 simulated games: number of shots from one of their last 15 games, shots resampled from their last 300, and GAM make probability corrected by their talent (Laplace approximation) |

#### Round-by-round forecasts (2026-27)

Before each round, each player's normal range of **field goal points** (the central
80 % of the simulations) is computed. After the game, we look at which percentile of
their own range they landed in, and whether they made more or fewer shots than
expected given the shots they actually took.

| Rounds 1-18 (reconstructed, 3,459 performances) | Model | Baseline: their mean ± spread |
|---|---|---|
| Inside the 80 % range | **83.6 %** | 77.0 % |
| Below / above the range | 7.2 % / 9.2 % | 10.4 % / 12.6 % |
| Average range width | 10.7 points | 10.7 points |
| CRPS (distribution error, lower is better) | **2.55** | 2.61 |

With the same width, the model covers more and splits its misses more evenly. Since
points are whole numbers, the range includes its endpoints and covers slightly more
than the nominal 80 %. Rounds 1-18 were rebuilt using only the data available before
each one; from round 19 on, forecasts are genuinely frozen before the game.

---

### The app

**Try it at [euroleague-shot-quality-lab.streamlit.app](https://euroleague-shot-quality-lab.streamlit.app/?lang=en)** (if nobody has visited it for 12 hours, it takes a few seconds to wake up).

A Streamlit app in Spanish and English, designed for someone who knows basketball but
not statistics: each chart has a question as its title and a "how to read it" line;
green is better than usual and red, worse.

| Tab | What it answers |
|---|---|
| **Shot map** | Where a player or team shoots from, what each zone is worth and where they score more or less than expected |
| **Ranking** | Who converts above what their shots suggest, with their margin of doubt |
| **Player profile** | Their role, their percentiles against their role, their evolution by season and their map |
| **Roles** | What each of the 5 roles means and who plays that way |
| **Forecasts** | Each player's normal points range before the round, how it went afterwards against their typical game (points and shooting) and whether the model can be trusted |
| **Assistant** | Questions in plain language ("a corner shooter who scores more than expected"): Claude picks the search, Python runs it and the table it used is shown below. 10 free examples; free questions with your own Anthropic key |

---

### How it works

1. **Data** (`src/elsq/ingest_chunked.py`): game-by-game, resumable download. 3,298
   of 3,299 games up to 2025-26 are present; the missing one comes empty from the API.
2. **Context** (`src/elsq/features.py`): how the possession started, possession and
   period seconds, score and special shots (buzzer, half court, garbage time).
3. **xP** (`src/elsq/gam.py`, `scripts/compute_xp.py`): own GAM with P-splines.
4. **Players** (`src/elsq/players.py`): PAx, hierarchical model in PyMC and luck test.
5. **Roles** (`src/elsq/style.py`, `src/elsq/dmm.py`): style table and count mixture.
6. **App** (`app/`): Streamlit and Plotly; `core.py` holds the logic without Streamlit, for testing.
7. **Forecasts** (`src/elsq/forecast.py`, `scripts/forecast.py`,
   `scripts/daily_update.py`): a GitHub Actions workflow downloads new games every day,
   freezes the next round shortly before it starts, evaluates the previous ones and
   refreshes the app data (`scripts/refresh_app_data.py`).

### Setup and running it

On Windows, double-click `abrir_app.bat`: it creates `.venv`, installs what is needed
if it changed and opens the app. By hand:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app/app.py
```

The data are already in the repository; the full pipeline to rebuild everything is
listed in the Spanish section (*Ejecución*). Tests: `python -m pytest tests`.

### Limitations

- **The model does not see the defender.** There is no tracking data: PAx measures
  "conversion plus everything the model does not see", not pure talent.
- **No injuries or line-ups.** The forecast assumes the player plays; if they don't,
  it is voided.
- **Free throws are not in xP**: the data only include made ones.
- 2019-20 (COVID) is left out of training, pending a separate study.

### Data

Public EuroLeague API (`live.euroleague.net`, `api-live.euroleague.net`), through
[euroleague-api](https://pypi.org/project/euroleague-api/).

> **Data notice.** Game, shot and play-by-play data belong to Euroleague Basketball.
> This is a personal, non-commercial project with no affiliation with the EuroLeague.
> The data are included only so that the analysis can be reproduced, and they are
> **not** covered by the code licence (MIT, see [LICENSE](LICENSE)). If you hold
> rights to the data and want them removed, open an issue and they will be taken
> down. To download them yourself, use `src/elsq/ingest_chunked.py`.

### Tech stack

Python 3.12+ · pandas · NumPy · SciPy · PyMC · ArviZ · scikit-learn · LightGBM · Streamlit · Plotly · pytest

### Licence

Code under the MIT licence ([LICENSE](LICENSE)). The data are not covered by it (see *Data*).
