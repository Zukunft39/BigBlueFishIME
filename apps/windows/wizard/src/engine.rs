//! 安装与卸载执行引擎：
//! - 安装：停旧进程、配置 UWP AppContainer 权限、注册 64/32 位 TSF DLL、复制系统图标、
//!   可选配置开机自启、创建桌面快捷方式（设置）、立即启动后台服务（非提权用户态）。
//! - 卸载：停输入法/设置/桌宠进程、反注册 64/32 位 TSF DLL、清理自启项/桌面快捷方式/系统图标、
//!   可选清理用户配置与学习数据及 DeepSeek 凭据、删除便携目录（锁定 DLL 走 `MoveFileExW` 重启后删）。

use std::path::{Path, PathBuf};

#[derive(Debug, Clone)]
pub struct InstallOptions {
    pub install_dir: PathBuf,
    pub install_system_icon: bool,
    pub enable_autostart: bool,
    pub create_desktop_shortcut: bool,
    pub launch_server: bool,
}

#[derive(Debug, Clone, Default)]
pub struct InstallReport {
    pub missing_tsf_dll: bool,
    pub registered_64: bool,
    pub registered_32: bool,
    pub warning: Option<String>,
}

#[derive(Debug, Clone)]
pub struct UninstallOptions {
    pub install_dir: PathBuf,
    pub remove_autostart: bool,
    pub remove_program_files: bool,
    pub remove_user_data: bool,
    pub remove_credential: bool,
}

#[derive(Debug, Clone, Default)]
pub struct UninstallReport {
    pub need_reboot: bool,
    pub schedule_self_delete: bool,
    pub skipped_dir_reason: Option<String>,
}

const RUN_KEY_PATH: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
const RUN_VALUE_IME: &str = "BigBlueFishIME";
const RUN_VALUE_PET: &str = "BigBlueFishPet";
const DESKTOP_SHORTCUT_NAME: &str = "大肥鱼输入法设置.lnk";

/// 防止误删源码仓库、驱动器根目录或系统目录的安全守卫。
pub fn is_safe_to_delete_dir(dir: &Path) -> bool {
    if dir.parent().is_none() {
        return false;
    }
    // 源码仓库保护：存在 Cargo.toml 或 .git 时绝不删除目录本身
    if dir.join("Cargo.toml").is_file() || dir.join(".git").exists() {
        return false;
    }
    // 至少要有 BigBlueFishIME 的典型文件特征
    let has_marker = dir.join("bigbluefish-server.exe").is_file()
        || dir.join("bigbluefish_tsf.dll").is_file()
        || dir.join("bigbluefish-uninstall.exe").is_file()
        || dir.join("bigbluefish-install.exe").is_file();
    if !has_marker {
        return false;
    }
    // 避免在 cargo target/release 下误删编译缓存目录
    let normalized = dir.to_string_lossy().replace('/', "\\").to_lowercase();
    if normalized.ends_with("\\target\\release") || normalized.ends_with("\\target\\debug") {
        return false;
    }
    true
}

