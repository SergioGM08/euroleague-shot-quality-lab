# Cierre 04: roles de juego por estilo de tiro

## Resultado oficial (D16)

Mezcla de recuentos con **5 roles**, en `reports/roles/roles_oficial.parquet` (asignación blanda, con nombres ES/EN) y `perfil_roles_oficial.csv`.

| Rol | EN | n | Rasgo clave (la liga entre paréntesis) |
|---|---|---|---|
| Exterior autocreador | Self-creator | 550 | 32,5 % asistidas (54,2 %); 15,7 % de media distancia (12,5 %) |
| Especialista del triple | Three-point specialist | 337 | 63,0 % triples (39,1 %); 0,20 TL por tiro (0,29) |
| Tirador de triple y aro | 3-and-rim | 437 | 64,8 % asistidas; 11,2 % de esquina (6,7 %); 16,8 % en el aro |
| Interior con tiro | Stretch big | 212 | 22,2 % triples; 14,0 % de media distancia; 63,8 % en la pintura |
| Pívot finalizador | Rim finisher | 229 | 89,5 % en la pintura; 1,2 % triples; 0,46 TL por tiro; 23,4 % de segundas oportunidades |

Hay 126 de 1.765 casos (7 %) con una probabilidad máxima por debajo de 0,6.

## Datos

- `reports/roles/style_table.parquet`: 1.765 jugador-temporada con al menos 100 tiros, entre 2015-16 y 2026-27, sin la 2019-20.
- Generada con `scripts/build_style.py` y `src/elsq/style.py`.
- Zonas:
  - aro: d < 125;
  - zona: |x| < 245 e y < 422,5;
  - media distancia: el resto de tiros de dos;
  - triples por ángulo: esquina si es de 67,5° o más; 45° entre 22,5° y 67,5°; frontal por debajo de 22,5°.
- **D13:** x < 0 es la derecha del atacante.
- Asistidas: criterio oficial, el evento AS del play-by-play tras la canasta. Se busca hacia delante hasta el siguiente tiro de campo o un evento de corte (D, O, TO, ST, JB, BP, EP). Sale un 54 %. Un primer intento exigía el mismo segundo y daba un 14 %.

## Modelo

`src/elsq/dmm.py` (clase `CountMixture`):

- Zonas con Dirichlet-multinomial.
- Asistidas, transición y segunda oportunidad con beta-binomial.
- Tiros libres con binomial negativa (media μ·N).
- Posesión con una normal.

Supone independencia local dentro de cada rol. Se ajusta por EM, con un paso M por L-BFGS-B en escala logarítmica, 8 arranques y 18 parámetros por rol.

## Selección de k

`reports/roles/seleccion_k_dmm.json`, generado con `scripts/roles_dmm.py`. Tarda unos 60 minutos con 4 núcleos.

| k | BIC | CV log-verosimilitud por jugador | ARI media | ARI p10 |
|---|---|---|---|---|
| 2 | 146.062 | −41,320 | | |
| 3 | 144.666 | −40,921 | 0,80 | 0,64 |
| 4 | 143.446 | −40,542 | 0,88 | 0,79 |
| 5 | 142.774 | −40,321 | 0,85 | 0,80 |
| 6 | 142.408 | −40,203 | 0,75 | 0,56 |
| 7 | 142.185 | −40,128 | | |
| 8 | 142.042 | −40,053 | | |
| 9 | 141.960 | −40,014 | | |

- La estabilidad de k = 7 no terminó por un reinicio del worker.
- El BIC y la CV mejoran sin parar, así que se usan el codo (desde 5, la mejora se reduce a la mitad) y la estabilidad en el peor caso.
- ARI frente al GMM de k = 4: 0,46 con k = 5. Son particiones bastante distintas.
- Con k = 6, los autocreadores se parten en uno de media distancia (Shorts, Jokubaitis) y otro de triple (Campazzo, Micic).

## Probado y descartado

1. **CLR con 0,5 tiros por zona, PCA y GMM con k = 6.** Creaba un rol artificial de "0 triples" (el 100 % de un rol con 0 triples frente al 98 % del otro con alguno). Lessort cambiaba de rol. BIC mínimo en k = 5; ARI de 0,52 a 0,53.
2. **Prior de liga con a = 8, elegido a mano.** Se descartó por arbitrario. Con 5 roles, ARI de 0,56 de media y 0,43 en el p10. Los ficheros están en `reports/roles/gmm/*_a8*`.
3. **Prior de liga con a = 17 por Bayes empírico y GMM con k = 4.** BIC de 37.992 frente a 38.119 con k = 5. ARI de 0,75 y 0,47. Robustez: con a = 16, a = 32 y Hellinger sale la misma estructura; con a = 4 vuelve el artefacto. Ficheros en `reports/roles/gmm/`.
4. **Nombres provisionales rechazados por la revisión experta:** "Alero 3&D", "Pívot de poste" y "Creador". Implican defensa, juego de espaldas y pase, que no se miden.

## Decisiones

- D12: roles en lugar de posiciones.
- D13: lados según el atacante.
- D14 y D15: sustituidas.
- D16: método oficial.
- App bilingüe ES/EN, con nombre completo y temporada.

## Pendiente

- En la app: filtro por rol, reparto de probabilidades en los casos frontera y escala interna de cada rol.
- Posible mejora: dependencia entre bloques dentro del rol. Por ejemplo, transición frente a segundos de posesión.
