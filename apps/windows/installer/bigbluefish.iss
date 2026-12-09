; BigBlueFishIME（大肥鱼输入法）Windows 安装脚本（Inno Setup）。
; 独立安装到 Program Files\BigBlueFishIME，不依赖其他输入法。

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef AppVersionNumeric
  #define AppVersionNumeric AppVersion
#endif
#define AppName "大肥鱼输入法"
#define Publisher "BigBlueFishIME"
#define WebsiteUrl "https://github.com/Zukunft39/BigBlueFishIME"
#define Repo "..\..\.."
#define TsfDll "bigbluefish_tsf-" + AppVersion + ".dll"
#define TsfDll32 "bigbluefish_tsf-" + AppVersion + "-x86.dll"

[Setup]
AppId={{B4F82D91-7C3E-4E15-A6D0-89E4F2C1B753}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
AppSupportURL={#WebsiteUrl}
VersionInfoVersion={#AppVersionNumeric}
DefaultDirName={autopf}\BigBlueFishIME
DefaultGroupName={#AppName}
DisableWelcomePage=no
DisableDirPage=no
DisableReadyPage=no
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
PrivilegesRequired=admin
CloseApplications=no
OutputDir={#Repo}\target\installer
OutputBaseFilename=bigbluefish-ime-{#AppVersion}-windows-x86_64-setup
SetupIconFile={#Repo}\apps\windows\tsf\resources\bigbluefish.ico
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\bigbluefish.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
SetupWindowTitle=安装 — %1
UninstallAppTitle=卸载
UninstallAppFullTitle=卸载 %1
ButtonBack=< 上一步(&B)
ButtonNext=下一步(&N) >
ButtonInstall=安装(&I)
ButtonOK=确定
ButtonCancel=取消
ButtonYes=是(&Y)
ButtonNo=否(&N)
ButtonFinish=完成(&F)
ButtonBrowse=浏览(&R)...
ExitSetupTitle=退出安装
ExitSetupMessage=安装尚未完成。如果现在退出，将不会安装此程序。%n%n你以后可以再次运行安装程序以完成安装。%n%n确定要退出安装吗？
WelcomeLabel1=欢迎使用 [name] 安装向导
WelcomeLabel2=本向导将在你的计算机上安装 [name/ver]。%n%n大肥鱼输入法是面向 Windows 10/11 的独立中英双语学习输入法，附带英语学习桌宠组件。%n%n建议你在继续之前关闭其他正在运行的输入法设置窗口。
ClickNext=点击「下一步」继续，或点击「取消」退出安装。
WizardSelectDir=选择目标位置
SelectDirDesc=你想将 [name] 安装到哪里？
SelectDirLabel3=安装程序将把 [name] 安装到以下文件夹中。
SelectDirBrowseLabel=点击「下一步」继续。如果你想选择其他文件夹，请点击「浏览」。
DiskSpaceGBLabel=至少需要 [gb] GB 的可用磁盘空间。
DiskSpaceMBLabel=至少需要 [mb] MB 的可用磁盘空间。
WizardSelectTasks=选择附加任务
SelectTasksDesc=你想执行哪些附加任务？
SelectTasksLabel2=选择在安装 [name] 时要执行的附加任务，然后点击「下一步」：
WizardReady=准备安装
ReadyLabel1=安装程序现已准备就绪，即将开始在你的计算机上安装 [name]。
ReadyLabel2a=点击「安装」继续安装，或点击「上一步」查看或更改设置。
ReadyMemoDir=目标位置：
ReadyMemoTasks=附加任务：
WizardInstalling=正在安装
InstallingLabel=请稍候，安装程序正在你的计算机上安装 [name]。
FinishedHeadingLabel=正在完成 [name] 安装向导
FinishedLabel=安装程序已在你的计算机上安装 [name]。%n%n请注销后重新登录（或重启电脑），大肥鱼输入法才会在所有应用里生效；不方便注销的话，先关闭再重新打开要打字的应用即可。
ClickFinish=点击「完成」退出安装向导。
ConfirmUninstall=确定要从你的计算机中完全移除 %1 及其所有组件吗？
UninstallStatusLabel=请稍候，正在从你的计算机中移除 %1…
UninstalledAll=%1 已成功从你的计算机中移除。
UninstalledMost=%1 卸载完成。%n%n部分正在被其他应用占用的组件将在下次重启后自动清理。
UninstalledAndNeedsRestart=要完成 %1 的卸载，必须重新启动计算机。%n%n是否立即重新启动？

[Tasks]
Name: "autostart"; Description: "开机自动启动大肥鱼输入法后台服务（推荐）"; GroupDescription: "附加任务："
Name: "desktopicon"; Description: "创建桌面快捷方式（大肥鱼输入法设置）"; GroupDescription: "附加任务："
Name: "launchserver"; Description: "安装完成后立即启动大肥鱼输入法服务"; GroupDescription: "附加任务："

[Dirs]
Name: "{commonappdata}\BigBlueFishIME"; Permissions: users-modify

[Files]
Source: "{#Repo}\target\release\bigbluefish_tsf.dll"; DestDir: "{app}"; DestName: "{#TsfDll}"; Flags: ignoreversion uninsrestartdelete
Source: "{#Repo}\target\i686-pc-windows-msvc\release\bigbluefish_tsf.dll"; DestDir: "{app}"; DestName: "{#TsfDll32}"; Flags: ignoreversion uninsrestartdelete skipifsourcedoesntexist
Source: "{#Repo}\target\release\bigbluefish-settings.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Repo}\apps\windows\tsf\resources\bigbluefish.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Repo}\data\generated\*"; DestDir: "{app}\data\generated"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "{#Repo}\assets\emoji\emoji-zh.tsv"; DestDir: "{app}\assets\emoji"; Flags: ignoreversion
Source: "{#Repo}\assets\emoji\emoji-en.tsv"; DestDir: "{app}\assets\emoji"; Flags: ignoreversion
Source: "{#Repo}\assets\levels\levels-en.tsv"; DestDir: "{app}\assets\levels"; Flags: ignoreversion
Source: "{#Repo}\assets\levels\levels-ja.tsv"; DestDir: "{app}\assets\levels"; Flags: ignoreversion
Source: "{#Repo}\assets\sample\*"; DestDir: "{app}\assets\sample"; Flags: ignoreversion
Source: "{#Repo}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Repo}\NOTICE.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Repo}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Repo}\pet\pyproject.toml"; DestDir: "{app}\pet"; Flags: ignoreversion
Source: "{#Repo}\pet\uv.lock"; DestDir: "{app}\pet"; Flags: ignoreversion
Source: "{#Repo}\pet\run_pet.pyw"; DestDir: "{app}\pet"; Flags: ignoreversion
Source: "{#Repo}\pet\启动桌宠.cmd"; DestDir: "{app}\pet"; Flags: ignoreversion
Source: "{#Repo}\pet\来源与许可.md"; DestDir: "{app}\pet"; Flags: ignoreversion
Source: "{#Repo}\pet\pet\*.py"; DestDir: "{app}\pet\pet"; Flags: ignoreversion
Source: "{#Repo}\pet\tools\*.py"; DestDir: "{app}\pet\tools"; Flags: ignoreversion
Source: "{#Repo}\pet\assets\domain-en.tsv"; DestDir: "{app}\pet\assets"; Flags: ignoreversion
Source: "{#Repo}\pet\assets\domain-words.tsv"; DestDir: "{app}\pet\assets"; Flags: ignoreversion
Source: "{#Repo}\pet\assets\icon.ico"; DestDir: "{app}\pet\assets"; Flags: ignoreversion
Source: "{#Repo}\pet\assets\icon.png"; DestDir: "{app}\pet\assets"; Flags: ignoreversion
Source: "{#Repo}\pet\assets\lock.json"; DestDir: "{app}\pet\assets"; Flags: ignoreversion
Source: "{#Repo}\target\installer\onnxruntime\onnxruntime.dll"; DestDir: "{app}"; Flags: ignoreversion uninsrestartdelete skipifsourcedoesntexist
Source: "{#Repo}\target\installer\onnxruntime\*.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#Repo}\target\release\bigbluefish-server.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\大肥鱼输入法设置"; Filename: "{app}\bigbluefish-settings.exe"; IconFilename: "{app}\bigbluefish.ico"
Name: "{group}\卸载大肥鱼输入法"; Filename: "{uninstallexe}"
Name: "{autodesktop}\大肥鱼输入法设置"; Filename: "{app}\bigbluefish-settings.exe"; IconFilename: "{app}\bigbluefish.ico"; Tasks: desktopicon
Name: "{commonstartup}\BigBlueFishIME Server"; Filename: "{app}\bigbluefish-server.exe"; WorkingDir: "{app}"; IconFilename: "{app}\bigbluefish.ico"; Tasks: autostart

[Run]
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /grant *S-1-15-2-1:(OI)(CI)RX /T /C /Q"; Flags: runhidden waituntilterminated; StatusMsg: "配置应用容器权限…"
Filename: "{sys}\regsvr32.exe"; Parameters: "/s ""{app}\{#TsfDll}"""; Flags: runhidden waituntilterminated; StatusMsg: "注册输入法…"
Filename: "{syswow64}\regsvr32.exe"; Parameters: "/s ""{app}\{#TsfDll32}"""; Flags: runhidden waituntilterminated skipifdoesntexist; StatusMsg: "注册输入法（32 位）…"

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/im bigbluefish-server.exe /f"; Flags: runhidden; RunOnceId: "KillServer"
Filename: "{sys}\taskkill.exe"; Parameters: "/im bigbluefish-settings.exe /f"; Flags: runhidden; RunOnceId: "KillSettings"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\Software\Microsoft\Windows\CurrentVersion\Run"" /v BigBlueFishIME /f"; Flags: runhidden; RunOnceId: "DelImeRun"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\Software\Microsoft\Windows\CurrentVersion\Run"" /v BigBlueFishPet /f"; Flags: runhidden; RunOnceId: "DelPetRun"
Filename: "{sys}\regsvr32.exe"; Parameters: "/u /s ""{app}\{#TsfDll}"""; Flags: runhidden; RunOnceId: "UnregDll"
Filename: "{syswow64}\regsvr32.exe"; Parameters: "/u /s ""{app}\{#TsfDll32}"""; Flags: runhidden skipifdoesntexist; RunOnceId: "UnregDll32"

[UninstallDelete]
Type: files; Name: "{app}\bigbluefish_tsf-*.dll"
Type: files; Name: "{app}\bigbluefish-server.old-*.exe"
Type: filesandordirs; Name: "{commonappdata}\BigBlueFishIME"
Type: filesandordirs; Name: "{localappdata}\BigBlueFishIME\logs"

[Code]
function CreateMutex(Attributes: Longint; InitialOwner: BOOL; Name: String): THandle;
  external 'CreateMutexW@kernel32.dll stdcall';

procedure HoldInstallerMutex;
begin
  if CreateMutex(0, False, 'Global\BigBlueFishInstaller') = 0 then
    Log('Failed to create installer mutex');
end;

function InitializeSetup: Boolean;
begin
  HoldInstallerMutex;
  Result := True;
end;

function InitializeUninstall: Boolean;
begin
  HoldInstallerMutex;
  Result := True;
end;

procedure RetireServerExe;
var
  Path: String;
begin
  Path := ExpandConstant('{app}\bigbluefish-server.exe');
  if FileExists(Path) then
    RenameFile(Path, ExpandConstant('{app}\bigbluefish-server.old-') + IntToStr(Random(1000000)) + '.exe');
end;

procedure KillProcess(const Image: String);
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/im ' + Image + ' /f', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure RetireLoadedDll(const Name: String);
var
  Path, Retired: String;
begin
  Path := ExpandConstant('{app}\') + Name;
  if FileExists(Path) then
  begin
    Retired := ExpandConstant('{app}\bigbluefish_tsf-{#AppVersion}.old-') + IntToStr(Random(1000000)) + '.dll';
    RenameFile(Path, Retired);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  RetireServerExe;
  KillProcess('bigbluefish-server.exe');
  KillProcess('bigbluefish-settings.exe');
  RetireLoadedDll('{#TsfDll}');
  RetireLoadedDll('{#TsfDll32}');
  Result := '';
end;

procedure DeleteRetiredFiles(const Pattern: String; const Keep1: String; const Keep2: String);
var
  Dir, Path: String;
  Found: TFindRec;
begin
  Dir := ExpandConstant('{app}');
  if FindFirst(Dir + '\' + Pattern, Found) then
  begin
    try
      repeat
        if (CompareText(Found.Name, Keep1) <> 0) and (CompareText(Found.Name, Keep2) <> 0) then
        begin
          Path := Dir + '\' + Found.Name;
          if not DeleteFile(Path) then
            RestartReplace(Path, '');
        end;
      until not FindNext(Found);
    finally
      FindClose(Found);
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    DeleteRetiredFiles('bigbluefish_tsf*.dll', '{#TsfDll}', '{#TsfDll32}');
    DeleteRetiredFiles('bigbluefish-server.old-*.exe', '', '');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if CurUninstallStep = usUninstall then
    RetireServerExe;
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    if MsgBox('是否同时删除个人配置、词频学习数据与缓存目录（%APPDATA%\BigBlueFishIME 与 %LOCALAPPDATA%\BigBlueFishIME）？' + #13#10 + '点「否」将保留个人数据以便日后重装。', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{userappdata}\BigBlueFishIME'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\BigBlueFishIME'), True, True, True);
      Exec(ExpandConstant('{sys}\cmdkey.exe'), '/delete:BigBlueFishIME/DeepSeek', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    end;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  ErrorCode: Integer;
begin
  Result := True;
  if (CurPageID = wpFinished) and (not WizardSilent) and WizardIsTaskSelected('launchserver') then
    ShellExecAsOriginalUser('', ExpandConstant('{app}\bigbluefish-server.exe'), '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
end;
