@echo off
rem Abre la app del EuroLeague Shot Quality Lab con doble clic.
rem Crea el entorno .venv si no existe e instala requirements.txt solo si ha cambiado.
rem Antes, descarga del repositorio de GitHub las previsiones y los datos nuevos (git pull).
cd /d "%~dp0"
if exist .git (
    echo Buscando datos y previsiones nuevas en GitHub...
    git pull --ff-only || echo No se pudo actualizar desde GitHub: se abre la app con los datos que ya tienes.
)
if not exist .venv\Scripts\python.exe (
    echo Creando el entorno virtual .venv...
    python -m venv .venv || (echo No se encuentra Python. Instalalo desde python.org & pause & exit /b 1)
)
for /f %%h in ('certutil -hashfile requirements.txt SHA256 ^| findstr /v ":"') do set REQHASH=%%h
set OLDHASH=
if exist .venv\req.sha256 set /p OLDHASH=<.venv\req.sha256
if not "%REQHASH%"=="%OLDHASH%" (
    echo Instalando dependencias, la primera vez tarda unos minutos...
    .venv\Scripts\python -m pip install --upgrade pip
    .venv\Scripts\python -m pip install -r requirements.txt || (echo Fallo la instalacion & pause & exit /b 1)
    echo %REQHASH%>.venv\req.sha256
)
.venv\Scripts\streamlit run app\app.py
pause
