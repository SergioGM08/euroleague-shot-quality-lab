# El proyecto explicado en sencillo

Este documento acompaña a la [metodología](metodologia.md), que tiene las fórmulas. Aquí cada paso se cuenta en lenguaje llano y con la misma estructura:

- **Qué hicimos.**
- **Por qué así** (y frente a qué alternativa).
- **Qué esperábamos.**
- **Qué salió.**
- **Ejemplo.**

Los códigos D1, D2... remiten al registro de decisiones de la metodología (sección 7).

---

## 1. La pregunta del proyecto

**Qué hicimos.** Medir cuánto vale cada tiro de la Euroliga antes de saber si entra. Lo llamamos **xP** (puntos esperados): la probabilidad de que entre multiplicada por lo que vale.

**Por qué así.** El porcentaje de tiro clásico mezcla dos cosas: *qué tiros eliges* y *cuántos de ellos metes*. Un pívot que solo machaca tiene un 70 % y un escolta que tira triples, un 40 %, pero eso no dice quién lo hace mejor. El xP separa las dos cosas.

**Ejemplo.** Un triple de esquina entra el 45 % de las veces: vale 0,45 × 3 = **1,35 puntos**. Un tiro de 4,5 m entra el 38 %: vale 0,38 × 2 = **0,77**. Aunque entre menos, el triple de esquina vale casi el doble.

---

## 2. Los datos

**Qué hicimos.** Descargar 12 temporadas (de 2015-16 a la 2026-27 en curso) de la API pública de la Euroliga: cada tiro con sus coordenadas y cada jugada del partido (play-by-play). En total, 430.263 tiros de campo de 3.473 partidos.

**Por qué así.** Descargamos partido a partido, guardando cada uno por separado, en vez de temporadas enteras de golpe. Si la conexión se corta, al relanzar solo se piden los partidos que faltan. Antes de usar una temporada, se comprueba que están todos sus partidos.

**Qué esperábamos.** Algún partido perdido.

**Qué salió.** Están todos menos uno (Khimki-Efes, 2018-19), que viene vacío en la propia API. Se documenta y se excluye.

### La trampa escondida en los datos (fuga de información)

**Qué encontramos.** Los datos traen marcas de "contraataque", "segunda oportunidad" y "tras pérdida". Parecían perfectas para el modelo, pero **solo aparecen en las canastas**: cuando la marca vale 1, el tiro entró el 99,9 % de las veces.

**Por qué importa.** Si el modelo las usara, aprendería "si hay marca, entra", algo que solo se sabe *después* del tiro. Daría resultados espectaculares en el papel e inútiles en la práctica.

**Qué hicimos.** No usarlas, y reconstruir ese contexto nosotros a partir de la secuencia de jugadas (sección 3). Lo mismo con las asistencias, que también solo existen en canastas.

---

## 3. El contexto de cada tiro

**Qué hicimos.** Recorrer cada partido jugada a jugada y, para cada tiro, averiguar cómo empezó la posesión (rebote defensivo, robo, canasta rival...) y cuántos segundos han pasado.

**Por qué así.** Un mismo tiro desde el mismo sitio no es igual en un contraataque que tras 20 segundos de ataque estático.

**Qué esperábamos.** Que nuestra reconstrucción coincidiera con las marcas oficiales en las canastas, que es donde las oficiales sí son fiables.

**Qué salió.**

| Lo que reconstruimos | Coincide con la marca oficial |
| --- | --- |
| Segunda oportunidad | 99,7 % |
| Tras pérdida | 97,4 % |
| Transición (< 8 s) | 92,2 % |

La transición coincide menos porque la marca oficial solo cuenta contraataques claros, y nuestra regla de 8 s (D5) también incluye ataques rápidos. No es un error, sino una definición más amplia.

**Ejemplo del truco de validación.** Las marcas oficiales no sirven para predecir, por la fuga, pero sí para *comprobar*: en las canastas dicen la verdad, así que son un buen examen para nuestra reconstrucción.

---

## 4. El primer modelo y la forma de evaluarlo

**Qué hicimos.** Entrenar con 2015-16 a 2024-25, elegir modelo con la 2025-26 y guardar la 2026-27, en curso, como examen final que nadie toca (D6).

**Por qué así, y no mezclando partidos al azar.** Así se simula el uso real: predecir una temporada que el modelo no ha visto. Mezclando al azar, el modelo vería partidos de octubre y de mayo de la misma temporada y parecería mejor de lo que es.

**Cómo se mide** (tres medidas, cada una para una pregunta):

