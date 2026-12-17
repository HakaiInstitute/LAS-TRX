; Inno Setup script for the LAS-TRX Windows installer. Build after PyInstaller with:
;   iscc /DAppVersion=0.8.0 packaging\windows\las-trx.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{5971AC27-5DDB-47D0-A900-5C2CC5DDE930}
AppName=LAS-TRX
AppVersion={#AppVersion}
AppPublisher=Hakai Institute
AppPublisherURL=https://github.com/HakaiInstitute/LAS-TRX
AppSupportURL=https://github.com/HakaiInstitute/LAS-TRX/issues
; Installs for the current user, so it doesn't need administrator rights
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\LAS-TRX
DefaultGroupName=LAS-TRX
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=LAS-TRX-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\..\src\las_trx\resources\las-trx.ico
UninstallDisplayIcon={app}\LAS-TRX.exe

[Files]
Source: "..\..\dist\las-trx\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\LAS-TRX"; Filename: "{app}\LAS-TRX.exe"
Name: "{userdesktop}\LAS-TRX"; Filename: "{app}\LAS-TRX.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\LAS-TRX.exe"; Description: "Start LAS-TRX"; Flags: nowait postinstall skipifsilent
