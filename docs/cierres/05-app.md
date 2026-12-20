# Cierre 05: app bilingüe v1

## Resultado

- App en Streamlit: `streamlit run app/app.py`, o doble clic en `abrir_app.bat` (Windows). El .bat crea `.venv` si no existe, actualiza pip e instala requirements solo si cambian (huella SHA256 en `.venv/req.sha256`). Funciona en local y no está publicada (D18).
- Barra lateral común:
  - Idioma ES/EN, guardado en la URL (`?lang=`).
  - Aviso de dónde está el selector de tema (D19).
  - Temporada, de la 2015-16 a la 2026-27; por defecto la 2025-26.
  - Rol, con la descripción de los 5 en la ayuda.
  - Mínimo de tiros, 100 por defecto (D7).
  - Interruptores D3: bocina, medio campo y basura, todos incluidos por defecto.
- Pestañas:
  1. **Mapa de tiros** de un jugador (hexágonos de 75 cm) o de un equipo (50 cm): xP por tiro y puntos reales − xP, con 4 cifras resumen.
  2. **Ranking:** ordenado por PAx_100 bayesiano, xP por tiro o tiros, con un forest plot de los 25 primeros.
  3. **Ficha de jugador:**
     - Reparto de probabilidad entre roles, con aviso de caso frontera por debajo de 0,6 y la descripción del rol.
     - Percentiles frente a su rol o a toda la liga.
     - PAx_100 por temporada con su intervalo del 90 %.
     - Rol por temporada.
     - Mapa pequeño.
  4. **Roles:** descripción de cada rol, tabla de perfiles, jugadores del rol con su probabilidad y mapa medio del rol.
  5. **Metodología:** resumen y enlaces.
  6. **Previsiones:** solo un aviso de "próximamente" (minifase siguiente).
- Mockup previo aprobado por Sergio: `app/mockup_estructura.html`. Él pidió añadir la descripción de cada rol.

## Decisiones (todas del 20 dic 2026, aprobadas o pedidas por Sergio)

- **D17:** PAx con los filtros D3 cambiados mediante una aproximación de Laplace (`src/elsq/approx.py`).
- **D18:** diseño de la app.
  - Streamlit y Plotly, frente a una web en JavaScript.
  - Un solo fichero de traducciones.
  - Percentiles frente a su rol por defecto.
  - Solo en local.
  - Previsiones en una minifase aparte.
- **D19:** idioma y tema con mecanismos estándar. El idioma va en un selector y en la URL (`?lang=`). El tema usa el selector nativo del menú ⋮ (Sistema / Claro / Oscuro), activado con `[theme.light]` y `[theme.dark]` en `.streamlit/config.toml`, y por defecto sigue al sistema. `toolbarMode = "viewer"` oculta Deploy.
  - Comprobado con capturas: con `[theme] base = "dark"` el selector desaparece incluso en modo `auto`; con las dos secciones aparece.
  - Probado y descartado: un interruptor propio que escribía `stActiveTheme-<ruta>-v2` en `localStorage` y recargaba la página. Funcionaba, pero dependía de detalles internos y obligaba a fijar `streamlit<1.69`. También se descartó un CSS propio, que no alcanza a las tablas (se dibujan en canvas).
  - Pendiente si Sergio lo quiere: "oscuro por defecto" estricto solo es posible con ese truco o fijando el oscuro sin selector.

- **D20:** textos para el usuario final, que sabe de baloncesto pero no de estadística.
  - Guía rápida plegable arriba ("Guía rápida: cómo leer la app").
  - Icono "?" en las 4 cifras grandes, en las columnas del ranking y en los percentiles.
  - Sin códigos D-n, "Laplace" ni "bayesiano" en la interfaz: ahora se dice "ajustado". Esos términos quedan solo en Metodología, y un test lo comprueba.
  - El aviso de "aproximado" solo aparece si se quitan tiros especiales.
  - Descartado: un LEEME.txt de instalación.

- **D21:** gráficos para leer sin saber estadística.
  - Títulos en forma de pregunta y una línea de "cómo leerlo" debajo.
  - Verde = mejor de lo normal; rojo = peor.
  - Ranking: barras con la cifra, la tabla debajo y el margen de duda tras un interruptor.
  - Ficha: el rol en una frase; percentiles de 0 a 100 con la media marcada ("mejor que el X %"); evolución con zonas verde y roja; el rol de cada temporada escrito en la barra (pálido y con "(?)" si es un caso frontera).
  - Mapas: escala de color con palabras.
  - Las columnas del intervalo pasan a llamarse "Mínimo probable" y "Máximo probable".

