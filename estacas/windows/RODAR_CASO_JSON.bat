@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Arraste sobre este arquivo um caso .json OU o JSON do app de locacao (_plaxis3d.json): monta e calcula sem perguntar.
cd /d "%~dp0.."
if "%~1"=="" (echo Arraste um .json sobre este arquivo. & pause & exit /b)
%PY% programa_estacas.py --projeto "%~1" --sim
pause
