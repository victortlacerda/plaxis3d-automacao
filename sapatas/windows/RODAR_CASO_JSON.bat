@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Arraste o JSON do app: monta, calcula e le os resultados. Fecha o projeto aberto no PLAXIS.
cd /d "%~dp0.."
if "%~1"=="" (echo Arraste um .json sobre este arquivo. & pause & exit /b)
%PY% programa_sapatas.py "%~1"
pause
