//! Server 进程入口：读配置、装配 Engine、在命名管道上服务 TSF DLL。逻辑在库部分，这里只装配与启动。
//! release 编成 GUI 子系统（登录自启静默跑，日志走文件）；debug 保留控制台看 stderr。
#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]

mod panic_log;

use std::path::{Path, PathBuf};
use std::process::ExitCode;

use bbf_core::{Engine, Language};
use bbf_platform::pronunciations::ENGLISH_PRONUNCIATIONS_FILE;
use bbf_platform::{Config, ConfigError, LogLevel, UserDirs, resources};
use bbf_windows_server::assembly::{glossary_file, learning_language};
use bbf_windows_server::{
    AssemblySpec, LanguageModelFiles, Router, RouterConfig, ServerError, assembly, dispatch,
};

/// 用户数据目录 `%APPDATA%\Qingjian`。非 Windows 拿不到。
fn user_dir() -> Option<PathBuf> {
    bbf_platform::dirs::user_dir()
}

fn config_path() -> Option<PathBuf> {
    bbf_platform::dirs::config_path()
}

/// 首次启动把带说明的配置模板写到 `%APPDATA%\Qingjian\config.toml`（与 macOS 一致）；
/// 这时日志还没装好，结果交给 `main` 记。已有文件返回 `Ok(false)`。
fn write_config_template() -> Option<Result<bool, ConfigError>> {
    Some(Config::write_template_if_missing(&config_path()?))
}

/// 文件不存在按默认值；解析失败记错误退回默认。
fn load_config() -> Config {
    match config_path() {
        Some(path) => Config::load(&path).unwrap_or_else(|error| {
            tracing::error!(%error, path = %path.display(), "配置解析失败，用默认值");
            Config::default()
        }),
        None => Config::default(),
    }
}

/// 读密钥：工作目录 `.env`，再叠加 `%APPDATA%\Qingjian\.env`；不覆盖已有环境变量。
fn load_env() {
    let _ = dotenvy::dotenv();
    if let Some(env_file) = user_dir().map(|dir| dir.join(".env")) {
        let _ = dotenvy::from_path(&env_file);
    }
}

/// `<root>/data/generated/<name>`，不存在为 `None`。
fn generated(root: &Path, name: &str) -> Option<PathBuf> {
    existing(root.join("data/generated").join(name))
}

/// `<root>/assets/<rel>`，不存在为 `None`。
fn asset(root: &Path, rel: &str) -> Option<PathBuf> {
    existing(root.join("assets").join(rel))
}

fn existing(path: PathBuf) -> Option<PathBuf> {
    path.is_file().then_some(path)
}

/// 正式词库，没有就回落手写样例。
fn default_dict(root: &Path) -> PathBuf {
    generated(root, "dict.qj").unwrap_or_else(|| sample_dict(root))
}

fn sample_dict(root: &Path) -> PathBuf {
    root.join("assets/sample/dict.tsv")
}

/// 正式词库装配失败回落样例词库，连样例都装不起来才报错。
fn assemble_with_fallback(mut spec: AssemblySpec, root: &Path) -> Result<Engine, ServerError> {
    assembly::assemble(&spec).or_else(|error| {
        tracing::error!(%error, dict = %spec.dict.display(), "正式词库装配失败，回落样例词库");
        spec.dict = sample_dict(root);
        assembly::assemble(&spec)
    })
}

/// 三个进程共用的日志目录 `%LOCALAPPDATA%\Qingjian\logs`（见 `bbf_platform::dirs`），这里顺手建出来。
fn log_dir() -> Option<PathBuf> {
    let dir = bbf_platform::dirs::log_dir()?;
    std::fs::create_dir_all(&dir).ok()?;
    Some(dir)
}

