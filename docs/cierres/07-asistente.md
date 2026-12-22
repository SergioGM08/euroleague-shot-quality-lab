# Cierre 07: asistente de scouting con LLM

Hilo "Construir el asistente de scouting", 20 y 21 dic 2026.

## Resultado

- Pestaña 7 de la app, **Asistente**, en ES y EN.
- Preguntas en lenguaje normal: Claude Opus 5.5 las traduce a una de 6 búsquedas sobre los datos de la app. Python hace la búsqueda y el modelo redacta la respuesta solo con lo que devuelve. Debajo de cada respuesta se ve la tabla exacta que ha consultado.
- **10 preguntas de ejemplo** con la respuesta guardada, que se ven gratis.
- **Preguntas libres** con la clave de Anthropic del propio visitante. La clave solo vive en la sesión: no se guarda en disco ni en el repositorio. *Precisión del 22 dic 2026:* esa sesión está en el servidor de Streamlit, que es quien llama a Anthropic. El texto de la pestaña que decía "solo vive en esta pestaña del navegador" se corrigió (metodología §6.5).
- Sergio lo probó con su clave el 21 dic: "va de locos".

## Decisiones (D25; todas de Sergio, 20 y 21 dic)

- **Proveedor y modelo:** Claude Opus 5.5, con esfuerzo `low`. Se le ofrecieron Sonnet 5.5 y Haiku 5.5. El modelo es una constante (`scout.MODEL`), así que se puede cambiar.
- **Coste y clave:** Sergio no quiere pagar las consultas de los visitantes.
  - Descartados: un tope de 20 preguntas con un límite mensual en la consola pagado por él, y una versión de pago (cobros, cuentas, y datos de la Euroliga que no son suyos).
  - Elegido: preguntas de ejemplo con la respuesta guardada, más la clave del visitante.
- **Alcance:** jugadores, roles, zonas, equipos y previsiones, de la 2015-16 a la 2026-27. Si le preguntan otra cosa, lo dice en vez de inventar. Sin siglas (D24).
- **Ajuste por zona (bayes empírico normal-normal):** lo propuso Claude. Sergio pidió entenderlo antes de aprobarlo; se le explicó con Sterling Brown (factor 0,45) y Johnathan Motley (factor 0,06) y lo aprobó.
- **Respuestas de ejemplo:** las redactó Claude a petición de Sergio ("me da pereza hacer todas esas"). Para cada pregunta lanzó con `scout.run_tool` las búsquedas que haría el asistente, guardó los resultados y escribió el texto siguiendo las reglas del system prompt. Coste: 0. `scripts/build_examples.py` las regenera con el asistente real.

## Diseño

- **Herramientas** (`app/scout.py`): `buscar_jugadores`, `ficha_jugador`, `cambios_entre_temporadas`, `trayectoria`, `equipos` y `previsiones_temporada`. Devuelven como mucho 15 filas.
- **Bucle manual:** `client.beta.messages.create`, con `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`), un máximo de 6 rondas y `max_tokens` de 4.000. Se reenvía el historial de las últimas 4 preguntas, solo texto.
- **Coste estimado:** se calcula con los tokens a 4 $ y 20 $ por millón y se enseña debajo de cada respuesta.
- **Zonas:** las de `src/elsq/style.py` (aro < 125 cm; pintura; media; triples de esquina, 45° y frontales por ángulo). Las dos esquinas van juntas.
- **Tablas:** a la vista van las de las últimas búsquedas seguidas con la misma herramienta (por ejemplo, dos fichas al comparar); el resto, plegadas. Las columnas "mejor que el X %" llevan la barra de rojo a verde de D24.
- **Errores:** clave no válida, límite de peticiones, sin conexión, rechazo y demasiadas búsquedas. Cada uno tiene su mensaje en lenguaje sencillo.

## Cifras

- Ajuste por zona, 2025-26: τ̂ (diferencia real entre jugadores) y factor con unos 50 tiros.
  - Aro: 2,95 %, factor 0,22.
  - Media: 4,86 %, factor 0,33.
  - Triple: 1,79 %, factor 0,06.
  - Esquina: 6,25 %, factor 0,45.
- Sterling Brown (PAR, 2025-26): 28 de 51 triples de esquina, cuando lo normal eran 21,6. El azar con esos tiros pondría s = 6,9 %. Resultado: +37,6 sin ajustar y +16,9 ajustado.
- Las 6 búsquedas tardan menos de 1 s en total.
- **Tests:** 30 de 30 pasan, 16 de ellos en `tests/test_scout.py`. Incluyen un cliente simulado, AppTest de la pestaña y la comprobación de que las respuestas guardadas coinciden con las búsquedas de hoy (salvo las de la 2026-27).
- **Hallazgos de las respuestas de ejemplo:**
  - Valencia Basket tiene los tiros de más calidad de la 2025-26 (1,18 puntos por tiro), pero anota −6,3 por cada 100.
  - Elijah Bryant (HTA) tira más difícil que el 91 % de la liga y anota más que el 99 %.
  - Donatas Motiejunas es el más constante de 2021-22 a 2025-26: +8,0 de media y las 5 temporadas por encima.

## Ficheros

| Qué | Dónde |
|---|---|
| Herramientas, prompt y bucle | `app/scout.py` |
| Pestaña | `app/app.py` (sección 7), textos `as_*`, `ac_*`, `at_*` y `zn_*` en `app/i18n.py` |
| Respuestas de ejemplo | `app/data/asistente_ejemplos.json`; regenerar con `scripts/build_examples.py` (pide la clave sin mostrarla; `--solo esquina,aro`) |
| Tests | `tests/test_scout.py` |
| Mockup aprobado | `app/mockup_asistente.html` |
| Dependencia | `anthropic>=2.23` en `requirements.txt` |
| PR | #1 (asistente) y #2 (respuestas de ejemplo), fusionados en main |

## Probado y descartado

- **Que los nombres de la tabla abran la ficha:** Streamlit no deja cambiar de pestaña desde el código. Se avisó a Sergio.
- **Criterio de esquina del mockup** (|x| ≥ 660 e y ≤ 141,7) frente al de los roles (ángulo ≥ 67,5°): se usa el de los roles, por coherencia. Las cifras de la esquina cambiaron un poco respecto al mockup.
- **Ordenar por la diferencia sin ajustar:** premiaba rachas de 30-40 tiros. Sigue visible en la tabla.

## Limitaciones y pendiente

- τ̂ de la esquina sale mayor que el de todos los triples. Seguramente es ruido del estimador de momentos con muestras pequeñas. La app avisa por debajo de 50 tiros.
- Las respuestas de ejemplo de la 2026-27 ("aro" y "previsiones") envejecen. Llevan su fecha y se pueden regenerar.
- `app/data` (tiros de la 2026) sigue sin refrescarse a diario (pendiente del cierre 06). El asistente usa los mismos datos que la app.
- **Siguiente fase:** lanzamiento (repo público, qué hacer con `data/raw`, Streamlit Community Cloud, quitar la marca "private" del README del perfil) y post de LinkedIn.
