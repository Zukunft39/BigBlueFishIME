//! 从哪个仓库下载模型或词库。默认走 `BIGBLUEFISH_DOWNLOAD_MIRROR` 或 BigBlueFishIME Releases。

/// 设了它就只从这个地址下：Release 附件是 `<地址>/<标签>/<文件>`，仓库里的文件是 `<地址>/<路径>`。
const MIRROR_ENV: &str = "BIGBLUEFISH_DOWNLOAD_MIRROR";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Repo {
    Models,
    Dicts,
}

impl Repo {
    /// Release 附件的地址前缀，后面接 `/<标签>/<文件>`。
    pub fn release_hosts(self) -> Vec<String> {
        if let Some(mirror) = mirror() {
            return vec![mirror];
        }
        let _ = self;
        vec!["https://github.com/Zukunft39/BigBlueFishIME/releases/download".to_owned()]
    }

    /// 仓库 main 分支里文件的地址前缀，后面接 `/<路径>`。
    pub fn raw_hosts(self) -> Vec<String> {
        if let Some(mirror) = mirror() {
            return vec![mirror];
        }
        let _ = self;
        vec!["https://raw.githubusercontent.com/Zukunft39/BigBlueFishIME/main".to_owned()]
    }
}

fn mirror() -> Option<String> {
    std::env::var(MIRROR_ENV)
        .ok()
        .map(|value| value.trim_end_matches('/').to_owned())
        .filter(|value| !value.is_empty())
}
