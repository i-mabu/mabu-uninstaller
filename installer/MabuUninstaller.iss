; Mabu Uninstaller インストーラー (Inno Setup 6)
; 先に build_windows.bat で dist\MabuUninstaller.exe を作ってから
; build_installer.bat でコンパイルする。

#define MyAppName "Mabu Uninstaller"
#define MyAppVersion "0.12.0"
#define MyAppPublisher "i-mabu"
#define MyAppExeName "MabuUninstaller.exe"

[Setup]
AppId={{0C2404FE-EA6D-442C-B9E0-8514ABA58656}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppComments=インストール済みアプリの削除と残骸片付け
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=MabuUninstaller-Setup-{#MyAppVersion}
SetupIconFile=..\assets\mabu-uninstaller.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; 既定は管理者権限なしのユーザー単位インストール。
; 開始画面で全ユーザー向けにも切り替えられる。
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} セットアップ
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "contextmenu"; Description: "エクスプローラーの右クリックメニューに「Mabu Uninstallerで削除」を追加する"; GroupDescription: "連携:"

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} をアンインストール"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; 右クリックメニュー連携（アプリ内の登録と同じキー。HKCU のみ）
Root: HKCU; Subkey: "Software\Classes\exefile\shell\MabuUninstallerDelete"; ValueType: string; ValueName: ""; ValueData: "Mabu Uninstallerで削除"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\exefile\shell\MabuUninstallerDelete"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExeName}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\exefile\shell\MabuUninstallerDelete\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" --uninstall-path ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\exefile\shell\MabuUninstallerForce"; ValueType: string; ValueName: ""; ValueData: "Mabu Uninstallerで強制削除（残骸スキャン）"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\exefile\shell\MabuUninstallerForce"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExeName}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\exefile\shell\MabuUninstallerForce\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" --force-path ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\lnkfile\shell\MabuUninstallerDelete"; ValueType: string; ValueName: ""; ValueData: "Mabu Uninstallerで削除"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\lnkfile\shell\MabuUninstallerDelete"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExeName}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\lnkfile\shell\MabuUninstallerDelete\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" --uninstall-path ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\lnkfile\shell\MabuUninstallerForce"; ValueType: string; ValueName: ""; ValueData: "Mabu Uninstallerで強制削除（残骸スキャン）"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\lnkfile\shell\MabuUninstallerForce"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExeName}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\lnkfile\shell\MabuUninstallerForce\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" --force-path ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\MabuUninstallerDelete"; ValueType: string; ValueName: ""; ValueData: "Mabu Uninstallerで削除"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\MabuUninstallerDelete"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExeName}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\MabuUninstallerDelete\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" --uninstall-path ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\MabuUninstallerForce"; ValueType: string; ValueName: ""; ValueData: "Mabu Uninstallerで強制削除（残骸スキャン）"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\MabuUninstallerForce"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\{#MyAppExeName}"; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\MabuUninstallerForce\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" --force-path ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
