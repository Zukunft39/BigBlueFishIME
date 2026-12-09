//! BigBlueFishIME（大肥鱼输入法）主启动程序（`BigBlueFishIME.exe`）。
//!
//! 双击即可作为大肥鱼输入法的启动入口：
//! - 首次运行（或便携目录移动后）自动提权完成一次 TSF 64/32 位注册、UWP 应用容器权限与系统图标配置，
//!   并在当前用户下开启开机自启；
//! - 确保 `bigbluefish-server.exe` 以普通用户权限运行；
//! - 交互式双击时打开 `bigbluefish-settings.exe`（开机 `--autostart` 模式静默拉起后台服务，不弹窗）。

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::{Path, PathBuf};

const TSF_CLSID: &str = "{A7B3E410-8C52-4F6D-9B1A-3E7C902D4F18}";
const RUN_KEY_PATH: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
const RUN_VALUE_IME: &str = "BigBlueFishIME";

/// 定位当前目录下的 64 位与 32 位 TSF DLL（兼容便携版固定文件名与安装版带版本号文件名）。
fn find_tsf_dlls(app_dir: &Path) -> (Option<PathBuf>, Option<PathBuf>) {
    let direct64 = app_dir.join("bigbluefish_tsf.dll");
    let direct32 = app_dir.join("bigbluefish_tsf-x86.dll");
    let mut dll64 = direct64.is_file().then_some(direct64);
    let mut dll32 = direct32.is_file().then_some(direct32);

    if (dll64.is_none() || dll32.is_none())
        && let Ok(entries) = std::fs::read_dir(app_dir)
    {
        for entry in entries.flatten() {
            let path = entry.path();
            if !path.is_file() {
                continue;
            }
            let name = entry.file_name().to_string_lossy().to_lowercase();
            if !name.starts_with("bigbluefish_tsf")
                || !name.ends_with(".dll")
                || name.contains(".old-")
            {
                continue;
            }
            if name.ends_with("-x86.dll") {
                if dll32.is_none() {
                    dll32 = Some(path);
                }
            } else if dll64.is_none() {
                dll64 = Some(path);
            }
        }
    }
    (dll64, dll32)
}

fn same_path_ci(a: &Path, b: &Path) -> bool {
    let norm = |p: &Path| {
        p.to_string_lossy()
            .trim_matches('"')
            .replace('/', "\\")
            .to_lowercase()
    };
    norm(a) == norm(b)
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let bind_mode = args.iter().any(|a| a == "--bind");
    let autostart_mode = args.iter().any(|a| a == "--autostart");
    let no_autostart = args.iter().any(|a| a == "--no-autostart");

    let exe_path = std::env::current_exe().unwrap_or_else(|_| PathBuf::from("BigBlueFishIME.exe"));
    let app_dir = exe_path
        .parent()
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."));

    #[cfg(windows)]
    {
        if bind_mode {
            let ok = win::perform_elevated_bind(&app_dir);
            std::process::exit(if ok { 0 } else { 1 });
        }

        let (dll64, dll32) = find_tsf_dlls(&app_dir);
        let Some(dll64_path) = dll64 else {
            if !autostart_mode {
                win::show_error(
                    "无法启动大肥鱼输入法",
                    "未在当前目录找到 bigbluefish_tsf.dll，请勿单独移动 BigBlueFishIME.exe。",
                );
            }
            std::process::exit(1);
        };

        let mut did_bind = false;
        if !win::is_bound(&app_dir, &dll64_path, dll32.as_deref()) {
            if autostart_mode {
                // 开机自启阶段不弹 UAC，直接尽量启动后台服务
                win::ensure_server_running(&app_dir);
                return;
            }
            if !win::elevate_bind(&exe_path) {
                win::show_error(
                    "绑定未完成",
                    "首次启动需要管理员权限以向 Windows 注册输入法组件，请重新双击 BigBlueFishIME.exe 并在权限提示中点击「是」。",
                );
                std::process::exit(1);
            }
            if !no_autostart {
                win::register_autostart(&exe_path);
            }
            did_bind = true;
        }

        win::ensure_server_running(&app_dir);

        if autostart_mode {
            return;
        }

        if did_bind {
            win::show_info(
                "大肥鱼输入法已启动",
                "大肥鱼输入法已成功完成系统绑定并启动！\n\n\
                 • 已注册 64/32 位 TSF 输入法并配置应用容器权限\n\
                 • 已开启开机自动启动并运行后台服务\n\n\
                 请注销后重新登录（或关闭并重开要打字的应用），按 Win + 空格 切换到「大肥鱼输入法」。\n\n\
                 点击「确定」打开大肥鱼输入法设置。",
            );
        }

        win::launch_settings(&app_dir);
    }

    #[cfg(not(windows))]
    {
        let _ = (
            bind_mode,
            autostart_mode,
            no_autostart,
            app_dir,
            same_path_ci,
        );
    }
}

