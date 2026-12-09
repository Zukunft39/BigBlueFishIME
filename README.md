<p align="center"><img src="pet/assets/icon.png" alt="BigBlueFishIME" height="96"></p>

<h1 align="center">BigBlueFishIME（大肥鱼输入法）</h1>

<p align="center">独立的 Windows 中英双语学习输入法 + 60 帧互动英语学习桌宠（个人开源项目，非商用）。</p>

---

## 简介

**BigBlueFishIME** 是一个面向 Windows 10/11 的独立输入法与英语学习工具，由两部分组成：

| 模块 | 位置 | 技术栈 | 说明 |
|---|---|---|---|
| **Windows 输入法** | `apps/windows/server`、`apps/windows/tsf`、`apps/settings`、`crates/` | Rust（Edition 2024） | 独立 TSF 文本服务 DLL + 后台引擎 Server + 自绘候选窗/状态条 + 纯 Rust 图形设置程序 |
| **大肥鱼桌宠** | `pet/` | Python 3.13 + PySide6 | 60 帧透明桌宠，划词/拖放翻译、单词本、间隔复习、打字冒泡提示与互动玩法 |

### 核心特性

- **完全独立运行**：拥有独立的 TSF COM CLSID / Profile GUID、进程名（`bigbluefish-server.exe` / `bigbluefish_tsf.dll` / `bigbluefish-settings.exe`）、命名管道（`\\.\pipe\bigbluefish-*`）、配置目录（`%APPDATA%\BigBlueFishIME`）与凭据条目（`BigBlueFishIME/DeepSeek`），无需预先安装任何其他输入法。
- **中英对照与单词本联动**：
  - 候选词实时显示英文释义与词性；整句输入时显示淡色逐词英文提示。
  - 单词本中“在学”词汇带 `★` 标记并优先排序，“已认识”词汇自动淡化。
  - 英文模式下支持联想与英→中对照，修正 `u` / `v` 开头误入问字模式的问题。
- **隐私优先**：
  - 命名管道强制本机当前用户 SID 鉴权并拒绝远程访问；
  - 私密输入框（密码/PIN）、通讯录及词典未收录字母串不会推送给桌宠；
  - 日常打字全程本地离线，云翻译（DeepSeek API）仅在用户手动触发时调用。
- **大肥鱼英语桌宠**：
  - `Ctrl + Alt + Q` 划词翻译、文件拖放分析、本地离线翻译（MTranServer）或 DeepSeek API；
  - 单词收藏（``Alt + ` ``）、间隔重复复习（1/3/7/14/30 天）、CSV / Anki 导出、60 帧动画与好感度互动。

---

## 快速构建与安装（Windows）

### 前置环境

- Rust `1.96.0`（见 `rust-toolchain.toml`）+ Visual Studio C++ 生成工具 + Windows 10/11 SDK
- Python 3.13 + [uv](https://github.com/astral-sh/uv)（运行桌宠用）
- （可选）NSIS 3.x（仅打包 `.exe` 标准安装程序与便携版原生卸载程序时需要）

### 1. 编译输入法

所有依赖均直接来自 crates.io，无需任何第三方 Git 仓库补丁：

```powershell
# 构建 Server、TSF DLL、设置程序、词库工具与 CLI
.\apps\windows\installer\build.ps1

# 或直接使用 Cargo
cargo build --release -p bbf-windows-server -p bbf-windows-tsf -p bigbluefish-settings -p bbf-dict-convert -p bigbluefish-cli -p bbf-windows-launcher
```

### 2. 安装与注册（管理员 PowerShell）

```powershell
# 安装到 C:\Program Files\BigBlueFishIME 并注册 TSF 文本服务
.\scripts\install.cmd

