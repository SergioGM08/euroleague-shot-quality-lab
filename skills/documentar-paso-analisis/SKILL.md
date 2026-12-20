---
name: documentar-paso-analisis
description: Usar al terminar o decidir cualquier paso de modelado en los proyectos de datos de Sergio: actualiza metodología, explicado, registro de decisiones D-n y estado del README a la vez.
---

# Documentar un paso de análisis

Sergio quiere entender el proceso y el porqué de cada elección. Cada paso o decisión se documenta **en el mismo turno** en que se hace, en español, de forma sencilla pero rigurosa.

## Antes del paso
1. Explica el plan en lenguaje llano y da una **estimación de tiempo**.
2. Si hay una elección de modelado (criterio, umbral, método, k...), pregúntala antes con una recomendación justificada frente a la alternativa. Nunca elijas "por costumbre".

## Después del paso (los cuatro sitios, siempre juntos)
1. **docs/metodologia.md**: la sección del paso, con fórmulas (LaTeX), datos usados, tabla de resultados con cifras reales y limitaciones.
2. **docs/explicado.md**: la sección del paso, con esta estructura fija:
   - **Qué hicimos.**
   - **Por qué así** (frente a qué alternativa).
   - **Qué esperábamos.**
   - **Qué salió** (cifras).
   - **Ejemplo** concreto (un jugador, un tiro, una temporada).
3. **Registro de decisiones** (tabla D-n en metodologia.md): una fila por decisión, con las columnas *Decisión | Criterio*. Si la eligió Sergio, la fila termina en "Decidido por Sergio". Si una decisión sustituye a otra, actualiza la fila antigua en vez de dejar dos contradictorias.
4. **README.md**: la línea de **Estado**.

## Reglas
- Usa solo cifras que hayas calculado en esta sesión. Si un resultado contradice lo que se dijo antes, dilo y corrige los documentos.
- Haz una copia de los .md antes de reescribir secciones largas, y comprueba después los encabezados con `grep -n '^#'`.
- Los nombres de cara al público (roles, métricas) solo afirman lo que miden los datos, y van en español y en inglés.
- Guarda en la memoria del proyecto las decisiones nuevas y las preferencias de Sergio.
