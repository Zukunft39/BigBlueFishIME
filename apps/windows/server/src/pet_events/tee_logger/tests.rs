use std::sync::{Arc, Mutex};

use bbf_core::{CommitEntry, InputLogEntry, InputLogger, InputSource};

use super::TeeLogger;
use crate::pet_events::{PetEvent, PetSender};

#[derive(Clone, Default)]
struct Memory(Arc<Mutex<Vec<InputLogEntry>>>);

impl InputLogger for Memory {
    fn record(&mut self, entry: InputLogEntry) {
        self.0.lock().unwrap().push(entry);
    }
}

fn commit(text: &str, source: InputSource, english: bool) -> InputLogEntry {
    InputLogEntry::Commit(CommitEntry {
        id: 1,
        scope: "tuichi".into(),
        keys: "tuichi".into(),
        pinyin: "tui'chi".into(),
        corrected: false,
        text: text.into(),
        source,
        index: None,
        top: vec!["别的候选".into()],
        scheme: String::new(),
        english,
        rescored: false,
        choice: None,
        app: Some("secret.exe".into()),
        pages: 0,
        ms: 0,
    })
}

#[test]
fn only_committed_chinese_goes_to_the_pet() {
    let (pet, events) = PetSender::channel();
    let log = Memory::default();
    let mut tee = TeeLogger::new(Some(Box::new(log.clone())), pet);
    tee.record(commit("推迟", InputSource::Word, false));
    tee.record(commit("我们推迟会议", InputSource::Sentence, false));
    for source in [
        InputSource::Raw,
        InputSource::English,
        InputSource::Custom,
        InputSource::Shortcut,
        InputSource::Emoji,
        InputSource::Voice,
    ] {
        tee.record(commit("x", source, false));
    }
    tee.record(commit("词", InputSource::Word, true));
    tee.record(InputLogEntry::Passthrough { text: "p".into() });
    let sent: Vec<_> = events.try_iter().collect();
    assert_eq!(
        sent,
        [
            PetEvent::Commit {
                text: "推迟".into(),
                sentence: false
            },
            PetEvent::Commit {
                text: "我们推迟会议".into(),
                sentence: true
            },
        ]
    );
    // 敲的键、别的候选、在哪个应用，一样都不发
    let line = sent[0].to_line();
    assert!(!line.contains("tui") && !line.contains("别的候选") && !line.contains("secret"));
    // 原来的日志一条不少
    assert_eq!(log.0.lock().unwrap().len(), 10);
}

struct Words;

impl bbf_core::Translator for Words {
    fn language(&self) -> bbf_core::Language {
        bbf_core::Language::Chinese
    }

    fn translate(&self, text: &str) -> Option<bbf_core::Translation> {
        matches!(text, "hello" | "postpone" | "Canada" | "a1")
            .then(|| bbf_core::Translation::new(self.language(), Vec::new()))
    }
}

#[test]
fn only_dictionary_words_of_english_mode_go_to_the_pet() {
    let (pet, events) = PetSender::channel();
    let mut tee = TeeLogger::new(None, pet).with_words(Some(Box::new(Words)));
    for (text, source) in [
        ("hello", InputSource::English),
        ("Postpone", InputSource::Raw),
        ("Canada", InputSource::English),
        ("hello", InputSource::Translation),
    ] {
        tee.record(commit(text, source, true));
    }
    // 口令、账号这类查不到的；自定义短语；带数字的；中文模式的
    for (text, source) in [
        ("hunter", InputSource::Raw),
        ("hunter", InputSource::English),
        ("a1", InputSource::English),
        ("hello world", InputSource::Raw),
        ("hello", InputSource::Custom),
        ("hello", InputSource::Shortcut),
        ("", InputSource::Raw),
    ] {
        tee.record(commit(text, source, true));
    }
    tee.record(commit("hello", InputSource::English, false));
    tee.record(commit("hello", InputSource::Raw, false));
    let sent: Vec<_> = events.try_iter().collect();
    let word = |text: &str| PetEvent::Word(text.to_owned());
    assert_eq!(
        sent,
        [
            word("hello"),
            word("Postpone"),
            word("Canada"),
            word("hello")
        ]
    );
    assert_eq!(sent[0].to_line().trim(), r#"{"t":"word","text":"hello"}"#);
}

#[test]
fn works_without_an_input_log() {
    let (pet, events) = PetSender::channel();
    let mut tee = TeeLogger::new(None, pet);
    tee.record(commit("推迟", InputSource::Word, false));
    tee.flush();
    assert!(!tee.is_enabled());
    assert_eq!(events.try_iter().count(), 1);
}

#[test]
fn a_line_is_one_line_of_json() {
    let line = PetEvent::Commit {
        text: "a\n\"b".into(),
        sentence: false,
    }
    .to_line();
    assert_eq!(line.matches('\n').count(), 1);
    assert!(line.ends_with('\n'));
}
