# Cierre 09: estudio de la mano caliente

Hilo "Definir la siguiente fase del proyecto", 22 dic 2026. Fórmulas y tablas completas: `docs/metodologia.md`, sección 6.8.

## Resultado

- **No hay prueba de mano caliente.** +0,19 puntos de acierto por cada canasta de más en los 3 últimos tiros, IC 95 % [−0,06; +0,43]. En triples, −0,56 [−1,14; +0,01].
- **Revisión crítica (pedida por Sergio):** la conclusión global aguanta (+0,02 a +0,19 según el método), con matices: tiros de dos +0,46 ± 0,19 y triples −0,41 ± 0,27, sin interpretar; la cota de medio punto es de la media y depende del xP. Las 8 fallas están en `docs/metodologia.md`, 6.8.
- **La conducta sí cambia.** Por cada canasta de más, el jugador lanza +1,39 puntos de los 5 siguientes tiros de su equipo (media, 15,5 %) y su siguiente tiro tiene −1,06 puntos de acierto esperado.
- No se distinguen "jugadores de rachas" (218 jugadores, desviación típica de z de 1,02).

## Decisiones

- **D28 (criterios elegidos por Sergio, 22 dic):** qué es venir caliente, comparación del jugador consigo mismo, muestra y shrinkage por jugador. El protocolo se subió en el commit 6834e1c, antes de calcular nada con los aciertos reales.
- **D29 (Claude, 22 dic, pendiente del visto bueno de Sergio):** medida directa en lugar del barajado. Es un cambio **posterior** a ver el resultado; el del protocolo original (+0,18, p = 0,043) queda publicado.

## Cómo se encontró el fallo del barajado

1. El resultado principal salía en el límite y los triples, muy claros (+0,73, p = 0,002).
2. Al dibujar el acierto según los 3 tiros anteriores, el nivel barajado quedaba muy por encima del real (en triples, hasta 4 puntos).
3. Causa: el número de tiros del partido depende de los aciertos. El logit de que un tiro sea el último baja 0,21 por canasta de más (0,37 en triples).
4. Comprobación: en temporadas simuladas sin racha con esa conducta, el barajado inventa +0,07 (todos) y +0,30 (triples).

## Probado y descartado

- **Barajado dentro del partido (D28):** exacto solo si el número de tiros es fijo. `test_si_el_acierto_alarga_la_serie_...` lo reproduce.
- **Comparar tras acierto y tras fallo:** −11 puntos sin ninguna racha, en partidos de 8 tiros o más.
- **Atribuir el efecto a que los tiros se vuelven más difíciles:** simulado aparte, solo mueve el barajado unas centésimas.
- **Réplica del barajado en temporadas pares e impares:** los triples se repetían (+0,54 y +0,94). Un sesgo también se repite, así que no servía como prueba.

## Ficheros

| Qué | Dónde |
|---|---|
| Funciones | `src/elsq/hothand.py` |
| Protocolo D28 | `scripts/hot_hand.py` (unos 3 min), `reports/hot_hand/resultados.json`, `jugadores.csv` |
| Corrección D29 y gráficos | `scripts/hot_hand_checks.py` (unos 2 min), `reports/hot_hand/comprobaciones.json`, `reports/figures/mano_caliente_rachas.png`, `mano_caliente_conducta.png` |
| Revisión crítica | `scripts/hot_hand_robustness.py` (20 s), `reports/hot_hand/robustez.json` |
| Tests | `tests/test_hothand.py`, 9 pasan |

## Pendiente

- Visto bueno de Sergio a D29.
- Confirmar con partidos nuevos lo de los tiros de dos, fijando antes el método.
- Pantalla en la app, con boceto antes, si Sergio la quiere.
- Siguientes estudios: tiros sobre la bocina y, después, la 2019-20.
