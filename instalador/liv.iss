; El instalador de LIV para Windows. Lo hace hace.ps1; la version y la carpeta con el programa se las pasa el.
;
; Instala solo para la persona, en %LOCALAPPDATA%\Programs\LIV: sin pedir permisos de administrador, y en un sitio donde LIV puede
; ponerse al dia ella sola. Los datos (agenda, claves, lo hablado...) viven aparte, en GELA\LIV o GELA\ALPHA, y ni instalar encima ni
; desinstalar los toca. La carpeta no se elige a proposito: al desinstalar se borra entera, y no puede haber nada de nadie dentro.
#ifndef Version
  #error Falta /DVersion
#endif
#ifndef Programa
  #error Falta /DPrograma
#endif

[Setup]
AppId={{6B0E7B1E-3A5C-4C0B-9E63-2D6F0C4E11A7}
AppName=LIV
AppVersion={#Version}
AppVerName=LIV {#Version} beta
AppPublisher=GELA Engineering Lab
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\LIV
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
UsePreviousAppDir=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardImageFile=lado.bmp
WizardSmallImageFile=esquina.bmp
SetupIconFile=liv.ico
UninstallDisplayIcon={app}\LIV.exe
UninstallDisplayName=LIV
OutputBaseFilename=LIV-instalador
CloseApplications=no
SetupLogging=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
es.WelcomeLabel1=Instalar LIV
es.FinishedLabel=LIV ya está instalada. Ábrela desde su icono en el escritorio o en el menú Inicio.
es.FinishedLabelNoIcons=LIV ya está instalada. Ábrela desde su icono en el menú Inicio.

[Tasks]
Name: "escritorio"; Description: "Poner el icono de LIV en el escritorio"
Name: "alencender"; Description: "Abrir LIV al encender el PC"; Flags: unchecked

[InstallDelete]
; Lo del programa anterior, entero fuera: asi no queda ningun archivo que la version nueva ya no usa.
Type: filesandordirs; Name: "{app}\nucleo"
Type: filesandordirs; Name: "{app}\sentidos"
Type: filesandordirs; Name: "{app}\ui"
Type: filesandordirs; Name: "{app}\habilidades"
Type: filesandordirs; Name: "{app}\instalar"
; Una actualizacion que se quedo preparada, o la vuelta a otra version, ya no van con lo que se acaba de poner.
Type: files; Name: "{code:Casa}\agente\actualiza\lista.json"
Type: files; Name: "{code:Casa}\agente\actualiza\vuelve.json"
Type: files; Name: "{code:Casa}\agente\actualiza\recien.json"
Type: files; Name: "{code:Casa}\agente\actualiza\anterior.json"

[Files]
Source: "{#Programa}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\LIV"; Filename: "{app}\LIV.exe"; WorkingDir: "{app}"; AppUserModelID: "GELA.LIV"; Comment: "Abrir LIV"
Name: "{autoprograms}\Carpeta de LIV"; Filename: "{app}"; Comment: "Las herramientas y la guia de LIV"
Name: "{autodesktop}\LIV"; Filename: "{app}\LIV.exe"; WorkingDir: "{app}"; AppUserModelID: "GELA.LIV"; Tasks: escritorio
Name: "{userstartup}\LIV"; Filename: "{app}\LIV.exe"; WorkingDir: "{app}"; AppUserModelID: "GELA.LIV"; Tasks: alencender

[Run]
; Su Python y sus paquetes, ahora y no al abrirla. Si no hay internet no pasa nada: lo intenta otra vez al abrir.
Filename: "{cmd}"; Parameters: "/d /s /c """"{app}\instalar\lista.cmd"" < nul"""; WorkingDir: "{app}"; Flags: runhidden; StatusMsg: "Preparando LIV. La primera vez tarda un minuto o dos y necesita internet..."
Filename: "{app}\LIV.exe"; WorkingDir: "{app}"; Description: "Abrir LIV"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Lo que LIV haya anadido al ponerse al dia. Solo su carpeta, que es fija.
Type: filesandordirs; Name: "{app}"

[Code]
function CreateFileW(Nombre: String; Acceso, Comparte: DWORD; Seguridad: Integer; Como, Marcas: DWORD; Plantilla: Integer): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function LockFile(F: THandle; Desde, DesdeAlto, Largo, LargoAlto: DWORD): BOOL;
  external 'LockFile@kernel32.dll stdcall';
function CloseHandle(F: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';

{ Donde guarda LIV lo suyo: la misma cuenta que instalar\casa.cmd. }
function Casa(Nada: String): String;
begin
  Result := ExpandConstant('{localappdata}\GELA\LIV');
  if not DirExists(Result) and DirExists(ExpandConstant('{localappdata}\GELA\ALPHA')) then
    Result := ExpandConstant('{localappdata}\GELA\ALPHA');
end;

{ LIV abierta tiene cogido el primer byte de un archivo (nucleo\unica.py), venga del ZIP o del instalador. }
function EstaAbierta: Boolean;
var
  F: THandle;
begin
  Result := False;
  if not FileExists(Casa('') + '\agente\abierta.lock') then
    exit;
  F := CreateFileW(Casa('') + '\agente\abierta.lock', $C0000000, 3, 0, 3, 0, 0);
  if F = INVALID_HANDLE_VALUE then
    exit;
  Result := not LockFile(F, 0, 0, 1, 0);
  CloseHandle(F);
end;

{ Se le pide que se cierre ella, que guarda lo que tenga a medias. Las de antes de la 1.0 no saben: a esas las cierra la persona. }
function Cerrada(Que: String): Boolean;
var
  Vez: Integer;
begin
  Result := True;
  while EstaAbierta do
  begin
    SaveStringToFile(Casa('') + '\agente\cierra-liv', '', False);
    for Vez := 1 to 60 do
    begin
      if not EstaAbierta then
        break;
      Sleep(500);
    end;
    DeleteFile(Casa('') + '\agente\cierra-liv');
    if not EstaAbierta then
      break;
    if SuppressibleMsgBox('LIV está abierta. Ciérrala para ' + Que + ': en su ventana, Ajustes y «cerrar».' + #13#10 +
        'Cuando esté cerrada, pulsa Reintentar.', mbInformation, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
    begin
      Result := False;
      exit;
    end;
  end;
end;

{ LIV.exe acaba un momento despues que LIV: hasta entonces Windows no deja cambiarlo. }
procedure EsperaPrograma;
var
  F: THandle;
  Vez: Integer;
begin
  for Vez := 1 to 60 do
  begin
    if not FileExists(ExpandConstant('{app}\LIV.exe')) then
      exit;
    F := CreateFileW(ExpandConstant('{app}\LIV.exe'), $C0000000, 0, 0, 3, 0, 0);
    if F <> INVALID_HANDLE_VALUE then
    begin
      CloseHandle(F);
      exit;
    end;
    Sleep(250);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not Cerrada('instalar') then
    Result := 'LIV sigue abierta. Ciérrala y vuelve a abrir este instalador.'
  else
    EsperaPrograma;
end;

function InitializeUninstall(): Boolean;
begin
  Result := Cerrada('desinstalarla');
  if Result then
    EsperaPrograma;
end;

procedure CurUninstallStepChanged(Paso: TUninstallStep);
begin
  if Paso = usPostUninstall then
    SuppressibleMsgBox('LIV ya no está instalada en este PC. Tus datos y tus claves siguen guardados por si vuelves a instalarla:' + #13#10#13#10 +
      Casa('') + #13#10#13#10 + 'Si no la vas a usar más, borra esa carpeta.', mbInformation, MB_OK, IDOK);
end;
