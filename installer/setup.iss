#ifndef AppVersion
  #error "Provide /DAppVersion=x.y.z"
#endif
#define AppExe "PoE2LevelingOverlay.exe"

[Setup]
AppId=PoE2RouteOverlay.Herta83Love
AppName=PoE2 Route Overlay
AppVersion={#AppVersion}
AppPublisher=Herta83Love
AppPublisherURL=https://github.com/Herta83Love/Poe2-route
DefaultDirName={localappdata}\Programs\PoE2RouteOverlay
DefaultGroupName=PoE2 Route Overlay
DisableProgramGroupPage=yes
DisableStartupPrompt=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist\installer
OutputBaseFilename=PoE2RouteSetup
Compression=lzma2
SolidCompression=yes
SetupMutex=Local\PoE2RouteSetup
CloseApplications=no
RestartApplications=no
UninstallDisplayIcon={app}\{#AppExe}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "..\dist\PoE2LevelingOverlay\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\PoE2LevelingOverlay\*.md"; DestDir: "{app}"; Flags: ignoreversion

[INI]
Filename: "{app}\installed-release.ini"; Section: "Release"; Key: "Version"; String: "{#AppVersion}"

[UninstallDelete]
Type: files; Name: "{app}\installed-release.ini"

[Icons]
Name: "{autoprograms}\PoE2 Route Overlay"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\PoE2 Route Overlay"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,PoE2 Route Overlay}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

[Code]
const
  AppMutexName = 'Local\PoE2RouteInstalled';

function ShouldRelaunch: Boolean;
begin
  Result := (ExpandConstant('{param:AUTOUPDATE|0}') = '1') and
            (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

function InitializeSetup: Boolean;
var
  I: Integer;
begin
  if ExpandConstant('{param:AUTOUPDATE|0}') = '1' then
  begin
    I := 0;
    while CheckForMutexes(AppMutexName) and (I < 80) do
    begin
      Sleep(250);
      I := I + 1;
    end;
    { The frozen app's outer bootloader may still be releasing its executable. }
    Sleep(1000);
  end;
  Result := not CheckForMutexes(AppMutexName);
  if not Result then
    SuppressibleMsgBox('Close PoE2 Route Overlay before running Setup.', mbError, MB_OK, IDOK);
end;

function InitializeUninstall: Boolean;
begin
  Result := not CheckForMutexes(AppMutexName);
  if not Result then
    SuppressibleMsgBox('Close PoE2 Route Overlay before uninstalling.', mbError, MB_OK, IDOK);
end;