- **Log-loss:** ¿qué modelo es mejor? Castiga mucho el exceso de confianza. Si dice 95 % y falla, el castigo es enorme.
- **Brier:** lo mismo, en una escala más intuitiva. Si las dos coinciden, la conclusión es sólida.
- **Calibración:** ¿dónde falla? Si el modelo dice "62 %", ¿entra de verdad el 62 % de esos tiros?

**Ejemplo de calibración.** En la 2025-26 hubo 2.286 tiros a los que la primera versión daba un 62 %, y entraron el 58,8 %. Se pasaba de optimista en tiros cerca del aro. El modelo final lo corrige.

**Qué salió.**

| Modelo | Log-loss | Mejora |
| --- | --- | --- |
| % medio de cada zona (lo más simple) | 0,6442 | referencia |
| Logística (posición y contexto) | 0,6307 | 2,1 % |

**Por qué parece poca mejora.** El baloncesto tiene mucho azar que ningún modelo puede quitar: un tiro del 50 % es una moneda al aire. Por eso se comparan mejoras relativas entre modelos.

---

## 5. Elegir el modelo: GAM frente a LightGBM

**Qué hicimos.** Comparar tres modelos: la logística, un **GAM** (curvas suaves que se pueden dibujar) y **LightGBM** (cientos de árboles de decisión, más potente pero una caja negra).

**Por qué no quedarnos con el más preciso sin más.** Para un xP que se va a explicar y publicar, entender el modelo vale mucho. Regla fijada *antes* de ver resultados (D8): si el GAM queda a menos de un 1 % del mejor, nos quedamos con el GAM.

**Cómo saber si una diferencia es real** (bootstrap por partidos, D9). Se rehace la comparación 1.000 veces, sorteando cada vez qué partidos entran. Si en casi todas gana el mismo, la diferencia es real. Se sortean partidos y no tiros sueltos porque los tiros de un mismo partido se parecen entre sí (mismo rival, mismo ritmo).

**Qué salió.** LightGBM es mejor de verdad, pero solo en un **0,25 %** (intervalo del 0,17 % al 0,33 %). Muy por debajo del 1 %, así que **el modelo oficial es el GAM**.

**Un ajuste que decidimos (D10).** Con la máxima flexibilidad, el mapa del GAM salía con "anillos": el acierto subía y bajaba cada metro, algo que no pasa en la realidad. Elegimos un suavizado algo más rígido que solo empeora la puntuación un 0,05 %. Es como elegir una regla un poco más rígida para dibujar una curva por puntos con ruido.

**Qué dice el mapa.**

| Tiro | Puntos esperados |
| --- | --- |
| Junto al aro | 1,79 |
| Triple de esquina | 1,35 |
| Triple frontal | 1,21 |
| Media distancia (4,5 m) | 0,77 |

El tiro de media distancia es el peor del baloncesto: retrocediendo 3 metros, hasta el triple, el tiro vale un 60 % más.

**Examen final (2026-27, que nadie había tocado).** El GAM mejora al modelo por zonas un 2,5 %, lo mismo que en la validación. El modelo generaliza.

---

## 6. Los jugadores: puntos sobre lo esperado (PAx)

**Qué es el PAx.** Puntos que metió un jugador menos los xP de sus tiros. Si sus tiros "valían" 100 puntos y metió 110, su PAx es +10.

**Con quién se compara.** Con un jugador medio de la liga **de esa misma temporada** haciendo exactamente esos tiros (D11). No consigo mismo ni con otras temporadas.

**Por qué con la misma temporada.** El nivel de la liga cambia de un año a otro por cosas ajenas a los jugadores (balón, arbitraje, estilo). En la 2024-25 la liga entera anotó +2,5 puntos por cada 100 tiros sobre lo esperado, y en la 2019-20, −2,0. Sin el ajuste, dos jugadores idénticos saldrían separados 4,5 puntos solo por la temporada.

**Por qué no usar el xP "de entrenamiento".** El xP de cada temporada lo calcula un modelo que **no ha visto esa temporada**. Si no, el modelo ya conocería esos tiros y el PAx saldría artificialmente cerca de cero.

---

## 7. El shrinkage: no creerse los datos con poca muestra

**Qué hicimos.** Un modelo bayesiano jerárquico que acerca cada jugador a la media según los tiros que tenga: con pocos, mucho; con muchos, poco.

**Por qué, frente a usar el dato bruto.** Con pocos tiros, la suerte domina. Ejemplo inventado: 10 tiros con +0,60 por tiro no prueban nada; 400 tiros con +0,10, sí.

**Qué esperábamos.** Que el shrinkage predijera mejor el futuro que el dato bruto.

**Qué salió** (al predecir el PAx de la temporada siguiente, 983 casos):

