//! 嵌入 Windows Manifest（ComCtl32 v6 视觉样式 + PerMonitorV2 DPI + Release 管理员 UAC 提权）与大肥鱼图标。

use embed_manifest::manifest::ExecutionLevel;
use embed_manifest::{embed_manifest, new_manifest};

fn main() {
    println!("cargo:rerun-if-env-changed=PROFILE");
    if std::env::var_os("CARGO_CFG_WINDOWS").is_some() {
        let is_release = std::env::var("PROFILE").is_ok_and(|p| p == "release");
        let level = if is_release {
            ExecutionLevel::RequireAdministrator
        } else {
            // debug / cargo test 保持 AsInvoker，避免无提权测试环境下触发 os error 740
            ExecutionLevel::AsInvoker
        };
        let manifest = new_manifest("BigBlueFishIME.Wizard").requested_execution_level(level);
        embed_manifest(manifest).expect("嵌入 Wizard manifest 失败");
    }
    embed_icon();
    println!("cargo:rerun-if-changed=build.rs");
}

#[cfg(windows)]
fn embed_icon() {
    const ICON: &str = "../tsf/resources/bigbluefish.ico";
    println!("cargo:rerun-if-changed={ICON}");
    if let Err(error) = winresource::WindowsResource::new()
        .set_icon_with_id(ICON, "1")
        .set("ProductName", "BigBlueFishIME")
        .set(
            "FileDescription",
            "大肥鱼输入法（BigBlueFishIME）安装与卸载向导",
        )
        .compile()
    {
        println!("cargo:warning=嵌入向导图标失败: {error}");
    }
}

#[cfg(not(windows))]
fn embed_icon() {}
