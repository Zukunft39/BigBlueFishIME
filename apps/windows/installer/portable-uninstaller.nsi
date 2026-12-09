; BigBlueFishIME（大肥鱼输入法）便携版独立原生卸载向导生成器（NSIS Modern UI 2，官方简体中文）
; 打包阶段静默运行本生成器，产出标准原生 NSIS 卸载向导 `uninstall.exe` 放入便携版 ZIP。

Unicode True
ManifestDPIAware true
RequestExecutionLevel admin
SetCompressor /SOLID lzma

!ifndef APP_VERSION
  !define APP_VERSION "0.1.0"
!endif
!ifndef GEN_OUT
  !define GEN_OUT "..\..\..\target\installer\gen-portable-uninst.exe"
!endif
!ifndef UNINST_OUT
  !define UNINST_OUT "..\..\..\target\installer\portable-uninstall.exe"
!endif

!define APP_NAME "大肥鱼输入法（便携版）"
!define RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"

!include "MUI2.nsh"
!include "x64.nsh"
!include "Sections.nsh"

Name "${APP_NAME}"
OutFile "${GEN_OUT}"
SilentInstall silent
BrandingText "BigBlueFishIME v${APP_VERSION}"

!define MUI_UNABORTWARNING
!define MUI_ICON "..\tsf\resources\bigbluefish.ico"
!define MUI_UNICON "..\tsf\resources\bigbluefish.ico"
!define MUI_COMPONENTSPAGE_SMALLDESC

; --- 便携版标准多步卸载向导页面（与安装版完全一致的原生 Windows 体验）---
!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_COMPONENTS
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "SimpChinese"

; 生成器本体：静默运行写出独立原生 uninstall.exe 后即退出
Section ""
  WriteUninstaller "${UNINST_OUT}"
SectionEnd

Function un.onInit
  SetRegView 64
FunctionEnd

Section "un.停止进程、注销 TSF 输入法并清理自启与图标（必选）" UnSecCore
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
    IfFileExists "$INSTDIR\bigbluefish_tsf.dll" 0 +3
      nsExec::ExecToLog '"$WINDIR\System32\regsvr32.exe" /u /s "$INSTDIR\bigbluefish_tsf.dll"'
      Pop $0
  ${EnableX64FSRedirection}

  IfFileExists "$INSTDIR\bigbluefish_tsf-x86.dll" 0 +3
    nsExec::ExecToLog '"$WINDIR\SysWOW64\regsvr32.exe" /u /s "$INSTDIR\bigbluefish_tsf-x86.dll"'
    Pop $0

  DetailPrint "正在清理开机自启项、桌面快捷方式与系统图标…"
  DeleteRegValue HKCU "${RUN_KEY}" "BigBlueFishIME"
  DeleteRegValue HKCU "${RUN_KEY}" "BigBlueFishPet"

  SetShellVarContext current
  Delete "$DESKTOP\大肥鱼输入法.lnk"
  Delete "$DESKTOP\大肥鱼输入法设置.lnk"

  SetShellVarContext all
  Delete "$DESKTOP\大肥鱼输入法.lnk"
  Delete "$DESKTOP\大肥鱼输入法设置.lnk"
  RMDir /r "$APPDATA\BigBlueFishIME"
SectionEnd

Section "un.删除当前便携目录中的程序文件" UnSecFiles
  ; 安全守卫：防止在源码仓库内误删整个工程目录
  IfFileExists "$INSTDIR\Cargo.toml" skip_dir 0
  IfFileExists "$INSTDIR\.git\*.*" skip_dir 0

  DetailPrint "正在清理便携目录程序文件（被占用的 DLL 将在下次重启后自动删除）…"
  Delete /REBOOTOK "$INSTDIR\bigbluefish_tsf.dll"
  Delete /REBOOTOK "$INSTDIR\bigbluefish_tsf-x86.dll"
  Delete /REBOOTOK "$INSTDIR\BigBlueFishIME.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish-server.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish-settings.exe"
  Delete /REBOOTOK "$INSTDIR\bbf-dict-convert.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish-cli.exe"
  Delete /REBOOTOK "$INSTDIR\bigbluefish.ico"
  Delete /REBOOTOK "$INSTDIR\LICENSE"
  Delete /REBOOTOK "$INSTDIR\NOTICE.md"
  Delete /REBOOTOK "$INSTDIR\README.md"
  Delete /REBOOTOK "$INSTDIR\PORTABLE-README.txt"
  Delete /REBOOTOK "$INSTDIR\uninstall.exe"
  RMDir /r /REBOOTOK "$INSTDIR\assets"
  RMDir /r /REBOOTOK "$INSTDIR\pet"
  RMDir /r /REBOOTOK "$INSTDIR\data"
  RMDir /REBOOTOK "$INSTDIR"
  Goto done_dir

  skip_dir:
    DetailPrint "检测到当前目录包含源码仓库标记（Cargo.toml / .git），已安全跳过删除目录本身。"
  done_dir:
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
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecCore} "停止输入法进程、注销系统 64/32 位 TSF 输入法、移除开机自启项与系统图标（必选）。"
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecFiles} "删除当前便携文件夹中的全部程序文件与自身；如 TSF DLL 仍被其他软件占用，将自动登记于重启后删除。"
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecUserData} "彻底删除个人配置、词频学习记录与缓存（%APPDATA% 与 %LOCALAPPDATA%）；不勾选则保留。"
  !insertmacro MUI_DESCRIPTION_TEXT ${UnSecCred} "从 Windows 凭据管理器中移除已保存的 DeepSeek API 密钥。"
!insertmacro MUI_UNFUNCTION_DESCRIPTION_END