/// 级别按 `[general] log_level`（`RUST_LOG` 可覆盖），同时写 stderr 与按天滚动的文件（留 7 天）。
/// 返回的 guard 要活到进程结束，否则缓冲的日志不落盘。
fn init_logging(config: &Config) -> Option<tracing_appender::non_blocking::WorkerGuard> {
    use tracing_subscriber::fmt::writer::MakeWriterExt;
    let level = if config.general.log_level == LogLevel::Debug {
        "debug"
    } else {
        "info"
    };
    let filter = tracing_subscriber::EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| tracing_subscriber::EnvFilter::new(level));
    match log_dir() {
        Some(dir) => {
            let appender = tracing_appender::rolling::RollingFileAppender::builder()
                .rotation(tracing_appender::rolling::Rotation::DAILY)
                .filename_prefix("server")
                .filename_suffix("log")
                .max_log_files(7)
                .build(&dir)
                .expect("构建滚动日志文件");
            let (writer, guard) = tracing_appender::non_blocking(
                bbf_platform::logs::secrets::MaskingWriter::new(appender),
            );
            tracing_subscriber::fmt()
                .with_env_filter(filter)
                .with_ansi(false)
                .with_writer(writer.and(std::io::stderr))
                .init();
            Some(guard)
        }
        None => {
            tracing_subscriber::fmt().with_env_filter(filter).init();
            None
        }
    }
}

/// 主题投稿用：把主题目录画成预览图写进它的 preview/，不起服务（主题仓库的 tools/preview.py 调它）。
fn theme_preview(dir: Option<String>) -> i32 {
    attach_parent_console();
    let Some(dir) = dir else {
        eprintln!(
            "用法：bigbluefish-server {} <主题目录>",
            bbf_render::preview::FLAG
        );
        return 2;
    };
    #[cfg(windows)]
    let family_files = bbf_render::system_fonts::family_files;
    #[cfg(not(windows))]
    let family_files = |_: &str| Vec::new();
    bbf_render::preview::run(Path::new(&dir), family_files)
}

/// release 是 GUI 子系统，从 cmd / PowerShell 直接运行时没有标准输出：挂到父进程的控制台上。
/// 被管道调用（tools/preview.py）时已经有输出句柄，不动。
#[cfg(windows)]
fn attach_parent_console() {
    use windows::Win32::System::Console::{
        ATTACH_PARENT_PROCESS, AttachConsole, GetStdHandle, STD_OUTPUT_HANDLE,
    };
    // SAFETY: 只查询与挂接本进程的控制台，不涉及内存
    unsafe {
        let has_stdout = GetStdHandle(STD_OUTPUT_HANDLE).is_ok_and(|handle| !handle.is_invalid());
        if !has_stdout {
            let _ = AttachConsole(ATTACH_PARENT_PROCESS);
        }
    }
}

#[cfg(not(windows))]
fn attach_parent_console() {}

