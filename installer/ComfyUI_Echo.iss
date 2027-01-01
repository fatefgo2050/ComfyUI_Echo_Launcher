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
#define MyAppVersion     "0.1.8"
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
; ⚠ DisableDirPage 的默认值是 auto：一旦检测到「已装过」，Inno 会自动
;   跳过选目录页当成升级。但本程序允许用户装到任意目录（移动硬盘、D 盘、
;   中文路径等），跳过了就没法改。这里显式设为 no，装多少次都让你选。
DisableDirPage=no
PrivilegesRequired=lowest
; 不提供「所有用户安装」选项：那需要 UAC 提权，而装到 Program Files 后
; 程序往 exe 同目录写 launcher_config.json / data / logs 会直接失败。
; 固定为「仅为我安装」，全程不弹 UAC，也不再有那个权限选择页。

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
; 只保留「选目录 → 安装 → 完成」三步，其余向导页全部去掉：
;   欢迎页 / 语言选择 / 许可协议 / 附加任务 / 准备安装 都跳过
DisableWelcomePage=yes
DisableReadyPage=yes
ShowLanguageDialog=no
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
MinVersion=10.0

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; 故意留空：没有可选任务，向导里就不会出现「附加任务」页。
; 桌面快捷方式改成无条件创建（见 [Icons]）。

[Files]
; 整份 dist 原样装进去（exe + resources + data 初始目录数据）
Source: "{#MyDistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; 只带面向用户的 README。术语表.md / BUG_REPORT 是内部开发文档（里面全是
; 源码类名、函数名、行号），装给用户只会造成困惑，不放。
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 只清理我们自己生成的空目录，用户数据由下面的代码按需删
Type: dirifempty; Name: "{app}\logs"
Type: dirifempty; Name: "{app}\data"
Type: dirifempty; Name: "{app}\_internal"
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
