#ifndef AppVersion
  #error Pass the version: ISCC.exe /DAppVersion=x.y.z packaging\Arkysuite.iss
#endif

[Setup]
AppId={{6F755F11-5153-4274-AA2A-6BEC680E92DF}
AppName=Arkysuite
AppVersion={#AppVersion}
AppVerName=Arkysuite {#AppVersion}
AppPublisher=maiduchung2004
AppPublisherURL=https://github.com/maiduchung2004/arkysuite
AppSupportURL=https://maiduchung2004.github.io/arkysuite/report/
AppUpdatesURL=https://github.com/maiduchung2004/arkysuite/releases/latest
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Arkysuite
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=E7Tools
CloseApplications=yes
SourceDir=..
OutputDir=..\dist
OutputBaseFilename=Arkysuite-Setup
SetupIconFile=assets\arkysuite.ico
UninstallDisplayIcon={app}\Arkysuite.exe
UninstallDisplayName=Arkysuite
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Arkysuite\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Arkysuite"; Filename: "{app}\Arkysuite.exe"
Name: "{autodesktop}\Arkysuite"; Filename: "{app}\Arkysuite.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Arkysuite.exe"; Description: "{cm:LaunchProgram,Arkysuite}"; Flags: nowait postinstall skipifsilent
