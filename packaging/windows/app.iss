; Inno Setup: the Windows installer of Jolt Cracker (built by build.ps1 in CI).
; Installs for the person who runs it, so Windows doesn't ask for an administrator.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#ifdef Arm64
  #define Arch "arm64"
  #define Suffix "-windows-arm64-setup"
#else
  #define Arch "x64compatible"
  #define Suffix "-windows-setup"
#endif

[Setup]
AppId={{E8A9632A-434E-587C-B909-310F85250325}
AppName=Jolt Cracker
AppVersion={#AppVersion}
AppPublisher=MC OS
AppPublisherURL=https://github.com/MCOperatingSystem/Jolt-Cracker
DefaultDirName={autopf}\Jolt Cracker
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=..\..\out
OutputBaseFilename=jolt-cracker-{#AppVersion}{#Suffix}
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed={#Arch}
ArchitecturesInstallIn64BitMode={#Arch}
PrivilegesRequired=lowest
WizardStyle=modern
UninstallDisplayName=Jolt Cracker
CloseApplications=force
RestartApplications=no
#ifdef Sign
SignTool=mcos
#endif

[Tasks]
Name: "desktopicon"; Description: "Put Jolt Cracker on the desktop"; Flags: unchecked

[InstallDelete]
; an update must not leave the older version's files behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\Jolt Cracker\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Jolt Cracker"; Filename: "{app}\Jolt Cracker.exe"
Name: "{autodesktop}\Jolt Cracker"; Filename: "{app}\Jolt Cracker.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Jolt Cracker.exe"; Description: "Open Jolt Cracker"; Flags: nowait postinstall skipifsilent
