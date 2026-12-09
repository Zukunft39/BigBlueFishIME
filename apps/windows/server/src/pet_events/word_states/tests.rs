use std::sync::Mutex;

use super::{WordState, WordStates, WordStatesFile};

/// 当前状态是进程级的，测试之间要排队。
pub(crate) static LOCK: Mutex<()> = Mutex::new(());

#[test]
fn bad_lines_are_skipped() {
    let words = WordStates::parse(
        "# 说明\nL\tPostpone\t推迟\nK\tdelay\t推迟\n\nX\ta\tb\nL\tonly\nL\t\t空\nL\ta\tb\tc\nK\tx\t\n\u{0}\n",
    );
    assert_eq!(words.0.len(), 2);
}

#[test]
fn state_is_per_meaning_and_learning_wins() {
    let _guard = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    WordStates::parse("K\taddress\t地址\nL\taddress\t处理\nK\taddress\t处理\n").install();
    assert_eq!(WordStates::state("Address", "地址"), Some(WordState::Known));
    assert_eq!(
        WordStates::state("address", "处理"),
        Some(WordState::Learning)
    );
    assert_eq!(WordStates::state("address", "演说"), None);
    assert_eq!(WordStates::state("other", "地址"), None);
    WordStates::default().install();
}

#[test]
fn the_file_is_followed() {
    let _guard = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let dir = std::env::temp_dir().join(format!("qj-words-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let path = dir.join("words.tsv");
    let mut file = WordStatesFile::new(&path);
    assert!(!file.refresh(), "no file, nothing to do");
    std::fs::write(&path, "L\tpostpone\t推迟\n").unwrap();
    assert!(file.refresh());
    assert!(!file.refresh(), "unchanged");
    assert_eq!(
        WordStates::state("postpone", "推迟"),
        Some(WordState::Learning)
    );
    std::fs::write(
        &path,
        b"K\tpostpone\t\xe6\x8e\xa8\xe8\xbf\x9f\n\xff\xfe bad\n",
    )
    .unwrap();
    assert!(file.refresh());
    assert_eq!(
        WordStates::state("postpone", "推迟"),
        Some(WordState::Known)
    );
    std::fs::write(&path, vec![b'a'; 9 * 1024 * 1024]).unwrap();
    assert!(file.refresh(), "too big counts as gone");
    assert_eq!(WordStates::state("postpone", "推迟"), None);
    std::fs::write(&path, "L\tpostpone\t推迟\n").unwrap();
    assert!(file.refresh());
    std::fs::remove_file(&path).unwrap();
    assert!(file.refresh());
    assert_eq!(WordStates::state("postpone", "推迟"), None);
}
