//! 拿真实数据看逐词提示的质量、耗时与画面；要环境变量给数据与主题，平时不跑。

use std::time::{Duration, Instant};

use bbf_render::{FontLibrary, Layout, Preedit, Renderer, Row, Theme, Tone};
use bbf_windows_server::LanguageModelFiles;
use bbf_windows_server::pet_events::{WordState, WordStates};

use crate::support::*;

#[test]
#[ignore = "needs real data: QJ_DATA, QJ_THEME, QJ_OUT"]
fn hint_live() {
    let var = |name| PathBuf::from(std::env::var(name).expect(name));
    let data = var("QJ_DATA");
    let engine = assembly::assemble(&AssemblySpec {
        glossary: Some((Language::English, data.join("glossary-en.qj"))),
        language_model: LanguageModelFiles::find(&data),
        ..AssemblySpec::new(data.join("dict.qj"))
    })
    .expect("assemble");
    let config = RouterConfig {
        page_size: 5,
        ..RouterConfig::default()
    };
    let mut router = Router::new(engine, config);
    open_session(&mut router, SESSION, None);
    let shown = RecordingCandidates::default();
    router.set_candidate_sink(Box::new(shown.clone()));
    if let Ok(words) = std::env::var("QJ_WORDS") {
        WordStates::parse(&words).install();
    }
    let mut slowest = Duration::ZERO;
    for letters in [
        "tuichi",
        "danshisihu",
        "womenxuyaotuichihuiyi",
        "jintiantianqihenhao",
        "zhegefanganbutaikaopu",
        "tazongshifuyanleshi",
        "woxiangqubeijingdaxuexuexijisuanjikexue",
        "zhegedongxizenmeyong",
    ] {
        for c in letters.chars() {
            let started = Instant::now();
            press(&mut router, letter(c));
            slowest = slowest.max(started.elapsed());
            router.handle(ClientMessage::PositionCandidates {
                session: SESSION,
                rect: rect(),
            });
        }
        let frame = shown.0.lock().unwrap().last().cloned().unwrap();
        let lead = &frame.candidates.items[0];
        println!(
            "{letters} => {} [{:?}] {:?}",
            lead.text, lead.reading, lead.kind
        );
        if letters == "tuichi" {
            draw(&frame, &var("QJ_THEME"), &var("QJ_OUT"));
        }
        if letters == "danshisihu" && std::env::var_os("QJ_OUT2").is_some() {
            draw(&frame, &var("QJ_THEME"), &var("QJ_OUT2"));
        }
        press(&mut router, KeyEvent::new(0x1B, None, Default::default()));
    }
    println!("slowest key {slowest:?}");
}

/// 与 `ui/candidates/row.rs` 同样的片段种类。
fn draw(frame: &Frame, theme: &std::path::Path, out: &std::path::Path) {
    draw_in(frame, theme, out, false);
}

fn draw_in(frame: &Frame, theme: &std::path::Path, out: &std::path::Path, english: bool) {
    let rows = frame
        .candidates
        .items
        .iter()
        .enumerate()
        .map(|(i, candidate)| {
            let mut row = Row::plain(i, candidate.text.clone());
            if let Some(reading) = &candidate.reading {
                row.annotation.push((reading.clone(), Tone::Faint));
            }
            if let Some(translation) = &candidate.translation {
                for (n, sense) in translation.senses().iter().enumerate() {
                    if n > 0 {
                        row.annotation.push((" · ".to_owned(), Tone::Separator));
                    }
                    let state = WordStates::state(&sense.text, &candidate.text);
                    if state == Some(WordState::Learning) {
                        row.annotation.push(("★ ".to_owned(), Tone::Fresh));
                    }
                    let known = state == Some(WordState::Known);
                    let tone = if known { Tone::Faint } else { Tone::Gloss };
                    row.annotation.push((sense.text.clone(), tone));
                }
            }
            row
        })
        .collect();
    let theme = Theme::from_dir(theme, true).expect("theme");
    let mut renderer = Renderer::new(FontLibrary::system("zh-CN").expect("fonts"));
    let frame = bbf_render::Frame {
        preedit: Some(Preedit::plain("dan'shi'si'hu", 13)),
        rows,
        highlighted: Some(0),
        footer: Some("1/117".to_owned()),
        next_page: true,
        mode: bbf_render::Mode {
            english,
            ..Default::default()
        },
        ..bbf_render::Frame::default()
    };
    renderer
        .render(&frame, Layout::Horizontal, &theme.with_dark(true), 2.0)
        .expect("render")
        .pixmap
        .save_png(out)
        .expect("save");
}

