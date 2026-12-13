@echo off
rem Lance la comparaison des seances (double-clic). Necessite uv : https://docs.astral.sh/uv/
cd /d "%~dp0"

where uv >nul 2>nul || (echo uv introuvable. Installer : winget install astral-sh.uv & pause & exit /b 1)

uv run streamlit run prototypes/comparaison.py
pause