fn main() -> ExitCode {
    let mut arguments = std::env::args().skip(1);
    if arguments.next().as_deref() == Some(bbf_render::preview::FLAG) {
        return ExitCode::from(u8::try_from(theme_preview(arguments.next())).unwrap_or(1));
    }
    load_env();

    // 日志级别取自配置，所以先写模板、读配置，再装日志。
    let template = write_config_template();
    let config = load_config();
    let _log_guard = init_logging(&config);
    panic_log::install();
    tracing::info!(pid = std::process::id(), "Server process started");
    #[cfg(windows)]
    let Some(_instance) = bbf_windows_server::ipc::instance::Instance::acquire() else {
        tracing::info!("another bigbluefish-server is already running, exiting");
        return ExitCode::SUCCESS;
    };
    match template {
        Some(Ok(true)) => tracing::info!("config template written"),
        Some(Err(error)) => tracing::warn!(%error, "failed to write config template"),
        _ => {}
    }
    let language = learning_language(&config);
    // 装机布局与 exe 同级，开发布局是仓库 `ime/`；都找不到回落工作目录。
    let root = resources::bundled_root().unwrap_or_else(|| PathBuf::from("."));
    let dict = std::env::var_os("BIGBLUEFISH_DICT")
        .map(PathBuf::from)
        .unwrap_or_else(|| default_dict(&root));
    let user = bbf_platform::dirs::user_dirs();
    if let Some(user) = &user {
        user.prepare();
    }
    let downloads = user.as_ref().map(UserDirs::downloads);
    let glossary_path = language.and_then(|language| {
        std::env::var_os("BIGBLUEFISH_GLOSSARY")
            .map(PathBuf::from)
            .or_else(|| glossary_file(&root, downloads.as_deref(), language))
            .filter(|path| path.is_file())
    });
    let glossary = language.zip(glossary_path);
    let bundled_dicts_dir = Some(root.join("data/generated/dicts")).filter(|dir| dir.is_dir());
    let bundled_codes_dir = Some(root.join("data/generated/codes")).filter(|dir| dir.is_dir());
    let pet = bbf_windows_server::pet_events::PetSender::spawn();
    let spec = AssemblySpec {
        glossary: glossary.clone(),
        english_glossary: glossary_file(&root, downloads.as_deref(), Language::Chinese),
        english: english_words(downloads.as_deref()).or_else(|| generated(&root, "english.qj")),
        english_ipa: generated(&root, ENGLISH_PRONUNCIATIONS_FILE),
        emoji: ["emoji-zh.tsv", "emoji-en.tsv"]
            .into_iter()
            .filter_map(|name| asset(&root, &format!("emoji/{name}")))
            .collect(),
        language_model: LanguageModelFiles::find(&root.join("data/generated")),
        bundled_dicts_dir: bundled_dicts_dir.clone(),
        dictionaries: config.dictionaries.clone(),
        bundled_codes_dir: bundled_codes_dir.clone(),
        bundled_schemes_dir: dispatch::find_bundled_schemes(&root),
        aux_code: config.aux_code.clone(),
        user: user.clone(),
        input_log: config.general.input_log,
        pet: pet.clone(),
        ..AssemblySpec::new(&dict)
    };
    let mut engine = match assemble_with_fallback(spec, &root) {
        Ok(engine) => engine,
        Err(error) => {
            tracing::error!(%error, "sample dictionary failed to assemble too");
            return ExitCode::FAILURE;
        }
    };
    engine.set_fuzzy(config.fuzzy.clone());
    // Windows 端此前漏装 custom_phrases（macOS 端 apply_config 有）；失败只记日志不阻塞启动
    if let Err(error) = engine.set_custom_phrases(config.custom_phrases.clone()) {
        tracing::warn!(%error, "custom phrase config not applied");
    }
    // 拼音侧与形码侧在 `configure_schemes` 里一起装配（双拼 / 注音 / 混输都在那）
    engine.set_traditional(config.general.traditional());
    engine.set_learning(config.general.learning);
    engine.set_auto_phrase(config.auto_phrase.enabled, config.auto_phrase.max_chars);
    engine.set_mode_keys(config.shortcut.mode);
    engine.set_aux_code_key(config.general.aux_code_key(), config.general.page_keys());
    engine.set_aux_keep_empty(config.general.aux_code_keep_empty);
    engine.set_aux_enabled(config.aux_code.enabled);
    engine.set_aux_show(config.general.aux_code_show);
    engine.set_show_tones(config.general.show_tones);
    engine.set_chinese_first(config.general.chinese_first);
    engine.set_spelling_correction(config.general.spelling_correction);
    engine.set_emoji_limit(usize::from(config.general.emoji.get()));
    engine.set_kaomoji_limit(usize::from(config.general.kaomoji.get()));
    engine.set_symbol_limit(usize::from(config.general.symbols.get()));
    engine.set_english_in_chinese(config.general.english_in_chinese);
    engine.set_show_english_pronunciation(config.general.show_english_pronunciation);
    engine.set_english_max_in_chinese(config.general.english_max_in_chinese());
    engine.set_english_min_position(config.general.english_min_position());
    engine.set_shift_letter_compose(config.general.shift_letter.compose());
    engine.set_auto_space(config.general.auto_space);
    engine.set_half_width_symbols(&config.general.half_width_symbols);
    engine.set_shuangpin_raw_preedit(config.general.shuangpin_raw_preedit);
    engine.set_shuangpin_raw_window(config.general.shuangpin_raw_window);
    engine.set_shuangpin_full_pinyin(config.general.shuangpin_full_pinyin);
    engine.set_hold_selections(config.general.hold_selections);
    engine.set_context_memory(config.model.context_memory_seconds);
    engine.log_session(env!("CARGO_PKG_VERSION"), "windows");
    let usage_path = user
        .as_ref()
        .map(|user| user.records().join(bbf_predict::API_USAGE_FILE));
    dispatch::attach_cloud(&mut engine, &config.predict, usage_path);
    let router_config = RouterConfig::from(&config);
    let mut router = Router::new(engine, router_config.clone());
    let vietnamese_words = generated(&root, "vietnamese.qj").and_then(|path| {
        match bbf_dictionary::WordList::from_path(&path) {
            Ok(words) => Some(words),
            Err(error) => {
                tracing::warn!(%error, path = %path.display(), "vietnamese word list unreadable");
                None
            }
        }
    });
    router.set_pet(pet);
    router.set_vietnamese_words(vietnamese_words);
    let vietnamese_glossary = generated(&root, "vietnamese-chinese.qj").and_then(|path| {
        match bbf_translate::Glossary::from_path(Language::Chinese, &path) {
            Ok(bundled) => {
                let personal = user.as_ref().map_or_else(
                    || bbf_translate::PersonalGlossary::in_memory(Language::Chinese),
                    |user| {
                        bbf_translate::PersonalGlossary::open(
                            Language::Chinese,
                            user.learning().join("user-glossary-input-vi-zh.tsv"),
                        )
                    },
                );
                Some(bbf_translate::LayeredTranslator::new(
                    bundled, personal,
                ))
            }
            Err(error) => {
                tracing::warn!(%error, path = %path.display(), "vietnamese-chinese glossary unreadable");
                None
            }
        }
    });
    router.set_vietnamese_glossary(vietnamese_glossary);
    router.configure_local_model(
        dispatch::ModelDirs {
            downloaded: user.as_ref().map(UserDirs::models),
            bundled_root: root.clone(),
        },
        &config.model,
    );
    router.configure_schemes(&config, dispatch::find_bundled_schemes(&root));
    if let Some(path) = config_path() {
        router.watch_config(
            &config,
            path,
            root.clone(),
            dispatch::DataDirs {
                user: user.clone(),
                bundled_dicts: bundled_dicts_dir,
                bundled_codes: bundled_codes_dir,
                bundled_schemes: dispatch::find_bundled_schemes(&root),
            },
        );
    }
    tracing::info!(
        dict = %dict.display(),
        glossary = glossary.as_ref().map(|(_, p)| p.display().to_string()).unwrap_or_default(),
        language = language.map_or("off", |l| l.code()),
        page_size = router_config.page_size,
        page_keys = %format!("{}{}", router_config.page_keys.0, router_config.page_keys.1),
        highlight_keys = router_config.highlight_keys.key(),
        layout = router_config.layout.key(),
        appearance = router_config.appearance.key(),
        scheme = %router.scheme_name(),
        fuzzy = config.fuzzy.any(),
        cloud = config.predict.enabled,
        model = config.model.name.key(),
        model_enabled = config.model.enabled,
        sessions = router.session_count(),
        "BigBlueFishIME Windows Server ready"
    );

    let code = serve(router);
    tracing::info!(pid = std::process::id(), ?code, "Server process stopped");
    code
}