- **D22:** rediseño visual v2, hecho por un agente de diseño a petición de Sergio.
  - Tarjetas, un estilo común para todos los gráficos y acento azul.
  - Tarjetas de cifras con la diferencia frente a la media de la liga.
  - Percentiles separados en estilo y resultado.
  - Evolución en barras.
  - Línea de tiempo de roles.
  - Reparto por zonas de cada rol.
  - Centro gris en el mapa de diferencias.
  - Descartados: colores propios para cada rol (competían con el verde y rojo de bueno/malo) y títulos de subgráfico de Plotly (se cortaban en inglés).
  - Capturas: `reports/figures/app_v2_*.png`.

## Datos de la app (`scripts/build_app_data.py` → `app/data/`, unos 4,4 MB)

| Fichero | Contenido |
|---|---|
| `shots.parquet` (3,8 MB) | 430.263 tiros. `p_xp` es la probabilidad ya ajustada a su temporada (D11); un test comprueba que suma las canastas de cada temporada. |
| `players.parquet` (0,57 MB) | 3.418 jugador-temporada: PAx oficial de PyMC, rol con sus 5 probabilidades (1.765 con rol) y variables de estilo. |
| `teams.parquet` | Código y nombre de los equipos por temporada (220 filas). |
| `roles.csv` | Copia de `perfil_roles_oficial.csv`. |

## Validación de la aproximación (`scripts/validate_approx.py` → `reports/app/validacion_aproximacion.json`)

Frente a PyMC, con todos los tiros, en los 1.765 casos con al menos 100 tiros:

- PAx_100 bayesiano: diferencia media de 0,059, p99 de 0,215 y máxima de 0,336.
- Extremos del intervalo del 90 %: diferencia media de 0,191 (inferior) y 0,194 (superior).
- Spearman mínimo por temporada: 0,9994.
- Tiempo de cálculo: unos 4 s para las 12 temporadas.

Ejemplo, Carsen Edwards en la 2025-26:

| Cálculo | PAx_100 bayesiano | Intervalo del 90 % |
|---|---|---|
| Oficial (PyMC) | −7,36 | [−14,17; −0,57] |
| Laplace | −7,34 | [−14,16; −0,41] |
| Sin bocina ni medio campo (566 tiros) | −7,63 | [−14,48; −0,67] |

## Tests (`tests/test_app.py`, 11 de 11 pasan)

- Traducciones completas.
- Sin jerga interna en la interfaz (D20).
- Nombres de rol iguales a los de D16.
- Integridad de los datos de la app y calibración D11.
- Coincidencia entre lo oficial y lo aproximado (correlación > 0,99).
- Percentiles entre 0 y 100.
- Los hexágonos conservan todos los tiros.
- La configuración activa el selector nativo de tema.
- La app arranca en ES y en EN, y con un filtro D3 desactivado aparece el aviso D17 (AppTest de Streamlit).

## Detalles de implementación

- Los hexágonos se dibujan como marcadores de Plotly. El tamaño en píxeles se calcula con la altura del gráfico, y su área crece con el número de tiros (entre el 35 % y el 100 % del ancho de la celda).
- En el mapa de diferencias solo se pintan los hexágonos con 3 tiros o más, y la escala de color está fijada en ±0,6.
- El percentil es de rango medio (los empates cuentan la mitad).
- Las variables de estilo no cambian con los filtros D3. xP por tiro y PAx sí.
- Los nombres se muestran como "Nombre Apellido (EQUIPO, temporada)".

## Probado y descartado

- Precalcular con PyMC las 8 combinaciones de filtros en las 12 temporadas: horas de cálculo a cambio de una mejora de 0,06 puntos por cada 100 tiros de media.
- Marcadores de tamaño fijo en píxeles: con pocos tiros, el mapa salía punteado y no se leía.

## Pendiente

- **Minifase de previsiones:** previsión congelada antes de cada jornada de la 2026-27, comparación después, y rango y percentil del jugador frente a sí mismo. La pestaña ya está reservada.
- Publicar en Streamlit Community Cloud cuando exista el repositorio en GitHub (solo si Sergio lo pide).
- Posibles mejoras: un buscador de jugadores de todas las temporadas y la descarga del ranking en CSV.
