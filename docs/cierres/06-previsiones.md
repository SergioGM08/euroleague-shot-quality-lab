# Cierre 06: previsiones por jornada y textos de la app

Hilo "Construir las previsiones por jornada", 20 y 21 dic 2026.

## Resultado

- Antes de cada jornada de la 2026-27, cada jugador tiene su **rango normal de puntos en tiros de campo** (el 80 % central de 10.000 simulaciones). Después del partido, se dice dónde cayó lo que hizo frente a su partido típico, en puntos y en puntería.
- Las jornadas 1-18 están **reconstruidas** con solo los datos anteriores a cada una. Desde la 19 (empieza el 22 dic 2026 a las 17:00 UTC), las previsiones se **congelan de verdad** antes del partido.
- Todo corre solo en **GitHub Actions**, sin el PC de Sergio ni tokens de Claude, y se guarda en el repositorio privado `github.com/SergioGM08/euroleague-shot-quality-lab` (rama main).
- La app tiene la pestaña Previsiones, y todos los textos quedaron sin siglas (D24).

## Decisiones

- **D23 (criterios C1-C6, decididos por Sergio el 20 dic):**
  - C1: solo puntos en tiros de campo, porque los datos solo traen los tiros libres anotados.
  - C2: el nivel sale de las temporadas previas más la 2026-27 hasta la jornada anterior, con shrinkage. El GAM no se reentrena.
  - C3: nº de tiros de uno de sus últimos 15 partidos al azar, y tiros remuestreados de sus últimos 300.
  - C4: jugadores con ≥ 5 partidos y ≥ 30 tiros. La previsión supone que juega, porque no hay datos públicos estructurados de lesiones.
  - C5: J1-18 reconstruidas y J19 en adelante congeladas.
  - C6: rango del 80 %, 10.000 simulaciones, congelado automático.
- **Almacenamiento:** repositorio privado en GitHub. La fecha del commit prueba el congelado. La carpeta local de Sergio pasó a ser un clon, y `abrir_app.bat` hace `git pull --ff-only` antes de abrir la app.
- **Automatismo:** `.github/workflows/previsiones.yml`, a diario a las 10:17 UTC (11:17 en Madrid). Primero fue una tarea programada de Claude, que se borró porque se habría parado al agotarse el uso.
- **D24 (pedido y aprobado por Sergio frase a frase):**
  - Pestaña con tres vistas.
  - Barras de rojo a gris a verde con un marcador.
  - "Su partido típico" en lugar de "lo suyo".
  - Ranking con "mejor que el X %".
  - Siglas solo en Metodología.
  - Ayuda de los mapas en un desplegable.
- **Lanzamiento:** el repo sigue privado y fuera del README del perfil hasta el "lanzamiento oficial". Antes hay que decidir qué hacer con `data/raw`: la redistribución de los datos de la Euroliga es dudosa. La propuesta es publicar solo código y resultados, o dejar los datos en un repo privado aparte. El último paso será Streamlit Community Cloud, que requiere un repo público.

## Cifras (jornadas 1-18 reconstruidas, 3.459 actuaciones; 146 con 0 tiros)

| | Modelo | Referencia (media ± 1,28·sd de 15 partidos) |
|---|---|---|
| Dentro del rango del 80 % | 83,6 % | 77,0 % |
| Por debajo / por encima | 7,2 % / 9,2 % | 10,4 % / 12,6 % |
| Anchura media | 10,70 puntos | 10,73 puntos |
| CRPS | 2,553 | 2,610 |

- **CRPS:** −0,057 frente a la referencia (error típico 0,008), un 2,2 % mejor.
- **PIT por deciles:** 478, 357, 306, 326, 307, 294, 329, 343, 336, 377 (lo uniforme serían 346). Sobra masa abajo por las noches muy malas: pocos minutos, faltas o partidos decididos.
- **Jornada 18:** 211 jugadores; 82 % dentro del rango, 12 % por encima y 5 % por debajo.
- **Ejemplo, Kendrick Nunn en la J18:**
  - Rango de 7 a 21 puntos, con 13,7 de media.
  - Hizo 12 puntos: percentil 39.
  - Lanzó 9 tiros frente a sus 11,6 habituales, con un xP real de 8,7: percentil de puntería 83.