/// 日志目录 `%LOCALAPPDATA%\Qingjian\logs` 给 AppContainer 应用（任务栏搜索 / 设置）写权限：
/// 那些进程里的 DLL 默认写不了用户目录，出了问题连日志都没有。失败只记警告。
#[cfg(windows)]
fn grant_appcontainer_log_access() {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let Some(dir) = log_dir() else {
        return;
    };
    // S-1-15-2-1 = ALL APPLICATION PACKAGES，S-1-15-2-2 = ALL RESTRICTED APPLICATION PACKAGES。
    let status = std::process::Command::new("icacls")
        .arg(&dir)
        .args(["/grant", "*S-1-15-2-1:(OI)(CI)M"])
        .args(["/grant", "*S-1-15-2-2:(OI)(CI)M"])
        .creation_flags(CREATE_NO_WINDOW)
        .status();
    match status {
        Ok(status) if status.success() => {}
        Ok(status) => tracing::warn!(%status, "给 AppContainer 授权日志目录失败"),
        Err(error) => tracing::warn!(%error, "跑 icacls 失败"),
    }
}

/// 起 UI 线程作为候选窗口 / 状态条的输出端（失败退化为不画），再在命名管道上服务到进程结束。
#[cfg(windows)]
fn serve(mut router: Router) -> ExitCode {
    use bbf_platform::pipe::{UserSid, pipe_name};
    use bbf_windows_server::ipc::{Work, pipe};
    use bbf_windows_server::ui::UiHandle;
    grant_appcontainer_log_access();
    // 工人循环的活：各连接的消息 + 状态条、候选窗、符号面板上的操作（UI 线程投进来）。
    let (work_tx, work_rx) = std::sync::mpsc::channel::<Work>();
    let status_events = work_tx.clone();
    let on_status = Box::new(move |event| {
        let _ = status_events.send(Work::Status(event));
    });
    let clicks = work_tx.clone();
    let on_click = Box::new(move |mouse| {
        let _ = clicks.send(Work::Click(mouse));
    });
    let panel_events = work_tx.clone();
    let on_panel = Box::new(move |hit| {
        let _ = panel_events.send(Work::Panel(hit));
    });
    match UiHandle::spawn(on_status, on_click, on_panel) {
        Ok(ui) => {
            router.set_candidate_sink(Box::new(ui.clone()));
            router.set_status_sink(Box::new(ui));
        }
        Err(error) => {
            tracing::error!(%error, "UI thread failed to start, no candidate window or status bar")
        }
    }
    let name = match UserSid::current().and_then(|me| pipe_name(&me)) {
        Ok(name) => name,
        Err(error) => {
            tracing::error!(%error, "Cannot derive the named pipe name from the user token");
            return ExitCode::FAILURE;
        }
    };
    if let Err(error) = pipe::serve_pipe(&name, &mut router, work_tx, work_rx) {
        tracing::error!(%error, "Named pipe service stopped");
        return ExitCode::FAILURE;
    }
    ExitCode::SUCCESS
}

