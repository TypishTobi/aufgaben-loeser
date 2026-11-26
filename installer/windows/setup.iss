; Installer für den Aufgaben-Löser (Windows). Bauen: python tools\build.py
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Aufgaben-Löser"

[Setup]
AppId={{5659F783-0F4A-4708-A9F2-616CEDD47FAC}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=TypishTobi
AppPublisherURL=https://github.com/TypishTobi/aufgaben-loeser
DefaultDirName={localappdata}\Aufgaben-Loeser
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=Aufgaben-Loeser-Setup-{#AppVersion}
SetupIconFile=..\..\app\icon.ico
UninstallDisplayIcon={app}\app\icon.ico
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Symbol auf dem Desktop anlegen"; GroupDescription: "Zusätzlich:"
Name: "autostart"; Description: "Beim Anmelden automatisch starten"; GroupDescription: "Zusätzlich:"; Flags: unchecked

[Files]
Source: "..\..\app\*.py"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\..\app\requirements-*.txt"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\..\app\icon.ico"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "..\..\app\icon.png"; DestDir: "{app}\app"; Flags: ignoreversion
Source: "setup_env.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\launcher.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\icon.ico"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\launcher.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\icon.ico"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\launcher.py"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\icon.ico"; Tasks: autostart

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup_env.ps1"" -AppDir ""{app}"""; StatusMsg: "Python und Pakete werden eingerichtet (kann einige Minuten dauern) …"; Flags: runhidden waituntilterminated
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app\launcher.py"" --no-update"; WorkingDir: "{app}\app"; Description: "Aufgaben-Löser jetzt starten"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -like '{app}\*' } | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }"""; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\app"
Type: files; Name: "{app}\setup.log"
Type: dirifempty; Name: "{app}"

[Code]
procedure StopRunningApp();
var
  ResultCode: Integer;
begin
  Exec('powershell.exe',
    '-NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like ''' +
    ExpandConstant('{app}') + '\*'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRunningApp();
  Result := '';
end;
