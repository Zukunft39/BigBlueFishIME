//! 事件的入口：按键线程只管往有界队列里放，放不下就丢。

use std::sync::mpsc::{Receiver, SyncSender, sync_channel};

use super::PetEvent;
use super::writer;

/// 队列长度：桌宠卡住时最多压这么多条，再多就丢。
const QUEUE: usize = 64;

#[derive(Debug, Clone)]
pub struct PetSender(SyncSender<PetEvent>);

impl PetSender {
    /// 起写线程；线程起不来返回 `None`，输入法照常。
    pub fn spawn() -> Option<Self> {
        let (sender, receiver) = Self::channel();
        std::thread::Builder::new()
            .name("pet-events".into())
            .spawn(move || writer::run(&receiver))
            .inspect_err(|error| tracing::warn!(%error, "pet event thread failed to start"))
            .ok()?;
        Some(sender)
    }

    pub fn channel() -> (Self, Receiver<PetEvent>) {
        let (sender, receiver) = sync_channel(QUEUE);
        (Self(sender), receiver)
    }

    /// 从不阻塞、从不失败。
    pub fn send(&self, event: PetEvent) {
        let _ = self.0.try_send(event);
    }
}

#[cfg(test)]
mod tests {
    use super::{PetEvent, PetSender, QUEUE};

    #[test]
    fn a_stuck_or_dead_pet_never_blocks_typing() {
        let (sender, receiver) = PetSender::channel();
        for _ in 0..QUEUE * 10 {
            sender.send(PetEvent::Typing(true));
        }
        assert_eq!(receiver.try_iter().count(), QUEUE);
        drop(receiver);
        sender.send(PetEvent::Mode(true));
    }
}
