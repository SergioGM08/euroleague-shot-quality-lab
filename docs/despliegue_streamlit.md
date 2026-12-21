# Publicar la app en Streamlit Community Cloud

Guía para hacerlo a mano (unos 10 minutos, más 3-5 de la primera instalación). Preparada el 21 dic 2026.

## Lo que ya está listo en el repositorio

- `app/requirements.txt`: solo lo que usa la app (Streamlit, Plotly, pandas, pyarrow, NumPy, SciPy y anthropic). Streamlit Cloud busca primero el fichero de dependencias en la carpeta de `app/app.py` y después en la raíz, así que no instala PyMC ni LightGBM, que la app no necesita.
- `.streamlit/config.toml` en la raíz: los dos temas (claro y oscuro) y la barra de herramientas sin el botón Deploy.
- Los datos de la app (`app/data/`, unos 4,5 MB) y las previsiones (`forecasts/`) van en el repositorio. La tarea diaria los actualiza y hace push a `main`. Streamlit Cloud recoge el push casi al momento, y la app vacía sus cachés cuando ve ficheros nuevos (`core.refresh_if_changed`, D27), sin reiniciarse.
- La clave de Anthropic **no** se configura en Streamlit: cada visitante pega la suya en la pestaña Asistente. No hace falta ningún *secret*.

## Pasos

1. Entra en https://share.streamlit.io con tu cuenta de GitHub (SergioGM08).
2. Si el repositorio sigue privado, Streamlit pedirá el permiso adicional `repo` de GitHub para leer repositorios privados. Acéptalo. Si ya es público, no hace falta.
3. **Create app** → *Deploy a public app from GitHub*:
   - Repository: `SergioGM08/euroleague-shot-quality-lab`
   - Branch: `main`
   - Main file path: `app/app.py`
   - App URL: por ejemplo `euroleague-shot-quality-lab` (queda `https://euroleague-shot-quality-lab.streamlit.app`).
4. **Advanced settings** → Python **3.12** (la versión con la que se desarrolló y la del workflow). Sin secrets.
5. **Deploy**. La primera instalación tarda unos minutos.
6. Si el repositorio es privado, la app nace privada: en la app, **Settings → Sharing → "This app is public and searchable"**.
7. Comprueba: idioma ES/EN, una ficha, la pestaña Previsiones y uno de los 10 ejemplos del Asistente.

## Después

- Pásame la URL y la pongo en el README (ES/EN), en el README del perfil y en el primer comentario del post.
- La app se duerme tras 12 horas sin visitas; cualquiera la despierta con un clic ("Yes, get this app back up!").
- Límites aproximados del plan gratuito: hasta 2,7 GB de memoria y 2 núcleos. La app usa los 430.000 tiros en memoria (unos cientos de MB), dentro del límite.
- Los servidores están en Estados Unidos; no se puede cambiar.

## Fuentes

- Dependencias: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies
- Límites y suspensión: https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app
- Repos privados: https://docs.streamlit.io/deploy/streamlit-community-cloud/status
