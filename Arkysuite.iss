; Inno Setup 6: dist\Arkysuite\ (from Arkysuite.spec) -> dist\Arkysuite-Setup.exe. Used by build_exe.bat, which passes the version:
;   ISCC.exe /DAppVersion=2.1.0 Arkysuite.iss
; Installs for the current user only (no administrator rights) in %LOCALAPPDATA%\Programs\Arkysuite, with Start menu and desktop
; shortcuts and an uninstaller. Settings and logs stay in %LOCALAPPDATA%\Arkysuite, also after an uninstall.
#ifndef AppVersion
  #error Pass the version: ISCC.exe /DAppVersion=x.y.z Arkysuite.iss
#endif

[Setup]
; Never change AppId: Windows uses it to find the installed copy when a new version is installed over it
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
; The shared window holds this mutex while it runs (hub.single_instance): Setup and the uninstaller ask to close it first
AppMutex=E7Tools
CloseApplications=yes
OutputDir=dist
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
; Files of the previous version that the new one no longer has
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Arkysuite\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Arkysuite"; Filename: "{app}\Arkysuite.exe"
Name: "{autodesktop}\Arkysuite"; Filename: "{app}\Arkysuite.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Arkysuite.exe"; Description: "{cm:LaunchProgram,Arkysuite}"; Flags: nowait postinstall skipifsilent
