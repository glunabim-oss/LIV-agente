@echo off
setlocal
title LIV - ensayo de AutoCAD
cd /d "%~dp0"
echo.
echo   Esto ensaya AutoCAD con una COPIA de un plano tuyo. El original no se
echo   toca: se comprueba al empezar y al terminar.
echo.
echo   Antes de seguir:
echo   1. Cierra LIV.
echo   2. Abre AutoCAD, sin ningun comando a medias ni cuadros abiertos.
echo   3. Ten a mano un plano grande de los de siempre. Puedes arrastrar el
echo      .dwg encima de este archivo, o elegirlo de los que tengas abiertos.
echo.
echo   Tarda entre 5 y 15 minutos. Te pedira tres cosas a mano en AutoCAD.
echo   No gasta nada de Claude ni sale nada de tu PC.
echo.
pause
call "instalar\python.cmd"
if errorlevel 1 goto sinpython
"%LIVPY%" -E -s -B -m nucleo.ensayo_cad "%~1"
echo.
pause
exit /b 0
:sinpython
echo No se ha podido preparar Python. Lo de arriba dice por que.
pause
exit /b 1
