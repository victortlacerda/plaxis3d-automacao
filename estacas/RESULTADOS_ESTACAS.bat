@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Le o Output do caso mais recente (ou arraste a pasta do caso sobre este arquivo).
cd /d "%~dp0"
if "%~1"=="" (%PY% resultados_estacas.py) else (%PY% resultados_estacas.py --pasta "%~1")
pause
