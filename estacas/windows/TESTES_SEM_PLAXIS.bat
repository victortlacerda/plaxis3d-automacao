@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Fluxo completo com um PLAXIS falso (nao precisa do PLAXIS).
cd /d "%~dp0.."
%PY% testes\teste_fluxo_falso.py
%PY% testes\teste_app_local.py
pause
