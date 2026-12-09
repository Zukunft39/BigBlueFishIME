//! 设置页 ⓘ 的在线文档链接（指向 BigBlueFishIME 仓库文档）。

use crate::page_id::PageId;

/// 返回某页某行的说明链接；未单独配置锚点时返回 `None`。
pub fn link(_page: PageId, _title: &str) -> Option<String> {
    None
}
