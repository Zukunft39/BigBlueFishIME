//! 输入法图标：`AddLanguageProfile` 需要一个图标文件路径。这里编译进大肥鱼图标，
//! 在 `regsvr32` 注册时写入 `%ProgramData%\BigBlueFishIME\bigbluefish.ico`。

use std::path::PathBuf;

/// 大肥鱼图标（彩色蓝鲸尾）。
const ICON: &[u8] = include_bytes!("../../../resources/bigbluefish.ico");

/// `%ProgramData%\BigBlueFishIME\bigbluefish.ico`。注册是机器级的，所有用户都能读到。
fn path() -> Option<PathBuf> {
    std::env::var_os("ProgramData").map(|base| {
        PathBuf::from(base)
            .join("BigBlueFishIME")
            .join("bigbluefish.ico")
    })
}

/// 写不了返回 `None`，调用方注册成无图标。
pub(super) fn install() -> Option<PathBuf> {
    let path = path()?;
    let dir = path.parent()?;
    let _ = std::fs::remove_file(&path);
    if let Err(error) = std::fs::create_dir_all(dir).and_then(|()| std::fs::write(&path, ICON)) {
        crate::com::log::log(&format!("写图标文件失败，注册成无图标: {error}"));
        return None;
    }
    Some(path)
}

pub(super) fn uninstall() {
    if let Some(path) = path() {
        let _ = std::fs::remove_file(path);
    }
}
