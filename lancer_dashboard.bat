@echo off
rem Lance le dashboard natation (double-clic)
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creation de l'environnement Python...
    py -3 -m venv .venv || (echo Python introuvable. & pause & exit /b 1)
    ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || (pause & exit /b 1)
)

".venv\Scripts\python.exe" -m streamlit run app.py
pause
