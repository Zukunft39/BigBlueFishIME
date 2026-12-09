//! BigBlueFishIME（大肥鱼输入法）Windows 经典图形化卸载向导程序。
//!
//! 双击打开经典 Windows 卸载向导窗口（Release 版通过 Manifest 自动申请 UAC 管理员权限，无黑框）；
//! 也支持静默命令行：`/S` 或 `--quiet`、`--purge-data`、`--keep-folder`。

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let quiet = args
        .iter()
        .any(|a| a.eq_ignore_ascii_case("/s") || a == "--quiet");
    let purge_data = args.iter().any(|a| a == "--purge-data");
    let keep_folder = args.iter().any(|a| a == "--keep-folder");

    let install_dir = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(PathBuf::from))
        .unwrap_or_else(|| PathBuf::from("."));

    #[cfg(windows)]
    {
        use bbf_windows_wizard::engine::{self, UninstallOptions};
        use bbf_windows_wizard::ui::{OptionItem, WizardSpec, run_wizard};

        let report = if quiet {
            let options = UninstallOptions {
                install_dir: install_dir.clone(),
                remove_autostart: true,
                remove_program_files: !keep_folder,
                remove_user_data: purge_data,
                remove_credential: purge_data,
            };
            Some(engine::run_uninstall(&options, |_, _| {}))
        } else {
            let spec = WizardSpec {
                window_title: "卸载 大肥鱼输入法（BigBlueFishIME）".to_owned(),
                banner_title: "卸载 大肥鱼输入法（BigBlueFishIME）".to_owned(),
                banner_subtitle: "选择要移除的组件，点击「卸载」即可从计算机中移除大肥鱼输入法。"
                    .to_owned(),
                location_text: format!("目标目录：{}", install_dir.display()),
                group_label: "请选择要执行的卸载项：".to_owned(),
                options: vec![
                    OptionItem {
                        label: "停止输入法/桌宠进程并注销 64/32 位 TSF 输入法（必选）".to_owned(),
                        default_checked: true,
                        enabled: false,
                    },
                    OptionItem {
                        label: "移除开机自启项、桌面快捷方式与系统图标（%ProgramData%\\BigBlueFishIME）"
                            .to_owned(),
                        default_checked: true,
                        enabled: true,
                    },
                    OptionItem {
                        label: "删除当前便携目录中的程序文件（占用中的 DLL 自动重启后删除）"
                            .to_owned(),
                        default_checked: true,
                        enabled: true,
                    },
                    OptionItem {
                        label: "同时删除个人配置、词频学习数据与缓存（%APPDATA% / %LOCALAPPDATA%）"
                            .to_owned(),
                        default_checked: false,
                        enabled: true,
                    },
                    OptionItem {
                        label: "同时删除已保存的 DeepSeek API 凭据（Windows 凭据管理器）".to_owned(),
                        default_checked: false,
                        enabled: true,
                    },
                ],
                ready_status: "准备就绪，点击「卸载」开始。".to_owned(),
                action_label: "卸载(&U)".to_owned(),
                confirm_before_run: Some(Box::new(|choices| {
                    let remove_user_data = choices.get(3).copied().unwrap_or(false);
                    let remove_cred = choices.get(4).copied().unwrap_or(false);
                    if remove_user_data || remove_cred {
                        Some((
                            "确认删除个人数据".to_owned(),
                            "你勾选了删除个人配置/学习数据或 DeepSeek 凭据，删除后无法恢复。\n\n确定继续卸载吗？"
                                .to_owned(),
                        ))
                    } else {
                        None
                    }
                })),
            };

            let dir_for_worker = install_dir.clone();
            run_wizard(spec, move |choices, emit| {
                let options = UninstallOptions {
                    install_dir: dir_for_worker,
                    remove_autostart: choices.get(1).copied().unwrap_or(true),
                    remove_program_files: choices.get(2).copied().unwrap_or(true),
                    remove_user_data: choices.get(3).copied().unwrap_or(false),
                    remove_credential: choices.get(4).copied().unwrap_or(false),
                };
                let report = engine::run_uninstall(&options, |pct, msg| emit(pct, msg));
                let summary = if let Some(reason) = &report.skipped_dir_reason {
                    format!("卸载已完成（{reason}）")
                } else if report.need_reboot {
                    "卸载已完成！占用中的 DLL 已登记为下次重启自动删除。".to_owned()
                } else {
                    "卸载已完成！点击「完成」即可关闭并清理目录。".to_owned()
                };
                (summary, report)
            })
        };

        if let Some(report) = report
            && report.schedule_self_delete
        {
            engine::launch_self_delete(&install_dir, report.need_reboot);
        }
    }

    #[cfg(not(windows))]
    {
        let _ = (quiet, purge_data, keep_folder, install_dir);
    }
}