#[test]
#[ignore = "needs real data: QJ_DATA, QJ_THEME, QJ_OUT"]
fn english_live() {
    let var = |name| PathBuf::from(std::env::var(name).expect(name));
    let data = var("QJ_DATA");
    let engine = assembly::assemble(&AssemblySpec {
        english_glossary: Some(data.join("glossary-zh.qj")),
        english: Some(data.join("english.qj")),
        ..AssemblySpec::new(data.join("dict.qj"))
    })
    .expect("assemble");
    let mut config = RouterConfig {
        page_size: 5,
        ..RouterConfig::default()
    };
    config.apps.english_candidates_on = vec!["*".to_owned()];
    let mut router = Router::new(engine, config);
    open_session(&mut router, SESSION, Some("Code.exe".to_owned()));
    let shown = RecordingCandidates::default();
    router.set_candidate_sink(Box::new(shown.clone()));
    let mut slowest = Duration::ZERO;
    for word in [
        "use",
        "vue",
        "shad",
        "shader",
        "overfit",
        "backprop",
        "transformer",
        "epoch",
        "isekai",
        "tsundere",
        "teh",
        "adn",
        "thier",
        "becuase",
        "wich",
        "recieve",
        "seperate",
        "occured",
        "definately",
        "untill",
        "wierd",
        "freind",
        "helo",
        "hte",
        "taht",
        "waht",
        "woudl",
        "tommorow",
        "adress",
        "beleive",
        "goverment",
    ] {
        for c in word.chars() {
            let started = Instant::now();
            press(&mut router, letter_with(c, ENGLISH));
            slowest = slowest.max(started.elapsed());
            router.handle(ClientMessage::PositionCandidates {
                session: SESSION,
                rect: rect(),
            });
        }
        let frame = shown.0.lock().unwrap().last().cloned().unwrap();
        let list: Vec<_> = frame
            .candidates
            .items
            .iter()
            .map(|c| {
                let zh = c.translation.as_ref().map(|t| t.senses()[0].text.clone());
                format!("{}={}", c.text, zh.unwrap_or_default())
            })
            .collect();
        if matches!(word, "transformer" | "shad") {
            draw_in(
                &frame,
                &var("QJ_THEME"),
                &var("QJ_OUT").join(format!("{word}.png")),
                true,
            );
        }
        let (_, commit, _) = press(&mut router, KeyEvent::new(0x20, Some(' '), ENGLISH));
        println!("{word} -> {commit:?} hl={} {list:?}", frame.highlight);
    }
    println!("slowest {slowest:?}");
}

/// 一行一个拼错的词，打印空格会上屏什么；换词表前后各跑一遍对比。
#[test]
#[ignore = "needs real data: QJ_DATA, QJ_TYPOS"]
fn typos_live() {
    let var = |name| PathBuf::from(std::env::var(name).expect(name));
    let data = var("QJ_DATA");
    let engine = assembly::assemble(&AssemblySpec {
        english: Some(data.join("english.qj")),
        ..AssemblySpec::new(data.join("dict.qj"))
    })
    .expect("assemble");
    let mut router = Router::new(engine, RouterConfig::default());
    open_session(&mut router, SESSION, Some("notepad.exe".to_owned()));
    let typos = std::fs::read_to_string(var("QJ_TYPOS")).expect("typos");
    let mut out = String::new();
    for word in typos.lines() {
        let frame = type_english(&mut router, word).2;
        let first = candidate_texts(&frame).first().copied().unwrap_or("-");
        out.push_str(&format!(
            "{word} {first}
"
        ));
        press(&mut router, KeyEvent::new(0x1B, None, ENGLISH));
    }
    std::fs::write(var("QJ_RESULT"), out).expect("result");
}
