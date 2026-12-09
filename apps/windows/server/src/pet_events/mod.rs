//! 把「刚上屏的中文、在不在组句、中英模式」告诉本机的桌宠，走只许本人访问的命名管道。
//!
//! 输入法绝不等桌宠：事件进有界队列，满了就丢；连管道与写管道都在单独的线程里，桌宠没开、卡住、崩溃都碰不到按键。
//! 私密输入与通讯录名字不会到这里：[`TeeLogger`] 装在 Core 的 `MutedLogger` 里面，那一层先丢。

mod event;
mod ranked_translator;
mod sender;
mod tee_logger;
mod word_states;
mod writer;

/// 起写线程并往真管道发几条，给 `tools` 里的端到端检查用。
#[cfg(all(test, windows))]
mod live_tests;

/// 词状态是进程级的，碰它的测试排队跑。
#[cfg(test)]
pub(crate) fn test_lock() -> std::sync::MutexGuard<'static, ()> {
    word_states::tests::LOCK
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
}

pub use event::PetEvent;
pub use ranked_translator::RankedTranslator;
pub use sender::PetSender;
pub use tee_logger::TeeLogger;
pub use word_states::{WordState, WordStates, WordStatesFile};
