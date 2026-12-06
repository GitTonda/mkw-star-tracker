; Inno Setup script for StarTracker-<version>-setup.exe (the Windows installer).
; Build after PyInstaller, from the repository root:
;   python -c "from mkw_star_tracker.install import _ico, _png; open('build/star.ico','wb').write(_ico(_png()))"
;   iscc /DAppVersion=1.2.0 packaging\star-tracker.iss
;
; It bundles its own Python (the PyInstaller build), so nothing else needs to be installed.
; Per user, no administrator rights. The files go exactly where the app's updater keeps its
; versions (%LOCALAPPDATA%\StarTracker\versions\<version>\StarTracker), and the uninstaller
; sits one level up so that removing old versions after an update never removes it.

#ifndef AppVersion
  #error Pass the version: iscc /DAppVersion=1.2.0 packaging\star-tracker.iss
#endif

[Setup]
; Keep this AppId: install.py updates the "Apps" entry's version under it after in-app updates.
AppId={{6E0D6B1C-5B8A-4F57-9C51-3A3C2F1D7A11}
AppName=Star Tracker
AppVersion={#AppVersion}
AppVerName=Star Tracker {#AppVersion}
AppPublisher=GitTonda
AppPublisherURL=https://github.com/GitTonda/mkw-star-tracker
AppSupportURL=https://github.com/GitTonda/mkw-star-tracker/issues
PrivilegesRequired=lowest
DefaultDirName={localappdata}\StarTracker
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
OutputDir=..\dist
OutputBaseFilename=StarTracker-{#AppVersion}-setup
SetupIconFile=..\build\star.ico
UninstallDisplayIcon={app}\star.ico
UninstallDisplayName=Star Tracker
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no

[Tasks]
Name: "autostart"; Description: "Start Star Tracker when I sign in to Windows (it uses almost no resources until Dolphin is running)"; Flags: unchecked

[Files]
Source: "..\dist\StarTracker\*"; DestDir: "{app}\versions\{#AppVersion}\StarTracker"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\build\star.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; The Start Menu entry itself is written by "StarTracker.exe install" below (as in-app updates do).
Name: "{userstartup}\Star Tracker"; Filename: "{app}\versions\{#AppVersion}\StarTracker\StarTracker.exe"; WorkingDir: "{app}\versions\{#AppVersion}\StarTracker"; Tasks: autostart

[Run]
Filename: "{app}\versions\{#AppVersion}\StarTracker\StarTracker.exe"; Parameters: "install"; Flags: runhidden waituntilterminated
Filename: "{app}\versions\{#AppVersion}\StarTracker\StarTracker.exe"; Description: "Start Star Tracker now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/c taskkill /f /im StarTracker.exe"; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
; In-app updates add versions this installer didn't put there; your race history is
; elsewhere (%APPDATA%) and is kept.
Type: filesandordirs; Name: "{app}\versions"
Type: files; Name: "{userprograms}\Star Tracker.lnk"
Type: files; Name: "{userstartup}\Star Tracker.lnk"
Type: dirifempty; Name: "{app}"
