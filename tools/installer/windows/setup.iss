; NexusDeck - Windows installer (needs admin: maps https://nexusdeck in hosts
; and trusts its certificate during setup)
; Build from repo root:
;   iscc /DMyAppVersion="1.0.0" /DStagingDir="staging" /O"installer-out" tools\installer\windows\setup.iss
#ifndef MyAppVersion
  #define MyAppVersion "dev"
#endif
#ifndef StagingDir
  #define StagingDir "."
#endif

[Setup]
AppName=NexusDeck
AppVersion={#MyAppVersion}
AppVerName=NexusDeck {#MyAppVersion}
AppId={{7B4E2A1D-9C3F-4A5F-8D2E-1F3A5B6C7D8E}
AppPublisher=Mostafa Elwakil
AppPublisherURL=https://github.com/mostafa-elwakil/NexusDeck
AppSupportURL=https://github.com/mostafa-elwakil/NexusDeck/issues
AppUpdatesURL=https://github.com/mostafa-elwakil/NexusDeck/releases/latest
AppCopyright=Copyright (C) 2026 Mostafa Elwakil
VersionInfoCompany=Mostafa Elwakil
VersionInfoDescription=NexusDeck Setup
VersionInfoProductName=NexusDeck
; MyAppVersion is a tag name ("v2.4.12" / "dev"), and the VersionInfo*Version
; directives only accept numeric values, so only the text version is set.
VersionInfoTextVersion={#MyAppVersion}
VersionInfoCopyright=Copyright (C) 2026 Mostafa Elwakil
DefaultDirName={localappdata}\Programs\NexusDeck
DefaultGroupName=NexusDeck
PrivilegesRequired=admin
OutputDir=.
OutputBaseFilename=NexusDeck-Setup-{#MyAppVersion}-windows-x64
; Store the payload uncompressed on purpose. The companion exe is already a
; compressed PyInstaller archive, so LZMA2 only saved ~1 MB here while nesting
; one compressed executable inside another compressed container - a classic
; antivirus false-positive pattern (Kaspersky flagged v2.4.16 as
; Trojan.Win64.Agent even though the same exe scans clean on its own).
Compression=none
SolidCompression=no
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=NexusDeckCompanion.exe
UninstallDisplayName=NexusDeck
SetupIconFile=..\..\..\streamdeck-simulator\server\assets\nexusdeck.ico
UninstallDisplayIcon={app}\nexusdeck.ico
; Keep user profiles/settings on uninstall:
; profile_state.json and server_settings.json are left in {app}.

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startup"; Description: "Start NexusDeck automatically at Windows logon (runs in background)"; GroupDescription: "Background:"

[Files]
Source: "{#StagingDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\Open NexusDeck"; Filename: "{app}\NexusDeckCompanion.exe"; IconFilename: "{app}\nexusdeck.ico"
Name: "{group}\Uninstall NexusDeck"; Filename: "{uninstallexe}"
Name: "{autodesktop}\NexusDeck"; Filename: "{app}\NexusDeckCompanion.exe"; IconFilename: "{app}\nexusdeck.ico"; Tasks: desktopicon
Name: "{userstartup}\NexusDeck"; Filename: "{app}\NexusDeckCompanion.exe"; Parameters: "--minimized"; Tasks: startup

[Run]
; Map the name + trust the cert so https://nexusdeck/ works right after
; install (installer runs elevated, so no extra UAC prompts).
; 1) generate the cert now (the exe has a dedicated --ensure-cert hook)
; 2) add the hosts entry, 3) trust the cert in the machine root store.
Filename: "{app}\NexusDeckCompanion.exe"; Parameters: "--ensure-cert"; Flags: runhidden waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""& '{app}\setup-hostname.ps1'; & '{app}\setup-https.ps1'"""; Flags: runhidden
Filename: "{app}\NexusDeckCompanion.exe"; Description: "Launch NexusDeck now"; Flags: postinstall nowait skipifsilent runasoriginaluser
