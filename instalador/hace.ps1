# Hace LIV-instalador.exe a partir de lo que hay en el ultimo commit. Se lanza desde la raiz del proyecto, en Windows.
# Usa el compilador de C# que ya trae Windows y el Inno Setup de la maquina (si no esta, lo pone con choco).
param([string]$Sale = 'sale')
$ErrorActionPreference = 'Stop'
$Version = [regex]::Match((Get-Content -Raw nucleo\__init__.py), 'VERSION = "(\d+\.\d+\.\d+)"').Groups[1].Value
if (-not $Version) { throw 'No encuentro la version.' }
$Obra = Join-Path ([IO.Path]::GetTempPath()) ('liv-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $Obra, $Sale | Out-Null
$Sale = (Resolve-Path $Sale).Path
# Los mismos archivos que lleva el ZIP de GitHub: ni pruebas ni nada que no este en el commit.
git archive --format=zip -o "$Obra\liv.zip" HEAD
if ($LASTEXITCODE) { throw 'git archive ha fallado.' }
Expand-Archive "$Obra\liv.zip" "$Obra\LIV"
$Csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $Csc /nologo /target:winexe /optimize+ /warnaserror+ /out:"$Obra\LIV\LIV.exe" /win32icon:instalador\liv.ico /win32manifest:instalador\LIV.manifest `
  /reference:System.Core.dll /reference:System.Windows.Forms.dll /reference:System.Drawing.dll instalador\LIV.cs
if ($LASTEXITCODE) { throw 'LIV.exe no compila.' }
$Busca = { @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1 }
$Iscc = & $Busca
if (-not $Iscc) { choco install innosetup -y --no-progress | Out-Null; $Iscc = & $Busca }
if (-not $Iscc) { throw 'Falta Inno Setup 6.' }
& $Iscc /Qp "/DVersion=$Version" "/DPrograma=$Obra\LIV" "/O$Sale" instalador\liv.iss
if ($LASTEXITCODE) { throw 'El instalador no se ha podido hacer.' }
Remove-Item -Recurse -Force $Obra
$Hecho = Get-Item (Join-Path $Sale 'LIV-instalador.exe')
"LIV $Version : $($Hecho.FullName), $([math]::Round($Hecho.Length / 1MB, 1)) MB"
