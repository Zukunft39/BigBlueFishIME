//! 候选窗口的绘制方式（自绘渲染器 / 系统原生），对应配置项 `renderer`。

use serde::{Deserialize, Serialize};

use crate::i18n::tr;

/// 候选窗口由谁绘制：内置自绘渲染器（支持主题）或系统原生绘制。
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum CandidateRenderer {
    /// 内置自绘渲染器出位图，壳只贴图。
    #[default]
    #[serde(alias = "qingjian")]
    Custom,

    /// 平台原生绘制（Windows GDI）。
    System,
}

impl CandidateRenderer {
    /// 全部取值，设置界面按这个顺序列出。
    pub const ALL: [Self; 2] = [Self::Custom, Self::System];

    /// 配置文件里的写法。
    pub fn key(self) -> &'static str {
        match self {
            Self::Custom => "custom",
            Self::System => "system",
        }
    }

    /// 界面上的名字。
    pub fn label(self) -> &'static str {
        match self {
            Self::Custom => tr("renderer.custom"),
            Self::System => tr("renderer.system"),
        }
    }
}
