; Inno Setup script for the Windows installer (built by packaging/build-installer.py).
;
; The installer only carries the app's wheel, uv and the pinned requirements (~20 MB).
; While installing, install-env.cmd downloads Python 3.12 and the dependencies into
; the installation folder. Per-user install: no administrator rights needed.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define Stage "..\..\build\installer\windows"

[Setup]
AppId={{2B4AA053-EE91-418D-B27C-746F22323775}
AppName=Local Transcriptor
AppVersion={#AppVersion}
AppVerName=Local Transcriptor {#AppVersion}
AppPublisher=Luis García
AppPublisherURL=https://github.com/lordlouis/local-transcriptor
DefaultDirName={localappdata}\Programs\Local Transcriptor
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\..\dist
OutputBaseFilename=LocalTranscriptor-{#AppVersion}-windows-x64-setup
SetupIconFile={#Stage}\app.ico
UninstallDisplayIcon={app}\app.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
en.Downloading=Downloading Python and the dependencies (~450 MB). This takes a few minutes…
es.Downloading=Descargando Python y las dependencias (~450 MB). Tarda unos minutos…
en.EnvFailed=The Python environment could not be created (the console window shows the reason).%n%nRun "install-env.cmd" in the installation folder to retry.
es.EnvFailed=No se pudo crear el entorno de Python (la ventana de consola muestra el motivo).%n%nEjecuta "install-env.cmd" en la carpeta de instalación para reintentar.
en.Diagnostics=Local Transcriptor diagnostics
es.Diagnostics=Diagnóstico de Local Transcriptor

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Only the wheel of this version
Type: files; Name: "{app}\wheels\*.whl"

[Files]
Source: "{#Stage}\uv.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Stage}\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Stage}\wheels\*.whl"; DestDir: "{app}\wheels"; Flags: ignoreversion
Source: "{#Stage}\app.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "install-env.cmd"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Local Transcriptor"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: "-m localtranscriptor"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"
Name: "{userprograms}\{cm:Diagnostics}"; Filename: "{cmd}"; Parameters: "/k ""{app}\venv\Scripts\local-transcriptor.exe"" doctor"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"
Name: "{userdesktop}\Local Transcriptor"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: "-m localtranscriptor"; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"; Tasks: desktopicon

[Registry]
; Autostart entry the app creates when enabled in its settings
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "LocalTranscriptor"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: "-m localtranscriptor --show"; Description: "{cm:LaunchProgram,Local Transcriptor}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-Process | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\venv"
Type: filesandordirs; Name: "{app}\python"
Type: dirifempty; Name: "{app}"

[Code]
procedure ExitProcess(uExitCode: Cardinal); external 'ExitProcess@kernel32.dll stdcall';

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Params: String;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := CustomMessage('Downloading');
    Params := '';
    if WizardSilent then
      Params := '--quiet';
    // Visible console: pip-style progress of the ~450 MB download.
    // As the original user: plain Exec() children inherit Setup's RedirectionGuard
    // (Inno Setup 6.7+), which blocks the junction uv creates for the Python minor
    // version ("untrusted mount point", os error 448). Per-user install: same user.
    if not ExecAsOriginalUser(ExpandConstant('{cmd}'), '/c ""' + ExpandConstant('{app}\install-env.cmd') + '" ' + Params + '"',
                ExpandConstant('{app}'),
                SW_SHOWNORMAL, ewWaitUntilTerminated, Code) or (Code <> 0) then
    begin
      SuppressibleMsgBox(CustomMessage('EnvFailed'), mbError, MB_OK, IDOK);
      // Silent installs (CI, deployment tools) must report the failure
      if WizardSilent then
        ExitProcess(2);
    end;
  end;
end;
