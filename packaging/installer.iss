; Installs for the current user only, no administrator rights. The user's own folder (%USERPROFILE%\JobAgent) is never touched.
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{9190BE61-C0DE-4AD6-B787-E241EF9FC1C4}
AppName=Job Agent
AppVersion={#Version}
AppPublisher=Job Agent
DefaultDirName={localappdata}\Programs\JobAgent
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=JobAgent-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\JobAgent.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "he"; MessagesFile: "compiler:Languages\Hebrew.isl"
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
[Files]
Source: "..\dist\JobAgent\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\Job Agent"; Filename: "{app}\JobAgent.exe"
Name: "{autodesktop}\Job Agent"; Filename: "{app}\JobAgent.exe"
[Run]
Filename: "{app}\JobAgent.exe"; Description: "{cm:LaunchProgram,Job Agent}"; Flags: nowait postinstall skipifsilent
