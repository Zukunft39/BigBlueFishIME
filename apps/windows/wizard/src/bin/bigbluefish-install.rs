//! BigBlueFishIME（大肥鱼输入法）Windows 经典图形化安装/配置向导程序（便携版专用）。
//!
//! 双击打开经典 Windows 安装向导窗口（Release 版通过 Manifest 自动申请 UAC 管理员权限，无黑框）；
//! 也支持静默命令行：`/S` 或 `--quiet`、`--no-autostart`、`--no-shortcut`、`--no-launch`。

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let quiet = args
        .iter()
        .any(|a| a.eq_ignore_ascii_case("/s") || a == "--quiet");
    let no_autostart = args.iter().any(|a| a == "--no-autostart");
    let no_shortcut = args.iter().any(|a| a == "--no-shortcut");
    let no_launch = args.iter().any(|a| a == "--no-launch");

    let install_dir = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(PathBuf::from))
        .unwrap_or_else(|| PathBuf::from("."));

    #[cfg(windows)]
    {
        use bbf_windows_wizard::engine::{self, InstallOptions};
        use bbf_windows_wizard::ui::{OptionItem, WizardSpec, run_wizard};

        if quiet {
            let options = InstallOptions {
                install_dir,
                install_system_icon: true,
                enable_autostart: !no_autostart,
                create_desktop_shortcut: !no_shortcut,
                launch_server: !no_launch,
            };
            let _ = engine::run_install(&options, |_, _| {});
            return;
        }

        let spec = WizardSpec {
            window_title: "安装 大肥鱼输入法（BigBlueFishIME）".to_owned(),
            banner_title: "安装 大肥鱼输入法（BigBlueFishIME）".to_owned(),
            banner_subtitle: "选择要启用的组件，点击「安装」即可将大肥鱼输入法注册到系统。"
                .to_owned(),
            location_text: format!("当前目录：{}", install_dir.display()),
            group_label: "请选择要执行的安装与配置项：".to_owned(),
            options: vec![
                OptionItem {
                    label: "配置 UWP 应用容器权限并注册 64/32 位 TSF 输入法（必选）".to_owned(),
                    default_checked: true,
                    enabled: false,
                },
                OptionItem {
                    label: "安装系统级输入法图标到 %ProgramData%\\BigBlueFishIME".to_owned(),
                    default_checked: true,
                    enabled: true,
                },
                OptionItem {
                    label: "开机自动启动大肥鱼输入法后台服务（推荐）".to_owned(),
                    default_checked: true,
                    enabled: true,
                },
                OptionItem {
                    label: "创建桌面快捷方式（大肥鱼输入法设置）".to_owned(),
                    default_checked: true,
                    enabled: true,
                },
                OptionItem {
                    label: "安装完成后立即启动大肥鱼输入法服务".to_owned(),
                    default_checked: true,
                    enabled: true,
                },
            ],
            ready_status: "准备就绪，点击「安装」开始配置。".to_owned(),
            action_label: "安装(&I)".to_owned(),
            confirm_before_run: None,
        };

        let dir_for_worker = install_dir.clone();
        let _ = run_wizard(spec, move |choices, emit| {
            let options = InstallOptions {
                install_dir: dir_for_worker,
                install_system_icon: choices.get(1).copied().unwrap_or(true),
                enable_autostart: choices.get(2).copied().unwrap_or(true),
                create_desktop_shortcut: choices.get(3).copied().unwrap_or(true),
                launch_server: choices.get(4).copied().unwrap_or(true),
            };
            let report = engine::run_install(&options, |pct, msg| emit(pct, msg));
            let summary = if let Some(warn) = &report.warning {
                warn.clone()
            } else {
                "安装完成！注销重登或重启目标应用后，按 Win + 空格 切换大肥鱼输入法。".to_owned()
            };
            (summary, report)
        });
    }

    #[cfg(not(windows))]
    {
        let _ = (quiet, no_autostart, no_shortcut, no_launch, install_dir);
    }
}
