# CLAUDE.md

本文件为 AI 编码助手提供 BigBlueFishIME（大肥鱼输入法）仓库的目录地图、常用命令与架构约定。交流一律使用中文。

## 项目定位

BigBlueFishIME 是面向 **Windows 10/11** 的独立中英双语学习输入法与英语学习桌宠（个人开源项目，非商用，代码许可 `GPL-3.0-or-later`）。
核心输入法引擎与 UI 框架基于并参考青简输入法（Qingjian）`windows-v0.3.5` 设计，现已完全解耦为独立工程：独立 crate 命名（`bbf-*`）、独立 TSF GUID、独立进程名/管道名/数据目录/凭据名，且不再依赖任何外部 Git 补丁仓库。

## 目录地图

- `crates/bbf-core`：核心输入法引擎（`Engine` 为唯一对外门面），涵盖拼音/双拼/注音/形码解析、纠错、整句、候选排序、英文模式、简繁转换、emoji 与符号。
- `crates/bbf-dictionary`：词库与英文词表（TSV 与零拷贝二进制容器）。
- `crates/bbf-format`：二进制数据容器（原生魔数 `BBFIME\0\0`，向下兼容读取旧版 `.qj`）。
- `crates/bbf-translate`：中英/多语释义表 `Glossary` 与词汇等级表 `LevelTable`。
- `crates/bbf-learning`：用户侧学习落盘（词频、用户词、个人 n-gram、敲错表、输入日志与统计）。
- `crates/bbf-lm`：N-gram 语言模型（`BigramModel` / `TrigramModel` / `MixedModel`）。
- `crates/bbf-neural`：本地神经模型推理（Candle / ONNX Runtime）。
- `crates/bbf-platform`：平台层共用：TOML `Config`、用户目录（`%APPDATA%\BigBlueFishIME` / `%LOCALAPPDATA%\BigBlueFishIME`）、Windows 命名管道协议与 SID 安全鉴权。
- `crates/bbf-predict`：可选的 OpenAI 兼容云联想与释义兜底（`BIGBLUEFISH_API_KEY`）。
- `crates/bbf-render`：候选窗与状态条场景树渲染与主题库（默认主题 `bigbluefish`，纯矢量无第三方版权图）。
- `crates/bbf-code`：代码片段识别与高亮。
- `crates/bamboo-slip` / `crates/bamboo-slip-i18n`：独立自绘 UI 引擎与编译期嵌入的多语言库。
- `apps/windows/server`：`bigbluefish-server.exe`，持有 `Engine`、命名管道服务、自绘候选窗/状态条，以及 `pet_events` 桌宠事件推送模块。
- `apps/windows/tsf`：`bigbluefish_tsf.dll`，Windows TSF COM 文本服务外壳（独立 CLSID / Profile GUID，不带核心引擎依赖树）。
- `apps/windows/launcher`：`BigBlueFishIME.exe`，主启动程序（双击即启动，首次或目录变动时自动提权完成 TSF 绑定、UWP 权限与开机自启，后续直接无 UAC 启动服务并打开设置）。
- `apps/windows/installer`：原生 NSIS Modern UI 2（简体中文）标准安装程序脚本（`bigbluefish.nsi`）与便携版独立原生卸载向导脚本（`portable-uninstaller.nsi`）。
- `apps/settings`：`bigbluefish-settings.exe`，基于 `bamboo-slip` 的纯 Rust 图形设置程序，读写 `%APPDATA%\BigBlueFishIME\config.toml`。
- `apps/cli`：`bigbluefish-cli.exe`，命令行引擎查询与评测工具。
- `tools/dict-convert`、`tools/gloss-gen`：词库与释义表打包/生成工具。
- `pet/`：大肥鱼英语学习桌宠（Python 3.13 + PySide6，路径与常量统一收口在 `pet/pet/paths.py`，无硬编码盘符）。
- `scripts/`：Windows 独立安装（`install.ps1`）与卸载（`uninstall.ps1`）脚本。
- `docs/`：架构说明文档（`docs/architecture.md`）。

## 常用命令

```powershell
# Rust 格式化、静态检查与测试
cargo fmt --all --check
cargo clippy --all-targets -- -D warnings
cargo test

# 仅构建 Windows 核心产物
.\apps\windows\installer\build.ps1

# 命令行验证引擎
cargo run -p bigbluefish-cli -- nihao

# 桌宠检查（在 pet/ 目录下）
.\.venv\Scripts\python.exe tools\check_words.py
.\.venv\Scripts\python.exe tools\check_bond.py
.\.venv\Scripts\python.exe tools\hidden.py tools\check_ime.py
```

## 红线与开发约定

1. **严禁将个人数据提交入库**：`pet/data/`、`words.db`、`bond.json`、`config.json`、`words.tsv`、`my-words.tsv`、`user-*.tsv`、`*.jsonl`、`*.log`、任何 API 密钥或本机绝对路径（如盘符写死）一律不许进入代码库。
2. **隐私边界不可破坏**：
   - `apps/windows/server/src/pet_events/tee_logger/` 必须位于核心 `MutedLogger` 内部，确保私密框与通讯录在到达桌宠前已被过滤。
   - 打字热路径绝不发起任何网络请求；DeepSeek API 仅限用户手动触发。
   - 命名管道（`\\.\pipe\bigbluefish-*` 与 `\\.\pipe\bigbluefish-pet-<SID>`）必须校验本机当前用户 SID 且拒绝远程访问。
3. **性能指标**：桌宠动画保持 60 帧；桌宠管道发送采用有界非阻塞队列，桌宠未启动或阻塞时绝不拖慢打字。
4. **PowerShell 脚本兼容**：`.ps1` 保持纯 ASCII 编码，确保 Windows PowerShell 5.1 正常解析。
5. **代码组织**：保持 `apps/windows/tsf` 依赖极简（不引入渲染/模型依赖），新增或修改路径常量统一放在 `crates/bbf-platform/src/dirs.rs` 与 `pet/pet/paths.py`。
