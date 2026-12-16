; Скрипт інсталятора для Inno Setup 6 (https://jrsoftware.org/isinfo.php)
; Перед компіляцією зберіть програму: .\build_exe.bat  (має з'явитися тека dist\micro з micro.exe)

#define MyAppName "MikroTik Control Center"
#define MyAppVersion "1.10.0"
#define MyAppExeName "micro.exe"

[Setup]
AppId={{B7E2C1A4-5D3F-4C8A-9E21-6F0A3D7B1C55}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\MikroTikControlCenter
DefaultGroupName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=app.ico
OutputDir=installer_output
OutputBaseFilename=MikroTik-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
PrivilegesRequired=lowest

[Languages]
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\micro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
