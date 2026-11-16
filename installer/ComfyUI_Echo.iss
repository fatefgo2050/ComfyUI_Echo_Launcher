; ============================================================================
;  ComfyUI Echo 启动器 —— Inno Setup 安装脚本
;  用法：ISCC.exe installer\ComfyUI_Echo.iss
;  产物：installer\output\ComfyUI_Echo_Launcher_v<版本>_Setup.exe
;
;  设计要点：
;  1. echo_launcher 冻结态把 launcher_config.json / data / logs 放在 exe 同
;     目录，所以默认装到 %LOCALAPPDATA%\Programs 这种用户可写位置，且用
;     PrivilegesRequired=lowest 免 UAC；用户仍可自选任意目录（含 D:\ 之类）。
;  2. 卸载时询问是否保留用户数据（配置、还原点、缩略图缓存），默认保留。
;  3. 带官方简体中文语言包。
; ============================================================================

#define MyAppName        "ComfyUI Echo 启动器"
#define MyAppShortName   "ComfyUI Echo"
#define MyAppVersion     "0.1.4"
#define MyAppPublisher   "fatefgo2050"
#define MyAppURL         "https://github.com/fatefgo2050/ComfyUI_Echo_Launcher"
#define MyAppExeName     "ComfyUI Echo启动器.exe"
#define MyDistDir        "..\dist"

[Setup]
; AppId 一经发布不可更改，否则升级会被当成两个不同程序
AppId={{8F3A2C71-4D6B-4E19-9C2A-7B5E1F0D3A84}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} 安装程序
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}.0

; 便携工具 → 默认装到用户可写目录，不需要管理员权限
DefaultDirName={localappdata}\Programs\{#MyAppShortName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

; 允许装到已存在的非空目录（用户可能先解压过免安装版）
AllowNoIcons=yes
OutputDir=output
OutputBaseFilename=ComfyUI_Echo_Launcher_v{#MyAppVersion}_Setup
SetupIconFile={#MyDistDir}\resources\echo_white.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}

; dist 里最大的是 82MB exe 和 68MB 便携 git，用 lzma2/max 压得最狠
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4

WizardStyle=modern
ShowLanguageDialog=auto
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
MinVersion=10.0

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; 整份 dist 原样装进去（exe + resources + data 初始目录数据）
Source: "{#MyDistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\术语表.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只清理我们自己生成的空目录，用户数据由下面的代码按需删
Type: dirifempty; Name: "{app}\logs"
Type: dirifempty; Name: "{app}\data"
Type: dirifempty; Name: "{app}\resources"
Type: dirifempty; Name: "{app}"

[Code]
// ---------------------------------------------------------------------------
// 卸载时询问是否删除用户数据。默认「否」，避免误删用户攒的还原点。
// ---------------------------------------------------------------------------
var
  KeepUserData: Boolean;

function InitializeUninstall(): Boolean;
var
  DataDir: String;
  Answer: Integer;
begin
  Result := True;
  DataDir := ExpandConstant('{app}\data');
  KeepUserData := True;

  // 没有用户数据就什么都不问
  if not DirExists(DataDir) then
    Exit;

  // 静默卸载不许弹模态框，否则会一直挂着
  if UninstallSilent then
    Exit;

  Answer := MsgBox(
    '是否保留用户数据？' + #13#10#13#10 +
    '包括：启动器配置（launcher_config.json）、插件目录缓存、' + #13#10 +
    '模型备注数据库、媒体缩略图缓存、还原点备份。' + #13#10#13#10 +
    '选「是」= 保留（以后重装可直接用）' + #13#10 +
    '选「否」= 连同数据一起删除' + #13#10#13#10 +
    '数据目录：' + DataDir,
    mbConfirmation, MB_YESNO or MB_DEFBUTTON1);

  KeepUserData := (Answer = IDYES);
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Root, Cfg, CfgBak: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  if KeepUserData then
    Exit;

  Root := ExpandConstant('{app}');
  Cfg := Root + '\launcher_config.json';
  CfgBak := Root + '\launcher_config.json.bak';
  if FileExists(Cfg) then DeleteFile(Cfg);
  if FileExists(CfgBak) then DeleteFile(CfgBak);
  DelTree(Root + '\data', True, True, True);
  DelTree(Root + '\logs', True, True, True);
  DelTree(Root + '\resources', True, True, True);
end;

// ---------------------------------------------------------------------------
// 安装完成后提示：如果用户以前用过免安装版，配置不会自动迁移，这里提示一句。
// ---------------------------------------------------------------------------
procedure CurStepChanged(CurStep: TSetupStep);
var
  Cfg: String;
begin
  if CurStep <> ssPostInstall then
    Exit;
  // 静默安装不弹提示
  if WizardSilent then
    Exit;
  Cfg := ExpandConstant('{app}\launcher_config.json');
  if FileExists(Cfg) then
    MsgBox(
      '检测到目标目录里已有 launcher_config.json，已保留原有配置。' + #13#10 +
      '首次启动后请在「设置 → 路径」里确认 ComfyUI 目录与 Python 解释器路径。',
      mbInformation, MB_OK);
end;
