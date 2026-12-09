; BigBlueFishIME（大肥鱼输入法）Windows 标准安装程序（NSIS Modern UI 2，官方简体中文）
; 独立安装到 Program Files\BigBlueFishIME，完全原生安装与卸载向导流程。

Unicode True
ManifestDPIAware true
RequestExecutionLevel admin
SetCompressor /SOLID lzma

!ifndef APP_VERSION
  !define APP_VERSION "0.1.0"
!endif
!ifndef APP_VERSION_NUM
  !define APP_VERSION_NUM "0.1.0.0"
!endif
!ifndef OUT_FILE
  !define OUT_FILE "..\..\..\dist\bigbluefish-ime-${APP_VERSION}-windows-x86_64-setup.exe"
!endif

!define APP_NAME "大肥鱼输入法"
!define APP_EN_NAME "BigBlueFishIME"
!define APP_PUBLISHER "BigBlueFishIME"
!define APP_URL "https://github.com/Zukunft39/BigBlueFishIME"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\BigBlueFishIME"
!define RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define REPO "..\..\.."
!define TSF_DLL64 "bigbluefish_tsf.dll"
!define TSF_DLL32 "bigbluefish_tsf-x86.dll"

!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "${OUT_FILE}"
InstallDir "$PROGRAMFILES64\BigBlueFishIME"
InstallDirRegKey HKLM "${UNINST_KEY}" "InstallLocation"
BrandingText "BigBlueFishIME v${APP_VERSION}"

VIProductVersion "${APP_VERSION_NUM}"
VIAddVersionKey /LANG=2052 "ProductName" "${APP_NAME} (${APP_EN_NAME})"
VIAddVersionKey /LANG=2052 "FileDescription" "${APP_NAME} Windows x86_64 安装程序"
VIAddVersionKey /LANG=2052 "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=2052 "FileVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "LegalCopyright" "GPL-3.0-or-later"

; --- MUI2 经典原生向导外观配置 ---
!define MUI_ABORTWARNING
!define MUI_UNABORTWARNING
!define MUI_ICON "..\tsf\resources\bigbluefish.ico"
!define MUI_UNICON "..\tsf\resources\bigbluefish.ico"
!define MUI_COMPONENTSPAGE_SMALLDESC

; 开始菜单文件夹变量
Var StartMenuFolder
!define MUI_STARTMENUPAGE_REGISTRY_ROOT "HKLM"
!define MUI_STARTMENUPAGE_REGISTRY_KEY "${UNINST_KEY}"
!define MUI_STARTMENUPAGE_REGISTRY_VALUENAME "StartMenuFolder"
!define MUI_STARTMENUPAGE_DEFAULTFOLDER "${APP_NAME}"

; 完成页：立即启动与注销/重启提示
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "立即启动大肥鱼输入法"
!define MUI_FINISHPAGE_RUN_FUNCTION "LaunchAsNormalUser"
!define MUI_FINISHPAGE_TEXT "安装程序已在你的计算机上安装 ${APP_NAME} ${APP_VERSION}。$\r$\n$\r$\n请注销后重新登录（或关闭并重新打开要打字的应用），按 Win + 空格 即可切换到「大肥鱼输入法」。$\r$\n$\r$\n点击「完成」关闭安装向导。"

; --- 标准多步安装向导页面 ---
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${REPO}\LICENSE"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_STARTMENU Application $StartMenuFolder
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; --- 标准多步卸载向导页面 ---
!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_COMPONENTS
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

; --- 官方内置完整简体中文 ---
!insertmacro MUI_LANGUAGE "SimpChinese"

; --- 安装初始化：校验 64 位 Windows 并启用 64 位注册表视图 ---
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "本安装包仅支持 64 位 Windows 10 / 11。"
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd

Function un.onInit
  SetRegView 64
FunctionEnd

; 以普通非提权用户身份启动 BigBlueFishIME.exe，避免后台输入法服务继承管理员权限
Function LaunchAsNormalUser
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\BigBlueFishIME.exe"'
FunctionEnd

