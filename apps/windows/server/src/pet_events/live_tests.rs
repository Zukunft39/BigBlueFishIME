//! 对着真管道的检查，接收端由桌宠那边的 `tools/check_ime.py` 开，平时不跑。
//! 管道名由 `BBF_PET_PIPE` 给，不用真桌宠那条，免得把用户正在打的收进测试。

use std::time::{Duration, Instant};

use super::writer::run_on;
use super::{PetEvent, PetSender, WordState, WordStates};

fn commit(text: String) -> PetEvent {
    PetEvent::Commit {
        text,
        sentence: false,
    }
}

#[test]
#[ignore = "needs a listening pet pipe: BBF_PET_PIPE, BBF_PET_WORDS"]
fn pet_live() {
    let name = std::env::var("BBF_PET_PIPE").expect("BBF_PET_PIPE");
    let words = std::env::var_os("BBF_PET_WORDS").map(Into::into);
    let (sender, receiver) = PetSender::channel();
    std::thread::spawn(move || run_on(&receiver, &name, words));
    let started = Instant::now();
    sender.send(PetEvent::Mode(true));
    // 接收端随后才确认连上；第一拍之后才有连接
    std::thread::sleep(Duration::from_millis(1300));
    let sending = Instant::now();
    for i in 0..20 {
        sender.send(commit(format!("推迟{i}\n\"引号\"")));
    }
    // 放进队列要快到感觉不出来，不管对面读不读
    assert!(sending.elapsed() < Duration::from_millis(50));
    // 接收端在 3 秒处重启，4.5 秒处这条是重启后的第一条，不能丢
    std::thread::sleep(Duration::from_millis(4500).saturating_sub(started.elapsed()));
    sender.send(commit("重启后的第一条".into()));
    // 词状态文件由接收端写
    std::thread::sleep(Duration::from_millis(6500).saturating_sub(started.elapsed()));
    assert_eq!(
        WordStates::state("postpone", "推迟"),
        Some(WordState::Learning)
    );
    let slow = Instant::now();
    for _ in 0..200_000 {
        sender.send(PetEvent::Typing(true));
    }
    assert!(
        slow.elapsed() < Duration::from_secs(2),
        "{:?}",
        slow.elapsed()
    );
    std::thread::sleep(Duration::from_millis(1500));
    sender.send(PetEvent::Typing(false));
    std::thread::sleep(Duration::from_millis(700));
}

/// 刚断就打字：当场重连补发。接收端一断开立刻重开，测试紧接着发。
#[test]
#[ignore = "needs a listening pet pipe: BBF_PET_PIPE"]
fn pet_live_resend() {
    let name = std::env::var("BBF_PET_PIPE").expect("BBF_PET_PIPE");
    let (sender, receiver) = PetSender::channel();
    std::thread::spawn(move || run_on(&receiver, &name, None));
    std::thread::sleep(Duration::from_millis(300));
    for i in 0..60 {
        sender.send(commit(format!("第{i}条")));
        std::thread::sleep(Duration::from_millis(50));
    }
    std::thread::sleep(Duration::from_millis(500));
}
