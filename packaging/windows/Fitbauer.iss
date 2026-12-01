; Instalador de Windows (Inno Setup 6). Lo compila build_executables.yml:
;   iscc /DAppVersion=5.3.1 /DSourceDir=...\dist\Fitbauer /DIconFile=...\fitbauer_icon.ico
;        /O<salida> /F<nombre> Fitbauer.iss
; Instala por usuario (sin pedir administrador) en %LOCALAPPDATA%\Programs\Fitbauer;
; el diálogo permite elegir «para todos los usuarios». El actualizador de
; Fitbauer reconoce esta instalación por unins000.exe y la actualiza lanzando el
; instalador nuevo en modo /SILENT, que al terminar vuelve a abrir el programa.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Fitbauer"
#endif
#ifndef IconFile
  #define IconFile "..\..\assets\fitbauer_icon.ico"
#endif

[Setup]
; El AppId no debe cambiar nunca: identifica la instalación entre versiones.
AppId={{6B0F8A3E-2C4D-4F7A-9E15-3D8B2A6C9F41}
AppName=Fitbauer
AppVersion={#AppVersion}
AppVerName=Fitbauer {#AppVersion}
AppPublisher=Jorge Sanchez Marcos (UAM)
AppPublisherURL=https://github.com/sullymike/Fitbauer
AppSupportURL=https://github.com/sullymike/Fitbauer/issues
AppUpdatesURL=https://github.com/sullymike/Fitbauer/releases
DefaultDirName={autopf}\Fitbauer
DefaultGroupName=Fitbauer
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UsePreviousPrivileges=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Fitbauer.exe
UninstallDisplayName=Fitbauer
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "portuguese"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Al actualizar, las librerías de la versión anterior no deben mezclarse.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Fitbauer"; Filename: "{app}\Fitbauer.exe"
Name: "{autodesktop}\Fitbauer"; Filename: "{app}\Fitbauer.exe"; Tasks: desktopicon

[Run]
; Sin skipifsilent: tras una actualización silenciosa también se vuelve a abrir.
Filename: "{app}\Fitbauer.exe"; Description: "{cm:LaunchProgram,Fitbauer}"; Flags: nowait postinstall