#[cfg(windows)]
pub fn run_install(
    options: &InstallOptions,
    mut on_progress: impl FnMut(u32, &str),
) -> InstallReport {
    use std::os::windows::process::CommandExt;
    use std::process::Command;

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let mut report = InstallReport::default();

    let dll64 = options.install_dir.join("bigbluefish_tsf.dll");
    if !dll64.is_file() {
        report.missing_tsf_dll = true;
        report.warning =
            Some("未在当前目录找到 bigbluefish_tsf.dll，请在便携包解压目录内运行。".to_owned());
        on_progress(100, "未找到输入法核心 DLL，安装未执行。");
        return report;
    }

    // 1. 停止已运行的旧服务，避免覆盖或注册冲突
    on_progress(15, "正在停止旧版大肥鱼输入法服务…");
    stop_related_processes(&options.install_dir);
    std::thread::sleep(std::time::Duration::from_millis(250));

    let sys_root = std::env::var_os("SystemRoot")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));

    // 2. 配置 UWP 应用容器读取与执行权限（让 Edge / 商店 / 系统搜索框可加载 TSF DLL）
    on_progress(35, "正在配置 UWP 应用容器权限…");
    let _ = Command::new(sys_root.join(r"System32\icacls.exe"))
        .arg(&options.install_dir)
        .args(["/grant", "*S-1-15-2-1:(OI)(CI)RX", "/T", "/C", "/Q"])
        .creation_flags(CREATE_NO_WINDOW)
        .status();

    // 3. 注册 64 位与 32 位 TSF DLL
    on_progress(55, "正在注册 64 位 / 32 位 TSF 输入法…");
    if let Ok(status) = Command::new(sys_root.join(r"System32\regsvr32.exe"))
        .args(["/s"])
        .arg(&dll64)
        .creation_flags(CREATE_NO_WINDOW)
        .status()
    {
        report.registered_64 = status.success();
    }
    let dll32 = options.install_dir.join("bigbluefish_tsf-x86.dll");
    let regsvr32_x86 = sys_root.join(r"SysWOW64\regsvr32.exe");
    if dll32.is_file()
        && regsvr32_x86.is_file()
        && let Ok(status) = Command::new(regsvr32_x86)
            .args(["/s"])
            .arg(&dll32)
            .creation_flags(CREATE_NO_WINDOW)
            .status()
    {
        report.registered_32 = status.success();
    }
    if !report.registered_64 {
        report.warning =
            Some("64 位 TSF 输入法注册返回非零状态，请确认以管理员身份运行。".to_owned());
    }

    // 4. 可选：安装系统图标到 %ProgramData%\BigBlueFishIME
    if options.install_system_icon {
        on_progress(70, "正在安装输入法系统图标…");
        let src_ico = options.install_dir.join("bigbluefish.ico");
        if src_ico.is_file()
            && let Some(prog_data) = std::env::var_os("ProgramData")
        {
            let dst_dir = PathBuf::from(prog_data).join("BigBlueFishIME");
            if std::fs::create_dir_all(&dst_dir).is_ok() {
                let _ = std::fs::copy(&src_ico, dst_dir.join("bigbluefish.ico"));
            }
        }
    }

    // 5. 可选：配置当前用户开机自启（bigbluefish-server.exe）
    if options.enable_autostart {
        on_progress(80, "正在配置开机自动启动…");
        let server_exe = options.install_dir.join("bigbluefish-server.exe");
        if server_exe.is_file()
            && let Ok(key) = windows_registry::CURRENT_USER.create(RUN_KEY_PATH)
        {
            let cmd = format!("\"{}\"", server_exe.display());
            let _ = key.set_string(RUN_VALUE_IME, &cmd);
        }
    }

    // 6. 可选：创建桌面快捷方式（大肥鱼输入法设置）
    if options.create_desktop_shortcut {
        on_progress(90, "正在创建桌面快捷方式…");
        let settings_exe = options.install_dir.join("bigbluefish-settings.exe");
        let icon_file = options.install_dir.join("bigbluefish.ico");
        if settings_exe.is_file() {
            create_desktop_shortcut(
                &settings_exe,
                &options.install_dir,
                icon_file.is_file().then_some(icon_file.as_path()),
            );
        }
    }

    // 7. 可选：通过 explorer.exe 以普通用户权限启动后台服务
    if options.launch_server {
        on_progress(96, "正在启动大肥鱼输入法后台服务…");
        let server_exe = options.install_dir.join("bigbluefish-server.exe");
        if server_exe.is_file() {
            let _ = Command::new(sys_root.join("explorer.exe"))
                .arg(&server_exe)
                .spawn();
        }
    }

    on_progress(100, "安装完成！");
    report
}

