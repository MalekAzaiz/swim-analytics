@echo off
rem Lance le dashboard natation (double-clic). Necessite uv : https://docs.astral.sh/uv/
cd /d "%~dp0"

where uv >nul 2>nul || (echo uv introuvable. Installer : winget install astral-sh.uv & pause & exit /b 1)

uv run streamlit run src/swim_analytics/app.py
pause