| Si predices con... | Error |
| --- | --- |
| El PAx bruto del año anterior | 11,8 |
| "Todos son medios" (cero) | 10,7 |
| **El PAx con shrinkage** | **9,9** |

**La lección:** creerse el dato bruto es *peor que no saber nada*. Solo el shrinkage bate a las dos opciones.

**Ejemplo real.** Alec Peters hizo +23,7 por cada 100 tiros en la 2025-26. Con shrinkage se queda en +13,2. Sigue siendo el primero del ranking, pero con una cifra creíble.

### Selección frente a conversión

- **Dónde tira** un jugador se repite mucho de un año a otro (correlación 0,83). Es casi una huella dactilar.
- **Cuánto mete** sobre lo esperado se repite poco (0,36). De lo que se separa de la media este año, el siguiente suele conservar algo más de un tercio. El resto era suerte.

---

## 8. ¿Talento o suerte? Por qué el ranking no usa el p-valor

**Qué hicimos.** Para cada jugador, simular 10.000 temporadas en las que tirase como un jugador medio y ver con qué frecuencia la suerte sola igualaría su resultado real. Esa frecuencia es el **p-valor**.

**El problema de comparar a muchos a la vez.** Con 200 jugadores, por puro azar unos 10 salen con p < 0,05. Es como lanzar 200 monedas: alguna sacará 8 caras de 10 sin estar trucada. Se corrige con el método de Benjamini-Hochberg, que pide más evidencia cuanto más jugadores se comparan.

**Qué esperábamos.** Encontrar un grupo claro de "tiradores de élite demostrados".

**Qué salió.** En la 2025-26, 28 jugadores tienen p < 0,05, cuando el azar daría unos 10: **hay talento real**. Pero tras la corrección **solo 3 lo demuestran con una sola temporada**.

> **Por qué el ranking usa el shrinkage con su intervalo y no el p-valor.**
>
> El p-valor responde a "¿puedo descartar que sea suerte?". Con una temporada casi nunca se puede, así que el ranking quedaría casi vacío o lleno de falsos positivos. Además, un p-valor pequeño puede venir de una ventaja pequeña con muchos tiros, y no dice *cuánto* mejor es el jugador.
>
> El shrinkage responde a "¿cuál es mi mejor estimación de su nivel y con qué incertidumbre?". Siempre da una cifra útil para ordenar y un intervalo que dice cuánto fiarse. Además, es lo que mejor predice la temporada siguiente (sección 7).
>
> Ejemplo: Elijah Bryant tiene +12,1 con un intervalo del 90 % de [+4,8, +19,7]. Casi seguro es mejor que la media (más del 99 % de probabilidad posterior), aunque no pase la corrección de Benjamini-Hochberg. El ranking lo coloca bien. El p-valor solo diría "no concluyente".

---

## 9. Lo que el modelo no ve (limitación honesta)

El modelo no sabe dónde está el defensor. Por eso el PAx mide "conversión **más** todo lo que el modelo no ve". En la práctica, quien hace tiros difíciles tiende a salir positivo y quien hace tiros fáciles, negativo. Parte es real (los buenos creadores se ganan esos tiros), y parte se debe a que un triple de un especialista suele estar menos defendido de lo que el modelo supone.

---

## 10. Los roles de juego: agrupar a los jugadores por cómo tiran

**Qué hicimos.** Agrupamos a cada jugador-temporada con al menos 100 tiros según su **estilo**, no según si mete o falla. Usamos 13 rasgos:

- Desde qué zonas tira (8 zonas, con los lados vistos por el atacante, D13).
- Qué parte de sus canastas son asistidas.
- Cuántos tiros libres provoca.
- Cuánto tira en transición y en segunda oportunidad.
- Cuánto tarda en tirar dentro de la posesión.

Un modelo de mezcla busca grupos "naturales" y da a cada jugador una probabilidad de pertenecer a cada uno.

**Por qué así, y no por posición.** La API no trae posiciones, y además dos "aleros" pueden jugar de formas muy distintas. El rol según cómo juega cada uno es lo que de verdad sirve para comparar (D12).

**Primer intento y su problema (D14 y D15, descartados).** Primero convertimos el reparto por zonas en logaritmos y usamos un algoritmo para datos continuos (GMM). El logaritmo de 0 no existe, así que sumamos medio tiro a cada zona, y eso creaba un efecto raro. Para el modelo, un pívot con 0 triples y otro con 3 triples en 130 tiros eran muy distintos, porque log(0,5) y log(3,5) están lejos. Salía un rol artificial de "0 triples", y Lessort cambiaba de rol según la temporada.

