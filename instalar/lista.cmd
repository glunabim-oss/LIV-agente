@echo off
rem Deja LIV lista para abrir: su Python y sus paquetes. Lo llama el instalador
rem de Windows. Si algo falla no pasa nada: INICIAR_LIV.cmd lo vuelve a intentar.
setlocal
cd /d "%~dp0.."
call "instalar\casa.cmd"
call "instalar\python.cmd"
if errorlevel 1 exit /b 0
"%LIVPY%" -E -s -B -m nucleo.prepara
exit /b 0
