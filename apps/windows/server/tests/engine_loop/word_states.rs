//! 单词本状态：看到的次序与译词键打出来的一致，中文候选的顺序不变。词状态是进程级的，只放一个测试。

use bbf_windows_server::pet_events::WordStates;

use crate::support::*;

fn drawn(router: &mut Router, letters: &str) -> Frame {
    let shown = RecordingCandidates::default();
    router.set_candidate_sink(Box::new(shown.clone()));
    type_letters(router, letters);
    router.handle(ClientMessage::PositionCandidates {
        session: SESSION,
        rect: rect(),
    });
    shown.0.lock().unwrap().last().cloned().expect("drawn")
}

fn senses(frame: &Frame) -> Vec<String> {
    let lead = frame.candidates.items[0]
        .translation
        .as_ref()
        .expect("glossed");
    lead.senses().iter().map(|s| s.text.clone()).collect()
}

/// 译词键打出来的：`second` 是第二条译词。
fn typed(letters: &str, second: bool) -> String {
    let mut router = router();
    type_letters(&mut router, letters);
    let chord = KeyModifiers {
        ctrl: true,
        shift: second,
        ..KeyModifiers::default()
    };
    press(&mut router, KeyEvent::new(0x31, Some('1'), chord))
        .1
        .expect("translation typed")
}

#[test]
fn what_is_shown_first_is_what_the_key_types() {
    // 测试并行跑，只用别的测试不看译词次序的词：电（electricity）不行，用「现在」now / present
    let texts = |frame: &Frame| -> Vec<String> {
        frame
            .candidates
            .items
            .iter()
            .map(|c| c.text.clone())
            .collect()
    };
    let before = drawn(&mut router(), "xianzai");
    assert_eq!(senses(&before), ["now", "present"]);
    for (states, expected) in [
        ("K\tnow\t现在\n", ["present", "now"]),
        ("L\tpresent\t现在\n", ["present", "now"]),
        ("L\tnow\t现在\nK\tpresent\t现在\n", ["now", "present"]),
        ("K\tnow\t现在\nK\tpresent\t现在\n", ["now", "present"]),
        ("K\tnow\t别的义\n", ["now", "present"]),
    ] {
        WordStates::parse(states).install();
        let after = drawn(&mut router(), "xianzai");
        assert_eq!(senses(&after), expected, "{states}");
        assert_eq!(texts(&after), texts(&before), "中文候选的顺序不变");
        assert_eq!(typed("xianzai", false), expected[0]);
        assert_eq!(typed("xianzai", true), expected[1]);
    }
    // 星只画在窗上，打出来的没有
    WordStates::parse("L\tnow\t现在\n").install();
    assert_eq!(typed("xianzai", false), "now");
    WordStates::default().install();
    assert_eq!(senses(&drawn(&mut router(), "xianzai")), ["now", "present"]);
}
