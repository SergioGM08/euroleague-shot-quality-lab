# Metodología del EuroLeague Shot Quality Lab

Documento vivo. Cada sección dice qué se calcula, con qué fórmula y por qué. Las decisiones están en la sección 7.

## 1. Datos

### 1.1 Fuentes

Todo sale de la librería [euroleague-api](https://pypi.org/project/euroleague-api/) (v0.1.1), que envuelve la API pública de la Euroliga.

| Tabla | Una fila es | Campos que usamos |
| --- | --- | --- |
| Shot data | un lanzamiento (tiro de campo o tiro libre anotado) | `COORD_X`, `COORD_Y`, `ZONE`, `ID_ACTION`, `MINUTE`, `CONSOLE`, `POINTS_A`, `POINTS_B`, `NUM_ANOT` |
| Play-by-play | un evento del partido (tiro, rebote, pérdida, falta, cambio...) | `PLAYTYPE`, `MARKERTIME`, `PERIOD`, `CODETEAM`, `NUMBEROFPLAY` |

Las dos tablas se unen por partido y número de jugada: `(Season, Gamecode, NUM_ANOT) = (Season, Gamecode, NUMBEROFPLAY)`.

### 1.2 Sistema de coordenadas

Las coordenadas están en centímetros, con el aro en el origen $(0,0)$. El eje $y$ apunta hacia el centro del campo y el eje $x$ va de banda a banda. Para cada tiro $i$ definimos:

$$
d_i = \sqrt{x_i^2 + y_i^2} \qquad \theta_i = \operatorname{atan2}(x_i,\, y_i)
$$

$d_i$ es la distancia al aro en cm y $\theta_i$ es el ángulo respecto al eje de la canasta ($0^\circ$ = de frente, $\pm 90^\circ$ = esquina). La línea de triple FIBA está a $675$ cm (en las esquinas, a $660$ cm del eje).

### 1.3 Variable objetivo

Para cada tiro de campo, $Y_i \in \{0, 1\}$ indica si entra y $v_i \in \{2, 3\}$ es su valor. Los puntos del tiro son $P_i = v_i\,Y_i$.

### 1.4 Controles de calidad (temporada 2024-25)

| Control | Resultado | Decisión |
| --- | --- | --- |
| Duplicados por `(Gamecode, NUM_ANOT)` | 0 | nada que hacer |
| Tiros sin zona | 9 de 41.533 | se excluyen |
| Doble con $d > 680$ cm o triple con $d < 650$ cm | 46 (0,1 %) | se conserva el tipo oficial ($v_i$ manda sobre $d_i$) |
| Tiros libres fallados en shot data | no aparecen | se toman del play-by-play (`FTA`) si hacen falta |
| Partidos sin datos en la API | 1 de 3.299 partidos jugados (2018-19, jornada 3, Khimki 84-85 Efes): la API devuelve vacíos tanto los tiros como el play-by-play | se documenta y se excluye; no afecta al modelo (0,03 % de los partidos) |
| Tiros taponados | en 2015-16 tienen código propio (`2FGAB`, `3FGAB`: 1.353 tiros, el 4,7 %); en 2024-25 van dentro de `2FGA`/`3FGA` | se cuentan como fallos en todas las temporadas (decisión D2) |

### 1.5 Fuga de información (leakage)

Una variable *fuga* cuando contiene información posterior al resultado. En shot data, los flags `FASTBREAK`, `SECOND_CHANCE` y `POINTS_OFF_TURNOVER` solo se marcan en canastas:

$$
\hat P(Y=1 \mid \texttt{FASTBREAK}=1) = 0{,}999 \qquad \hat P(Y=1 \mid \texttt{SECOND\_CHANCE}=1) = 1{,}000
$$

Si el modelo las viera, aprendería "si el flag vale 1, entra", algo que no se sabe antes del tiro. Por eso **no se usan**, y el contexto equivalente se reconstruye a partir de los eventos anteriores del play-by-play (sección 2.2). Lo mismo pasa con las asistencias: solo existen en canastas.

## 2. Variables del modelo

Regla: solo se usa información conocida **antes** de soltar el balón.

### 2.1 Geometría

$d_i$, $\theta_i$, si es triple ($v_i = 3$) y la zona oficial (`ZONE`, de A a J).

### 2.2 Contexto reconstruido desde el play-by-play

**Cruce.** Cada tiro de shot data se une con su evento del play-by-play mediante $(\text{Gamecode}, \text{NUM\_ANOT}) = (\text{Gamecode}, \text{NUMBEROFPLAY})$. En 2015-16 se cruzaron el 100 % de los tiros.

**Reloj.** `MARKERTIME` es el tiempo que queda en el periodo ($600$ s en cuartos y $300$ s en prórrogas). El segundo de partido de un evento es

$$
t = \underbrace{600\cdot\min(q-1,\,4) + 300\cdot\max(q-5,\,0)}_{\text{inicio del periodo } q} + L_q - r
$$

donde $L_q$ es la duración del periodo y $r$ el tiempo restante.

**Posesiones.** Se recorre cada partido en orden (`TRUE_NUMBEROFPLAY`) y se guarda, para cada equipo, el último evento que le dio el balón y su segundo $t_0$:

| Evento | Quién recibe el balón | Tipo de inicio |
| --- | --- | --- |
| Inicio de periodo (`BP`) | ambos (se resuelve con el primer evento) | `PERIOD` |
| Rebote defensivo (`D`) | el que rebotea | `DREB` |
| Rebote ofensivo (`O`) | el que rebotea (renueva la posesión) | `OREB` |
| Robo (`ST`) | el que roba | `STEAL` |
| Pérdida sin robo (`TO`) | el rival, saque de banda | `TO` |
| Canasta (`2FGM`, `3FGM`) | el rival | `MADE` |
| Tiro libre anotado (`FTM`) | el rival | `FT` |

Para un tiro en el segundo $t$ del equipo $k$: $\text{sec\_in\_poss} = t - t_0(k)$.

- **Segunda oportunidad:** el inicio es `OREB`. Es idéntica a "tipo de inicio = OREB", así que en el modelo solo entra una de las dos (si entrasen ambas habría colinealidad perfecta y los coeficientes no serían interpretables).
- **Transición (D5):** inicio en `DREB`, `STEAL`, `MADE` o `FT` y $\text{sec\_in\_poss} < 8$.
- **Tras pérdida:** inicio en `STEAL` o `TO`.
- **Marcador:** $\Delta_i$ = puntos propios menos ajenos *antes* del tiro (al marcador oficial, que es posterior, se le restan los puntos del propio tiro).

**Limitación conocida.** Una posesión puede durar más de 24 s si hay faltas o fueras de banda que reinician el reloj de posesión, y el play-by-play no informa del reloj de 24 s. El 8,5 % de los tiros tienen $\text{sec\_in\_poss} > 24$. En el modelo, la variable se recorta a 35 s.

### 2.2.1 Validación de la reconstrucción (temporada 2024-25)

Las marcas oficiales tienen fuga en los fallos (sección 1.5), pero **en las canastas sí son fiables**. Eso permite usarlas como "verdad" para validar la reconstrucción, solo sobre los 19.759 tiros anotados:

| Variable reconstruida | Marca oficial | Acuerdo | Sensibilidad | Precisión |
| --- | --- | --- | --- | --- |
| Segunda oportunidad | `SECOND_CHANCE` | 99,7 % | 98,4 % | 99,4 % |
| Tras pérdida | `POINTS_OFF_TURNOVER` | 97,4 % | 97,5 % | 88,0 % |
| Transición (< 8 s) | `FASTBREAK` | 92,2 % | 85,7 % | 60,3 % |

Sensibilidad = de las canastas que la marca oficial etiqueta, cuántas detectamos. Precisión = de las que etiquetamos nosotros, cuántas etiqueta también la marca oficial.

**Lectura.** La segunda oportunidad y la pérdida se reconstruyen casi a la perfección. La transición tiene una precisión baja porque no mide lo mismo: el `FASTBREAK` oficial es un juicio del anotador sobre contraataques claros (mediana de 4 s desde la recuperación), mientras que nuestra regla de 8 s incluye también ataques rápidos sin ventaja clara. Es una diferencia de definición, no un error. Además, el modelo recibe el tiempo de posesión como variable continua, así que el umbral de 8 s solo afecta a la marca que se muestra en la app, no a las predicciones.

### 2.3 Lo que no se usa a propósito

La identidad del tirador. El xP describe la calidad del tiro para un jugador "medio" de la liga, y el talento se mide después como residuo (sección 4).

## 3. Modelo de puntos esperados (xP)

Se estima la probabilidad de acierto dada la información previa $\mathbf{x}_i$:

$$
p_i = P(Y_i = 1 \mid \mathbf{x}_i) \qquad xP_i = v_i \cdot p_i
$$

**Baseline:** regresión logística, $\operatorname{logit}(p_i) = \beta_0 + \boldsymbol\beta^\top \mathbf{x}_i$, con splines en $d_i$ para captar la caída no lineal con la distancia.

**Candidatos:** GAM logístico y gradient boosting (LightGBM). El modelo oficial se elige con la regla de la decisión D8.

**Evaluación.** Con $n$ tiros de test se miden:

$$
\text{LogLoss} = -\frac{1}{n}\sum_i \big[Y_i \log p_i + (1-Y_i)\log(1-p_i)\big] \qquad
\text{Brier} = \frac{1}{n}\sum_i (p_i - Y_i)^2
$$

- **Log-loss:** castigo medio por equivocarse; crece mucho cuando el modelo está muy seguro y falla. Si dice $0{,}95$ y el tiro no entra, el castigo es $-\log 0{,}05 \approx 3{,}0$; si dice $0{,}55$, es $-\log 0{,}45 \approx 0{,}8$.
- **Brier:** error cuadrático medio entre probabilidad y resultado. Castiga menos los errores extremos.
- **Curva de calibración:** se agrupan los tiros por la $p_i$ predicha y se compara con la proporción real de aciertos de cada grupo. Un modelo calibrado cae sobre la diagonal. Para el xP es lo más importante, porque $xP_i = v_i\,p_i$.

El esquema de validación es temporal (decisión D6).

### 3.1 Resultados del baseline (validación: 2025-26, 51.752 tiros)

Entrenamiento: 324.485 tiros de 2015-16 a 2024-25, sin la 2019-20. El acierto medio en el test es del 47,4 %.

| Modelo | Qué usa | Log-loss | Brier | Mejora de log-loss sobre zonas |
| --- | --- | --- | --- | --- |
| Constante | $p_i = \bar Y_{\text{train}}$ para todos | 0,6919 | 0,2494 | -7,4 % |
| Zonas | % histórico de la zona y el tipo de tiro | 0,6442 | 0,2276 | (referencia) |
| Logística, solo geometría | splines de $d$ y $\lvert\theta\rvert$ y si es triple | 0,6339 | 0,2229 | 1,6 % |
| **Logística completa** | geometría y contexto del play-by-play | **0,6307** | **0,2215** | **2,1 %** |

Sin los tiros de bocina ni de medio campo (interruptor D3), la logística completa da 0,6345 y las zonas 0,6464 (1,8 % de mejora).

**Lectura.**

1. La posición exacta mejora la zona oficial (1,6 %): dentro de una misma zona, la probabilidad cambia mucho con la distancia.
2. El contexto del play-by-play añade un 0,5 % más. Es una mejora pequeña pero consistente, del tamaño esperable: la mayor parte de la información está en dónde se tira.
3. Las mejoras de log-loss parecen pequeñas porque el baloncesto tiene mucho azar irreducible: un tiro del 50 % aporta $-\log 0{,}5 = 0{,}693$ hagas lo que hagas. Por eso se mide la mejora relativa entre modelos y no el valor absoluto.
4. La calibración es buena entre 0 y 0,6. Entre 0,6 y 0,9 el modelo es algo optimista: predice unos 3-5 puntos más de lo que entra. Es la zona de tiros cerca del aro, donde la posición sola no distingue una bandeja libre de una contestada. Es un objetivo para el GAM y LightGBM.

Figura: `reports/figures/calibracion_baseline_E2025.png`. Resultados completos: `reports/baseline_E2025.json`.

### 3.2 El GAM: P-splines ajustados por IRLS

El GAM está programado desde cero (`src/elsq/gam.py`) para que cada paso sea explícito.

**Bases.** Una B-spline cúbica $B_1(x), \dots, B_K(x)$ es un conjunto de "campanas" suaves y solapadas que cubren el rango de $x$ y suman 1 en cada punto. Una curva suave es una combinación $g(x) = \sum_k \beta_k B_k(x)$.

**Superficie de pista.** Para la posición se usa el producto tensorial de dos bases, $K_d = 20$ en distancia (0-10 m, un nodo cada ~50 cm) y $K_\theta = 8$ en ángulo:

$$
f(d, \theta) = \sum_{a=1}^{20}\sum_{b=1}^{8} \beta_{ab}\, B_a(d)\, B_b(\lvert\theta\rvert)
$$

Son 160 coeficientes que forman una "sábana" flexible sobre la pista. Se usa $\lvert\theta\rvert$ porque se asume simetría izquierda-derecha.

**Penalización (Eilers y Marx).** Con tantos coeficientes, la sábana podría seguir el ruido. Se penaliza que los coeficientes vecinos cambien de pendiente bruscamente, con la segunda diferencia $\Delta^2\beta_k = \beta_k - 2\beta_{k-1} + \beta_{k-2}$:

$$
\text{Pen}(\beta) = \lambda_s\big(\lVert D_2^{(d)}\beta\rVert^2 + \lVert D_2^{(\theta)}\beta\rVert^2\big) + \lambda_c \sum_k \lVert D_2\,\beta^{(k)}\rVert^2
$$

Con $\lambda \to 0$ la superficie es libre; con $\lambda \to \infty$ tiende a un plano. En forma matricial, $\text{Pen} = \beta^\top S \beta$.

**Ajuste.** Se maximiza la verosimilitud penalizada $\ell(\beta) - \tfrac12\beta^\top S\beta$ con Newton-Raphson, que en regresión logística se llama IRLS:

$$
\beta^{(t+1)} = \beta^{(t)} + (X^\top W X + S)^{-1}\big(X^\top(y - p) - S\beta^{(t)}\big), \qquad W = \operatorname{diag}\big(p_i(1-p_i)\big)
$$

Converge en unas 6 iteraciones (convergencia cuadrática).

**Dos detalles de identificabilidad.** (1) Las bases del producto tensorial suman 1, así que la superficie ya contiene la constante y no se añade intercepto. (2) Las curvas 1D se centran (se les resta su media), lo que deja una dirección redundante; un ridge mínimo ($10^{-4} I$) la fija sin cambiar las predicciones. Sin estos dos arreglos la matriz $X^\top W X + S$ es singular y el algoritmo diverge (pasó en la primera versión).

**Complejidad efectiva.** Los grados de libertad efectivos son $\text{edf} = \operatorname{tr}\big[(X^\top W X + S)^{-1} X^\top W X\big]$. El modelo final tiene 195 coeficientes pero solo unos 67 grados de libertad efectivos: la penalización "gasta" el resto.

### 3.3 Ajuste de hiperparámetros (sin tocar la validación)

Se entrena con 2015-16 a 2023-24 y se evalúa en 2024-25 (prueba interna). La 2025-26 no interviene.

- **GAM:** rejilla de $\lambda_s$ entre 0,001 y 1.000 y $\lambda_c \in \{1, 10, 100, 1.000\}$. La mejor log-loss se obtiene con el $\lambda_s$ más pequeño, pero el mapa resultante tiene anillos y ondulaciones sin sentido físico (sobreajuste en zonas con pocos tiros). **Regla (D10):** se elige el $\lambda_s$ más grande cuya log-loss esté a menos de un 0,05 % de la mejor. Sale $\lambda_s = 3$ y $\lambda_c = 100$: 0,63399 frente al mínimo de 0,63371.
- **LightGBM:** rejilla de hojas $\in \{15, 31, 63\}$ y mínimo de tiros por hoja $\in \{50, 200\}$, con tasa de aprendizaje 0,05 y parada temprana. El mejor tiene 15 hojas, 50 tiros por hoja y 166 árboles. Todas las configuraciones quedan a menos de un 0,05 % entre sí.

### 3.4 Comparación final en la validación (2025-26) y aplicación de D8

| Modelo | Log-loss | Brier |
| --- | --- | --- |
| Zonas (referencia) | 0,6442 | 0,2276 |
| Logística con splines | 0,6307 | 0,2215 |
| GAM | 0,6304 | 0,2214 |
| LightGBM | 0,6288 | 0,2208 |

Bootstrap por partidos ($B = 1.000$, 402 partidos), diferencia relativa de log-loss:

| Comparación | Media | IC 95 % |
| --- | --- | --- |
| GAM frente a LightGBM | +0,25 % | [+0,17 %, +0,33 %] |
| GAM frente a logística | -0,06 % | [-0,13 %, +0,02 %] |

**Lectura.**

1. LightGBM es mejor que el GAM, y la diferencia es real: el intervalo no contiene el 0. Pero es de un 0,25 %, muy por debajo del umbral del 1 % de D8. **El modelo oficial es el GAM.**
2. El GAM y la logística no se distinguen estadísticamente: el intervalo contiene el 0. La ventaja del GAM es que es interpretable, con la superficie de pista, y que está mejor calibrado en los tiros cercanos al aro.
3. Los tres modelos están bien calibrados en la validación (figura `calibracion_modelos_E2025.png`). El optimismo de la logística entre 0,6 y 0,9 (sección 3.1) desaparece con el GAM y con LightGBM.
4. LightGBM gana probablemente porque ve la posición sin la simetría izquierda-derecha y combina libremente el contexto con la posición. Queda como modelo de contraste.

**El mapa** (`mapa_xp_gam.png`, escala recortada a 0,6-1,4) muestra $xP = v \cdot p$ para un tiro "tipo": tras rebote defensivo, a los 14 s de posesión y con el marcador igualado. Valores del GAM en puntos concretos:

| Posición | $p$ | $xP$ |
| --- | --- | --- |
| Junto al aro (0,5 m) | 0,89 | 1,79 |
| Zona (2 m, de frente) | 0,51 | 1,02 |
| Media distancia frontal (5 m) | 0,44 | 0,88 |
| Media distancia a 45° (4,5 m) | 0,38 | 0,77 |
| Triple frontal (7,2 m) | 0,40 | 1,21 |
| Triple a 45° (7,2 m) | 0,41 | 1,22 |
| Triple de esquina | 0,45 | 1,35 |

El tiro de media distancia es el peor del baloncesto en puntos esperados: un tiro a 4,5 m vale 0,77 puntos, y un triple a solo 3 m más vale 1,22.

## 4. Métricas por jugador

Para un jugador $j$ con $n_j$ tiros:

- **Calidad media de sus tiros:** $\overline{xP}_j = \frac{1}{n_j}\sum_{i \in j} xP_i$, que mide la selección de tiro.
- **Puntos sobre lo esperado (PAx):** $\text{PAx}_j = \sum_{i \in j} (P_i - xP_i)$, que mide si anota más de lo que "debería".

Con pocos tiros, PAx tiene mucho ruido. Se corrige con shrinkage bayesiano: el acierto real del jugador se modela como $\text{logit}(p_i) = \text{logit}(\hat p_i) + \alpha_j$, con $\alpha_j \sim \mathcal N(0, \tau^2)$. Los jugadores con pocos tiros quedan cerca de $\alpha_j = 0$ (la media de la liga) y los que tienen muchos se acercan a su dato real. Se publica la media posterior de $\alpha_j$ con su intervalo de credibilidad del 90 %.

**Intuición.** En la versión simplificada (normal-normal), la estimación de cada jugador es una media ponderada entre su dato bruto y la media de la liga (0):

$$
\hat\alpha_j \approx \frac{n_j}{n_j + k}\,\bar r_j \qquad k = \frac{\sigma^2}{\tau^2}
$$

donde $\bar r_j$ es su PAx por tiro, $\sigma^2$ es la varianza del ruido de un tiro y $\tau^2$ la varianza del talento real entre jugadores. Las dos se estiman con los datos. Ejemplo inventado con $k = 200$: un jugador con +0,60 por tiro en 10 tiros queda en +0,03, y otro con +0,10 en 400 tiros queda en +0,07.

### 4.1 Cómo se calcula en la práctica

1. **xP fuera de temporada** (`scripts/compute_xp.py`). El xP de los tiros de la temporada $s$ lo da un GAM entrenado **sin** la temporada $s$ (leave-one-season-out). Para 2019-20, 2025-26 y 2026-27 se usa el GAM entrenado con todas las de entrenamiento, que nunca las vio. Así el modelo no "conoce" los tiros que evalúa.
2. **Ajuste por temporada** (D11). En escala logit se suma una constante $c_s$ para que la liga tenga PAx = 0 en cada temporada. Se resuelve con Newton en una dimensión. Valores: entre -0,044 (2019-20) y +0,057 (2024-25).
3. **Modelo jerárquico por temporada** (`scripts/player_metrics.py`, PyMC):

$$
Y_i \sim \text{Bernoulli}(q_i), \quad \operatorname{logit} q_i = \operatorname{logit} p_i + \alpha_{j(i)}, \quad \alpha_j = \tau z_j,\; z_j \sim \mathcal N(0,1), \quad \tau \sim \text{HalfNormal}(0{,}5)
$$

La parametrización "no centrada" ($\alpha_j = \tau z_j$) evita la geometría en forma de embudo que dificulta el muestreo cuando $\tau$ es pequeño. Se usan 4 cadenas con 1.000 muestras tras 1.000 de calentamiento; si alguna $\hat R > 1{,}01$, se repite con 2.000 + 2.000. Pasó en la 2023-24 ($\hat R = 1{,}013$); repetida, todas las temporadas quedan con $\hat R \le 1{,}010$ y un tamaño efectivo de muestra de al menos 3.759.

4. **Conversión a puntos.** Para cada muestra posterior de $\alpha_j$: $\text{PAx}_{100} = 100 \cdot \frac{1}{n_j}\sum_{i \in j} v_i\,(\operatorname{expit}(\operatorname{logit} p_i + \alpha_j) - p_i)$. Se publican la media y los percentiles 5 y 95.

### 4.2 Resultados

**Dispersión del talento.** La desviación típica del talento en escala logit es $\hat\tau \approx 0{,}12$-$0{,}16$ según la temporada. Un jugador a $+1\tau$ convierte un tiro del 50 % en uno del ~53,5 %.

**¿El PAx es talento o ruido? Prueba de la temporada siguiente.** Jugadores con al menos 100 tiros en dos temporadas consecutivas (983 pares, de 2015-16→2016-17 a 2025-26→2026-27):

| Métrica en la temporada $t$ | Correlación con la $t+1$ |
| --- | --- |
| Calidad de los tiros (xP por tiro) | 0,83 |
| PAx por 100 tiros, bruto | 0,36 |
| PAx por 100 tiros, con shrinkage | 0,36 |

Error al predecir el PAx bruto de $t+1$ (RMSE ponderado por tiros, en puntos por 100 tiros):

| Predicción | RMSE |
| --- | --- |
| PAx bruto de $t$ | 11,8 |
| Cero (todos en la media) | 10,7 |
| **PAx con shrinkage de $t$** | **9,9** |

**Lectura.**

1. **La selección de tiro es un rasgo muy estable** (r = 0,83): dónde y cómo tira un jugador cambia poco de un año a otro. Es la base natural del clustering de roles (D12).
2. **La conversión tiene una parte real, pero mucho ruido** (r = 0,36).
3. **El PAx bruto predice peor que no saber nada.** Usar el dato bruto del año pasado da más error (11,8) que suponer que todos son medios (10,7). El shrinkage es lo único que bate a las dos opciones (9,9). Es la prueba empírica de que el modelo jerárquico no es un adorno: con datos ruidosos, encoger hacia la media es mejor que creerse el dato.

**Talento frente a suerte.** Con unos 165-197 jugadores de 100 o más tiros por temporada, entre 10 y 28 por temporada tienen $p < 0{,}05$ sin corregir. El azar solo daría un 5 % (entre 6 y 10 jugadores), así que se observan de 2 a 3 veces más: hay señal real, pero repartida entre muchos jugadores y mezclada con falsos positivos. Tras la corrección de Benjamini-Hochberg al 10 %, pasan entre 0 y 14 por temporada (3 en 2025-26 y 1 en lo que va de 2026-27). **Demostrar con una sola temporada que alguien tira mejor de lo esperado es muy difícil.** Por eso el ranking se basa en la estimación con shrinkage y su intervalo, no en el p-valor.

> **Decisión clave: el ranking ordena por $\mathbb E[\text{PAx}_{100} \mid \text{datos}]$ y muestra el intervalo del 90 %, no el p-valor.**
>
> El p-valor contesta a "¿se puede descartar $H_0$?", no a "¿cuánto mejor es?". Con una temporada casi nunca se puede descartar (3 de 197 jugadores en 2025-26), y un p-valor pequeño puede venir de una ventaja pequeña con muchos tiros. La media posterior estima el tamaño del efecto, cuantifica la incertidumbre y es además el mejor predictor de la temporada siguiente (RMSE 9,9 frente a 11,8 del bruto). Ejemplo: Elijah Bryant, +12,1 [+4,8, +19,7], $P(\alpha > 0 \mid \text{datos}) > 0{,}99$, no pasa Benjamini-Hochberg al 10 %. El p-valor solo diría "no concluyente"; la posterior dice "casi seguro por encima de la media, probablemente entre +5 y +20".

**Limitación honesta (autoselección).** En el gráfico 2×2 de 2025-26, los jugadores con tiros más difíciles (xP por tiro bajo) tienden a tener PAx positivo, y los de tiros fáciles, negativo. Parte de esto es real: los creadores de tiro buenos se ganan tiros difíciles. Pero parte se debe a que el modelo no ve al defensor. Un triple de un especialista suele estar menos defendido de lo que el modelo supone, y un tiro cerca del aro de un pívot poco hábil suele estar más disputado. El PAx mide "conversión más todo lo que el modelo no ve", no talento puro.

Figuras y datos: `reports/figures/jugadores_2x2_E2025.png`, `reports/ranking_jugadores_E2025.csv`, `reports/jugadores_resumen.json`.

### 4.3 Rendimiento en el test (2026-27, 174 partidos, 22.918 tiros)

La temporada en curso, que no ha intervenido en ninguna decisión: GAM 0,6275 frente a zonas 0,6434 de log-loss (−2,5 %). La mejora es del mismo tamaño que en la validación, así que el modelo generaliza.

## 5. Métodos de Monte Carlo

Monte Carlo significa responder una pregunta de probabilidad simulando muchas veces en lugar de resolverla a mano. Se usa en tres sitios (decisión D9).

### 5.1 ¿Talento o suerte? (test de Monte Carlo paramétrico)

**Pregunta:** si el jugador $j$ fuese un tirador exactamente "medio", ¿con qué frecuencia lograría por suerte un PAx tan alto como el real?

**Hipótesis nula** $H_0$: cada tiro entra con la probabilidad que da el modelo, $Y_i \sim \text{Bernoulli}(p_i)$, de forma independiente.

**Procedimiento:**

1. Para $b = 1, \dots, B$ (con $B = 10.000$), simular $Y_i^{(b)} \sim \text{Bernoulli}(p_i)$ para cada tiro del jugador.
2. Calcular $\text{PAx}_j^{(b)} = \sum_{i \in j} v_i\,(Y_i^{(b)} - p_i)$.
3. El p-valor es la proporción de simulaciones que igualan o superan al dato real:

$$
\hat p_j = \frac{1 + \#\{b : \text{PAx}_j^{(b)} \ge \text{PAx}_j\}}{B + 1}
$$

El $+1$ evita un p-valor exactamente 0, que no se puede afirmar con un número finito de simulaciones.

**Cuidado con las comparaciones múltiples.** Con unos 200 jugadores, por puro azar unos 10 saldrán con $p < 0{,}05$. Se controla con el procedimiento de Benjamini-Hochberg (tasa de falsos descubrimientos del 10 %), y se informa de cuántos jugadores pasan esa corrección.

**Límite:** el test hereda los errores del modelo. Si el xP está mal calibrado en una zona, los especialistas de esa zona saldrán "con talento" de forma artificial. Por eso la calibración (sección 3) se comprueba antes.

### 5.2 Bootstrap por partidos (comparación de modelos)

**Pregunta:** ¿la diferencia de log-loss entre dos modelos es real o es ruido de la muestra de test?

Sea $L_g^{A}$ la suma de log-loss del modelo $A$ en los tiros del partido $g$, y $n_g$ el número de tiros. Para $b = 1, \dots, 1.000$: se sacan con reemplazo $G$ partidos del test ($G$ = número de partidos) y se calcula

$$
\Delta^{(b)} = \frac{\sum_{g} \big(L_g^{\text{GAM}} - L_g^{\text{LGBM}}\big)}{\sum_g L_g^{\text{LGBM}}}
$$

Los percentiles 2,5 y 97,5 de $\Delta^{(b)}$ dan el intervalo de confianza del 95 % de la pérdida relativa del GAM. La regla D8 se aplica sobre ese intervalo: si su extremo superior es menor que el 1 %, se elige el GAM.

**Por qué por partidos y no por tiros:** los tiros de un mismo partido comparten rival, ritmo y árbitros, así que no son independientes. Remuestrear tiros sueltos daría intervalos demasiado estrechos.

### 5.3 MCMC para el modelo jerárquico

El modelo de la sección 4 no tiene solución cerrada. Se ajusta con PyMC, que usa NUTS (una variante de Monte Carlo Hamiltoniano): genera muestras de la distribución posterior de $(\alpha_j, \tau)$. Con esas muestras, la media posterior es la estimación y los percentiles 5 y 95 dan el intervalo de credibilidad del 90 %.

**Diagnóstico de convergencia:** 4 cadenas, $\hat R < 1{,}01$ y tamaño efectivo de muestra superior a 400 por parámetro. Si no se cumple, el resultado no se publica.

## 6. Roles de juego (clustering) y fases siguientes

### 6.1 Roles de juego por estilo de tiro (D12-D16)

**Unidad.** Jugador-temporada con al menos 100 tiros de campo: $n = 1.765$ casos (2015-16 a 2026-27, sin 2019-20). Solo se usa el **estilo**, es decir, *dónde* y *cómo* tira cada jugador. No se usa si mete o falla, porque eso ya lo mide el PAx.

**Datos de cada jugador-temporada $j$:**

- Recuentos por 8 zonas $\mathbf n_j = (n_{j1}, \dots, n_{j8})$, con $N_j = \sum_z n_{jz}$ tiros. Las zonas son:
  - aro ($d < 125$ cm);
  - zona ($|x| < 245$, $y < 422{,}5$);
  - media distancia;
  - triple de esquina derecha e izquierda ($|\theta| \ge 67{,}5^\circ$);
  - triple a 45° derecha e izquierda ($22{,}5^\circ$ a $67{,}5^\circ$);
  - triple frontal.

  Los lados se nombran según el atacante (D13).
- Canastas asistidas $y^{A}_j$ de $M_j$ canastas, con el criterio oficial: la asistencia anotada en el play-by-play.
- Tiros en transición $y^{T}_j$ y de segunda oportunidad $y^{S}_j$, ambos de $N_j$.
- Tiros libres lanzados $y^{L}_j$.
- Mediana de segundos de posesión $s_j$.

**Modelo oficial (D16): mezcla de recuentos.** Cada rol $k$ es un modelo generativo de los recuentos. Dentro de un rol, los bloques se suponen independientes (*independencia local*, como en el análisis de clases latentes):

$$
\begin{aligned}
\mathbf n_j \mid k &\sim \text{DirMult}(N_j, \boldsymbol\alpha_k), \\
y^{A}_j \mid k &\sim \text{BetaBin}(M_j, a^{A}_k, b^{A}_k), \qquad y^{T}_j, y^{S}_j \mid k \sim \text{BetaBin}(N_j, \cdot, \cdot), \\
y^{L}_j \mid k &\sim \text{NegBin}(\text{media } \mu_k N_j, \text{ forma } r_k), \\
s_j \mid k &\sim \mathcal N(m_k, \sigma_k^2).
\end{aligned}
$$

La Dirichlet-multinomial (Holmes, Harris y Quince, 2012) es una multinomial cuyas probabilidades varían de un jugador a otro dentro del rol, según $\text{Dir}(\boldsymbol\alpha_k)$. La beta-binomial hace lo mismo con una proporción. Ambas recogen la **sobredispersión**: dos jugadores del mismo rol no son clones.

La verosimilitud es $\prod_j \sum_k \pi_k\, f_k(\text{datos}_j)$. Se ajusta por **EM**:

- Paso E: probabilidades de pertenencia $r_{jk} \propto \pi_k f_k(\cdot)$.
- Paso M: máxima verosimilitud ponderada por $r_{jk}$, con L-BFGS-B en escala logarítmica.
- Se hacen 8 arranques aleatorios y se queda el mejor.

Código en `src/elsq/dmm.py`, `scripts/roles_dmm.py` (selección de $k$) y `scripts/roles_final.py` (asignación oficial).

**Por qué es mejor que el camino anterior (CLR + PCA + GMM):**

1. **Los ceros no son un problema.** $\Gamma(0 + \alpha_{kz})$ está bien definida, así que no hace falta inventar tiros ni elegir un prior.
2. **Cada jugador pesa según su muestra.** Un 0 % de triples en 100 tiros es compatible con un tirador ocasional; en 500 tiros, no. El GMM trataba ambos casos igual.
3. **Se modela lo observado** (recuentos), sin transformaciones ni reducción de dimensión intermedias.

**Camino anterior, probado y descartado (D14 y D15).**

- **Ceros con 0,5 tiros por zona.** Primero se transformó el reparto con el CLR de Aitchison, $\operatorname{clr}(\mathbf p)_z = \log p_z - \tfrac{1}{8}\sum_{z'} \log p_{z'}$, sumando 0,5 tiros por zona para evitar $\log 0$. Eso creaba un rol artificial de "0 triples": $\log(3{,}5/0{,}5) = \log 7 \approx 1{,}95$ separaba a un pívot con 0 triples de otro con 3, y Lessort saltaba de un rol a otro.
- **Prior de liga.** Se probó $p_{jz} = (n_{jz} + a q_z)/(N_j + a)$ con $a$ por Bayes empírico ($\hat a = 17$), seguido de PCA (7 componentes, 90 % de la varianza) y un GMM. Daba 4 roles, pero era poco estable: ARI de 0,75 de media y 0,47 en el percentil 10.

**Elección de $k$.**

| $k$ | BIC | Log-verosimilitud fuera de muestra por jugador (5 bloques) | Mejora al añadir un rol | ARI bootstrap (media) | ARI (percentil 10) |
| --- | --- | --- | --- | --- | --- |
| 3 | 144.666 | −40,921 | +0,40 | 0,80 | 0,64 |
| 4 | 143.446 | −40,542 | +0,38 | 0,88 | 0,79 |
| **5** | 142.774 | −40,321 | +0,22 | **0,85** | **0,80** |
| 6 | 142.408 | −40,203 | +0,12 | 0,75 | 0,56 |
| 7 | 142.185 | −40,128 | +0,08 | n. d. | n. d. |
| 9 | 141.960 | −40,014 | +0,04 (desde 8) | n. d. | n. d. |

- El BIC y la verosimilitud fuera de muestra **mejoran hasta $k = 9$**. Es lo habitual con muestras grandes de recuentos y un modelo algo mal especificado (la independencia local): cualquier heterogeneidad real se premia. Por eso no sirven para fijar $k$ por sí solos.
- Se elige el **codo**: a partir de 5, cada rol extra mejora menos de la mitad que el anterior.
- Se elige también el **máximo de estabilidad en el peor caso**: un percentil 10 de 0,80 con $k = 5$, que cae a 0,56 con $k = 6$.
- Con $k = 6$, el exterior autocreador se partiría en uno de media distancia (Shorts, Jokubaitis) y otro de triple (Campazzo, Micic). Es un matiz real, pero inestable.

Decidido por Sergio.

**Perfiles (medias de cada rol frente a la liga).**

| Rol | Nombre (ES / EN) | n | Aro | Zona | Media | Triple | Esquina | Asistidas | TL/tiro | 2.ª oport. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Exterior autocreador / Self-creator | 550 | 10,7 % | 31,7 % | **15,7 %** | 41,9 % | 5,2 % | **32,5 %** | 0,29 | 9,5 % |
| 1 | Especialista del triple / Three-point specialist | 337 | 6,2 % | 18,6 % | 12,2 % | **63,0 %** | 10,1 % | 58,4 % | **0,20** | 10,9 % |
| 2 | Tirador de triple y aro / 3-and-rim | 437 | 16,8 % | 28,2 % | 9,7 % | 45,2 % | **11,2 %** | 64,8 % | 0,27 | 14,5 % |
| 3 | Interior con tiro / Stretch big | 212 | 24,6 % | 39,2 % | 14,0 % | 22,2 % | 3,4 % | 64,9 % | 0,34 | 16,6 % |
| 4 | Pívot finalizador / Rim finisher | 229 | **39,4 %** | **50,1 %** | 9,3 % | **1,2 %** | 0,1 % | 70,3 % | **0,46** | **23,4 %** |
| — | Liga | 1.765 | 16,7 % | 31,6 % | 12,5 % | 39,1 % | 6,7 % | 54,2 % | 0,29 | 13,6 % |

Los nombres se asignan por reglas sobre el perfil, no por el número del componente, que es arbitrario:

1. Menos triples: pívot finalizador.
2. Siguiente con menos triples: interior con tiro.
3. Menos asistidas: autocreador.
4. Más triples: especialista.
5. El resto: tirador de triple y aro.

Ejemplos (2023-24 a 2026-27):

- **Autocreador:** Mike James, Wade Baldwin IV, Nadir Hifi, Élie Okobo.
- **Especialista del triple:** Andreas Obst, Tamir Blatt, Dāvis Bertāns, Marco Belinelli.
- **Triple y aro:** Yakuba Ouattara, Derek Willis, Rokas Giedraitis, Malte Delow.
- **Interior con tiro:** Jan Veselý, Brandon Davies, Daniel Theis, Serge Ibaka.
- **Pívot finalizador:** Mouhamed Faye, Youssoupha Fall, Josh Nebo, Mathias Lessort.

La asignación es **blanda**: hay 126 de 1.765 casos (7 %) con una probabilidad máxima por debajo de 0,6, que son los jugadores frontera.

**Regla de nombres.** Un nombre solo afirma lo que miden las variables. Por eso no se usan:

- "3&D", porque no hay datos defensivos.
- "Poste", porque no hay datos de juego de espaldas.
- "Creador", porque no se miden las asistencias repartidas, solo que sus canastas no vienen de pase.
- Posiciones nominales ("alero", "base"), porque el rol de triple y aro incluye ala-pívots que abren el campo, como Willis o Juancho Hernangómez.

Revisado por un experto en estadística de baloncesto y validado por Sergio.


La app es **bilingüe**, con un selector ES/EN, y muestra siempre el nombre completo y la temporada, porque hay apellidos ambiguos.

**Limitaciones.**

- El % de asistidas solo existe en canastas anotadas.
- En los interiores, "no asistida" incluye los palmeos, así que no equivale a "autocreada".
- Los segundos de posesión apenas discriminan: van de 14,2 a 15,4 s según el rol.
- Independencia local: dentro de un rol, los bloques (zonas, asistidas, transición...) se tratan como independientes. Es una simplificación, y es la razón de que el BIC siga premiando más roles.
- El % de segunda oportunidad es en parte redundante con el % de tiros en el aro.

### 6.2 App bilingüe (D17, D18)

**Qué es.** Una app en Streamlit (`app/app.py`) que no entrena nada: lee ficheros precalculados de `app/data/` (unos 4,4 MB en total), generados por `scripts/build_app_data.py`. Tiene una barra lateral común (idioma, aviso del selector de tema (D19), temporada, rol, mínimo de tiros e interruptores D3) y 6 pestañas: mapa de tiros, ranking, ficha de jugador, roles, metodología y previsiones (esta última, reservada para la minifase siguiente). Todos los textos están en `app/i18n.py`, en español e inglés, y un test comprueba que los dos idiomas tienen las mismas claves.

**Probabilidad de cada tiro en la app.** Es la ya ajustada a su temporada (D11): $p_i^{\text{adj}} = \operatorname{expit}(\operatorname{logit} p_i + c_s)$, la misma que usa el PAx oficial. Así, en cada temporada, $\sum_i p_i^{\text{adj}} = \sum_i Y_i$.

**Mapas.** Hexágonos de lado $\ell$ (75 cm para un jugador, 50 cm para un equipo o un rol). Cada tiro se asigna al centro más cercano de dos retículas rectangulares de periodo $(\sqrt3\,\ell,\ 3\ell)$, la segunda desplazada $(\sqrt3\,\ell/2,\ 3\ell/2)$, que es exactamente su hexágono. En cada hexágono $h$: $n_h$, $\overline{xP}_h = \frac1{n_h}\sum_{i\in h} v_i p_i^{\text{adj}}$, puntos por tiro y la diferencia $\overline{\text{pts}}_h - \overline{xP}_h$. En el mapa de diferencias solo se pintan los hexágonos con $n_h \ge 3$.

**Percentiles (D18).** Para una métrica $m$ y un grupo de referencia $R$ (los jugadores de la temporada con al menos el mínimo de tiros, y por defecto solo los de su mismo rol principal), el percentil de rango medio es
$$\text{pct}_j = 100\left[\frac{\#\{k\in R: m_k < m_j\}}{|R|} + \frac12\,\frac{\#\{k\in R: m_k = m_j\}}{|R|}\right].$$
Las métricas son: % triples, % en la pintura (aro + zona), % media distancia, % triples de esquina, % canastas asistidas, tiros libres por tiro, xP por tiro y PAx_100 bayesiano. Las de estilo salen de la tabla de roles (todos los tiros); xP por tiro y PAx siguen los filtros D3.

**Aproximación de Laplace para los filtros D3 (D17).** Con todos los tiros, la app muestra el PAx oficial de PyMC (sección 4). Si se excluyen los tiros de bocina, de medio campo o de la basura, cambia la muestra y habría que volver a lanzar el MCMC, que tarda minutos por temporada. En su lugar, con los tiros filtrados:

1. Se recalcula $c_s$ (D11) con esos tiros.
2. Se fija $\tau$ en su media posterior oficial de esa temporada (entre 0,12 y 0,16).
3. Para cada jugador, la posterior de $\alpha_j$ se aproxima por una normal centrada en su moda:
$$\hat\alpha_j = \arg\max_\alpha \Big[\sum_{i\in j} \big(Y_i \log q_i + (1-Y_i)\log(1-q_i)\big) - \frac{\alpha^2}{2\tau^2}\Big],\quad q_i = \operatorname{expit}(z_i + \alpha),$$
$$s_j^{-2} = \sum_{i\in j} q_i(1-q_i)\Big|_{\hat\alpha_j} + \tau^{-2}.$$
La moda se busca con Newton, vectorizado para todos los jugadores a la vez.
4. $\text{PAx}_{100}(\alpha) = \frac{100}{n_j}\sum_{i\in j} v_i\big(\operatorname{expit}(z_i+\alpha) - \operatorname{expit}(z_i)\big)$ es creciente en $\alpha$. Por eso el intervalo del 90 % es exactamente $[\text{PAx}_{100}(\hat\alpha_j - 1{,}645\,s_j),\ \text{PAx}_{100}(\hat\alpha_j + 1{,}645\,s_j)]$ bajo la normal, y la media posterior se integra con Gauss-Hermite de 21 nodos.

Código: `src/elsq/approx.py`. Validación (`scripts/validate_approx.py`, `reports/app/validacion_aproximacion.json`), con todos los tiros y frente a PyMC, en los 1.765 jugador-temporada con al menos 100 tiros:

| Medida | Diferencia absoluta (puntos por 100 tiros) |
|---|---|
| PAx_100 bayesiano, media | 0,059 |
| PAx_100 bayesiano, percentil 99 | 0,215 |
| PAx_100 bayesiano, máxima | 0,336 |
| Extremo inferior del intervalo, media | 0,191 |
| Extremo superior del intervalo, media | 0,194 |

La correlación de Spearman entre los dos rankings es de al menos 0,9994 en todas las temporadas. Las 12 temporadas se calculan en unos 4 s.

**Limitaciones.** Fijar $\tau$ ignora su incertidumbre, que con unos 300 jugadores por temporada es pequeña. Laplace supone una posterior simétrica en $\alpha$, lo que explica que los intervalos difieran algo más que las medias (unas 0,19 frente a 0,06). Las variables de estilo y los roles no se recalculan con los filtros.

### 6.3 Fases siguientes

**Estudios aparte.** Hecho: la **"mano caliente"** (sección 6.8, D28 y D29), con la corrección del sesgo que Miller y Sanjurjo (2018) encontraron en el estudio clásico de Gilovich, Vallone y Tversky (1985). Pendientes: (1) los tiros de bocina y de medio campo (D3); (2) la temporada 2019-20, cortada por el COVID (D1).

**En la app, la comparación del jugador consigo mismo:** antes del partido se muestra el rango esperado (su media es casi trivial, porque coincide con su propio nivel); después del partido, el percentil en que cayó su actuación dentro de ese rango.

**Requisito de producto (18 dic 2026): previsión antes del partido y comparación después.** Antes de cada jornada de la 2026-27 se simula, para cada jugador, su acierto en el partido: se muestrean tiros de su distribución habitual (posición y contexto), se les asigna la probabilidad del GAM corregida con su talento estimado $\alpha_j$, y se repite 10.000 veces. Se guarda la previsión, con su media e intervalo del 80 %, *antes* del partido. Después del partido se compara con lo ocurrido. La previsión guardada no se puede recalcular a posteriori, para que la comparación sea honesta.

El asistente de scouting con LLM está en la sección 6.5 (D25).

### 6.4 Previsiones por jornada (D23)

**Objetivo.** Antes de cada jornada $R$ de la 2026-27, dar a cada jugador su rango normal de **puntos en tiros de campo** $X_j$ en el partido; después, decir en qué percentil de su propia distribución cayó lo ocurrido. Criterios C1-C6 aprobados por Sergio el 20 dic 2026.

**Historia disponible.** Solo $\mathcal H_R$ = todos los tiros y partidos anteriores a la jornada $R$ (temporadas previas, sin la 2019-20 por D1, y la 2026-27 hasta $R-1$). El GAM no se reentrena: es el entrenado con las temporadas de entrenamiento (`models/gam_full.pkl`, idéntico al de `compute_xp.py`; diferencia máxima de $p$ en los 22.918 tiros ya calculados: 0).

**Modelo generativo** (por jugador $j$, una simulación $b = 1, \dots, B$, con $B = 10.000$):

1. Volumen (C3): $N_b \sim \mathrm{Unif}\{n_{j,1}, \dots, n_{j,15}\}$, los tiros de campo de sus últimos 15 partidos jugados. "Jugado" = aparece en el play-by-play, así que entran los partidos con 0 tiros.
2. Tiros: $i_{b,1}, \dots, i_{b,N_b}$ con reemplazo de sus últimos 300 tiros; cada uno conserva su $z_i = \operatorname{logit} p_i$ del GAM.
3. Nivel de la liga: $c_R$ tal que $\sum \operatorname{expit}(z_i + c_R) = \sum Y_i$ en los últimos 20.000 tiros de $\mathcal H_R$ (como D11, pero solo con el pasado).
4. Talento (C2): $\alpha_b \sim N(m_j, s_j^2)$, la aproximación de Laplace (como D17) de la posterior de $\alpha_j$ con previa $N(0, \tau^2)$, $\tau$ = media posterior de PyMC en la 2025-26, usando sus tiros de la 2025-26 y de la 2026-27 hasta $R-1$.
5. $X_b = \sum_{k=1}^{N_b} v_{i_{b,k}} \, \mathbb 1\{U_{b,k} < \operatorname{expit}(z_{i_{b,k}} + c_R + \alpha_b)\}$.

Se guarda la función de probabilidad $\hat f_j(x)$, $x = 0, \dots, 90$. Rango del 80 % (C6): $[\ell_j, h_j]$ con $\ell_j = \min\{x : \hat F_j(x) \ge 0{,}1\}$ y $h_j = \min\{x : \hat F_j(x) \ge 0{,}9\}$.

**A quién (C4).** Jugadores con al menos 5 partidos y 30 tiros en la ventana, cuyo último equipo juega la jornada. La previsión supone que juega: si no aparece en el partido, se anula. No hay datos públicos estructurados de lesiones (la Euroliga publica un parte por jornada como noticia).

**Después del partido.**

- Percentil de rango medio: $\mathrm{pct}_j = 100\,[\hat F_j(x^{\mathrm{obs}} - 1) + \tfrac12 \hat f_j(x^{\mathrm{obs}})]$.
- Acierto con sus tiros reales: con los tiros que hizo de verdad, $\mathrm{xP}^{\mathrm{real}}_j = \sum_i v_i \, \mathbb E_\alpha[\operatorname{expit}(z_i + c_R + \alpha)]$ y el percentil de sus puntos en esa distribución (4.000 simulaciones). Separa el acierto del volumen.

**Evaluación.** PIT aleatorizado (para una variable discreta) $u = \hat F(x-1) + V \hat f(x)$, $V \sim \mathrm{Unif}(0,1)$, que debe ser uniforme; cobertura del rango; y CRPS discreto $\sum_k (\hat F(k) - \mathbb 1\{k \ge x\})^2$. Referencia sencilla: normal con la media y la desviación de sus puntos en esos mismos 15 partidos, rango $\bar x \pm 1{,}2816\,s$ truncado en 0 y CRPS normal en forma cerrada.

**Congelado.** `scripts/forecast.py freeze` se niega si la jornada ya ha empezado o faltan datos de la anterior, y nunca sobrescribe una previsión congelada. Cada fichero queda en `forecasts/E2026/R<nn>.parquet` con su fecha y SHA-256 en `forecasts/manifest.json`. Un workflow de GitHub Actions (`.github/workflows/previsiones.yml`, tres veces al día: 00:47, 07:17 y 14:17 UTC, D30) ejecuta `scripts/daily_update.py` (descarga, congela si la jornada empieza en menos de 36 h y evalúa) y lo sube al repositorio privado de GitHub: la fecha del commit es la prueba externa del congelado. Las jornadas 1-18 se **reconstruyen** con la misma regla de información y se marcan como tales.

**Resultados, jornadas 1-18 reconstruidas** (3.459 actuaciones de jugadores que jugaron; 146 de ellas con 0 tiros):

| | Modelo | Referencia |
| --- | --- | --- |
| Cobertura del rango del 80 % | 0,836 | 0,770 |
| Por debajo / por encima | 0,072 / 0,092 | 0,104 / 0,126 |
| Anchura media (puntos) | 10,70 | 10,73 |
| CRPS medio | 2,553 | 2,610 |

Diferencia de CRPS: $-0{,}057$ (error típico 0,008), un 2,2 % mejor. PIT del modelo por deciles: 478, 357, 306, 326, 307, 294, 329, 343, 336, 377 (lo uniforme serían 346): sobra masa en el decil más bajo, por actuaciones muy por debajo de lo normal (pocos minutos, faltas, partidos ya decididos). La referencia tiene forma de U más marcada (359 ... 436) y además se sale más del rango por arriba. La cobertura algo mayor que el 80 % nominal es en parte por ser una variable entera (el rango incluye sus extremos).

**Limitaciones.** Sin lesiones, minutos ni rival; el volumen no depende del contexto del partido; los tiros de las 15 últimas jornadas pueden incluir un cambio de equipo.

**En la app (D24).** Pestaña Previsiones con tres vistas: *Una jornada* (rangos de todos, tabla y reparto de un jugador), *Un jugador* (su rango jornada a jornada) y *¿Nos podemos fiar?* (cobertura por jornada; el PIT va plegado en «Detalles técnicos»). En una jornada jugada solo salen los que jugaron. Cada actuación se resume en dos percentiles: $\mathrm{pct}_j$ (puntos) y el de acierto con sus tiros reales, cada uno con una barra de rojo a gris a verde y un marcador en el percentil, y una palabra según el tramo: ≥ 90 «mucho mejor», ≥ 65 «mejor», (35, 65) «normal», (10, 35] «peor», ≤ 10 «mucho peor» que su partido típico.

**Barras de la tabla del ranking (D24).** Mismo dibujo, con el marcador en $q_j = 100\,(\mathrm{rango}_{\min}(x_j) - 1)/(n - 1)$, el porcentaje de los otros $n - 1$ jugadores de la tabla a los que supera, y la etiqueta «mejor que el $q_j$ %». El valor exacto solo aparece con «Mostrar margen de duda».

### 6.5 Asistente de scouting con LLM (D25)

**Arquitectura.** Pestaña 7 de la app (`app/scout.py`, sin Streamlit). Un modelo de lenguaje (Claude Opus 5.5, esfuerzo `low`) recibe la pregunta y **6 herramientas** con esquema JSON: `buscar_jugadores` (temporada, rol, zona, equipo, mínimos, orden), `ficha_jugador`, `cambios_entre_temporadas`, `trayectoria`, `equipos` y `previsiones_temporada`. El modelo solo elige herramienta y parámetros; Python las ejecuta sobre `app/data/` y `forecasts/` y le devuelve como mucho 15 filas. El modelo redacta la respuesta con esas filas y la app enseña debajo las tablas exactas consultadas. Tope: 6 rondas de herramientas por pregunta y `max_tokens` = 4.000. Se activa la *fallback* del servidor ante un rechazo (`fallbacks: "default"`). El historial que se reenvía son las últimas 4 preguntas y respuestas, solo texto.

**Zonas.** Las mismas fronteras que los roles (`src/elsq/style.py`): aro ($d < 125$ cm), pintura (aro y $|x| < 245$, $y < 422{,}5$), media (resto de dobles), y triples por ángulo $\theta = \operatorname{atan2}(x, y)$: esquina $|\theta| \ge 67{,}5°$, 45° entre $22{,}5°$ y $67{,}5°$ y frontal por debajo. Las dos esquinas se juntan.

**Diferencia en una zona y ajuste por la muestra.** Para el jugador $i$ con $n_i$ tiros en la zona, canastas $m_i$ y probabilidades $p_{ik}$ del GAM (ya ajustadas a su temporada, D11):

$$r_i = \frac{m_i - \sum_k p_{ik}}{n_i}, \qquad s_i^2 = \frac{\sum_k p_{ik}(1-p_{ik})}{n_i^2}, \qquad \hat\tau^2 = \max\Big(\widehat{\operatorname{Var}}(r_i) - \overline{s_i^2},\ 0\Big)$$

con $\hat\tau^2$ estimado por momentos entre los jugadores con $n_i \ge 20$ de esa zona y temporada. El valor que se ordena es el bayes empírico normal-normal $\tilde r_i = r_i\,\hat\tau^2/(\hat\tau^2 + s_i^2)$, en puntos por cada 100 tiros ($100 \cdot v \cdot \tilde r_i$, con $v$ el valor del tiro). Es la misma idea que D7, pero cerrada y al momento: no hace falta PyMC para cualquier combinación de zona y temporada.

| Zona (2025-26) | Jugadores | $\hat\tau$ (puntos de acierto) | Factor $\hat\tau^2/(\hat\tau^2+s^2)$ con unos 50 tiros |
|---|---|---|---|
| Aro | 304 | 2,95 % | 0,22 |
| Media | 289 | 4,86 % | 0,33 |
| Triple (todos) | 289 | 1,79 % | 0,06 |
| Esquina | 257 | 6,25 % | 0,45 |

Ejemplo: Sterling Brown (PAR, 2025-26) metió 28 de 51 triples de esquina, cuando lo normal eran 21,6. Eso son +37,6 puntos por cada 100 tiros sin ajustar y +16,9 ajustados.

**Limitaciones.**
- $\hat\tau$ de la esquina sale mayor que el de todos los triples. Lo más probable es ruido del estimador de momentos con muestras de 20-60 tiros, no que la esquina discrimine más. Por eso el ajuste en la esquina es más suave de lo que debería, y la app avisa por debajo de 50 tiros.
- La "calidad de sus tiros" del asistente usa todos los tiros: no le afectan los filtros D3 de la barra lateral.
- Las respuestas de ejemplo son fotos fijas, con su fecha. Las de la 2026-27 envejecen.
- El modelo de lenguaje puede elegir mal la búsqueda. Por eso se enseña siempre la tabla consultada, para poder comprobarlo.

**Coste y clave.** Cada visitante pega su propia clave de Anthropic. Como en toda app de Streamlit, lo que se escribe en la casilla viaja al servidor, y es el servidor quien llama a Anthropic: la clave no se queda en el navegador. Vive en `st.session_state` de esa sesión, en la memoria del servidor, y se pierde al cerrarla. La app no la escribe en disco, ni en el repositorio, ni en ningún registro: no hay `print` ni `logging` de la clave, y los errores que se enseñan son los de Anthropic, que no la incluyen. Lo que la app no controla es la infraestructura del alojamiento (Streamlit Community Cloud). Por eso la pestaña recomienda una clave creada solo para esto. Corregido el 22 dic 2026: el texto anterior decía que la clave "solo vive en esta pestaña del navegador", y no era exacto. Las 10 preguntas de ejemplo están en `app/data/asistente_ejemplos.json`. Para la primera versión (21 dic 2026) las redactó Claude (Opus 5.5) en la sesión de desarrollo, a petición de Sergio: lanzó con `scout.run_tool` las mismas búsquedas que haría el asistente, guardó sus resultados y escribió el texto siguiendo las reglas del system prompt. Así no costaron nada. `scripts/build_examples.py` las regenera con el asistente real y una clave. Un test comprueba que cada búsqueda guardada coincide con lo que devuelve hoy, salvo las de la temporada en curso, que cambian cada jornada. El coste estimado por pregunta, a 4 $ y 20 $ por millón de tokens de entrada y de salida, se enseña debajo de cada respuesta.

**Tests** (`tests/test_scout.py`, 15). Bucle con cliente simulado, errores de herramienta devueltos al modelo, tope de rondas, rechazo, historial, todas las herramientas con solo sus argumentos obligatorios, esquemas iguales a las firmas, zonas que suman el total, el ajuste nunca cambia el signo ni agranda la diferencia, columnas traducidas, sin siglas en los textos y la pestaña de punta a punta con AppTest.

### 6.6 Lanzamiento: repositorio público y datos (D26)

**Qué se publica.** Todo el repositorio, con su historial: código, documentación, resultados, previsiones y datos (`data/raw`, `data/processed`, `app/data`). El código va con licencia MIT (`LICENSE`); los datos quedan fuera de la licencia y el README lleva un aviso: pertenecen a Euroleague Basketball, el proyecto no tiene ánimo de lucro ni relación con la Euroliga, y se retiran si el titular lo pide.

**Por qué no se quitan los datos en bruto.** Que los datos se puedan consultar gratis no da permiso para redistribuirlos en bloque: la API no publica licencia y en la UE una base de datos tiene un derecho propio (Directiva 96/9/CE) aunque cada cifra sea pública. Pero quitar solo `data/raw` protege poco, porque `app/data/shots.parquet` ya lleva los 430.263 tiros con sus coordenadas, y hacerlo bien exigía un repositorio nuevo con el historial limpio y rehacer la tarea diaria (unas 3 horas). El riesgo que queda es una petición de retirada; si llega, se quitan los datos y se reescribe el historial.

**Hecho comprobado al preparar el lanzamiento.** Streamlit Community Cloud también despliega desde un repositorio privado (pide el permiso `repo` de GitHub y la app se hace pública en *Settings > Sharing*). En los cierres 06 y 07 se decía que hacía falta un repo público: era un error. Hacer público el repositorio es por el portfolio, no por la app.

**Revisión antes de publicar.** Los 25 commits de todas las ramas: sin claves (`sk-ant`, `ghp_`, `github_pat_`), contraseñas ni ficheros de secretos, autores solo con direcciones *noreply* y sin rutas personales.

### 6.7 Refresco diario de los datos de la app y despliegue (D27)

**Problema.** La tarea diaria (D23) añadía los partidos nuevos a `data/` y a las previsiones, pero `app/data` se quedaba como el 20 dic (174 partidos de la 2026-27). Los mapas, el ranking, las fichas y el asistente de la temporada en curso se iban quedando atrás.

**Qué hace ahora** (`scripts/refresh_app_data.py`, paso propio del workflow después de `scripts/daily_update.py`, con `continue-on-error` para que un fallo nunca impida subir una previsión congelada). Solo si `app/data` tiene menos partidos de la temporada que `shots_xp.parquet`:

1. Tabla de estilo de la temporada (sección 6.1), solo sus filas.
2. Roles de la temporada con el **modelo de roles congelado** `models/roles_dmm.pkl`: con los parámetros $\hat\theta$ de la mezcla ya ajustada, $r_{jk} = \pi_k f_k(x_j;\hat\theta_k) / \sum_l \pi_l f_l(x_j;\hat\theta_l)$, sin volver a ajustar por EM.
3. PAx bayesiano de la temporada con PyMC (sección 4), el mismo método que en el resto de temporadas: unos 70 s.
4. `app/data` con `scripts/build_app_data.py`.

El modelo congelado se obtuvo reajustando exactamente como `roles_final.py` (k = 5, 8 arranques, semilla 0) sobre la tabla de estilo con la que se calcularon los roles oficiales. Reproduce la asignación al 100 % y las probabilidades con diferencia máxima 0.

**Por qué congelar la mezcla** (frente a reajustarla cada día). Reajustar con cada jornada movería un poco las probabilidades de rol de las 11 temporadas cerradas y los perfiles de los roles, y en el peor caso podría intercambiar dos roles. Con el modelo fijo, la jornada nueva solo cambia la temporada en curso. El coste es que la 2026-27 deja de influir en la definición de los roles, que ya se apoyaba en 1.676 jugador-temporada de las temporadas cerradas.

**Primer refresco (21 dic 2026).** De 174 a 180 partidos: 431.044 tiros (407.345 de temporadas cerradas, sin cambios), 307 jugadores con PAx en la 2026-27 (antes 304) y 93 con rol (antes 89). De los 89 que ya tenían rol, el 96,6 % lo mantiene: cambian 3, todos casos frontera (probabilidad de su rol entre 0,47 y 0,68). Entran 4 al pasar de 100 tiros (por ejemplo, Rokas Jokubaitis, exterior autocreador, 0,99). Las temporadas cerradas quedan idénticas en roles, estilo y jugadores.

**Caché de la app.** En Streamlit Community Cloud, un push actualiza los ficheros sin reiniciar el proceso, así que las cachés en memoria (`lru_cache`) servirían datos viejos. `core.refresh_if_changed()` compara en cada ejecución la última modificación de `app/data` y `forecasts/` y vacía las cachés si ha cambiado. Hay un test.

**Despliegue.** `app/requirements.txt` con solo las dependencias de la app (Streamlit Cloud lo busca junto a `app/app.py` antes que en la raíz). La app ocupa unos 340 MB de memoria con todos los datos cargados, dentro del límite gratuito (2,7 GB). Pasos en `docs/despliegue_streamlit.md`. Publicada por Sergio el 21 dic 2026: https://euroleague-shot-quality-lab.streamlit.app.

### 6.8 Estudio de la mano caliente (D28)

**Este protocolo se escribió y se subió al repositorio antes de calcular el resultado con los datos reales.** Hasta entonces solo se habían hecho recuentos y simulaciones sin rachas.

**Pregunta.** Si un jugador viene de meter más de lo esperado en sus últimos tiros del partido, ¿tiene más probabilidad de meter el siguiente?

**Muestra.** Tiros de campo de 2015-16 a 2026-27 (hasta el 20 dic 2026), sin la 2019-20 (D1), y sin tiros de bocina, medio campo ni basura (D3, D4). Se ordenan por jugador y partido. Solo se analizan los tiros con al menos 3 anteriores en el mismo partido.

**Cómo de caliente viene.** Con $Y_i$ el acierto y $p_i$ la probabilidad del GAM que no ha visto esa temporada, ajustada a su media (D11):

$$S_i = \sum_{k=1}^{3} (Y_{i-k} - p_{i-k})$$

Son las canastas de más sobre lo esperado en sus 3 tiros anteriores.

**Hipótesis nula exacta.** Si $\operatorname{logit} P(Y_i = 1) = a_{jg} + \operatorname{logit} p_i$, con un nivel $a_{jg}$ propio de cada jugador $j$ en cada partido $g$, entonces, dado el número de canastas $K_{jg}$ del partido, el orden no depende de $a_{jg}$:

$$P(\mathbf Y = \mathbf y \mid K_{jg} = k) = \frac{\prod_i w_i^{y_i}}{e_k(\mathbf w)}, \qquad w_i = \frac{p_i}{1-p_i}$$

donde $e_k$ es el polinomio simétrico elemental. Se barajan así los aciertos dentro de cada partido. Esto quita a la vez lo bueno que es el jugador, cómo tiene el día y el sesgo de Miller y Sanjurjo.

**Medida principal.** Pendiente $b$ de $Y_i - p_i$ sobre $S_i$, menos su media bajo la nula. Se lee como puntos de acierto por cada canasta de más en los 3 últimos tiros. El p-valor es bilateral, con 2.000 barajados; el intervalo del 95 % sale de un bootstrap por jugadores. **Solo esta medida decide si hay mano caliente.** Para darle tamaño se simulan partidos con un efecto conocido y se busca cuál produce lo observado (calibración).

**Medidas secundarias, fijadas también de antemano.**

1. Diferencia de acierto entre venir de 3 aciertos y de 3 fallos, corregida igual.
2. Variantes: memoria de 1, 2 y 5 tiros; solo triples; sin tiros de segunda oportunidad; por temporada; y con $p_i$ corregido por lo bueno que es el jugador en cada tipo de tiro (aro, resto de dos, triple), calculado sin ese partido.
3. Conducta tras la racha: dificultad del tiro siguiente (con $p_i$ como respuesta) y parte de los 5 siguientes tiros de su equipo que lanza él, sin contar los que siguen a un rebote ofensivo.
4. Por jugador: pendiente de su carrera con shrinkage normal-normal, solo con al menos 300 tiros analizables.
5. "Tener el día": si los partidos de un jugador varían más de lo que explica el azar. La medida principal no puede verlo, porque descuenta el nivel de cada partido.

**Límite.** No hay datos de la defensa. Si al que está en racha lo defienden mejor, el efecto medido es menor que el real.

#### Resultado del protocolo y por qué no se da por bueno

Muestra: 382.497 tiros, 64.671 actuaciones de jugador en partido y 206.494 tiros analizados (`reports/hot_hand/resultados.json`).

| Medida con barajado (puntos de acierto por canasta de más) | Corregida | IC 95 % | p |
|---|---|---|---|
| **Principal** | +0,18 | [0,01; 0,36] | 0,043 |
| Ajustando el nivel por tipo de tiro | +0,16 | [−0,04; 0,34] | 0,093 |
| Sin tiros de segunda oportunidad | +0,11 | [−0,10; 0,34] | 0,28 |
| Memoria de 1 / 2 / 5 tiros | +0,07 / +0,04 / +0,30 | | 0,62 / 0,74 / 0,003 |
| Solo triples | +0,73 | [0,35; 1,13] | 0,002 |
| Tras 3 aciertos menos tras 3 fallos | +0,84 | [0,15; 1,52] | 0,007 |

Leído al pie de la letra, el protocolo daría una mano caliente muy pequeña ($p = 0{,}043$). **No es válido.** El barajado supone que el número de tiros $N_{jg}$ del jugador en el partido no depende de sus aciertos, y sí depende: por cada canasta de más en sus 3 últimos tiros, el logit de que ese tiro sea el último baja 0,21 (0,37 en los triples). Quien empieza metiendo sigue tirando. Los partidos con muchos tiros tienen entonces aciertos acumulados al principio, y barajarlos los reparte por todo el partido. En partidos simulados sin racha que imitan esa conducta, el barajado inventa un efecto de +0,07 ± 0,01 en todos los tiros y de +0,30 ± 0,03 en los triples (media ± error típico).

#### Corrección (D29): medida directa

Se decidió **después** de ver el resultado anterior. Con $\tilde p_i$ el xP ajustado al nivel del jugador en cada tipo de tiro (aro, resto de dos, triple), estimado sin ese partido y con shrinkage, se toma la pendiente de $Y_i - \tilde p_i$ sobre $\tilde S_i$ **sin barajar**. Si no hay racha, $E[Y_i - p_i \mid \text{pasado}] = 0$ sea cual sea la regla con la que el jugador decide seguir tirando, así que $N_{jg}$ deja de importar. Queda un resto positivo, porque el nivel del jugador se estima con error. Ese resto se mide con 60 temporadas completas simuladas sin racha, con la conducta de tiro observada (`scripts/hot_hand_checks.py`, `reports/hot_hand/comprobaciones.json`).

| Medida directa, memoria de 3 tiros | Observada | Sin racha | Diferencia | z |
|---|---|---|---|---|
| Todos los tiros | +0,35 | +0,17 | +0,19 ± 0,13 | 1,5 |
| Solo triples | −0,35 | +0,23 | −0,58 ± 0,30 | −1,9 |

Pasado a acierto real con partidos simulados de efecto conocido: **+0,19 puntos por canasta de más, IC 95 % [−0,06; +0,43]**, en todos los tiros, y −0,56 [−1,14; +0,01] en los triples. Con memorias de 1, 2 y 5 tiros, $z$ vale 1,0, 0,6 y 1,9 en todos los tiros, y −1,7, −1,6 y −2,7 en los triples.

Tras 3 aciertos frente a tras 3 fallos se observa −0,8 puntos, cuando sin racha saldría +0,4 ± 0,4. No hay subida tampoco ahí.

**Conclusión.** No hay prueba de mano caliente en el acierto. Si existe, su efecto medio es probablemente menor de medio punto por cada canasta de más (matices en la revisión crítica, más abajo).

#### Conducta tras la racha

Con $\tilde S_i$ y comparando al jugador con su media de la temporada (IC por bootstrap de jugadores), por cada canasta de más en sus 3 últimos tiros:

| Qué cambia | Media | Cambio | IC 95 % |
|---|---|---|---|
| Parte de los 5 siguientes tiros de su equipo que lanza él | 15,5 % | +1,39 puntos | [1,26; 1,53] |
| Acierto esperado de su siguiente tiro | 47,1 % | −1,06 puntos | [−1,17; −0,96] |
| Lo mismo, sin tiros de segunda oportunidad | 46,7 % | −0,99 puntos | [−1,09; −0,89] |

#### Por jugador y "tener el día"

- **Por jugador:** en los 218 con al menos 300 tiros analizables, la desviación típica de los $z$ es 1,02; si no hubiera diferencias entre jugadores sería 1. No se identifican "jugadores de rachas". Esta parte usa el barajado, así que su media arrastra el sesgo descrito.
- **Tener el día:** la variación entre partidos equivale a $\sigma = 0{,}09$ en logit, IC 95 % [0,03; 0,13], unos 2 puntos de acierto; frente a las simulaciones, $z = 1{,}7$. Tampoco es concluyente. Si fuera real, explicaría por sí sola la diferencia de +0,19 ($z$ bajaría de 1,5 a 0,1).

**Límites.** Las conclusiones dependen del xP, que no ve la defensa: el −1,06 puede ser elección del jugador o mejor marcaje. Que lance más incluye que el entrenador lo mantenga en pista. La simulación imita la conducta media, no la de cada jugador.

#### Revisión crítica de la medida directa

Tres revisiones independientes, pedidas por Sergio, intentaron refutar la medida: una del método estadístico, otra de los datos y del xP, y un cálculo hecho desde cero con otro método. Lo principal se volvió a calcular con código propio (`scripts/hot_hand_robustness.py`, `reports/hot_hand/robustez.json`). Todo esto es posterior al resultado, así que es **exploratorio**.

**Referencia sin simular.** En lugar de temporadas simuladas, $\tilde S$ se toma de otro partido del mismo jugador y temporada, sin usar ninguno de los dos partidos para su nivel. Recoge el nivel mal estimado, pero no una racha. El **ajuste por partido** añade a $p$ lo que comparten los demás jugadores de los dos equipos, por tipo de tiro.

| Diferencia (± error típico) | Todos | Tiros de dos | Triples |
|---|---|---|---|
| D29, con simulaciones | +0,19 ± 0,13 | | −0,58 ± 0,30 |
| Referencia de otros partidos | +0,14 ± 0,14 | +0,68 ± 0,19 | −0,37 ± 0,29 |
| Más ajuste por temporada y partido | +0,02 ± 0,13 | +0,46 ± 0,19 | −0,41 ± 0,27 |
| Cálculo desde cero (IC 95 %) | +0,04 [−0,18; +0,26] | | −0,75 [−1,17; −0,32] |

El cálculo desde cero deja fuera la 2026-27 y usa todos los tiros con al menos uno anterior.

**Fallas encontradas.**

1. **La media esconde signos opuestos.** Los tiros de dos salen positivos ($z = 2{,}4$ con todos los ajustes) y los triples negativos. En los de dos, los tiros antiguos del partido pesan casi como los recientes, lo que se parece más a un buen día, un emparejamiento favorable o un xP incompleto que a una racha. No se interpreta el signo de ninguno de los dos: en triples depende del método (el barajado da positivo y la medida directa negativo), y la simulación no reproduce bien esa discrepancia.
2. **Efecto del partido.** Los aciertos de jugadores distintos del mismo partido están relacionados, también entre rivales: $\sigma$ de 0,37 en logit en el aro, 0,20 en el resto de dos y 0,12 en triples. Puede ser la forma de anotar las coordenadas en cada pabellón. La simulación de D29 no lo incluía, y al ajustarlo la diferencia global pasa de +0,14 a +0,02.
3. **La referencia simulada (+0,17) es algo baja.** Con niveles relacionados entre tipos de tiro sube a +0,24. El +0,19 está, por tanto, más cerca del límite alto que del centro.
4. **La cota de medio punto es condicional.** Vale para el efecto medio y neto, si el xP recoge bien la dificultad. Una defensa no observada que explicara un 1-2 % más de la varianza llevaría el límite superior a 0,55-0,65 (ilustración, no estimación). Un estado de racha intermitente, que la suma de 3 tiros mide mal, puede existir con esa misma media.
5. **"Tener el día" no se puede separar de la racha** con esta medida: dentro del IC de su $\sigma$ [0,03; 0,13], el $z$ de la diferencia va de +1,3 a −1,5.
6. **"Lanza más tras la racha" es sobre todo "lanza más tras meter el último tiro":** +3,65 puntos por el último tiro, +0,54 por el anterior y +0,01 por el de antes. Parte se debe a que sigue en pista.
7. **Coordenadas en el aro.** Los tiros anotados a menos de 25 cm entran el 95,6 % de las veces. Si parte es que las canastas se anotan más cerca, el xP sabe algo del resultado y taparía racha. Promediando esos tiros, la diferencia sube a +0,26.
8. **Errata.** El protocolo dice que $p$ está ajustada a la media de su temporada (D11), pero D28 y D29 se calcularon sin ese ajuste. Con él, la pendiente cambia menos de 0,02 puntos.

**Lo que aguantó.** El orden de los tiros, el marcador previo, la regla de parada, el error típico (0,126 en la simulación frente a 0,126-0,128 en un bootstrap por jugador, partido o jugador-partido), el paso a puntos reales, los $\tau$ y el propio rechazo del barajado. Los tiros libres, que no tienen defensor, tampoco mejoran tras meter: −0,08 puntos [−0,44; +0,26].

**Sensibilidad.** Con un 80 % de potencia se detectaría un efecto de unos 0,35 puntos en todos los tiros y de unos 0,8 en los triples.

**Conclusión revisada.** En conjunto no hay prueba de mano caliente, y el efecto medio es probablemente menor de medio punto por canasta de más. No se puede descartar una racha intermitente ni una que la defensa compense.

## 7. Registro de decisiones

Cada decisión dice qué se hace y por qué. Fecha: 18 dic 2026, salvo D17 a D25 (20 dic 2026) y D26-D27 (21 dic 2026).

| Id | Decisión | Criterio |
| --- | --- | --- |
| D1 | Temporadas del modelo principal: 2015-16 a 2025-26, **sin la 2019-20**. La 2019-20 se analiza en un estudio aparte. | La 2019-20 se suspendió en la jornada 28 por el COVID y no tuvo playoffs ni Final Four: su muestra y su contexto no son comparables. |
| D2 | Los tiros taponados cuentan como fallos ($Y_i = 0$) en todas las temporadas. | Para el atacante, un tapón es un tiro que no entra. Así 2015-16 (código propio) y 2024-25 (código mezclado) se miden igual. |
| D3 | Los tiros desde el medio campo o más lejos ($y_i > 1242{,}5$ cm, zona J) y los lanzados en los últimos 3 s del cuarto se **marcan** con `is_heave` y `is_buzzer`, no se borran. Entran en un estudio aparte y en la app y las tablas habrá interruptores para incluirlos o excluirlos. | Son tiros forzados por el reloj, con acierto muy bajo (3,6 % en zona J en 2024-25), y su calidad no depende de la decisión del jugador. Mezclarlos sin control penaliza a quien asume esos tiros por el equipo. |
| D4 | Se marca `is_garbage` si quedan menos de 5 minutos y $|\Delta_i| > 20$ puntos. No se excluye. | Con el partido decidido cambian la defensa y las rotaciones. Marcarlo permite medir el efecto sin perder datos. |
| D5 | Transición: tiro en menos de 8 s desde la recuperación del balón. | En baloncesto FIBA, 8 s es el límite para pasar el medio campo: un tiro antes de ese límite casi siempre llega antes de que la defensa esté organizada. |
| D6 | Validación temporal en tres bloques: **entrenamiento** 2015-16 a 2024-25 (sin 2019-20); **validación** 2025-26, que se usa para elegir el modelo (D8); **test** 2026-27, en curso, que ningún paso toca hasta el final y se actualiza con cada jornada. | Simula el uso real: el modelo predice una temporada que no ha visto. Como la 2025-26 sirve para elegir modelo, ya no es del todo "virgen"; la 2026-27 es la única estimación honesta del rendimiento final. |
| D7 | Ranking con shrinkage bayesiano. Se muestran por defecto los jugadores con al menos 100 tiros de campo en la temporada, y el mínimo se puede ajustar en la app. El cálculo usa a todos los jugadores. | La Euroliga no publica un mínimo oficial. Como referencia, Basketball-Reference exige 5 canastas por partido y el 50 % de los partidos para el ranking de % de tiro de campo, unos 170 intentos en 34 jornadas ([requisitos](https://www.basketball-reference.com/international/leaders/requirements.html)). Ese umbral sirve para porcentajes brutos; con shrinkage, el ruido de las muestras pequeñas ya está corregido, así que el mínimo solo decide qué se enseña. |
| D8 | Se comparan tres modelos en el test 2025-26: logística con splines, GAM logístico y LightGBM, con log-loss, Brier y calibración. Si el GAM queda a menos de un 1 % de log-loss del mejor, el modelo oficial es el GAM. | El GAM, $\operatorname{logit}(p) = \beta_0 + f_1(d) + f_2(\theta) + f_3(d,\theta) + \boldsymbol\beta^\top \mathbf{z}$, es interpretable (cada $f$ se dibuja) y está bien calibrado por construcción. El boosting solo se prefiere si mejora de forma clara. |
| D9 | Se usan tres métodos de Monte Carlo: simulación de la nula para separar talento de suerte, bootstrap por partidos para comparar modelos y MCMC para el modelo jerárquico. La simulación de partidos se hizo después, en las previsiones por jornada (D23). | Convierten afirmaciones como "tira mejor de lo esperado" o "el GAM es casi igual de bueno" en afirmaciones con una probabilidad o un intervalo detrás. Ver sección 5. |
| D10 | El suavizado del GAM se elige con la regla "el $\lambda$ más grande cuya log-loss en la prueba interna esté a menos de un 0,05 % de la mejor". | Diferencias de log-loss de ese tamaño no tienen importancia práctica, y en cambio el exceso de flexibilidad produce mapas con artefactos que no tienen sentido físico. Es la misma idea que la regla de "un error estándar" de la validación cruzada: ante un empate práctico, el modelo más simple. |
| D11 | El PAx se mide frente a la media de **la misma temporada**: a la probabilidad del GAM se le suma en escala logit una constante $c_s$ por temporada tal que $\sum_{i \in s} \operatorname{expit}(\operatorname{logit} p_i + c_s) = \sum_{i \in s} Y_i$. | El nivel de acierto de la liga cambia entre temporadas por factores ajenos a los jugadores (balón, arbitraje, estilo, anotación). En la 2024-25 la liga anotó +2,5 puntos por cada 100 tiros sobre lo esperado, y en la 2019-20 −2,0. Sin el ajuste, dos jugadores idénticos y medios saldrían separados por 4,5 puntos por cada 100 tiros, y los rankings históricos se llenarían de jugadores de las temporadas "buenas". |
| D12 | Los rankings se filtran por **rol de juego** obtenido con clustering de perfiles de tiro (fase siguiente), no por posición nominal. El PAx se calcula siempre frente a toda la liga. | La API no trae posiciones, y el rol según cómo juega cada uno describe mejor el estilo y la selección de tiro que una etiqueta fija. El cálculo frente a toda la liga es robusto porque el xP ya compara cada tiro con su mismo tipo de tiro. Decidido por Sergio. |
| D13 | Lados de la pista **como los ve el atacante**: $x < 0$ es la derecha del atacante y $x > 0$, su izquierda. En el mapa, la derecha del lector es la izquierda del atacante. | Es la convención "de médico": el lado se nombra desde el jugador, no desde quien mira la imagen. Así "esquina derecha" significa lo mismo para un jugador y para un entrenador. Decidido por Sergio. |
| D14 | *(Sustituida por D16.)* Se probó un prior de liga antes del CLR, $p_{jz} = (n_{jz} + a q_z)/(N_j + a)$, con $\hat a = 17$ por Bayes empírico, en lugar de 0,5 tiros por zona. | El 0,5 creaba un rol artificial de "0 triples". El prior de liga lo corregía, pero el método seguía siendo poco estable (ver D16). |
| D15 | *(Sustituida por D16.)* Con CLR, PCA y GMM se eligieron 4 roles. Se mantienen los criterios de nombre: solo describen lo que se mide, en español e inglés, y la app tiene un selector de idioma. | BIC y estabilidad coincidían en 4 con $\hat a = 17$, pero el ARI en el peor 10 % era de solo 0,47. |
| D16 | **Roles oficiales: mezcla de recuentos con 5 roles.** Se modelan las zonas con Dirichlet-multinomial, las asistidas, la transición y las segundas oportunidades con beta-binomial, los tiros libres con binomial negativa y la posesión con una normal, y se ajusta por EM. Los 5 roles son exterior autocreador, especialista del triple, tirador de triple y aro, interior con tiro y pívot finalizador. | Modela los datos tal como son: los ceros no necesitan tratamiento y cada jugador pesa según su muestra. Es mucho más estable que el GMM (ARI de 0,85 de media y 0,80 en el peor 10 %, frente a 0,75 y 0,47). $k = 5$ es el codo de la mejora fuera de muestra y el máximo de estabilidad en el peor caso. Decidido por Sergio. |
| D17 | Con los filtros D3 cambiados, la app recalcula el PAx bayesiano con una **aproximación de Laplace** ($\tau$ fijo en su media posterior, posterior normal de cada $\alpha_j$) y lo marca como "aproximado". Con todos los tiros muestra el PAx oficial de PyMC. | Volver a lanzar el MCMC con cada clic tarda minutos, y precalcular las 8 combinaciones en 12 temporadas lleva horas. Frente a PyMC, la aproximación difiere en 0,06 puntos por 100 tiros de media (0,34 como máximo) y ordena igual (Spearman ≥ 0,9994). Decidido por Sergio. |
| D18 | **Diseño de la app v1:** Streamlit y Plotly; textos ES/EN en un único fichero de traducciones; percentiles por defecto frente a su mismo rol, con interruptor para compararlos con toda la liga; descripción de cada rol en la barra lateral, la ficha y la pestaña de roles; solo en local hasta publicar el repositorio. Las previsiones antes de cada jornada y la comparación del jugador consigo mismo van en una minifase aparte. | Streamlit reutiliza el código Python del proyecto. Comparar el % de triples de un pívot con el de un tirador no informa, por eso el percentil es frente a su rol. Las previsiones necesitan descarga automática y una previsión congelada con fecha, así que se hacen aparte para hacerlas bien. Decidido por Sergio (con un mockup previo). |
| D19 | **Idioma y tema con mecanismos estándar.** Idioma: selector en la barra lateral y guardado en la URL (`?lang=`); añadir un idioma es añadir una entrada en `app/i18n.py`. Tema: el selector nativo de Streamlit (menú ⋮: Sistema / Claro / Oscuro), activado definiendo `[theme.light]` y `[theme.dark]` en `.streamlit/config.toml`, con un aviso en la barra lateral que indica dónde está. Por defecto sigue al sistema operativo. | Es lo más fácil de mantener: no usa código propio ni detalles internos de Streamlit. Streamlit no ofrece una opción oficial para "oscuro por defecto con selector": fijar `[theme] base = "dark"` esconde el selector, y un interruptor propio exigía escribir en una clave interna de `localStorage` y fijar la versión de Streamlit. Se probó y se descartó por frágil. Pedido por Sergio ("el más escalable y fácil de mantener"). |
| D20 | **Textos para un usuario que sabe de baloncesto, no de estadística.** Guía rápida plegable arriba (cómo leer xP, PAx, ajustado, intervalo, percentil y los colores de los mapas), un icono "?" con una frase en cada cifra y columna, y fuera de la interfaz los códigos D-n, "Laplace" y "bayesiano" (pasa a llamarse "ajustado"), que quedan solo en la pestaña Metodología. Un test lo comprueba. | Se explica cómo leer cada número, no cómo se calcula. La jerga interna no le sirve a ese usuario y asusta en la primera pantalla. Se descartó un LEEME.txt de instalación: solo serviría para repartir la carpeta. Decidido por Sergio. |
| D21 | **Gráficos para leer sin saber estadística.** Cada gráfico lleva como título una pregunta de baloncesto y debajo una línea de "cómo leerlo"; verde es mejor de lo normal y rojo, peor. En el ranking, barras con la cifra (el margen de duda queda oculto tras un interruptor) y la tabla debajo. En la ficha, el rol en una frase con "perfil claro" o "a caballo entre dos roles"; percentiles de 0 a 100 con la media marcada y el texto "mejor que el X %"; evolución con zona verde y zona roja; el rol de cada temporada escrito en la barra. En los mapas, la escala de color dice "poco valioso / muy valioso" y "anota menos / anota más". | Sergio no entendía los gráficos de intervalos ni los de probabilidades. Se enseña lo que significa cada gráfico, no cómo se calcula, y la incertidumbre sigue disponible para quien la busque. Pedido por Sergio. |
| D22 | **Rediseño visual v2.** Cada gráfico en una tarjeta con su pregunta y su "cómo leerlo"; un estilo común para todos (fondo transparente, válido en claro y en oscuro); acento azul en el tema para que el rojo signifique solo "peor"; 4 tarjetas de cifras con la diferencia frente a la media de la liga. Cambios de tipo de gráfico: el margen de duda del ranking pasa a ser una franja; los percentiles, un punto sobre un carril de 0 a 100, separados en "cómo tira" (estilo, en gris: ni bueno ni malo) y "qué tal le sale" (verde o rojo); la evolución, barras verdes o rojas por temporada; el rol por temporada, una línea de tiempo con una fila por rol; los roles, barras apiladas de pintura, media distancia y triple. El centro de la escala del mapa de diferencias pasa a gris para que no se confunda con la pista blanca. | Sergio pidió más orden y estética, y que se cambiara el tipo de gráfico donde hiciera falta. Separar estilo y resultado evita pintar de verde algo que no es mejor ni peor, como tirar más triples. Hecho con un agente de diseño a petición de Sergio. |
| D23 | **Previsiones por jornada (C1-C6).** Puntos en tiros de campo (sin libres); nivel del jugador con las temporadas previas y la actual hasta la jornada anterior, con previa jerárquica; nº de tiros de uno de sus últimos 15 partidos y tiros de sus últimos 300; jugadores con ≥ 5 partidos y ≥ 30 tiros, condicionado a que juegue; rango del 80 % con 10.000 simulaciones; congelado por una tarea diaria en GitHub Actions dentro del repositorio privado; jornadas 1-18 reconstruidas y marcadas. | Solo usa lo sabido antes del partido; el GAM no se reentrena con el test. Los libres fallados no están en los datos. Remuestrear partidos reales recoge la variación de minutos que una Poisson subestima. El 80 % deja fuera 1 de cada 5 y así se aprende algo de cada jornada. La fecha del commit prueba el congelado sin depender del PC de Sergio ni de su uso de Claude. Decidido por Sergio. |
| D24 | **Pestaña de previsiones y lenguaje común en toda la app.** Tres vistas (una jornada, un jugador, ¿nos podemos fiar?); cada actuación con dos barras de rojo a verde con marcador (puntos y puntería) y una palabra frente a «su partido típico»; en la tabla del ranking, barras iguales con «mejor que el X %» de la tabla; en toda la interfaz, «calidad de sus tiros» y «puntos de más por cada 100 tiros» en lugar de xP y PAx (las siglas solo en Metodología, que lo avisa); el detalle de los colores de los mapas en un desplegable de Ayuda. | El usuario final sabe de baloncesto, no de estadística. Una barra con marcador se lee sin leyenda, y un porcentaje lo entiende cualquiera; el número en bruto (1,02 puntos por tiro) no dice nada sin referencia. Descartado: barras de un solo color e iconos sueltos. Pedido y aprobado por Sergio, frase a frase. |
| D25 | **Asistente de scouting con LLM.** Pestaña nueva en la que Claude Opus 5.5 (esfuerzo bajo) traduce la pregunta a 6 búsquedas fijas sobre los datos de la app. Python las ejecuta y el modelo redacta la respuesta solo con esos resultados; debajo se enseñan las tablas consultadas. Para el público hay 10 preguntas de ejemplo con la respuesta guardada (gratis) y preguntas libres con la clave del propio visitante, que el servidor usa solo durante su sesión y no guarda. En una zona, la diferencia se ajusta por la muestra con bayes empírico normal-normal. Sin siglas en las respuestas (D24). | El modelo no ve ni calcula los datos, así que no puede inventarse una cifra, y cada cifra se puede comprobar en la tabla. Sergio no quiere pagar las consultas de los visitantes, y se descartó una versión de pago (cobros, cuentas y datos de la Euroliga que no son suyos). El ajuste cerrado sigue la idea de D7 sin necesitar PyMC para cada combinación de zona y temporada. Las 10 respuestas de ejemplo las redactó Claude con las mismas búsquedas. Decidido por Sergio (modelo, clave, alcance y ajuste por zona, este último tras verlo explicado con el ejemplo de Sterling Brown). |
| D26 | **Repositorio público con los datos dentro.** Se publica el repositorio entero, con su historial y los datos, más un aviso en el README (los datos son de Euroleague Basketball, uso sin ánimo de lucro, se retiran si lo piden) y licencia MIT solo para el código. | Quitar solo `data/raw` no protege casi nada, porque la app ya lleva cada tiro con sus coordenadas, y obligaba a un repositorio nuevo y a rehacer la tarea diaria. El riesgo es una petición de retirada, poco probable en un proyecto sin ánimo de lucro, y tiene arreglo. Decidido por Sergio el 21 dic 2026, con la recomendación de Claude. |
| D27 | **Datos de la app al día cada jornada.** La tarea diaria refresca la temporada en curso en `app/data`: estilo, roles con el modelo de roles congelado (`models/roles_dmm.pkl`), PAx bayesiano con PyMC y datos de la app. La app vacía sus cachés cuando cambian los ficheros. | Congelar la mezcla deja intactas las temporadas cerradas y los perfiles de los roles; reajustarla cada día los movería. El PAx sigue siendo el oficial (PyMC), no una aproximación. El modelo congelado reproduce exactamente los roles oficiales. Propuesto y hecho por Claude el 21 dic 2026, mientras Sergio dormía y con su encargo de seguir; pendiente de su visto bueno. |
| D28 | **Estudio de la mano caliente.** "Venir caliente" = canastas de más sobre lo esperado en los 3 tiros anteriores del partido; se compara al jugador consigo mismo, barajando sus aciertos dentro del partido según la dificultad; todas las temporadas menos la 2019-20, sin bocina, medio campo ni basura; primero la liga y, por jugador, solo con shrinkage. | Meter 3 triples difíciles no es lo mismo que 3 bandejas. Barajar dentro del partido corrige el sesgo de Miller y Sanjurjo y no confunde racha con talento. El método se fijó antes de ver el resultado. Los 4 criterios los propuso Claude; el detalle estadístico de 6.8 también. Criterios decididos por Sergio el 22 dic 2026. |
| D29 | **La mano caliente se juzga con la medida directa, no con el barajado de D28.** Se compara el acierto con el esperado según el nivel del jugador, estimado sin ese partido, y con temporadas simuladas sin racha que imitan su conducta de tiro. | El barajado supone que el número de tiros del partido no depende de los aciertos, y sí depende: inventa un efecto de +0,07 (todos) y +0,30 (triples). Se cambió después de ver el resultado, y el del protocolo original se publica también. Propuesto por Claude y, tras la revisión crítica, aprobado por Sergio el 22 dic 2026. |
| D30 | **Tres ejecuciones diarias de la tarea de previsiones** (00:47, 07:17 y 14:17 UTC) en lugar de una a las 10:17. Si solo cambia la hora de `ultima_ejecucion.json`, no se sube nada. | Los datos de la Euroliga se llenan en directo y están completos minutos después del final (el último partido acaba hacia las 21:45 UTC), pero GitHub retrasó la ejecución programada 7-9 horas el 21 y el 22 dic. Con tres intentos repartidos, los partidos de la noche entran como pronto de madrugada y casi seguro antes de la tarde. Cada pasada dura ~1 minuto; la congelación (< 36 h antes) no cambia. Pedido por Sergio (23 dic). |
| D31 | **Vistas de una jornada y de un jugador: los extremos del rango cuentan como fuera** (la de un jugador, aprobada después el mismo día). Verde si $x \ge h_j$, rojo si $x \le \ell_j$, salvo $x = \ell_j = 0$ (gris); las cifras de la jornada siguen el mismo criterio. La cobertura de «¿Nos podemos fiar?» y las cifras publicadas siguen contando los extremos como dentro, y la app lo explica. La media prevista sale junto a lo anotado en la tabla y en el tooltip; el rombo de la media se quita en las jornadas jugadas. | Con puntos enteros muchos partidos caen justo en el borde, y Sergio quiere verlos marcados. Hacer 0 con un rango que empieza en 0 es lo normal. El rombo casi siempre cae entre el 38 % y el 52 % del rango y no aportaba. Decidido por Sergio (23 dic). |
| D32 | **El estado de una jornada se decide por equipo.** Un equipo ha terminado si su partido está entre los jugados (`data/raw/games_E<S>.parquet`) y ya hay resultados suyos en la evaluación. Cada jugador queda como jugado (tiene resultado), pendiente (su equipo no ha terminado) o no jugó (su equipo terminó y él no tiene resultado; no se enseña). La jornada es "por jugar", "en juego" o "jugada" según hayan terminado ninguno, algunos o todos los equipos con previsión. Los porcentajes solo cuentan a los que ya jugaron. | Antes bastaba un resultado para dar la jornada entera por jugada: los equipos que aún no habían jugado salían con 0 jugadores y "nan %" (visto en la J20 con el Real Madrid). No basta con mirar los resultados del equipo, porque un jugador que cambia de equipo tras congelar conserva el antiguo en la previsión (Jared Butler, de RED a HTA). Solo cambia la pantalla: ni las previsiones congeladas ni la evaluación se tocan. Visto por Sergio, propuesto por Claude y aprobado por Sergio (29 dic). |
