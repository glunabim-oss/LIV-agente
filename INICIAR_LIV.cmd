@echo off
setlocal
title LIV
set "LIV_YO=%~f0"
cd /d "%~dp0"
if not exist "liv.py" goto falta
call "instalar\casa.cmd"
call "instalar\python.cmd"
if errorlevel 1 goto sinpython
rem La primera vez instala el paquete de Claude en la carpeta de LIV. Luego no hace nada.
"%LIVPY%" -E -s -B -m nucleo.prepara
if errorlevel 1 goto sinpaquete
set "LIV_INICIADOR=1"
"%LIVPY%" -E -s -B -u "liv.py"
if errorlevel 76 goto fallo
if errorlevel 75 goto cambia
if errorlevel 1 goto fallo
exit /b 0
:cambia
rem LIV ha pedido reiniciarse. Entre parentesis a proposito: cmd lee el bloque
rem entero antes de empezar, y este mismo archivo puede cambiar por el camino.
(
"%LIVPY%" -I -B "instalar\cambia.py" pon
call "%LIV_YO%"
exit /b
)
:falta
echo Falta liv.py. Extrae el ZIP completo y abre este archivo desde la carpeta extraida.
pause
exit /b 1
:sinpython
echo LIV no ha podido arrancar. Lo de arriba dice por que.
pause
exit /b 1
:sinpaquete
if exist "%LIV_CASA%\agente\actualiza\recien.json" goto vuelve
echo.
echo No se ha podido preparar LIV. Lo de arriba dice por que.
echo Comprueba que hay internet y vuelve a abrir este archivo.
pause
exit /b 1
:fallo
if exist "%LIV_CASA%\agente\actualiza\recien.json" goto vuelve
echo.
echo LIV se ha cerrado con un error. Copia lo de arriba y mandaselo a Claude.
pause
exit /b 1
:vuelve
rem La version recien puesta no arranca: se deja la de antes y se abre.
(
echo.
echo La version nueva no ha arrancado. Vuelvo a la de antes...
"%LIVPY%" -I -B "instalar\cambia.py" vuelve
if errorlevel 1 echo No he podido volver a la version de antes. Baja LIV otra vez desde GitHub.& pause& exit /b 1
call "%LIV_YO%"
exit /b
)
