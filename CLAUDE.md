# CLAUDE.md: EuroLeague Shot Quality Lab

Proyecto de portfolio (GitHub y LinkedIn) de Sergio, de perfil matemático, analista y científico de datos. Se trabaja **en español**. Los nombres de cara al público son bilingües (ES/EN).

## Forma de trabajar (obligatorio)

- **Antes de cada paso, explicar el plan en sencillo y dar una estimación de tiempo.** Las elecciones de modelado se preguntan antes, con una recomendación justificada. No se elige nada "por costumbre".
- **Cada paso se documenta en dos sitios, siempre a la vez:**
  - `docs/metodologia.md`: fórmulas y criterio.
  - `docs/explicado.md`: en sencillo, con la estructura *qué, por qué (frente a qué alternativa), qué esperábamos, qué salió y un ejemplo*.
- **Cada decisión va al registro D-n** (`docs/metodologia.md`, sección 7). Se indica quién la decidió. También se actualiza la línea de estado del `README.md`.
- **Honestidad:** si un resultado contradice una recomendación anterior, se dice y se corrige.

## Cierre de fase y gestión del contexto

Al terminar cada fase independiente, o cada minifase con varios pasos:

1. **Se escribe `docs/cierres/<nn>-<fase>.md` con todo el detalle:**
   - Decisiones y su motivo.
   - Cifras.
   - Ficheros y scripts.
   - Lo que se probó y se descartó.
   - Lo pendiente.

   Es la fuente para recuperar cualquier detalle si se pide.
2. **En la memoria del proyecto solo se guarda lo que una sesión nueva necesitaría para continuar sin volver a preguntar:**
   - Decisiones vigentes.
   - Preferencias de Sergio.
   - Dónde está cada cosa.
   - Pendientes.
   - Trampas del entorno.

   Las cifras intermedias, las pruebas descartadas y la implementación van solo al cierre.
3. **Cada fase nueva empieza en un hilo nuevo**, con el contexto limpio. Ese hilo parte de este CLAUDE.md, de la memoria y de los cierres que necesite.

## Entorno

- La carpeta del proyecto está en un montaje de red (`/mnt/project-files/...`). **No ejecutes Python con el directorio de trabajo ahí**, porque el montaje puede desaparecer y Python falla al resolver rutas. Ejecuta desde un directorio local y pasa la ruta del script.
- Para el entorno virtual: `python -m venv .venv && pip install -r requirements.txt`.
- Hosts de datos permitidos: `live.euroleague.net` y `api-live.euroleague.net`.
- Las descargas se hacen por partido y son reanudables (`src/elsq/ingest_chunked.py`). Tras un reinicio, los procesos en segundo plano pueden fallar en silencio: comprueba el número de partidos.

## Datos y reglas del modelo

- Hay 3.298 de 3.299 partidos entre 2015-16 y 2025-26. Falta el partido 21 de la 2018, que viene vacío de la API. La 2026-27 está en curso.
- Coordenadas en cm, con el aro en (0,0).
  - Triple a 675 cm. Esquina con |x| ≥ 660 e y ≤ 141,7.
  - **Lados según el atacante (D13): x < 0 es la derecha del atacante.**
- **Fuga de información:** `FASTBREAK`, `SECOND_CHANCE`, `POINTS_OFF_TURNOVER` y las asistencias solo existen en canastas anotadas. **No se usan como variables.** El contexto se reconstruye desde el play-by-play (`src/elsq/features.py`).
- Tapones = fallos (D2). Los tiros desde medio campo o más lejos, los de bocina y la basura se marcan, no se borran (D3, D4).
- **Partición (D6):** entrenamiento de 2015-16 a 2024-25, sin la 2019-20 (D1). Validación en 2025-26. Test en 2026-27, que no se toca hasta el final.
- El xP de cada temporada se calcula con un modelo que no ha visto esa temporada (`scripts/compute_xp.py`).
- Rankings con shrinkage bayesiano, no por p-valor (D7). El PAx se ajusta a la media de su temporada (D11).

## Mapa del código

| Paso | Código | Salida |
|---|---|---|
| Variables | `scripts/build_features.py` | `data/processed/features.parquet` |
| Modelos xP | `src/elsq/models.py`, `src/elsq/gam.py` (GAM oficial, D8 y D10); `scripts/baseline.py`, `scripts/tune.py`, `scripts/compare_models.py` | `reports/*.json`, `reports/figures/` |
| xP por tiro | `scripts/compute_xp.py` | `data/processed/shots_xp.parquet` |
| Jugadores | `src/elsq/players.py` (PyMC); `scripts/player_metrics.py`, `scripts/player_report.py` | `reports/players/` |
| App (D17, D18) | `app/app.py` (Streamlit), `app/core.py` (lógica sin Streamlit), `app/i18n.py` (textos ES/EN), `src/elsq/approx.py` (Laplace con filtros D3); `scripts/build_app_data.py`, `scripts/validate_approx.py`; tests en `tests/test_app.py` | `app/data/`, `reports/app/validacion_aproximacion.json` |
| Roles (D16) | `src/elsq/style.py` (tabla de estilo), `src/elsq/dmm.py` (mezcla de recuentos); `scripts/build_style.py`, `scripts/roles_dmm.py` (selección de k), `scripts/roles_final.py` (oficial). El GMM descartado está en `scripts/roles.py` y `roles_profile.py` | `reports/roles/roles_oficial.parquet`, `perfil_roles_oficial.csv`; descartado en `reports/roles/gmm/` |

## Pendiente

- Minifase de previsiones: guardada antes de cada jornada de la 2026-27 y comparada después; rango del jugador antes del partido y percentil después (pestaña ya reservada en la app).
- Asistente de scouting con LLM.
- Estudios aparte: 2019-20, bocina y "mano caliente".
- Publicar el repositorio en GitHub solo cuando Sergio lo pida.
