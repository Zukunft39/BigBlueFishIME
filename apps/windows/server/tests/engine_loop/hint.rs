//! 整句的逐词提示：自绘窗看得到，发给 DLL 的、上屏的、译词键、生词记录都碰不到。

use bbf_core::{CandidateKind, Encounter, VocabularyTracker};

use crate::support::*;

/// 打完一串字母，返回（发给 DLL 的帧，自绘窗的帧）。
fn both_frames(router: &mut Router, letters: &str) -> (Frame, Frame) {
    let shown = RecordingCandidates::default();
    router.set_candidate_sink(Box::new(shown.clone()));
    let (_, _, dll) = type_letters(router, letters);
    router.handle(ClientMessage::PositionCandidates {
        session: SESSION,
        rect: rect(),
    });
    let drawn = shown.0.lock().unwrap().last().cloned().expect("drawn");
    (dll, drawn)
}

const SENTENCE: &str = "kaifazhongguoxianzai";

#[test]
fn the_lead_sentence_is_hinted_word_by_word_only_on_screen() {
    let mut router = router();
    let (dll, drawn) = both_frames(&mut router, SENTENCE);
    let lead = &drawn.candidates.items[0];
    assert_eq!(lead.kind, CandidateKind::Sentence, "{}", lead.text);
    let hint = lead.reading.as_deref().expect("hinted");
    assert!(hint.starts_with("develop · China"), "{hint}");
    assert!(lead.translation.is_none());
    assert!(
        drawn.candidates.items[1..]
            .iter()
            .all(|c| c.reading.is_none())
    );
    assert!(dll.candidates.items.iter().all(|c| c.reading.is_none()));
}

#[test]
fn the_translation_key_cannot_type_a_hint() {
    let mut router = router();
    both_frames(&mut router, SENTENCE);
    let ctrl = KeyModifiers {
        ctrl: true,
        ..KeyModifiers::default()
    };
    let (_, commit, frame) = press(&mut router, KeyEvent::new(0x31, Some('1'), ctrl));
    assert_eq!(commit, None);
    assert!(!frame.is_empty(), "still composing");
    let (_, commit, _) = press(&mut router, digit(1));
    let text = commit.expect("committed");
    assert!(!text.contains(|c: char| c.is_ascii_alphabetic()), "{text}");
}

#[derive(Clone, Default)]
struct Seen(Arc<Mutex<Vec<String>>>);

impl VocabularyTracker for Seen {
    fn exposures(&self, _: Language, _: &str) -> u32 {
        0
    }

    fn record_exposure(&mut self, _: Language, word: &str) {
        self.0.lock().unwrap().push(word.to_owned());
    }

    fn record_commit(&mut self, _: Language, word: &str, _: bool) {
        self.0.lock().unwrap().push(word.to_owned());
    }

    fn record_encounter(&mut self, encounter: &Encounter) {
        self.0.lock().unwrap().push(encounter.translation.clone());
    }
}

#[test]
fn a_hint_is_not_recorded_as_vocabulary() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let seen = Seen::default();
    let engine = assembly::assemble(&AssemblySpec {
        glossary: Some((
            Language::English,
            root.join("assets/sample/glossary-en.tsv"),
        )),
        ..AssemblySpec::new(root.join("assets/sample/dict.tsv"))
    })
    .expect("assemble")
    .with_vocabulary_tracker(Box::new(seen.clone()));
    let mut router = Router::new(
        engine,
        RouterConfig {
            page_size: 1,
            ..RouterConfig::default()
        },
    );
    open_session(&mut router, SESSION, None);
    let (_, drawn) = both_frames(&mut router, SENTENCE);
    assert!(drawn.candidates.items[0].reading.is_some());
    assert!(press(&mut router, digit(1)).1.is_some());
    let words = seen.0.lock().unwrap();
    assert!(
        words.iter().all(|w| w != "develop" && w != "China"),
        "{words:?}"
    );
}

#[test]
fn words_keep_their_own_translation_and_get_no_hint() {
    let mut router = router();
    let shown = RecordingCandidates::default();
    router.set_candidate_sink(Box::new(shown.clone()));
    type_letters(&mut router, "kaifa");
    router.handle(ClientMessage::PositionCandidates {
        session: SESSION,
        rect: rect(),
    });
    let drawn = shown.0.lock().unwrap().last().cloned().unwrap();
    assert!(drawn.candidates.items[0].translation.is_some());
    assert!(drawn.candidates.items.iter().all(|c| c.reading.is_none()));
}