Lo corregimos con shrinkage: sumamos 17 tiros de "jugador medio de la liga", una cifra que eligen los datos por Bayes empírico. Aun así, los roles eran poco estables: al remuestrear, en el peor 10 % de los casos solo se repetían a medias (0,47).

**Método final (D16): modelar los recuentos tal como son.** En vez de transformar los datos para que encajen en un algoritmo, usamos un modelo hecho para recuentos. Cada rol es una "receta" de tiros:

- Cómo reparte sus tiros por zonas: Dirichlet-multinomial.
- Qué parte de sus canastas son asistidas, y cuánto tira en transición y en segunda oportunidad: beta-binomial.
- Cuántos tiros libres provoca: binomial negativa.
- Cuánto tarda en tirar: normal.

El algoritmo (EM) busca las 5 recetas que mejor explican a todos los jugadores, y da a cada uno la probabilidad de seguir cada receta.

**Por qué así, frente al primer intento.**

- Un 0 no es un problema: 0 triples es simplemente un recuento.
- Pesa más quien tira más. Un 0 % de triples en 100 tiros puede ser mala suerte de un tirador ocasional; en 500 tiros, no.
- Es mucho más estable: 0,85 de media y 0,80 en el peor 10 %, frente a 0,75 y 0,47 del primer intento.

**Cuántos roles.** Los criterios automáticos (BIC y predicción de jugadores no vistos) siguen mejorando hasta 9 roles. Con tantos datos, cualquier matiz real "puntúa", así que por sí solos no deciden. Elegimos 5 por dos razones:

- A partir de 5, cada rol extra mejora menos de la mitad que el anterior: es el codo.
- Con 5 los roles son más estables en el peor caso. Con 6 se rompen al remuestrear (0,56).

**Qué esperábamos.** Unos 3 tipos de exterior y 2 de interior.

**Qué salió.** 3 exteriores y 2 interiores:

| Rol | Inglés | En una frase | Ejemplos (temporadas 23-27) |
| --- | --- | --- | --- |
| Exterior autocreador | Self-creator | Se fabrica su tiro: solo el 33 % de sus canastas vienen de pase (la liga, 54 %), y es el que más tira de media distancia. | Mike James, Baldwin, Hifi, Okobo |
| Especialista del triple | Three-point specialist | El 63 % de sus tiros son triples (la liga, 39 %), y provoca pocos tiros libres. | Obst, Blatt, Bertāns, Belinelli |
| Tirador de triple y aro | 3-and-rim | Recibe y finaliza: 65 % de canastas asistidas, triples (muchos de esquina) y aro, casi sin media distancia. | Ouattara, Willis, Giedraitis, Delow |
| Interior con tiro | Stretch big | Juega cerca del aro, pero 1 de cada 5 tiros es triple y mantiene la media distancia. | Veselý, Davies, Theis, Ibaka |
| Pívot finalizador | Rim finisher | Casi todo en la pintura (90 %), sin triple, muchos tiros libres y segundas oportunidades. | Faye, Fall, Nebo, Lessort |

**Por qué estos nombres.** Un nombre solo puede decir lo que medimos:

- "3&D" (triple y defensa) no vale, porque no medimos defensa.
- "Pívot de poste" no vale, porque no medimos juego de espaldas.
- "Creador" sugiere que reparte asistencias, y eso tampoco lo medimos.

La app tendrá los nombres en español y en inglés.

**Ejemplo.** Juancho Hernangómez es ala-pívot, pero en la 2025-26 sale como "tirador de triple y aro" porque juega así: recibe fuera y tira, o finaliza en el aro. Por eso no usamos la palabra "alero". Hay 126 jugador-temporada (un 7 %) a caballo entre dos roles. La app lo enseña como un reparto de probabilidades en lugar de forzar una etiqueta.

---

## 11. La app: enseñar todo esto sin fórmulas

**Qué hicimos.** Una app con selector de idioma (español o inglés) y seis pestañas:

- Mapa de tiros de un jugador o un equipo.
- Ranking.
- Ficha de jugador, con su rol y sus percentiles.
- Roles, con lo que significa cada uno.
- Metodología.
- Previsiones, que llegará en la minifase siguiente.

La app no entrena ningún modelo, solo lee resultados ya calculados, así que va rápida.

**Por qué así (frente a qué alternativa).**