; ============================================================================
; 安装组件
; ============================================================================
Section "大肥鱼输入法核心组件（必选）" SecCore
  SectionIn RO

  ; 1) 覆盖安装前先停止运行中的旧进程
  DetailPrint "正在停止运行中的旧版进程…"
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /IM bigbluefish-server.exe /F'
  Pop $0
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /IM bigbluefish-settings.exe /F'
  Pop $0
  Sleep 250

  ; 2) 释放核心程序与数据文件
  SetOutPath "$INSTDIR"
  File "${REPO}\target\release\BigBlueFishIME.exe"
  File "${REPO}\target\release\bigbluefish-server.exe"
  File "${REPO}\target\release\bigbluefish-settings.exe"
  File "${REPO}\target\release\bigbluefish_tsf.dll"
  File "${REPO}\target\release\bbf-dict-convert.exe"
  File "${REPO}\target\release\bigbluefish-cli.exe"
  File "..\tsf\resources\bigbluefish.ico"
  File "${REPO}\LICENSE"
  File "${REPO}\NOTICE.md"
  File "${REPO}\README.md"

  SetOutPath "$INSTDIR\assets\emoji"
  File /r "${REPO}\assets\emoji\*.*"
  SetOutPath "$INSTDIR\assets\levels"
  File /r "${REPO}\assets\levels\*.*"
  SetOutPath "$INSTDIR\assets\sample"
  File /r "${REPO}\assets\sample\*.*"

  ; 系统级输入法图标目录（语言栏图标：%ProgramData%\BigBlueFishIME）
  SetShellVarContext all
  CreateDirectory "$APPDATA\BigBlueFishIME"
  CopyFiles /SILENT "$INSTDIR\bigbluefish.ico" "$APPDATA\BigBlueFishIME\bigbluefish.ico"

  ; 3) 64 位原生系统工具：配置 UWP 应用容器读取/执行权限并注册 64 位 TSF DLL
  DetailPrint "正在配置 UWP 应用容器权限并注册 64 位 TSF 输入法…"
  ${DisableX64FSRedirection}
    nsExec::ExecToLog '"$WINDIR\System32\icacls.exe" "$INSTDIR" /grant *S-1-15-2-1:(OI)(CI)RX /T /C /Q'
    Pop $0
    nsExec::ExecToLog '"$WINDIR\System32\regsvr32.exe" /s "$INSTDIR\${TSF_DLL64}"'
    Pop $0
  ${EnableX64FSRedirection}

  ; 4) 写出原生标准卸载程序与控制面板注册表项
  WriteUninstaller "$INSTDIR\uninstall.exe"

  !insertmacro MUI_STARTMENU_WRITE_BEGIN Application
    CreateDirectory "$SMPROGRAMS\$StartMenuFolder"
    CreateShortcut "$SMPROGRAMS\$StartMenuFolder\大肥鱼输入法.lnk" "$INSTDIR\BigBlueFishIME.exe" "" "$INSTDIR\bigbluefish.ico" 0
    CreateShortcut "$SMPROGRAMS\$StartMenuFolder\大肥鱼输入法设置.lnk" "$INSTDIR\bigbluefish-settings.exe" "" "$INSTDIR\bigbluefish.ico" 0
    CreateShortcut "$SMPROGRAMS\$StartMenuFolder\卸载大肥鱼输入法.lnk" "$INSTDIR\uninstall.exe" "" "$INSTDIR\bigbluefish.ico" 0
  !insertmacro MUI_STARTMENU_WRITE_END

  WriteRegStr HKLM "${UNINST_KEY}" "DisplayName" "${APP_NAME} (${APP_EN_NAME})"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "${UNINST_KEY}" "URLInfoAbout" "${APP_URL}"
  WriteRegStr HKLM "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\bigbluefish.ico"
  WriteRegStr HKLM "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKLM "${UNINST_KEY}" "EstimatedSize" "$0"
SectionEnd

Section "32 位应用程序兼容支持（推荐）" SecX86
  SetOutPath "$INSTDIR"
  File "/oname=${TSF_DLL32}" "${REPO}\target\i686-pc-windows-msvc\release\bigbluefish_tsf.dll"
  DetailPrint "正在注册 32 位 TSF 输入法…"
  nsExec::ExecToLog '"$WINDIR\SysWOW64\regsvr32.exe" /s "$INSTDIR\${TSF_DLL32}"'
  Pop $0
SectionEnd

Section "开机自动启动大肥鱼输入法（推荐）" SecAutostart
  WriteRegStr HKCU "${RUN_KEY}" "BigBlueFishIME" '"$INSTDIR\BigBlueFishIME.exe" --autostart'
SectionEnd

Section "创建桌面快捷方式" SecDesktop
  SetShellVarContext all
  CreateShortcut "$DESKTOP\大肥鱼输入法.lnk" "$INSTDIR\BigBlueFishIME.exe" "" "$INSTDIR\bigbluefish.ico" 0
SectionEnd

Section "大肥鱼英语学习桌宠脚本" SecPet
  SetOutPath "$INSTDIR\pet"
  File "${REPO}\pet\pyproject.toml"
  File "${REPO}\pet\uv.lock"
  File "${REPO}\pet\run_pet.pyw"
  File "${REPO}\pet\启动桌宠.cmd"
  File "${REPO}\pet\来源与许可.md"

  SetOutPath "$INSTDIR\pet\pet"
  File "${REPO}\pet\pet\*.py"

  SetOutPath "$INSTDIR\pet\tools"
  File "${REPO}\pet\tools\*.py"

  SetOutPath "$INSTDIR\pet\assets"
  File "${REPO}\pet\assets\domain-en.tsv"
  File "${REPO}\pet\assets\domain-words.tsv"
  File "${REPO}\pet\assets\icon.ico"
  File "${REPO}\pet\assets\icon.png"
  File "${REPO}\pet\assets\lock.json"
SectionEnd

