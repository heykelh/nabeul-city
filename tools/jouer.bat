@echo off
REM Nabeul City : lance juste le jeu (rien n'est reconstruit). Puis ouvrir http://localhost:8000
cd /d "%~dp0.."
python tools\serve.py