- **Streamlit, no una web en JavaScript.** Streamlit reutiliza el código Python del proyecto. La web habría quedado más fina, pero habría costado el doble y nos obligaba a repetir la lógica en otro lenguaje.
- **Percentiles frente a su rol, no frente a toda la liga.** Decir que un pívot está en el percentil 5 de triples no dice nada. Lo que interesa es cómo se compara con los otros pívots. Hay un interruptor para ver toda la liga.
- **Aproximación con los filtros cambiados.** Los interruptores de tiros de bocina, medio campo y basura cambian la muestra. Volver a lanzar el modelo bayesiano oficial tarda minutos por temporada. En su lugar, la app usa una aproximación (Laplace) que da la respuesta al momento, y lo avisa con un cartel.

**Qué esperábamos.** Que la aproximación quedara muy cerca del modelo oficial, porque cada jugador tiene cientos de tiros, y con tanta muestra la incertidumbre de su talento tiene forma de campana.

**Qué salió.** Con todos los tiros, la aproximación se separa del PAx oficial en **0,06 puntos por cada 100 tiros** de media, y como mucho en 0,34. El orden del ranking es prácticamente el mismo: una correlación de rangos de al menos 0,9994. Las 12 temporadas se recalculan en unos 4 segundos.

**Ejemplo.** Carsen Edwards, 2025-26, con 571 tiros. Su PAx_100 bayesiano oficial es −7,36, con un intervalo del 90 % de [−14,17; −0,57], y la aproximación da −7,34 [−14,16; −0,41]. Si quitamos sus 5 tiros de bocina y de medio campo, pasa a −7,63 [−14,48; −0,67]. Esos tiros apenas le cambian el balance. En la ficha aparece como exterior autocreador al 99 %, en el percentil 6 de PAx dentro de su rol y en el 63 de xP por tiro: elige tiros algo mejores que la media de su rol, pero los convierte peor.

---

## 12. Las previsiones por jornada

**Qué hicimos.** Antes de cada jornada, para cada jugador, simulamos su próximo partido 10.000 veces. En cada simulación elegimos cuántos tiros hace (copiando uno de sus últimos 15 partidos), de dónde y en qué situación (copiando tiros de sus últimos 300) y si entra cada uno (con la probabilidad del modelo, corregida con su acierto propio). Así sale su **rango normal de puntos en tiros de campo**: el 80 % central de las simulaciones. La previsión se guarda con fecha y huella antes del partido. Después, miramos en qué percentil de su propio rango cayó lo que hizo.

**Por qué así (frente a qué alternativa).**

- **Puntos en tiros de campo, no puntos totales.** Los datos solo traen los tiros libres anotados, no los fallados, así que no se pueden modelar con honestidad.
- **Copiar partidos reales, no una fórmula.** Una distribución de Poisson para el número de tiros se queda corta: los minutos cambian mucho de un partido a otro (faltas, rotaciones, partidos decididos). Copiar sus partidos recientes recoge esa variación tal cual.
- **Su nivel con lo sabido hasta ese día.** Usamos la temporada anterior y lo jugado esta temporada hasta la jornada anterior, con el mismo freno de siempre a quien tira poco. El modelo de tiro no se vuelve a entrenar.
- **Frente a sí mismo.** El rango es el de ese jugador, no el de la liga: un percentil 90 de un suplente y uno de una estrella significan lo mismo, "mucho mejor de lo que suele hacer".
- **Congelado en GitHub.** Una tarea automática de GitHub (GitHub Actions, gratis y sin depender de nadie) descarga los partidos cada día, congela la jornada siguiente cuando faltan menos de 36 horas y lo sube al repositorio. La fecha del commit demuestra que la previsión es anterior al partido, y no hace falta tener el PC encendido.

**Qué esperábamos.** Que el 80 % de las actuaciones cayeran dentro del rango, y que ganáramos a una referencia sencilla (su media de los últimos 15 partidos, más o menos su variación habitual), aunque por poco: en un solo partido manda el azar.

**Qué salió** (jornadas 1-18, reconstruidas con solo los datos anteriores a cada una; 3.459 actuaciones):

| | Nuestro modelo | Referencia |
| --- | --- | --- |
| Dentro del rango | 83,6 % | 77,0 % |
| Por debajo / por encima | 7,2 % / 9,2 % | 10,4 % / 12,6 % |
| Anchura del rango | 10,7 puntos | 10,7 puntos |
| Error de la distribución (CRPS) | 2,55 | 2,61 |

Con rangos igual de anchos, el nuestro acierta más y falla por igual por arriba y por abajo; la referencia se queda corta sobre todo por arriba. Lo que más se le escapa al modelo son las noches muy malas (pocos minutos, problemas de faltas). Al ser puntos enteros, el rango cubre algo más del 80 %.

