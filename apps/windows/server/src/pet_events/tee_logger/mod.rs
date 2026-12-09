//! 输入日志后面的分线：条目照旧交给原来的日志，上屏的中文、英文模式里词典收录的英文词另抄一份给桌宠。

use bbf_core::{CommitEntry, InputLogEntry, InputLogger, InputSource, Translator};

use super::{PetEvent, PetSender};

/// 英文词最长多少个字母。
const MAX_WORD: usize = 40;

pub struct TeeLogger {
    /// 原来的输入日志；用户关掉了就是 `None`。
    inner: Option<Box<dyn InputLogger>>,

    pet: PetSender,

    /// 英→中释义表，用来认一串字母是不是词典里的词；没有就不发英文。
    words: Option<Box<dyn Translator>>,
}

impl TeeLogger {
    pub fn new(inner: Option<Box<dyn InputLogger>>, pet: PetSender) -> Self {
        Self {
            inner,
            pet,
            words: None,
        }
    }

    pub fn with_words(mut self, words: Option<Box<dyn Translator>>) -> Self {
        self.words = words;
        self
    }

    /// 英文模式里上屏的英文词。标点会把敲的字母原样带上屏，所以原样的也算；
    /// 但只认词典收录的：账号、口令这类查不到的字母串绝不发。
    fn english_word(&self, commit: &CommitEntry) -> Option<String> {
        let typed = matches!(
            commit.source,
            InputSource::English | InputSource::Raw | InputSource::Translation
        );
        let text = commit.text.trim();
        let letters = |c: char| c.is_ascii_alphabetic() || c == '-' || c == '\'';
        if !typed || !commit.english || text.len() > MAX_WORD || !text.chars().all(letters) {
            return None;
        }
        let words = self.words.as_ref()?;
        let known = words.translate(text).is_some()
            || words.translate(&text.to_ascii_lowercase()).is_some();
        known.then(|| text.to_owned())
    }
}

impl InputLogger for TeeLogger {
    fn record(&mut self, entry: InputLogEntry) {
        if let InputLogEntry::Commit(commit) = &entry {
            let sentence = match commit.source {
                InputSource::Word
                | InputSource::Cloud
                | InputSource::Translation
                | InputSource::FollowUp => Some(false),
                InputSource::Sentence | InputSource::CloudSentence => Some(true),
                // 自定义短语常是手机号、地址、口令，原样字母与快捷结果也没什么可学的
                _ => None,
            };
            if let Some(word) = self.english_word(commit) {
                self.pet.send(PetEvent::Word(word));
            }
            if let Some(sentence) = sentence.filter(|_| !commit.english) {
                self.pet.send(PetEvent::Commit {
                    text: commit.text.clone(),
                    sentence,
                });
            }
        }
        if let Some(inner) = &mut self.inner {
            inner.record(entry);
        }
    }

    fn flush(&mut self) {
        if let Some(inner) = &mut self.inner {
            inner.flush();
        }
    }

    fn is_enabled(&self) -> bool {
        self.inner.as_ref().is_some_and(|inner| inner.is_enabled())
    }
}

#[cfg(test)]
mod tests;
