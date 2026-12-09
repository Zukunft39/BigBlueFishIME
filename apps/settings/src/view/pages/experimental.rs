//! 「实验功能」页：可下载的本地语言模型（知意、通变）。

use bamboo_slip::taffy::NodeId;
use bamboo_slip::{
    DownloadRow, DownloadState, FieldValue, RenderError, SettingRow, Switch, Ui, fields, group,
    paragraph, section_title,
};
use bbf_platform::{LocalModel, ZhiyiTier};

use crate::i18n::tr;
use crate::jobs::download::{Item, Pack};
use crate::message::Message;
use crate::support::Feature;
use crate::view::Page;
use crate::view::parts::controls::choice;
use crate::view::parts::download::{DownloadStatus, labels};

pub fn experimental(ui: &mut Ui<Message>, page: &Page) -> Result<Vec<NodeId>, RenderError> {
    let theme = &page.theme;
    let mut out = Vec::new();
    if let Some(("download", error)) = &page.settings.notice {
        out.push(paragraph(ui, theme, error, None)?);
    }
    if Feature::ExperimentalModels.here() {
        for pack in Pack::ALL {
            out.push(section_title(ui, theme, title(pack.model))?);
            let rows = card(ui, page, pack)?;
            out.push(group(ui, theme, &rows)?);
        }
    }
    Ok(out)
}

fn title(model: LocalModel) -> &'static str {
    match model {
        LocalModel::Zhiyi => tr("experimental.zhiyi_recommended"),
        _ => model.label(),
    }
}

fn description(model: LocalModel) -> &'static str {
    match model {
        LocalModel::Zhiyi => tr("experimental.zhiyi_description"),
        LocalModel::Tongbian => tr("experimental.tongbian_description"),
    }
}

/// 一个模型一张卡片：下载项一行（装好后右边多一个开关），开着知意时下面再一行选档位。
fn card(ui: &mut Ui<Message>, page: &Page, pack: Pack) -> Result<Vec<NodeId>, RenderError> {
    let theme = &page.theme;
    let settings = page.settings;
    let model = &settings.config.model;
    let on = model.enabled && model.name == pack.model;
    let item = Item::Model(pack.model);
    let status = DownloadStatus::of(page, &item);
    let switch = if pack.installed() {
        Some(Switch::new(on).build(
            ui,
            theme,
            ("use", pack.tag),
            Message::UseModel((!on).then_some(pack.model)),
        )?)
    } else {
        None
    };
    let state = status.state(pack.installed().then_some(false));
    let row = DownloadRow::new(pack.model.label(), state, labels())
        .detail(description(pack.model))
        .caption(|ui| {
            fields(
                ui,
                theme,
                &[(tr("dictionaries.size"), FieldValue::Text(pack.size))],
            )
        })
        .armed(settings.remove_armed == Some(pack.model))
        .extra(switch)
        .build(
            ui,
            theme,
            pack.tag,
            (
                Message::DownloadModel(pack.model),
                Message::CancelDownload(Item::Model(pack.model)),
                Message::RemoveModel(pack.model),
            ),
        )?;
    let mut rows = vec![row];
    if matches!(state, DownloadState::Installed { .. }) && on && pack.model == LocalModel::Zhiyi {
        let tiers = choice(
            ui,
            page,
            "zhiyi-tier",
            &ZhiyiTier::ALL,
            model.zhiyi_tier,
            ZhiyiTier::label,
            |tier| Message::set("model", "zhiyi_tier", tier.key()),
        )?;
        rows.push(
            SettingRow::new(tr("experimental.tier"))
                .control(tiers)
                .build(ui, theme)?,
        );
    }
    Ok(rows)
}