**Ejemplo.** Kendrick Nunn (Panathinaikos), jornada 18. Antes del partido: entre **7 y 21 puntos** en tiros de campo, con 13,7 de media; suele hacer 11,6 tiros. Hizo **12 puntos**: percentil 39, un partido normal. Pero solo lanzó 9 tiros, y con esos 9 lo esperable eran 8,7 puntos: con lo que tiró, acertó en el percentil 83. Es decir, tiró poco, pero lo que tiró lo metió bien.

### La pestaña de previsiones y el lenguaje de la app (D24)

**Qué hicimos.** En la app, la pestaña Previsiones tiene tres vistas: una jornada entera, un jugador a lo largo de la temporada y "¿nos podemos fiar?", que enseña jornada a jornada cuántos cayeron dentro de su rango. Cada actuación se resume con dos barras que van del rojo (peor) al verde (mejor), con una bolita donde cayó: una para los **puntos** y otra para la **puntería**, siempre frente a **su partido típico**. Aprovechamos para quitar las siglas de toda la app: donde ponía xP ahora pone "calidad de sus tiros", y donde ponía PAx, "puntos de más por cada 100 tiros".

**Por qué así (frente a qué alternativa).** Un número suelto (un percentil 83, un 1,02 por tiro) obliga a saber qué es lo normal. Una barra con colores y una bolita se entiende sin leer nada. En el ranking, la bolita dice "mejor que el 16 %" de la tabla, porque un porcentaje lo entiende cualquiera. Probamos barras de un solo color e iconos, y se leían peor.

**Qué esperábamos.** Que alguien que sabe de baloncesto, pero no de estadística, pudiera leer la app sin ayuda.

**Qué salió.** Sergio la revisó pestaña por pestaña y pidió aclarar cada frase que no se entendía. El detalle de los colores de los mapas pasó a un desplegable de Ayuda para no cargar las tarjetas.

**Ejemplo.** Gabriel Deck en la 2025-26: calidad de sus tiros "mejor que el 16 %" (elige tiros difíciles) y puntos de más "mejor que el 99 %" (+11,2 cada 100 tiros). Es decir, se complica la vida, pero los mete como casi nadie.

---

### Las jornadas a medias (D32)

**Qué hicimos.** Una jornada se juega en dos o más días. Ahora la app mira equipo por equipo: quien ya jugó sale con su resultado y quien no, con su previsión pendiente. Mientras falte algún partido, la jornada pone "en juego".

**Por qué así (frente a qué alternativa).** Antes, con un solo partido terminado la app daba por jugada la jornada entera y escondía a todos los demás. Mirar solo si hay resultados de un equipo tampoco vale: si un jugador cambia de equipo después de congelar la previsión, su equipo antiguo parecería haber jugado. Por eso se mira la lista de partidos terminados.

**Qué esperábamos.** Que los equipos sin jugar volvieran a verse sin tocar ninguna previsión congelada.

**Qué salió.** Eso mismo. En la jornada 20, con 2 partidos con resultado de 10, salen 40 jugadores con su punto y 228 con su previsión pendiente.

**Ejemplo.** El 29 de diciembre el Real Madrid salía con "0 jugadores" y "nan %" antes de tener resultado. Ahora se ven sus 15 previsiones.

---

## 13. El asistente de scouting

**Qué hicimos.** Una pestaña nueva, "Asistente", en la que se pregunta con palabras normales, por ejemplo *"búscame un tirador de esquina que meta más de lo esperado"*. Un modelo de lenguaje (Claude Opus 5.5) convierte la pregunta en una búsqueda sobre nuestros datos: temporada, rol, zona y mínimo de tiros. La app hace la búsqueda y el modelo explica el resultado en 3 a 6 frases. Debajo se ve la tabla exacta que ha consultado.

**Por qué así (frente a qué alternativa).**
- **Frente a darle los datos al modelo y que conteste.** Así podría inventarse una cifra o equivocarse al calcular. Con el diseño elegido, el modelo solo decide *qué* buscar: los números los calcula Python y se pueden comprobar en la tabla.
- **Frente a pagar yo las consultas o hacer una versión de pago.** Sergio no quiere gastos por cada visitante, y cobrar exigiría cuentas, pagos y vender datos de la Euroliga que no son nuestros. Por eso hay 10 preguntas de ejemplo con la respuesta guardada, que se ven gratis, y quien quiera preguntar lo que sea pega su propia clave. La clave pasa por el servidor de la app, que la usa solo para llamar a Anthropic mientras dura la sesión, y no se guarda en ningún fichero ni registro. (Al principio pusimos que "solo vivía en la pestaña del navegador", pero no era exacto: en Streamlit todo lo que se escribe llega al servidor.)
- **En una zona concreta, la diferencia se ajusta por la muestra.** Con 30 o 50 tiros desde la esquina, meter 5 de más puede ser pura racha. El ajuste acerca a 0 la diferencia de quien tira poco, igual que hace el ranking general (sección 7). La diferencia es que aquí la cuenta es una fórmula directa, que se calcula al momento para cualquier zona y temporada.

