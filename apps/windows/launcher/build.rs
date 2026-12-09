//! 嵌入普通用户权限 Manifest（AsInvoker + ComCtl32 v6 + PerMonitorV2）与大肥鱼主图标。

use embed_manifest::manifest::ExecutionLevel;
use embed_manifest::{embed_manifest, new_manifest};

fn main() {
    if std::env::var_os("CARGO_CFG_WINDOWS").is_some() {
        let manifest = new_manifest("BigBlueFishIME.Launcher")
            .requested_execution_level(ExecutionLevel::AsInvoker);
        embed_manifest(manifest).expect("嵌入 Launcher manifest 失败");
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
        .set("FileDescription", "大肥鱼输入法（BigBlueFishIME）")
        .compile()
    {
        println!("cargo:warning=嵌入主启动器图标失败: {error}");
    }
}

#[cfg(not(windows))]
fn embed_icon() {}