#[cfg(not(windows))]
fn serve(_router: Router) -> ExitCode {
    tracing::warn!("命名管道传输仅 Windows 提供；本平台只装配 Engine 供测试");
    ExitCode::SUCCESS
}

/// 桌宠合并的英文词表，放在下载目录里；没有或读不了就用随包的，绝不因为它坏了起不来。
fn english_words(downloads: Option<&Path>) -> Option<PathBuf> {
    let path = downloads?.join("english.qj");
    if !path.is_file() {
        return None;
    }
    match bbf_dictionary::WordList::open_qj(&path) {
        Ok(_) => Some(path),
        Err(error) => {
            tracing::warn!(%error, "merged english word list is unusable, using the bundled one");
            None
        }
    }
}

#[cfg(test)]
mod english_words_tests {
    use super::english_words;

    /// 坏文件、空文件、目录都退回随包的，好文件才用。
    #[test]
    fn a_broken_word_list_falls_back() {
        let dir = std::env::temp_dir().join(format!("qj-english-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("english.qj");
        assert_eq!(english_words(None), None);
        assert_eq!(english_words(Some(&dir)), None);
        for bytes in [&b""[..], b"garbage", b"QINGJIAN\x01\x00\xff\xff\xff\xff"] {
            std::fs::write(&path, bytes).unwrap();
            assert_eq!(english_words(Some(&dir)), None);
        }
        let words = bbf_dictionary::WordList::parse("hello\thello\t1\n").unwrap();
        words.write_qj(&path, &Default::default()).unwrap();
        assert_eq!(english_words(Some(&dir)), Some(path.clone()));
        std::fs::remove_file(&path).unwrap();
        std::fs::create_dir(&path).unwrap();
        assert_eq!(english_words(Some(&dir)), None);
        std::fs::remove_dir_all(&dir).ok();
    }
}
