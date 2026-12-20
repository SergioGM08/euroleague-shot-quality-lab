# Cierre 01: datos (descarga, calidad y variables)

## Resultado

- Tiros y play-by-play de 2015-16 a 2025-26: 3.298 de 3.299 partidos. Falta el partido 21 de la 2018 (Khimki-Efes), que viene vacío de la API.
- 2026-27 en curso: 174 de 174 partidos jugados hasta hoy.
- `data/processed/features.parquet`: 430.263 tiros de campo. Se descartaron 8 filas con NaN.

## Cómo se descarga

- Script: `src/elsq/ingest_chunked.py`.
- Va partido a partido, a `data/chunks/<tipo>/E<temporada>/<partido>.parquet`.
- Escritura atómica y 4 reintentos con espera exponencial. Es reanudable.
- `assemble()` convierte a texto las columnas de tipo object y falla si falta algún partido.
- Lo pidió Sergio: descargas en trozos, reanudables y sin interrupciones.

## Incidencias resueltas

- **Puerto del proxy:** tras reiniciar el worker cambia, y las descargas en segundo plano fallaban en silencio con "Skip and continue". Se relanzaron y se comprueba siempre el número de partidos.
- **pyarrow con tipos mezclados:** se convierte a texto, y `normalize()` en `features.py` vuelve a convertir a número.
- **Montaje /mnt:** con el directorio de trabajo ahí, Python falla con "failed to make path absolute". Se ejecuta desde un directorio local.
- **Phase vacía en muchas temporadas:** se cruza con los metadatos de partidos (`games_E*.parquet`).

## Calidad (2024-25)

- 330 partidos, 41.533 tiros y 0 duplicados.
- 46 tiros (0,1 %) tienen un tipo incoherente con su distancia, y 9 no tienen zona.
- Tapones: la 2015 usa los códigos 2FGAB/3FGAB y la 2024 los mete en 2FGA/3FGA. En todas las temporadas cuentan como fallos (D2).
- Tiros libres fallados: no aparecen en el endpoint de tiros, pero sí en el play-by-play (FTA).
- Unión entre tiros y play-by-play: NUM_ANOT = NUMBEROFPLAY, con un 100 % de coincidencia en 2015.

## Fuga de información

`FASTBREAK`, `SECOND_CHANCE`, `POINTS_OFF_TURNOVER` y las asistencias solo se marcan en canastas anotadas, así que no se usan como variables.

El contexto se reconstruye desde el play-by-play:

- Inicio de posesión con los eventos BP, D, O, ST, TO, canasta y TL anotado.
- Variables: `sec_in_poss`, `is_transition` (< 8 s, D5), `is_second_chance` e `is_off_turnover`.

## Validación de la reconstrucción (canastas de 2024-25 frente a los flags oficiales)

| Variable | Acuerdo | Sensibilidad | Precisión |
|---|---|---|---|
| Segunda oportunidad | 99,7 % | | |
| Tras pérdida | 97,4 % | 97,5 % | 88 % |
| Transición | 92,2 % | 85,7 % | 60,3 % |

Las posesiones de más de 24 s son el 8,5 %.

## Otras variables

- `score_diff`: diferencia antes del tiro.
- `is_buzzer`: 3 s o menos en el cuarto.
- `is_heave`: y > 1242,5 o zona J.
- `is_garbage`: menos de 5 minutos en el 4.º cuarto o la prórroga y |diferencia| > 20.

Decisiones D1 a D5.

## Pendiente

Ninguno en esta fase.