# 卸载（保留 %APPDATA%\BigBlueFishIME 用户数据）
.\scripts\uninstall.cmd
```

安装完成后注销重新登录（或重启应用）即可在 `Win + 空格` 输入法列表中切换到 **大肥鱼输入法**。如需生成独立安装包，可运行 `.\apps\windows\installer\build.ps1 -With32Bit -Installer`。

### 3. 启动大肥鱼桌宠

```powershell
cd pet
uv sync
.\.venv\Scripts\python.exe tools\fetch_assets.py
.\启动桌宠.cmd
```

> 桌宠通过环境变量 `BIGBLUEFISH_HOME`（默认自动取 `pet/` 的上级目录）定位输入法词库，无需修改源码路径。本地离线翻译与 ECDICT 数据体积较大，未随仓库分发，请参考 [pet/来源与许可.md](pet/来源与许可.md) 准备。

---

## 项目结构

```text
BigBlueFishIME/
├── apps/
│   ├── windows/
│   │   ├── server/          # bigbluefish-server.exe：输入法引擎宿主、IPC、候选窗与桌宠事件推送
│   │   ├── tsf/             # bigbluefish_tsf.dll：Windows TSF COM 文本服务外壳
│   │   ├── launcher/        # BigBlueFishIME.exe：主启动程序（双击启动、首次自动绑定 TSF 与开机自启）
│   │   └── installer/       # 原生 NSIS Modern UI 2 安装脚本与便携版卸载向导脚本
│   ├── settings/            # bigbluefish-settings.exe：纯 Rust 图形设置程序（基于 bamboo-slip）
│   └── cli/                 # bigbluefish-cli.exe：命令行引擎评测与回归验证工具
├── crates/
│   ├── bbf-core/            # 拼音/双拼/注音/形码解析、纠错、整句、候选排序核心引擎
│   ├── bbf-dictionary/      # 词库与英文词表加载（TSV / 二进制零拷贝容器）
│   ├── bbf-format/          # 二进制数据容器（原生 BBFIME 格式，向下兼容读取 .qj）
│   ├── bbf-translate/       # 释义表与词汇等级表
│   ├── bbf-learning/        # 用户侧词频、个人 n-gram、输入统计与学习数据
│   ├── bbf-lm/              # N-gram 语言模型
│   ├── bbf-neural/          # 本地神经模型推理（Candle / ONNX Runtime）
│   ├── bbf-platform/        # TOML 配置、用户目录布局、Windows 命名管道协议与安全鉴权
│   ├── bbf-predict/         # 可选 OpenAI 兼容云联想与释义兜底
│   ├── bbf-render/          # 候选窗与状态条场景树渲染与主题系统
│   ├── bbf-code/            # 代码片段识别与高亮
│   ├── bamboo-slip/         # 自绘 UI 引擎
│   └── bamboo-slip-i18n/    # 编译期嵌入的多语言文案
├── tools/
│   ├── dict-convert/        # 词库、释义表与语言模型二进制打包工具
│   └── gloss-gen/           # 释义表批量生成工具
├── pet/                     # 大肥鱼英语学习桌宠（Python 3.13 + PySide6）
├── scripts/                 # 独立安装 / 卸载脚本
├── assets/                  # Emoji、词汇等级、样例词表与模式图标资源
└── docs/                    # 架构说明文档
```

---

## 致谢、设计参考与许可

- **开源协议**：本项目代码遵循 **GNU GPL v3 或更高版本（`GPL-3.0-or-later`）**，详见 [LICENSE](LICENSE)。
- **设计参考声明**：本项目的核心输入法引擎、Windows TSF 架构、自绘 UI 引擎（`bamboo-slip`）与设置界面框架**基于并参考开源项目「青简输入法（Qingjian）」`windows-v0.3.5` 设计**，在此向原项目作者与贡献者致谢。本项目已与原项目完成代码、标识、配置与运行环境的全面解耦，与青简团队无从属关系，不使用“青简”商标及原版竹简标志。
- **桌宠素材与第三方词典**：大肥鱼形象与动画遵循 **CC BY-NC-SA 4.0**（非商业使用），完整署名与第三方开源许可清单见 [NOTICE.md](NOTICE.md) 与 [pet/来源与许可.md](pet/来源与许可.md)。
