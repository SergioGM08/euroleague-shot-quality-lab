# Cierre 02: modelo de puntos esperados (xP)

## Partición (D6)

- Entrenamiento: 2015-16 a 2024-25, sin la 2019-20 (D1).
- Validación: 2025-26.
- Test: 2026-27, que no se toca.

## Modelos probados (log-loss en la validación 2025-26)

| Modelo | Log-loss |
|---|---|
| Constante | 0,6919 |
| Zonas (suavizado de Laplace) | 0,6442 |
| Logística, solo geometría | 0,6339 |
| Logística completa (splines) | 0,6307 |
| **GAM con P-splines (oficial)** | **0,6304** |
| LightGBM (15 hojas, 50 min_child, 166 árboles) | 0,6288 |

Bootstrap por partidos:

- GAM frente a LightGBM: +0,25 % [0,17; 0,33].
- GAM frente a la logística: −0,06 % [−0,13; +0,02].

Por la regla D8 (menos de un 1 % de diferencia), el modelo oficial es el **GAM**.

## El GAM (`src/elsq/gam.py`)

- Producto tensorial de distancia (20 bases, 0-1000 cm) por |ángulo| (8 bases, 0-180°).
- Curvas 1D:
  - `sec_in_poss`: 0-35, 8 bases.
  - `sec_left_period`: 0-600, 8 bases.
  - `score_diff_c`: −25 a 25, 6 bases.
- Términos lineales y categóricos: `poss_start` (base MADE) y Phase (base regular).
- IRLS penalizado. Sin intercepto, porque las bases tensoriales suman 1, y con un ridge de 1e-4·I.
- Converge en unas 6 iteraciones. Unos 67 grados de libertad efectivos.
- λs = 3 y λc = 100, elegidos con la regla D10: el λ más grande a menos de un 0,05 % de la mejor log-loss en la prueba interna 2024 (`scripts/tune.py`). Con λ pequeño aparecían anillos y artefactos.

## xP en puntos clave

| Aro | Pintura | Media frontal | Media a 45° | Triple frontal | Triple a 45° | Triple de esquina |
|---|---|---|---|---|---|---|
| 1,79 | 1,02 | 0,88 | 0,77 | 1,21 | 1,22 | 1,35 |

## Test 2026-27

GAM 0,6275 frente a 0,6434 de las zonas: un 2,5 % mejor.

## Descartado

- `is_second_chance` como variable lineal, por ser colineal con `poss_start == OREB`.
- Un intercepto junto a las bases tensoriales, porque hacía divergir el ajuste.

## Ficheros

- Scripts: `scripts/baseline.py`, `tune.py` y `compare_models.py`.
- Resultados: `reports/comparacion_modelos_E2025.json`.
- Figuras: `reports/figures/calibracion_modelos_E2025.png` y `mapa_xp_gam.png`.
