@echo off
chcp 65001 >nul
where python >nul 2>nul && (set "PY=python") || (set "PY=py -3")
%PY% -m pip install --upgrade ezdxf
echo.
echo Pronto. Para DWG, instale tambem o ODA File Converter (gratuito).
pause
