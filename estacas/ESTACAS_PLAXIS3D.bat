@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Pergunta os dados no terminal (Enter = padrao), monta e calcula no PLAXIS 3D.
rem Deixe o PLAXIS 3D Input aberto com o servidor de scripts ativo (porta 10000).
cd /d "%~dp0"
title Estacas - PLAXIS 3D
%PY% programa_estacas.py %*
pause
