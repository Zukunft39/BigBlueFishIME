//! 组句按键账（见 [`CompositionTrace`]）：每条消息前后看组句开始还是结束，结束时记一行。

use bbf_platform::logs::CompositionTrace;
use bbf_platform::protocol::{ClientMessage, ServerMessage};

use super::Router;
use crate::pet_events::PetEvent;

impl Router {
    pub(super) fn traced(&mut self, message: ClientMessage) -> Option<ServerMessage> {
        let label = CompositionTrace::message_label(&message);
        let before = !self.engine.composition().is_empty();
        let reply = self.dispatch(message);
        let after = !self.engine.composition().is_empty();
        let app = self.focused_app().map(str::to_owned);
        CompositionTrace::observe(
            &mut self.trace,
            (before, after),
            label,
            reply.as_ref(),
            app.as_deref(),
            self.config.preedit,
        );
        self.tell_pet(before, after);
        reply
    }

    /// 组句开始 / 结束、中英模式变了就告诉桌宠；只有状态，没有内容。
    fn tell_pet(&mut self, before: bool, after: bool) {
        let Some(pet) = &self.pet else {
            return;
        };
        if self.pet_mode != Some(self.english) {
            self.pet_mode = Some(self.english);
            pet.send(PetEvent::Mode(self.english));
        }
        if before != after {
            pet.send(PetEvent::Typing(after));
        }
    }
}
