; Inno-Setup-Skript fuer die Artikel-Datenbank
; Version wird beim Build per /DMyAppVersion=... uebergeben.

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "Artikel-Datenbank"
#define MyAppExe "ArtikelDatenbank.exe"

[Setup]
AppId={{6F2A8C3E-4B1D-4E7A-9C55-2D8E1F0A7B34}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=McFleck
AppPublisherURL=https://github.com/McFleck/artikel-datenbank
DefaultDirName={localappdata}\Programs\Artikel-Datenbank
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=ArtikelDatenbank-Setup-{#MyAppVersion}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Verknüpfung auf dem Desktop erstellen"; GroupDescription: "Zusätzliche Verknüpfungen:"

[InstallDelete]
; alte Programmdateien entfernen (Daten liegen getrennt in Dokumente\Artikel-Datenbank)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\ArtikelDatenbank\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Artikel-Datenbank jetzt starten"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExe}"; Flags: nowait; Check: ShouldRelaunch

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