**Qué esperábamos.** Que bastaran una o dos búsquedas por pregunta y que el ajuste cambiara bastante el orden de las zonas con pocos tiros.

**Qué salió.**
- Las 6 búsquedas tardan menos de 1 segundo en total, y los 15 tests pasan con un modelo simulado.
- El ajuste encoge mucho en los triples en general: con unos 50 tiros conserva solo el 6 % de la diferencia, porque entre tiradores de la Euroliga el acierto real varía poco frente al azar de 50 tiros.
- En la esquina conserva el 45 % y en el aro el 22 %. Que la esquina conserve más que los triples en general seguramente es ruido de la estimación, así que la app avisa cuando hay menos de 50 tiros.
- Sergio lo probó con su clave y funcionó bien a la primera.
- Las 10 respuestas de ejemplo las redactó Claude durante el desarrollo, con las mismas búsquedas que hace el asistente. Así no costaron nada y cada cifra sale de las tablas guardadas. Si hace falta, se pueden regenerar con `scripts/build_examples.py`.

**Ejemplo.** Sterling Brown (PAR, 2025-26) metió 28 de 51 triples de esquina, cuando lo normal con esos tiros eran unos 22. Sin ajustar son 37,6 puntos de más por cada 100 tiros de esquina. Ajustado, 16,9: sigue siendo el primero, pero con una cifra más creíble. En el conjunto de sus tiros está en la media (mejor que el 45 %). En cambio, Tarik Biberovic (ULK) acierta más de lo esperado en la esquina y también en el total (mejor que el 89 %).

## 14. El lanzamiento: hacer público el repositorio

**Qué hicimos.** El repositorio pasa a ser público, con el código, los resultados, las previsiones y también los datos de la Euroliga. El README lleva un aviso: los datos son de la Euroliga, el proyecto no tiene ánimo de lucro, y se retiran si lo pide su dueño. El código lleva licencia MIT, que deja reutilizarlo citando al autor; los datos no entran en esa licencia.

**Por qué así (frente a qué alternativa).**
- **Frente a publicar sin los datos en bruto.** Que algo se pueda ver gratis en internet no quiere decir que se pueda copiar entero y repartirlo: en la UE, una base de datos tiene protección propia aunque cada número suelto sea público. Pero la app ya lleva cada tiro con su posición, así que quitar solo los ficheros en bruto apenas cambiaba nada, y costaba unas 3 horas (un repositorio nuevo y otra forma de guardar la tarea diaria).
- **Lo que sí cambia de verdad** es el aviso: deja claro de quién son los datos y que se quitan si lo piden.

**Qué esperábamos.** Que hiciera falta el repositorio público para poder publicar la app.

**Qué salió.** No hacía falta: Streamlit Community Cloud también publica apps desde un repositorio privado. Lo habíamos dicho mal en los cierres anteriores y queda corregido. Hacerlo público sirve para que quien vea el post pueda leer el código.

**Ejemplo.** Si mañana la Euroliga pidiera retirar los datos, se borrarían `data/` y `app/data/` del repositorio y de su historial, y la app pasaría a leer sus datos de un sitio privado. El código y la metodología seguirían públicos.

## 15. Los datos de la app, al día cada jornada

**Qué hicimos.** Cada mañana, después de descargar los partidos nuevos y congelar la previsión, la tarea automática actualiza también lo que enseña la app de la temporada en curso: los tiros, el ranking, las fichas y los roles. Antes solo se actualizaban las previsiones.

**Por qué así (frente a qué alternativa).**
- **Los roles se calculan con el modelo ya ajustado, sin reajustarlo.** El modelo de roles aprendió de unas 1.700 temporadas de jugadores. Si se reajustara cada día, cada jornada nueva movería un poco los roles de jugadores de hace diez años. Con el modelo fijo, a cada jugador de este año se le pregunta "¿a qué rol te pareces más?" con los mismos 5 roles de siempre.
- **El ranking usa el mismo cálculo bayesiano (PyMC) que el resto de temporadas,** no una aproximación. Tarda poco más de un minuto.
- **La app se entera sola.** Cuando llegan ficheros nuevos, vuelve a leerlos sin tener que reiniciarla.

**Qué esperábamos.** Que los roles de este año cambiaran poco al añadir 6 partidos.

**Qué salió.** Se pasó de 174 a 180 partidos. Hay 93 jugadores de este año con rol (antes 89), y de los 89 que ya lo tenían, el 96,6 % sigue en el mismo. Las temporadas anteriores no cambian ni una cifra.

