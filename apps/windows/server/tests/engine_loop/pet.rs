//! 桌宠事件：从按键一路走到队列，核对发了什么、没发什么。

use std::sync::mpsc::Receiver;

use bbf_windows_server::pet_events::{PetEvent, PetSender};

use crate::support::*;

fn router_with_pet() -> (Router, Receiver<PetEvent>) {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let (pet, events) = PetSender::channel();
    let engine = assembly::assemble(&AssemblySpec {
        pet: Some(pet.clone()),
        user: None,
        ..AssemblySpec::new(root.join("assets/sample/dict.tsv"))
    })
    .expect("assemble engine from sample data");
    let mut router = Router::new(engine, RouterConfig::default());
    router.set_pet(Some(pet));
    open_session(&mut router, SESSION, Some("notepad.exe".to_owned()));
    (router, events)
}

fn commits(events: &Receiver<PetEvent>) -> Vec<String> {
    events
        .try_iter()
        .filter_map(|event| match event {
            PetEvent::Commit { text, .. } => Some(text),
            _ => None,
        })
        .collect()
}

#[test]
fn a_word_is_announced_once_with_typing_around_it() {
    let (mut router, events) = router_with_pet();
    type_letters(&mut router, "kaifa");
    let (_, commit, _) = press(&mut router, digit(1));
    let text = commit.expect("committed");
    let all: Vec<_> = events.try_iter().collect();
    assert_eq!(
        all,
        [
            PetEvent::Mode(false),
            PetEvent::Typing(true),
            PetEvent::Commit {
                text,
                sentence: false
            },
            PetEvent::Typing(false),
        ]
    );
}

#[test]
fn nothing_is_announced_from_a_private_box() {
    let (mut router, events) = router_with_pet();
    type_letters(&mut router, "kaifa");
    router.handle(ClientMessage::Privacy {
        session: SESSION,
        private: true,
    });
    assert!(press(&mut router, digit(1)).1.is_some());
    assert!(commits(&events).is_empty());
    router.handle(ClientMessage::Privacy {
        session: SESSION,
        private: false,
    });
    type_letters(&mut router, "kaifa");
    press(&mut router, digit(1));
    assert_eq!(commits(&events).len(), 1);
}

#[test]
fn raw_letters_and_english_are_not_announced() {
    let (mut router, events) = router_with_pet();
    type_letters(&mut router, "kaifa");
    let enter = KeyEvent::new(0x0D, None, Default::default());
    assert_eq!(press(&mut router, enter).1.as_deref(), Some("kaifa"));
    type_english(&mut router, "hello");
    assert!(commits(&events).is_empty());
}

/// 装上词表与释义，从真按键走一遍。
#[test]
fn english_mode_announces_dictionary_words_only() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let tsv = std::env::temp_dir().join(format!("qj-pet-words-{}.tsv", std::process::id()));
    std::fs::write(&tsv, "hello\tint. 你好\n").unwrap();
    let (pet, events) = PetSender::channel();
    let engine = assembly::assemble(&AssemblySpec {
        pet: Some(pet.clone()),
        english: Some(root.join("assets/sample/english.tsv")),
        english_glossary: Some(tsv.clone()),
        ..AssemblySpec::new(root.join("assets/sample/dict.tsv"))
    })
    .expect("assemble");
    std::fs::remove_file(&tsv).ok();
    let mut router = Router::new(engine, RouterConfig::default());
    router.set_pet(Some(pet));
    open_session(&mut router, SESSION, Some("notepad.exe".to_owned()));
    let words = || -> Vec<String> {
        let pick = |event| match event {
            PetEvent::Word(text) => Some(text),
            _ => None,
        };
        events.try_iter().filter_map(pick).collect()
    };
    let space = KeyEvent::new(0x20, Some(' '), ENGLISH);
    let comma = KeyEvent::new(0xBC, Some(','), ENGLISH);
    type_english(&mut router, "hello");
    press(&mut router, space);
    assert_eq!(words(), ["hello"]);
    type_english(&mut router, "hello");
    press(&mut router, comma);
    assert_eq!(
        words(),
        ["hello"],
        "punctuation commits the letters as typed"
    );
    for secret in ["hunterpw", "xq"] {
        type_english(&mut router, secret);
        press(&mut router, function_key(0x0D));
        type_english(&mut router, secret);
        press(&mut router, space);
    }
    assert!(words().is_empty());
    router.handle(ClientMessage::Privacy {
        session: SESSION,
        private: true,
    });
    type_english(&mut router, "hello");
    press(&mut router, space);
    assert!(words().is_empty(), "private box");
}

#[test]
fn a_dead_pet_does_not_change_typing() {
    let (mut router, events) = router_with_pet();
    drop(events);
    for _ in 0..200 {
        type_letters(&mut router, "kaifa");
        assert!(press(&mut router, digit(1)).1.is_some());
    }
}
