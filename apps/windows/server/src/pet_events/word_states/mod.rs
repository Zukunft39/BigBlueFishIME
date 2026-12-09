//! 桌宠单词本里各词的状态：在学的在候选里带星并排前，认识的画淡并排后。只读桌宠导出的文件，从不写它。

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::{PoisonError, RwLock};
use std::time::SystemTime;

/// 文件大过这个就不读，免得坏文件拖垮输入法。
const MAX_BYTES: u64 = 8 * 1024 * 1024;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum WordState {
    /// 收藏了在学。
    Learning,

    /// 认识了。
    Known,
}

/// 英文（小写）→ 各个中文义与状态。
#[derive(Debug, Default, PartialEq, Eq)]
pub struct WordStates(HashMap<String, Vec<(String, WordState)>>);

static CURRENT: RwLock<Option<WordStates>> = RwLock::new(None);

impl WordStates {
    /// 一行一条 `L|K<TAB>英文<TAB>中文义`；`#` 开头与格式不对的行跳过。
    pub fn parse(text: &str) -> Self {
        let mut words: HashMap<String, Vec<(String, WordState)>> = HashMap::new();
        for line in text.lines() {
            let mut fields = line.split('\t');
            let (Some(state), Some(english), Some(chinese), None) =
                (fields.next(), fields.next(), fields.next(), fields.next())
            else {
                continue;
            };
            let state = match state {
                "L" => WordState::Learning,
                "K" => WordState::Known,
                _ => continue,
            };
            if !english.is_empty() && !chinese.is_empty() {
                words
                    .entry(english.to_lowercase())
                    .or_default()
                    .push((chinese.to_owned(), state));
            }
        }
        Self(words)
    }

    /// 换上新的一份，候选窗与译词排序都按它。
    pub fn install(self) {
        *CURRENT.write().unwrap_or_else(PoisonError::into_inner) = Some(self);
    }

    /// 中文候选 `chinese` 的译词 `english` 是什么状态；同一个义既在学又认识时按在学。
    pub fn state(english: &str, chinese: &str) -> Option<WordState> {
        let current = CURRENT.read().unwrap_or_else(PoisonError::into_inner);
        current
            .as_ref()?
            .0
            .get(&english.to_lowercase())?
            .iter()
            .filter(|(text, _)| text == chinese)
            .map(|&(_, state)| state)
            .min()
    }
}

/// 盯着导出的文件，变了就重读。
#[derive(Debug)]
pub struct WordStatesFile {
    path: PathBuf,

    /// 上次读到的样子（修改时间、长度）；没有文件为 `None`。
    stamp: Option<(SystemTime, u64)>,
}

impl WordStatesFile {
    pub fn new(path: impl Into<PathBuf>) -> Self {
        Self {
            path: path.into(),
            stamp: None,
        }
    }

    /// 桌宠导出到哪：`%LOCALAPPDATA%\BigBlueFishIME\pet\words.tsv`。
    pub fn default_path() -> Option<PathBuf> {
        let local = std::env::var_os("LOCALAPPDATA").filter(|v| !v.is_empty())?;
        Some(
            Path::new(&local)
                .join("BigBlueFishIME")
                .join("pet")
                .join("words.tsv"),
        )
    }

    /// 文件变了就换上；没了就清空；读不了就照旧用上一份、下次再试。返回换没换。
    pub fn refresh(&mut self) -> bool {
        let stamp = match std::fs::metadata(&self.path) {
            Ok(meta) if meta.is_file() && meta.len() <= MAX_BYTES => {
                meta.modified().ok().map(|time| (time, meta.len()))
            }
            Ok(_) => None,
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => None,
            Err(_) => return false,
        };
        if stamp == self.stamp {
            return false;
        }
        if stamp.is_none() {
            WordStates::default().install();
        } else {
            let Ok(bytes) = std::fs::read(&self.path) else {
                return false;
            };
            WordStates::parse(&String::from_utf8_lossy(&bytes)).install();
        }
        self.stamp = stamp;
        true
    }
}

#[cfg(test)]
pub(super) mod tests;
