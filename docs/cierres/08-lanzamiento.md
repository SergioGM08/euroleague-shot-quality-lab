# Cierre 08: lanzamiento (preparación)

Hilo "Preparar el lanzamiento público", 21 dic 2026. Repositorio público y app publicada el 21 dic 2026 (https://euroleague-shot-quality-lab.streamlit.app). Post de LinkedIn programado para el martes 12 de enero de 2027 a las 9:00 (Madrid).

## Resultado

- El repositorio está listo para ser público: licencia MIT para el código, aviso de los datos de la Euroliga en el README (ES/EN) y revisión del historial sin secretos.
- La tarea diaria también refresca los datos de la app de la temporada en curso (D27), y la app recoge los datos nuevos sin reiniciarse.
- Guía de despliegue en Streamlit Community Cloud (`docs/despliegue_streamlit.md`) y dependencias propias de la app (`app/requirements.txt`).
- Borrador del post de LinkedIn en `/mnt/project-files/lanzamiento/post_linkedin.md` (fuera del repositorio).

## Decisiones

- **D26 (Sergio, 21 dic):** repositorio público **con** los datos, aviso y licencia MIT solo para el código. Sergio preguntó "si son públicos, qué más da". Se le explicó que verlos gratis no da permiso para redistribuirlos en bloque (la API no tiene licencia; en la UE hay un derecho propio sobre las bases de datos, Directiva 96/9/CE), pero que el riesgo práctico es una petición de retirada y que quitar solo `data/raw` protegía poco, porque `app/data/shots.parquet` ya lleva cada tiro con sus coordenadas. Eligió la opción recomendada en la tarjeta.
- **D27 (Claude, 21 dic, pendiente del visto bueno de Sergio):** refresco diario de `app/data` con el modelo de roles congelado y el PAx oficial con PyMC. Ver `docs/metodologia.md` §6.7.

## Corrección de una afirmación anterior

Los cierres 06 y 07 y la memoria decían que Streamlit Community Cloud necesita un repositorio público. **No es cierto**: despliega desde uno privado si se le da el permiso `repo` de GitHub, y la app se hace pública en *Settings > Sharing* (documentación de Streamlit, página *Status and limitations*, y su foro). Hacer público el repositorio es por el portfolio.

## Cifras

- Revisión del historial (25 commits, todas las ramas): sin `sk-ant`, `ghp_`, `github_pat_`, contraseñas ni `.env`; autores solo con direcciones *noreply*.
- Primer refresco de la app: de 174 a 180 partidos de la 2026-27; 431.044 tiros (407.345 de temporadas cerradas, idénticos); 307 jugadores con PAx (antes 304); 93 con rol (antes 89). Mantienen rol el 96,6 % de los 89; cambian 3, todos frontera (0,47-0,68): Dario Saric, Matthew Strazel y Tyson Carter. Entran 4: Jokubaitis (MUN), Darius Thompson (MIL), DeJulius (BES) y Ethan Thompson (PAR).
- Congelado de los roles: el reajuste igual que `roles_final.py` reproduce la asignación al 100 % y `prob_rol` con diferencia máxima 0.
- Tiempo del refresco: 73 s en local (PyMC de una temporada, 4 cadenas, r̂ máximo 1,0096; τ = 0,138).
- Memoria de la app con todo cargado: unos 340 MB (límite gratuito de Streamlit, 2,7 GB).
- Tests: 31 de 31 (nuevo `test_cache_se_refresca_con_datos_nuevos`; `test_datos_app` ya no fija el total de tiros, solo el de las temporadas cerradas, 407.345, y que la 2026-27 coincida con `shots_xp`).
- Post de LinkedIn: 1.980 caracteres con hashtags (la skill pide 1.300-1.900); gancho de 134.

## Ficheros

| Qué | Dónde |
|---|---|
| Licencia | `LICENSE` (MIT; excluye los datos) |
| Aviso de datos y licencia | `README.md`, secciones *Datos* / *Data* y *Licencia* / *Licence* |
| Refresco de la app | `scripts/refresh_app_data.py` (`--freeze-roles` creó `models/roles_dmm.pkl`) |
| Tarea diaria | `.github/workflows/previsiones.yml`: paso nuevo "Refrescar los datos de la app" (instala pymc y arviz, `continue-on-error`), sube también `reports/players`, `reports/roles` y `app/data`; 45 min |
| Caché de la app | `app/core.py` (`data_version`, `refresh_if_changed`), llamada al principio de `app/app.py` |
| Despliegue | `app/requirements.txt`, `docs/despliegue_streamlit.md` |
| Post | `/mnt/project-files/lanzamiento/post_linkedin.md` |
| PR | #4 (licencia y aviso) y #5 (refresco, despliegue y documentación) |

## Probado y descartado

- **Cambiar la visibilidad del repositorio desde la sesión:** el proxy de GitHub de este entorno no permite escribir en los ajustes del repositorio. Lo tiene que hacer Sergio.
- **Publicar sin `data/raw`:** exigía un repositorio nuevo con historial limpio y rehacer la tarea diaria (unas 3 horas) para una protección pequeña. Descartado por D26.
- **Reajustar la mezcla de roles cada día:** movería las probabilidades de las temporadas cerradas y podría intercambiar roles.
- **PAx de la temporada en curso con la aproximación de Laplace:** más rápido, pero sería otro método que el oficial; PyMC tarda poco más de un minuto.

## Pendiente

1. Hecho: repositorio público (Sergio, 21 dic, 10:43 Madrid). Sergio preguntó si alguien le podía "robar" la autoría; se le explicó que los commits la prueban y que la MIT obliga a citarle, y mantuvo la MIT.
2. Hecho: app publicada por Sergio (21 dic, 12:22 Madrid), comprobada por él (ES/EN, ficha, Previsiones con la J19 y ejemplo del Asistente). URL en el README y en el post.
3. Quitar "private until its public release" del README del perfil (SergioGM08/SergioGM08) cuando Sergio lo confirme.
4. Visto bueno de Sergio a D27.
5. Hecho: el programado de las 10:17 UTC se retrasó y se lanzó a mano (run 50786822289, 11:06 UTC). Congeló la J19 (29,9 h antes del primer partido) y el paso D27 terminó bien (sin partidos nuevos).
6. Hecho: post programado en el LinkedIn de Sergio (22 dic) desde su Chrome, con una sesión en su PC. Sergio descartó Buffer. Texto de 1.841 caracteres y carrusel PDF de 6 diapositivas. Los ficheros están en `/mnt/project-files/lanzamiento/`.
7. Lunes 11 de enero, 10:00: actualizar las cifras de previsiones (jornadas congeladas, J19 en adelante) en el texto y en la diapositiva 5, y cambiar el post programado.
8. Martes 12 de enero, 9:00: Sergio pega el primer comentario con los enlaces.