#[cfg(windows)]
mod win {
    use std::os::windows::process::CommandExt;
    use std::path::{Path, PathBuf};
    use std::process::Command;

    use windows::Win32::Foundation::{CloseHandle, HWND};
    use windows::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW,
        TH32CS_SNAPPROCESS,
    };
    use windows::Win32::System::Threading::{GetExitCodeProcess, INFINITE, WaitForSingleObject};
    use windows::Win32::UI::Shell::{SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW, ShellExecuteExW};
    use windows::Win32::UI::WindowsAndMessaging::{
        MB_ICONERROR, MB_ICONINFORMATION, MB_OK, MessageBoxW, SW_HIDE,
    };
    use windows::core::{HSTRING, PCWSTR, w};

    use super::{RUN_KEY_PATH, RUN_VALUE_IME, TSF_CLSID, find_tsf_dlls, same_path_ci};

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    pub fn is_bound(app_dir: &Path, dll64: &Path, dll32: Option<&Path>) -> bool {
        let key64 = format!(r"CLSID\{TSF_CLSID}\InprocServer32");
        let Ok(k) = windows_registry::CLASSES_ROOT.open(&key64) else {
            return false;
        };
        let Ok(registered64) = k.get_string("") else {
            return false;
        };
        if !same_path_ci(Path::new(&registered64), dll64) {
            return false;
        }
        if let Some(d32) = dll32 {
            let key32 = format!(r"WOW6432Node\CLSID\{TSF_CLSID}\InprocServer32");
            let ok32 = windows_registry::CLASSES_ROOT
                .open(&key32)
                .and_then(|k32| k32.get_string(""))
                .is_ok_and(|p| same_path_ci(Path::new(&p), d32));
            if !ok32 {
                return false;
            }
        }
        if app_dir.join("bigbluefish.ico").is_file()
            && let Some(prog_data) = std::env::var_os("ProgramData")
            && !PathBuf::from(prog_data)
                .join(r"BigBlueFishIME\bigbluefish.ico")
                .is_file()
        {
            return false;
        }
        true
    }

    pub fn elevate_bind(exe_path: &Path) -> bool {
        let file = HSTRING::from(exe_path.as_os_str());
        let params = HSTRING::from("--bind");
        let mut info = SHELLEXECUTEINFOW {
            cbSize: size_of::<SHELLEXECUTEINFOW>() as u32,
            fMask: SEE_MASK_NOCLOSEPROCESS,
            hwnd: HWND::default(),
            lpVerb: w!("runas"),
            lpFile: PCWSTR(file.as_ptr()),
            lpParameters: PCWSTR(params.as_ptr()),
            nShow: SW_HIDE.0,
            ..Default::default()
        };
        if unsafe { ShellExecuteExW(&mut info) }.is_err() {
            return false;
        }
        let handle = info.hProcess;
        if handle.is_invalid() {
            return false;
        }
        unsafe {
            WaitForSingleObject(handle, INFINITE);
        }
        let mut exit_code = 1u32;
        let _ = unsafe { GetExitCodeProcess(handle, &mut exit_code) };
        let _ = unsafe { CloseHandle(handle) };
        exit_code == 0
    }

    pub fn perform_elevated_bind(app_dir: &Path) -> bool {
        let (Some(dll64), dll32) = find_tsf_dlls(app_dir) else {
            return false;
        };
        let sys_root = std::env::var_os("SystemRoot")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(r"C:\Windows"));

        let _ = Command::new(sys_root.join(r"System32\icacls.exe"))
            .arg(app_dir)
            .args(["/grant", "*S-1-15-2-1:(OI)(CI)RX", "/T", "/C", "/Q"])
            .creation_flags(CREATE_NO_WINDOW)
            .status();

        let ok64 = Command::new(sys_root.join(r"System32\regsvr32.exe"))
            .args(["/s"])
            .arg(&dll64)
            .creation_flags(CREATE_NO_WINDOW)
            .status()
            .is_ok_and(|s| s.success());

        if let Some(d32) = dll32 {
            let reg32 = sys_root.join(r"SysWOW64\regsvr32.exe");
            if reg32.is_file() {
                let _ = Command::new(reg32)
                    .args(["/s"])
                    .arg(&d32)
                    .creation_flags(CREATE_NO_WINDOW)
                    .status();
            }
        }

        let src_ico = app_dir.join("bigbluefish.ico");
        if src_ico.is_file()
            && let Some(prog_data) = std::env::var_os("ProgramData")
        {
            let dst_dir = PathBuf::from(prog_data).join("BigBlueFishIME");
            if std::fs::create_dir_all(&dst_dir).is_ok() {
                let _ = std::fs::copy(&src_ico, dst_dir.join("bigbluefish.ico"));
            }
        }

        ok64
    }

    pub fn register_autostart(exe_path: &Path) {
        if let Ok(key) = windows_registry::CURRENT_USER.create(RUN_KEY_PATH) {
            let cmd = format!("\"{}\" --autostart", exe_path.display());
            let _ = key.set_string(RUN_VALUE_IME, &cmd);
        }
    }

    pub fn ensure_server_running(app_dir: &Path) {
        if is_process_running("bigbluefish-server.exe") {
            return;
        }
        let server = app_dir.join("bigbluefish-server.exe");
        if server.is_file() {
            let _ = Command::new(server).current_dir(app_dir).spawn();
        }
    }

    pub fn launch_settings(app_dir: &Path) {
        let settings = app_dir.join("bigbluefish-settings.exe");
        if settings.is_file() {
            let _ = Command::new(settings).current_dir(app_dir).spawn();
        }
    }

    pub fn show_info(title: &str, body: &str) {
        unsafe {
            MessageBoxW(
                None,
                &HSTRING::from(body),
                &HSTRING::from(title),
                MB_OK | MB_ICONINFORMATION,
            );
        }
    }

    pub fn show_error(title: &str, body: &str) {
        unsafe {
            MessageBoxW(
                None,
                &HSTRING::from(body),
                &HSTRING::from(title),
                MB_OK | MB_ICONERROR,
            );
        }
    }

    fn is_process_running(target_lower: &str) -> bool {
        let Ok(snapshot) = (unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) }) else {
            return false;
        };
        let mut entry = PROCESSENTRY32W {
            dwSize: size_of::<PROCESSENTRY32W>() as u32,
            ..Default::default()
        };
        let mut found = false;
        if unsafe { Process32FirstW(snapshot, &mut entry) }.is_ok() {
            loop {
                let len = entry
                    .szExeFile
                    .iter()
                    .position(|&c| c == 0)
                    .unwrap_or(entry.szExeFile.len());
                let name = String::from_utf16_lossy(&entry.szExeFile[..len]).to_lowercase();
                if name == target_lower {
                    found = true;
                    break;
                }
                if unsafe { Process32NextW(snapshot, &mut entry) }.is_err() {
                    break;
                }
            }
        }
        let _ = unsafe { CloseHandle(snapshot) };
        found
    }
}

#[cfg(test)]
mod tests {
    use super::{find_tsf_dlls, same_path_ci};
    use std::path::Path;

    #[test]
    fn matches_case_insensitive_paths() {
        assert!(same_path_ci(
            Path::new(r"C:\Tools\BigBlueFish\bigbluefish_tsf.dll"),
            Path::new(r"c:/tools/bigbluefish/BIGBLUEFISH_TSF.DLL"),
        ));
    }

    #[test]
    fn finds_portable_and_versioned_tsf_dlls() {
        let dir = std::env::temp_dir().join(format!("bbf-launch-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("bigbluefish_tsf-0.1.0.dll"), b"").unwrap();
        std::fs::write(dir.join("bigbluefish_tsf-0.1.0-x86.dll"), b"").unwrap();
        let (d64, d32) = find_tsf_dlls(&dir);
        assert!(d64.is_some());
        assert!(d32.is_some());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
