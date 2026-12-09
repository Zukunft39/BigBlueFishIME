//! 套在释义表外面的一层：同一个中文词的几个译词，在学的排前、认识的排后。
//!
//! 放在译者这一层，候选窗看到的与译词键打出来的用的是同一份次序，不会看到 A 打出 B。中文候选的顺序不受影响。

use bbf_core::{Language, Translation, Translator};

use super::{WordState, WordStates};

pub struct RankedTranslator<T>(pub T);

impl<T: Translator> Translator for RankedTranslator<T> {
    fn language(&self) -> Language {
        self.0.language()
    }

    fn translate(&self, text: &str) -> Option<Translation> {
        let mut translation = self.0.translate(text)?;
        // 稳定排序：状态相同的保持释义表原来的次序
        translation
            .senses_mut()
            .sort_by_key(|sense| match WordStates::state(&sense.text, text) {
                Some(WordState::Learning) => 0,
                None => 1,
                Some(WordState::Known) => 2,
            });
        Some(translation)
    }

    fn learn(&mut self, word: &str, translation: Translation) {
        self.0.learn(word, translation);
    }

    fn flush(&mut self) {
        self.0.flush();
    }
}
