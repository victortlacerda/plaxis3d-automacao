@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Bibliotecas opcionais (graficos). O plxscripting vem com o PLAXIS.
%PY% -m pip install matplotlib
pause
