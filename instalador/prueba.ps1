# El instalador, como lo usa una persona, en un Windows sin nada de LIV: instalar, abrir desde el icono, instalar encima con LIV
# abierta, ponerse al dia y desinstalar. Se lanza desde la raiz del proyecto con el instalador ya hecho.
param([Parameter(Mandatory = $true)][string]$Instalador)
$ErrorActionPreference = 'Stop'
$Casa = Join-Path $env:LOCALAPPDATA 'GELA\LIV'
$App = Join-Path $env:LOCALAPPDATA 'Programs\LIV'
$Inicio = Join-Path ([Environment]::GetFolderPath('Programs')) 'LIV.lnk'
$Mesa = Join-Path ([Environment]::GetFolderPath('Desktop')) 'LIV.lnk'
$env:LIV_PYTHON_PROPIO = '1'
$env:LIV_SIN_PREGUNTAS = '1'

function Instala {
  $p = Start-Process $Instalador -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$env:RUNNER_TEMP\instala.log" -PassThru
  $p.Handle | Out-Null
  if (-not $p.WaitForExit(420000)) { throw 'El instalador no acaba.' }
  if ($p.ExitCode -ne 0) { Get-Content "$env:RUNNER_TEMP\instala.log" -Tail 60; throw "El instalador sale con $($p.ExitCode)." }
}
function De-LIV { @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'liv\.py|INICIAR_LIV|--app=http://127' -or $_.ExecutablePath -eq "$App\LIV.exe" }) }
function Registro { Get-ChildItem "$Casa\agente\arranque-*.txt" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1 }
function Abre([string]$Como) {
  $antes = (Registro).FullName
  Start-Process $Como -ArgumentList 'callada'
  foreach ($i in 1..120) {
    Start-Sleep -Seconds 1
    $r = Registro
    if ($r -and $r.FullName -ne $antes -and (Select-String -Path $r.FullName -Pattern 'esta abierta y responde' -Quiet)) { Start-Sleep -Seconds 3; return $r.FullName }
  }
  if (Registro) { Get-Content (Registro).FullName }
  throw 'LIV no abre su ventana desde el icono.'
}

'1. Instalar'
Instala
foreach ($f in "$App\LIV.exe", "$App\liv.py", "$App\INICIAR_LIV.cmd", "$Casa\python312\python.exe", $Inicio, $Mesa) { if (-not (Test-Path $f)) { throw "Falta $f" } }
if (Test-Path "$App\tests") { throw 'El instalador lleva las pruebas dentro.' }
$Version = [regex]::Match((Get-Content -Raw "$App\nucleo\__init__.py"), 'VERSION = "([\d.]+)"').Groups[1].Value
$Quien = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' | Where-Object { $_.DisplayName -eq 'LIV' }
if ($Quien.DisplayVersion -ne $Version) { throw 'No sale en Aplicaciones instaladas con su version.' }

'2. Abrir desde el icono del escritorio, sin ventana negra'
$Dicho = Abre $Mesa
Get-Content $Dicho
if (Select-String -Path $Dicho -Pattern 'Traceback|trae su propio Python' -Quiet) { throw 'Abre con un error, o no la dejo preparada el instalador.' }
$Vistas = @(Get-Process cmd, python, LIV -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 })
if ($Vistas) { $Vistas | Format-Table Name, MainWindowTitle | Out-String; throw 'Hay una ventana de mas.' }
Push-Location $App
$Nombre = & "$Casa\python312\python.exe" -E -s -B -c "from nucleo import ventana; print(ventana.marcada())"
Pop-Location
"En la barra de tareas es: $Nombre"
if ($Nombre -ne "['GELA.LIV']") { throw 'La barra de tareas no la junta con su icono.' }
Push-Location $App
$Llena = & "$Casa\python312\python.exe" -E -s -B -c "from nucleo import ventana; print(ventana.llenas())"
Pop-Location
"A pantalla completa: $Llena"
if ($Llena -ne '[True]') { throw 'No se abre a pantalla completa.' }

'3. Abrirla otra vez no abre dos'
$q = Start-Process $Inicio -ArgumentList 'callada' -PassThru
Start-Sleep -Seconds 12
if (@(De-LIV | Where-Object { $_.Name -eq 'python.exe' }).Count -ne 1) { De-LIV | Format-List Name, CommandLine | Out-String; throw 'Hay dos LIV.' }

'4. Instalar encima con LIV abierta: se cierra ella, y luego vuelve a abrir'
Set-Content "$App\nucleo\sobra_de_antes.py" 'x = 1'
Set-Content "$Casa\agente\mio.txt" 'esto es de la persona'
Instala
Start-Sleep -Seconds 5
$Quedan = De-LIV
if ($Quedan) { $Quedan | Format-List Name, CommandLine | Out-String; throw 'Se ha instalado encima de una LIV que seguia abierta.' }
if (Test-Path "$App\nucleo\sobra_de_antes.py") { throw 'Queda un archivo del programa de antes.' }
Abre $Inicio | Out-Null

'5. Ponerse al dia de verdad, desde GitHub, en la carpeta donde la deja el instalador'
Set-Content "$Casa\agente\cierra-liv" ''
foreach ($i in 1..40) { if (-not (De-LIV)) { break }; Start-Sleep -Seconds 1 }
Remove-Item "$Casa\agente\cierra-liv" -ErrorAction SilentlyContinue
if (De-LIV) { throw 'LIV no se cierra cuando se le pide.' }
$Ini = "$App\nucleo\__init__.py"
[IO.File]::WriteAllText($Ini, ([IO.File]::ReadAllText($Ini) -replace 'VERSION = "[\d.]+"', 'VERSION = "0.80.0"'))
# Mira mas atras que LIV: si las ultimas subidas no pasaron sus examenes, aqui tambien tiene que haber una que ofrecer.
Push-Location $App
$env:LIV_INICIADOR = '1'
& "$Casa\python312\python.exe" -E -s -B -c "from nucleo import actualiza as a; a.MIRADAS = 20; a.mira(); print('ofrece', a.hay()); a.prepara()"
if ($LASTEXITCODE) { throw 'No baja la version nueva.' }
$env:LIV_INICIADOR = ''
& "$Casa\python312\python.exe" -I -B instalar\cambia.py pon
Pop-Location
$Puesta = [regex]::Match([IO.File]::ReadAllText($Ini), 'VERSION = "([\d.]+)"').Groups[1].Value
"Ahora es la $Puesta"
if ($Puesta -eq '0.80.0') { throw 'La version nueva no se ha puesto.' }
if (-not (Test-Path "$App\LIV.exe")) { throw 'La actualizacion se ha llevado LIV.exe.' }
Abre $Mesa | Out-Null
De-LIV | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }     # la publicada puede no saber cerrarse a peticion
Start-Sleep -Seconds 3

'6. Desinstalar: se va el programa y se quedan los datos'
$p = Start-Process "$App\unins000.exe" -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES' -PassThru
$p.WaitForExit(120000) | Out-Null
foreach ($i in 1..30) { if (-not (Test-Path $App)) { break }; Start-Sleep -Seconds 1 }
foreach ($f in $App, $Inicio, $Mesa) { if (Test-Path $f) { throw "Sigue ahi $f" } }
if ((Get-Content "$Casa\agente\mio.txt") -ne 'esto es de la persona') { throw 'Se han perdido los datos de la persona.' }
'Todo bien.'
exit 0