#[cfg(windows)]
pub fn run_uninstall(
    options: &UninstallOptions,
    mut on_progress: impl FnMut(u32, &str),
) -> UninstallReport {
    use std::os::windows::process::CommandExt;
    use std::process::Command;

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let mut report = UninstallReport::default();

    // 1. 停止正在运行的输入法服务、设置程序以及本目录的桌宠进程
    on_progress(15, "正在停止大肥鱼输入法与桌宠进程…");
    stop_related_processes(&options.install_dir);
    std::thread::sleep(std::time::Duration::from_millis(350));

    // 2. 反注册 64 位与 32 位 TSF DLL
    on_progress(35, "正在注销 64 位 / 32 位 TSF 输入法…");
    let sys_root = std::env::var_os("SystemRoot")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));
    let dll64 = options.install_dir.join("bigbluefish_tsf.dll");
    if dll64.is_file() {
        let _ = Command::new(sys_root.join(r"System32\regsvr32.exe"))
            .args(["/u", "/s"])
            .arg(&dll64)
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }
    let dll32 = options.install_dir.join("bigbluefish_tsf-x86.dll");
    let regsvr32_x86 = sys_root.join(r"SysWOW64\regsvr32.exe");
    if dll32.is_file() && regsvr32_x86.is_file() {
        let _ = Command::new(regsvr32_x86)
            .args(["/u", "/s"])
            .arg(&dll32)
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }

    // 3. 移除输入法与桌宠开机自启项、桌面快捷方式与系统级图标目录
    on_progress(55, "正在清理开机自启、桌面快捷方式与系统图标…");
    if options.remove_autostart {
        if let Ok(key) = windows_registry::CURRENT_USER.create(RUN_KEY_PATH) {
            let _ = key.remove_value(RUN_VALUE_IME);
            let _ = key.remove_value(RUN_VALUE_PET);
        }
        remove_desktop_shortcut();
        if let Some(prog_data) = std::env::var_os("ProgramData") {
            let icon_dir = PathBuf::from(prog_data).join("BigBlueFishIME");
            let _ = std::fs::remove_dir_all(icon_dir);
        }
    }

    // 4. 可选：清理个人配置、学习词频、缓存与 DeepSeek 凭据
    on_progress(75, "正在处理用户数据与凭据…");
    if options.remove_user_data {
        if let Some(roaming) = std::env::var_os("APPDATA") {
            let _ = std::fs::remove_dir_all(PathBuf::from(roaming).join("BigBlueFishIME"));
        }
        if let Some(local) = std::env::var_os("LOCALAPPDATA") {
            let _ = std::fs::remove_dir_all(PathBuf::from(local).join("BigBlueFishIME"));
        }
    }
    if options.remove_credential {
        delete_deepseek_credential();
    }

    // 5. 可选：清理便携目录中的程序文件（锁定中的 DLL 走 MoveFileExW 重启后自动删）
    if options.remove_program_files {
        on_progress(90, "正在清理便携目录中的程序文件…");
        if is_safe_to_delete_dir(&options.install_dir) {
            let self_exe = std::env::current_exe().ok();
            report.need_reboot =
                remove_dir_contents_except(&options.install_dir, self_exe.as_deref());
            report.schedule_self_delete = true;
        } else {
            report.skipped_dir_reason =
                Some("检测到当前处于开发环境或非便携目录，已跳过删除目录本身。".to_owned());
        }
    }

    on_progress(100, "卸载已完成！");
    report
}