- **Control del GAM:** la diferencia máxima de p entre `models/gam_full.pkl` y `compute_xp.py` es 0.
- **Prueba del workflow:** la ejecución 50664511548 terminó bien y subió el commit "Actualización diaria 2026-12-20: jornada 18".

## Ficheros

| Qué | Dónde |
|---|---|
| Motor (simulación, percentil, PIT, CRPS, puntería) | `src/elsq/forecast.py` |
| Comandos reconstruct / freeze / evaluate | `scripts/forecast.py` |
| Partidos nuevos y su xP | `scripts/update_season.py` (descarga solo lo que falta; `models/gam_full.pkl`) |
| Tarea diaria | `scripts/daily_update.py`, `.github/workflows/previsiones.yml`, `requirements-previsiones.txt` |
| Salidas | `forecasts/E2026/R<nn>.parquet` (+ `_partidos`), `forecasts/manifest.json` (SHA-256 y tipo reconstruida/congelada), `forecasts/E2026/evaluacion.parquet`, `forecasts/ultima_ejecucion.json` |
| App | `app/app.py` (pestaña 6, ranking, mapas, ayuda), `app/core.py` (`load_forecasts`, `verdict`, `level`, `gauge_svg`, `calibration`), `app/i18n.py` |
| Tests | `tests/test_app.py`: 14 pasan, incluidos `test_previsiones_coherentes`, `test_manifiesto_huellas` y `test_pestana_previsiones_no_rompe` |
| Mockups | `app/mockup_previsiones.html`, `app/mockup_colores_tabla.html` |
| Capturas | `reports/figures/app_previsiones_*.png`, `app_ranking_tabla.png`, `app_mapa_ayuda.png`, `app_portada_tarjetas.png`, `app_guia_rapida.png` |
| README | Reescrito bilingüe al estilo de StockSentinel |

## Probado y descartado

- **Poisson para el nº de tiros:** subestima la variación de minutos, así que se remuestrean partidos reales.
- **Puntos totales:** faltan los tiros libres fallados.
- **Tarea programada de Claude:** se pararía al agotarse el uso. Se pasó a GitHub Actions.
- **En la tabla:** se descartaron las barras azules de un solo color y los iconos sueltos. Sergio eligió la barra de rojo a verde con marcador (comparado en `mockup_colores_tabla.html`).
- **En el ranking:** el número en bruto en la etiqueta (1,02) despistaba. Se cambió por "mejor que el X %"; el número queda con el margen de duda.
- **Colores del reparto en modo oscuro:** se leían al revés. Ahora es azul dentro del rango y gris fuera.
- **Filas de jugadores que no jugaron** en jornadas ya jugadas: quitadas.

## Trampas encontradas

- La API no trae la columna Season en los partidos. `update_season.py` la añade.
- El percentil podía salir en 100,0000015 por redondeo. Se recorta a ≤ 100.
- En `i18n.py` una clave repetida en el diccionario pisa a la anterior sin avisar (pasó con `better_than`). Mira si existe antes de añadirla.
- Las capturas usan playwright con `/usr/bin/google-chrome` contra streamlit en el puerto 8599, lanzado desde el clon.

## Pendiente

- **Comprobar el primer congelado real:** el 21 dic a las 12:15 (Madrid), mirar que la J19 está en el manifiesto como "congelada". Si no, congelarla a mano antes de las 18:00 del 22 dic y subirla.
- **Datos de la app:** `app/data` (tiros y jugadores de la 2026) no se refresca a diario. Las previsiones sí. Se podría añadir a la tarea diaria.
- **Posibles mejoras de la previsión:** minutos o rival, si algún día hay datos.
- **Siguiente fase:** asistente de scouting con LLM. También los estudios aparte (2019-20, bocina, "mano caliente") y el lanzamiento.
