//! 发给桌宠的一条事件：一行 JSON。

use serde_json::json;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum PetEvent {
    /// 上屏了一段中文；`sentence` 是整句还是词。
    Commit { text: String, sentence: bool },

    /// 英文模式里上屏了一个词典收录的英文词。
    Word(String),

    /// 组句开始 / 结束，不含内容。
    Typing(bool),

    /// 中英模式，`true` 英文。
    Mode(bool),

    /// 没有内容，只为发现桌宠那头断了；桌宠不理它。
    Ping,
}

impl PetEvent {
    pub fn to_line(&self) -> String {
        let value = match self {
            Self::Commit { text, sentence } => {
                json!({ "t": "commit", "text": text, "sentence": sentence })
            }
            Self::Word(text) => json!({ "t": "word", "text": text }),
            Self::Typing(on) => json!({ "t": "typing", "on": on }),
            Self::Ping => json!({ "t": "ping" }),
            Self::Mode(english) => json!({ "t": "mode", "english": english }),
        };
        format!("{value}\n")
    }
}