/// 进程退出前调用：在 `%TEMP%` 释放一次性隐身清理脚本，删除 `bigbluefish-uninstall.exe` 与外层目录。
#[cfg(windows)]
pub fn launch_self_delete(install_dir: &Path, need_reboot: bool) {
    use std::os::windows::process::CommandExt;
    use std::process::Command;

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let Ok(self_exe) = std::env::current_exe() else {
        return;
    };
    if need_reboot {
        schedule_delete_on_reboot(&self_exe);
        schedule_delete_on_reboot(install_dir);
    }
    let temp_bat = std::env::temp_dir().join(format!("bbf-uninstall-{}.cmd", std::process::id()));
    let script = format!(
        "@echo off\r\nping 127.0.0.1 -n 3 >nul\r\ndel /f /q \"{}\" >nul 2>&1\r\nrmdir /s /q \"{}\" >nul 2>&1\r\ndel /f /q \"%~f0\" >nul 2>&1\r\n",
        self_exe.display(),
        install_dir.display()
    );
    if std::fs::write(&temp_bat, script).is_ok() {
        let _ = Command::new("cmd.exe")
            .args(["/c"])
            .arg(&temp_bat)
            .creation_flags(CREATE_NO_WINDOW)
            .spawn();
    }
}

#[cfg(windows)]
fn desktop_shortcut_path() -> Option<PathBuf> {
    use windows::Win32::System::Com::CoTaskMemFree;
    use windows::Win32::UI::Shell::{FOLDERID_Desktop, KF_FLAG_DEFAULT, SHGetKnownFolderPath};

    unsafe {
        let raw = SHGetKnownFolderPath(&FOLDERID_Desktop, KF_FLAG_DEFAULT, None).ok()?;
        let desktop = raw.to_string().ok();
        CoTaskMemFree(Some(raw.0 as *const _));
        desktop.map(|dir| PathBuf::from(dir).join(DESKTOP_SHORTCUT_NAME))
    }
}

#[cfg(windows)]
fn create_desktop_shortcut(target_exe: &Path, work_dir: &Path, icon_path: Option<&Path>) {
    use windows::Win32::System::Com::{
        CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx,
        CoUninitialize, IPersistFile,
    };
    use windows::Win32::UI::Shell::{IShellLinkW, ShellLink};
    use windows::core::{HSTRING, Interface, w};

    let Some(lnk_path) = desktop_shortcut_path() else {
        return;
    };
    unsafe {
        let init_hr = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        if let Ok(link) = CoCreateInstance::<_, IShellLinkW>(&ShellLink, None, CLSCTX_INPROC_SERVER)
        {
            let _ = link.SetPath(&HSTRING::from(target_exe.as_os_str()));
            let _ = link.SetWorkingDirectory(&HSTRING::from(work_dir.as_os_str()));
            let _ = link.SetDescription(w!("大肥鱼输入法（BigBlueFishIME）设置"));
            if let Some(ico) = icon_path {
                let _ = link.SetIconLocation(&HSTRING::from(ico.as_os_str()), 0);
            }
            if let Ok(persist) = link.cast::<IPersistFile>() {
                let _ = persist.Save(&HSTRING::from(lnk_path.as_os_str()), true);
            }
        }
        if init_hr.is_ok() {
            CoUninitialize();
        }
    }
}

#[cfg(windows)]
fn remove_desktop_shortcut() {
    if let Some(lnk_path) = desktop_shortcut_path() {
        let _ = std::fs::remove_file(lnk_path);
    }
}

