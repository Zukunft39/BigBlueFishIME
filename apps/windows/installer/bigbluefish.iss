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
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
PrivilegesRequired=admin
CloseApplications=no
OutputDir={#Repo}\target\installer
OutputBaseFilename=bigbluefish-ime-{#AppVersion}-windows-x86_64-setup
SetupIconFile={#Repo}\apps\windows\tsf\resources\bigbluefish.ico
UninstallDisplayIcon={app}\bigbluefish.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
FinishedLabel=安装完成。请注销后重新登录（或重启电脑），大肥鱼输入法才会在所有应用里生效。%n%n不方便注销的话，先关掉再重新打开要打字的应用也可以。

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
Name: "{commonstartup}\BigBlueFishIME Server"; Filename: "{app}\bigbluefish-server.exe"; WorkingDir: "{app}"; IconFilename: "{app}\bigbluefish.ico"

[Run]
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /grant *S-1-15-2-1:(OI)(CI)RX /T /C /Q"; Flags: runhidden waituntilterminated; StatusMsg: "配置应用容器权限…"
Filename: "{sys}\regsvr32.exe"; Parameters: "/s ""{app}\{#TsfDll}"""; Flags: runhidden waituntilterminated; StatusMsg: "注册输入法…"
Filename: "{syswow64}\regsvr32.exe"; Parameters: "/s ""{app}\{#TsfDll32}"""; Flags: runhidden waituntilterminated skipifdoesntexist; StatusMsg: "注册输入法（32 位）…"

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/im bigbluefish-server.exe /f"; Flags: runhidden; RunOnceId: "KillServer"
Filename: "{sys}\taskkill.exe"; Parameters: "/im bigbluefish-settings.exe /f"; Flags: runhidden; RunOnceId: "KillSettings"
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
  if (CurPageID = wpFinished) and (not WizardSilent) then
    ShellExecAsOriginalUser('', ExpandConstant('{app}\bigbluefish-server.exe'), '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
end;