**Ejemplo.** Rokas Jokubaitis (MUN) no tenía rol porque no llegaba a 100 tiros. Con los partidos nuevos llega justo a 100, y la app ya lo pone como exterior autocreador, con una probabilidad del 99 %. De los 3 que cambian de rol, los 3 eran casos frontera (probabilidad entre 0,47 y 0,68), como Dario Saric.

## 16. La mano caliente: ¿existen las rachas?

**Qué hicimos.** Miramos si un jugador que viene de meter más de lo esperado en sus 3 últimos tiros del partido tiene más probabilidad de meter el siguiente. "Más de lo esperado" cuenta la dificultad: meter 3 triples difíciles calienta más que meter 3 bandejas.

**Por qué así (frente a qué alternativa).**
- **Frente a comparar "tras acierto" con "tras fallo".** Esa cuenta engaña: en partidos simulados sin ninguna racha, con 8 tiros o más, sale 11 puntos peor tras acierto, solo por la forma de contar.
- **Escribimos el método antes de mirar el resultado**, para no elegir la cuenta que más nos gustara.
- **Y aun así hubo que corregirlo.** El plan era barajar los aciertos de cada jugador dentro del partido y ver si los reales se salían de lo normal. Pero barajar supone que el jugador habría tirado lo mismo metiendo o fallando, y no es verdad: quien empieza metiendo sigue tirando. Eso hacía aparecer rachas donde no las hay. Lo cambiamos por una comparación sin barajar, contra temporadas simuladas sin rachas en las que los jugadores también tiran más cuando meten.

**Qué esperábamos.** Un efecto pequeño, de uno o dos puntos, o ninguno.

**Qué salió.**
- **No hay prueba de mano caliente.** Cada canasta de más en los 3 últimos tiros cambia el acierto del siguiente en +0,19 puntos, con un margen de −0,06 a +0,43. Puede ser cero y, si existe, de media es probablemente menos de medio punto.
- **En los triples, tampoco.** El método original daba una racha clara; al corregirlo, desaparece.
- **El jugador sí cambia.** Por cada canasta de más lanza 1,4 puntos más de los siguientes tiros de su equipo (lo normal es un 15,5 %), sobre todo por haber metido el último, y su siguiente tiro es más difícil: 1,1 puntos menos de acierto esperado.
- **No encontramos "jugadores de rachas".** Las diferencias entre los 218 con más tiros son las que daría el azar.

**Ejemplo.** Doncic, en sus temporadas de Euroliga, sale en bruto entre los que más "se calientan": +4,5 puntos por canasta de más. Pero son solo 320 tiros, con un error de ±2,4. Al ajustarlo por la muestra se queda en +0,2, como casi todos.

**La revisión.** Tres revisores independientes intentaron tumbar el resultado. La conclusión general aguanta: otro cálculo hecho desde cero da +0,04. Pero salieron matices:
- La media junta dos cosas opuestas. En los tiros de dos sale un poco de efecto positivo (+0,46) y en los triples negativo (−0,41). Lo de los tiros de dos se parece más a tener un buen día que a una racha, y no se puede asegurar.
- Hay partidos en los que aciertan más los dos equipos, quizá por cómo se anotan los tiros en cada pabellón. Al tenerlo en cuenta, el efecto global baja casi a cero.
- "Menos de medio punto" es la media. Una racha que aparece y desaparece, o que la defensa tapa, no la veríamos.

**Límite.** No sabemos cómo lo defienden. Que el tiro siguiente sea más difícil puede ser confianza del jugador o que lo marcan mejor.

## 17. Estado y siguientes pasos

| Fase | Estado |
| --- | --- |
| Datos | Hecha |
| Modelo xP | Hecha |
| Jugadores (PAx, shrinkage, talento o suerte) | Hecha |
| Roles por clustering (D12-D16) | Hecha |
| App bilingüe v1 (D17, D18) | Hecha |
| Previsiones por jornada (D23, D24): motor, jornadas 1-18, congelado diario y pestaña de la app | Hecha |
| Asistente de scouting con LLM (D25) | Hecha |
| Lanzamiento: repositorio público con aviso de datos (D26) | Hecho |
| Datos de la app al día cada jornada (D27) | Hecho |
| Lanzamiento: repositorio público y app en Streamlit Community Cloud | Hecho (21 dic 2026) |
| Post de LinkedIn | Borrador, a falta de publicar |
| Estudio de la mano caliente (D28, D29) | Hecho (22 dic 2026) |
| Estudios aparte: bocina y 2019-20 | Apuntados |
