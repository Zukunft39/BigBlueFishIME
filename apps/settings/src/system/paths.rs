//! 用户目录：配置、数据、主题、日志放在哪，与输入法进程读写的位置一致。

use std::path::PathBuf;

use bbf_platform::UserDirs;

/// 用户数据目录的根（「打开数据文件夹」打开它），里面按 [`UserDirs`] 分类。
pub fn user_dir() -> Option<PathBuf> {
    if cfg!(windows) {
        bbf_platform::dirs::user_dir()
    } else {
        xdg("XDG_DATA_HOME", ".local/share")
    }
}

/// 用户数据的分类布局；Windows 的下载与缓存另在 `%LOCALAPPDATA%`。
pub fn user_dirs() -> Option<UserDirs> {
    if cfg!(windows) {
        bbf_platform::dirs::user_dirs()
    } else {
        user_dir().map(UserDirs::at)
    }
}

pub fn config_path() -> Option<PathBuf> {
    if cfg!(windows) {
        user_dir().map(|dir| dir.join("config.toml"))
    } else {
        xdg("XDG_CONFIG_HOME", ".config").map(|dir| dir.join("config.toml"))
    }
}

pub fn themes_dir() -> Option<PathBuf> {
    user_dirs().map(|dirs| dirs.themes())
}

/// 输入法的运行日志目录。
pub fn log_dir() -> Option<PathBuf> {
    if cfg!(windows) {
        bbf_platform::dirs::log_dir()
    } else {
        xdg("XDG_STATE_HOME", ".local/state").map(|dir| dir.join("logs"))
    }
}

/// 输入日志（每次上屏一行）。
pub fn input_log() -> Option<PathBuf> {
    user_dirs().map(|dirs| dirs.input_log())
}

/// 兼容调用方的资源目录钩子（Windows 不使用 macOS .app 布局，固定返回空）。
pub fn mac_resources() -> Vec<PathBuf> {
    Vec::new()
}

/// 随包资源（相对随包根，如 `data/generated/dicts`）：优先 `BIGBLUEFISH_RESOURCES`，再走 exe 同级或开发布局。
pub fn bundled(rel: &str) -> Option<PathBuf> {
    std::env::var_os("BIGBLUEFISH_RESOURCES")
        .map(PathBuf::from)
        .map(|root| root.join(rel))
        .filter(|path| path.exists())
        .or_else(|| bbf_platform::resources::bundled_resource(rel))
}

fn home() -> Option<PathBuf> {
    std::env::var_os("HOME").map(PathBuf::from)
}

fn xdg(name: &str, fallback: &str) -> Option<PathBuf> {
    std::env::var_os(name)
        .map(PathBuf::from)
        .filter(|path| path.is_absolute())
        .or_else(|| home().map(|home| home.join(fallback)))
        .map(|dir| dir.join("bigbluefish-ime"))
}