; 组件描述文案
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore} "安装大肥鱼输入法核心服务、64 位 TSF 输入法引擎、图形设置程序与主启动程序（必选）。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecX86} "安装并注册 32 位 TSF 输入法组件，确保在老旧 32 位桌面软件中也能正常打字。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAutostart} "登录 Windows 时静默启动大肥鱼输入法后台服务。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "在桌面创建「大肥鱼输入法」快捷方式图标。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecPet} "附带大肥鱼英语学习桌宠源码与词表资源（需配合 uv / Python 3.13 运行）。"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; ============================================================================
; 卸载组件（标准多步卸载向导）
; ============================================================================
Section "un.移除大肥鱼输入法并注销 TSF 组件（必选）" UnSecCore
  SectionIn RO

  DetailPrint "正在停止大肥鱼输入法与设置进程…"
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /IM bigbluefish-server.exe /F'
  Pop $0
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /IM bigbluefish-settings.exe /F'
  Pop $0
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /IM BigBlueFishIME.exe /F'
  Pop $0
  Sleep 350

  DetailPrint "正在注销 64 位与 32 位 TSF 输入法…"
  ${DisableX64FSRedirection}
    IfFileExists "$INSTDIR\${TSF_DLL64}" 0 +3
      nsExec::ExecToLog '"$WINDIR\System32\regsvr32.exe" /u /s "$INSTDIR\${TSF_DLL64}"'
      Pop $0
  ${EnableX64FSRedirection}

  IfFileExists "$INSTDIR\${TSF_DLL32}" 0 +3
    nsExec::ExecToLog '"$WINDIR\SysWOW64\regsvr32.exe" /u /s "$INSTDIR\${TSF_DLL32}"'
    Pop $0

  DetailPrint "正在清理开机自启项、快捷方式与系统图标…"
  DeleteRegValue HKCU "${RUN_KEY}" "BigBlueFishIME"
  DeleteRegValue HKCU "${RUN_KEY}" "BigBlueFishPet"

  SetShellVarContext current
  Delete "$DESKTOP\大肥鱼输入法.lnk"
  Delete "$DESKTOP\大肥鱼输入法设置.lnk"

  SetShellVarContext all
  Delete "$DESKTOP\大肥鱼输入法.lnk"
  Delete "$DESKTOP\大肥鱼输入法设置.lnk"

  !insertmacro MUI_STARTMENU_GETFOLDER Application $StartMenuFolder
  Delete "$SMPROGRAMS\$StartMenuFolder\大肥鱼输入法.lnk"
  Delete "$SMPROGRAMS\$StartMenuFolder\大肥鱼输入法设置.lnk"
  Delete "$SMPROGRAMS\$StartMenuFolder\卸载大肥鱼输入法.lnk"
  RMDir "$SMPROGRAMS\$StartMenuFolder"

  RMDir /r "$APPDATA\BigBlueFishIME"
  DeleteRegKey HKLM "${UNINST_KEY}"

  DetailPrint "正在清理安装目录程序文件（被占用的 DLL 将在重启后自动删除）…"
  Delete /REBOOTOK "$INSTDIR\${TSF_DLL64}"
  Delete /REBOOTOK "$INSTDIR\${TSF_DLL32}"
  Delete /REBOOTOK "$INSTDIR\bigbluefish-server.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish-settings.exe"
  Delete /REBOOTOK "$INSTDIR\BigBlueFishIME.exe"
  Delete /REBOOTOK "$INSTDIR\bbf-dict-convert.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish-cli.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish.ico"
  Delete /REBOOTOK "$INSTDIR\LICENSE"
  Delete /REBOOTOK "$INSTDIR\NOTICE.md"
  Delete /REBOOTOK "$INSTDIR\README.md"
  Delete /REBOOTOK "$INSTDIR\uninstall.exe"
  RMDir /r /REBOOTOK "$INSTDIR\assets"
  RMDir /r /REBOOTOK "$INSTDIR\pet"
  RMDir /r /REBOOTOK "$INSTDIR\data"
  RMDir /REBOOTOK "$INSTDIR"
SectionEnd

Section /o "un.同时删除个人配置、词频学习数据与缓存" UnSecUserData
  DetailPrint "正在删除 %APPDATA%\BigBlueFishIME 与 %LOCALAPPDATA%\BigBlueFishIME…"
  SetShellVarContext current
  RMDir /r "$APPDATA\BigBlueFishIME"
  RMDir /r "$LOCALAPPDATA\BigBlueFishIME"
SectionEnd

Section /o "un.同时删除已保存的 DeepSeek API 凭据" UnSecCred
  DetailPrint "正在删除 Windows 凭据管理器中的 BigBlueFishIME/DeepSeek…"
  ${DisableX64FSRedirection}
    nsExec::ExecToLog '"$WINDIR\System32\cmdkey.exe" /delete:BigBlueFishIME/DeepSeek'
    Pop $0
  ${EnableX64FSRedirection}
SectionEnd

!insertmacro MUI_UNFUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecCore} "停止后台进程、注销系统 TSF 输入法、清理自启项与快捷方式并移除程序文件（必选）。"
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecUserData} "彻底删除个人配置、词频学习记录与运行缓存，删除后无法恢复；不勾选则保留以便日后重装。"
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecCred} "从 Windows 凭据管理器中删除已保存的 DeepSeek API 密钥。"
!insertmacro MUI_UNFUNCTION_DESCRIPTION_END
