; 心迹 HeartTrace installer
; Compile with:
;   ISCC.exe /DAppVersion=<VERSION> /O<release dir> packaging\hearttrace.iss
; Requires Inno Setup 6.7+ and packaging\ChineseSimplified.isl.
;
; The app is installed per-user to avoid UAC. User data lives in
; %LOCALAPPDATA%\HeartTrace and is deliberately not removed by the uninstaller.

#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif

#define AppName "心迹 HeartTrace"
#define AppShortName "心迹"
#define AppExeName "HeartTrace.exe"
#define AppPublisher "HeartTrace Studio"
#define AppIdValue "{{F042F262-F281-44F5-ACF9-74973B46EABF}"

[Setup]
AppId={#AppIdValue}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright=Copyright (C) 2026 HeartTrace contributors
DefaultDirName={localappdata}\Programs\HeartTrace
DefaultGroupName={#AppShortName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\release
OutputBaseFilename=HeartTrace-Setup-v{#AppVersion}-win64
SetupIconFile=..\assets\icons\hearttrace.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
SetupLogging=yes
SetupMutex=HeartTraceSetupMutex
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousTasks=yes
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion={#AppVersion}.0
VersionInfoProductVersion={#AppVersion}.0
VersionInfoTextVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=心迹 HeartTrace 安装程序
VersionInfoProductName={#AppName}
LicenseFile=..\LICENSE
InfoBeforeFile=before-install.txt
; 不创建文件关联，不修改环境变量。
ChangesAssociations=no
ChangesEnvironment=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\HeartTrace\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppShortName}\{#AppShortName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Comment: "心迹 · 心率广播工作站"
Name: "{autoprograms}\{#AppShortName}\数据目录"; Filename: "explorer.exe"; Parameters: """{localappdata}\HeartTrace"""
Name: "{autoprograms}\{#AppShortName}\卸载{#AppShortName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppShortName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppShortName}}"; Flags: nowait postinstall skipifsilent