#[cfg(windows)]
fn stop_related_processes(install_dir: &Path) {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW,
        TH32CS_SNAPPROCESS,
    };
    use windows::Win32::System::Threading::{
        OpenProcess, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_TERMINATE,
        QueryFullProcessImageNameW, TerminateProcess,
    };
    use windows::core::PWSTR;

    let my_pid = std::process::id();
    let pet_prefix = install_dir.join("pet").to_string_lossy().to_lowercase();

    let Ok(snapshot) = (unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) }) else {
        return;
    };
    let mut entry = PROCESSENTRY32W {
        dwSize: size_of::<PROCESSENTRY32W>() as u32,
        ..Default::default()
    };
    if unsafe { Process32FirstW(snapshot, &mut entry) }.is_ok() {
        loop {
            let pid = entry.th32ProcessID;
            if pid != my_pid && pid != 0 {
                let len = entry
                    .szExeFile
                    .iter()
                    .position(|&c| c == 0)
                    .unwrap_or(entry.szExeFile.len());
                let name = String::from_utf16_lossy(&entry.szExeFile[..len]).to_lowercase();
                let is_ime_proc =
                    name == "bigbluefish-server.exe" || name == "bigbluefish-settings.exe";
                let is_python = name == "pythonw.exe" || name == "python.exe";
                if is_ime_proc || is_python {
                    let should_kill = if is_ime_proc {
                        true
                    } else if let Ok(h) =
                        unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) }
                    {
                        let mut buf = [0u16; 1024];
                        let mut cap = buf.len() as u32;
                        let matched = unsafe {
                            QueryFullProcessImageNameW(
                                h,
                                PROCESS_NAME_WIN32,
                                PWSTR(buf.as_mut_ptr()),
                                &mut cap,
                            )
                        }
                        .is_ok()
                            && String::from_utf16_lossy(&buf[..cap as usize])
                                .to_lowercase()
                                .starts_with(&pet_prefix);
                        let _ = unsafe { CloseHandle(h) };
                        matched
                    } else {
                        false
                    };
                    if should_kill
                        && let Ok(h) = unsafe { OpenProcess(PROCESS_TERMINATE, false, pid) }
                    {
                        let _ = unsafe { TerminateProcess(h, 0) };
                        let _ = unsafe { CloseHandle(h) };
                    }
                }
            }
            if unsafe { Process32NextW(snapshot, &mut entry) }.is_err() {
                break;
            }
        }
    }
    let _ = unsafe { CloseHandle(snapshot) };
}

#[cfg(windows)]
fn delete_deepseek_credential() {
    use windows::Win32::Security::Credentials::{CRED_TYPE_GENERIC, CredDeleteW};
    use windows::core::w;
    let _ = unsafe { CredDeleteW(w!("BigBlueFishIME/DeepSeek"), CRED_TYPE_GENERIC, Some(0)) };
}

#[cfg(windows)]
fn schedule_delete_on_reboot(path: &Path) {
    use windows::Win32::Storage::FileSystem::{MOVEFILE_DELAY_UNTIL_REBOOT, MoveFileExW};
    use windows::core::{HSTRING, PCWSTR};
    let wide = HSTRING::from(path.as_os_str());
    let _ = unsafe { MoveFileExW(&wide, PCWSTR::null(), MOVEFILE_DELAY_UNTIL_REBOOT) };
}

#[cfg(windows)]
fn remove_dir_contents_except(dir: &Path, skip_file: Option<&Path>) -> bool {
    let mut need_reboot = false;
    let skip_lower = skip_file.map(|p| p.to_string_lossy().to_lowercase());
    let Ok(entries) = std::fs::read_dir(dir) else {
        return false;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        if let Some(skip) = &skip_lower
            && path.to_string_lossy().to_lowercase() == *skip
        {
            continue;
        }
        if path.is_dir() {
            need_reboot |= remove_dir_contents_except(&path, skip_file);
            if std::fs::remove_dir(&path).is_err() {
                schedule_delete_on_reboot(&path);
                need_reboot = true;
            }
        } else if std::fs::remove_file(&path).is_err() {
            schedule_delete_on_reboot(&path);
            need_reboot = true;
        }
    }
    need_reboot
}

#[cfg(test)]
mod tests {
    use super::is_safe_to_delete_dir;
    use std::path::Path;

    #[test]
    fn refuses_drive_root_and_source_repo() {
        assert!(!is_safe_to_delete_dir(Path::new(r"C:\")));
        let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
        assert!(!is_safe_to_delete_dir(&repo));
    }

    #[test]
    fn accepts_clean_portable_folder_with_marker() {
        let dir = std::env::temp_dir().join(format!("bbf-wizard-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        assert!(!is_safe_to_delete_dir(&dir));
        std::fs::write(dir.join("bigbluefish-install.exe"), b"").unwrap();
        assert!(is_safe_to_delete_dir(&dir));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
