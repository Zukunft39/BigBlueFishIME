# 开源署名与第三方许可声明（NOTICE）

## 1. 核心输入法引擎与 UI 架构（设计参考与衍生声明）

BigBlueFishIME（大肥鱼输入法）的 Windows 输入法引擎、TSF 文本服务框架、二进制词库容器格式、候选窗渲染器、设置界面框架以及自绘 UI 库（`crates/bamboo-slip`、`crates/bamboo-slip-i18n`）**基于并参考开源项目「青简输入法（Qingjian）」`windows-v0.3.5`（GPL-3.0-or-later）进行设计与重构**。

- 原项目采用 `GPL-3.0-or-later` 许可；本项目遵循同一 `GPL-3.0-or-later` 协议（见 [LICENSE](LICENSE)）。
- 本项目与原青简团队无任何官方或从属关系；请勿向原项目反馈本仓库的问题。
- 本项目已移除原项目商标名称、竹简标志及版权归属不明的内置插画主题，并改用独立的 crate 命名、COM GUID、命名管道、数据目录与品牌图标。

## 2. 大肥鱼形象与桌宠素材

- **动画来源**：<https://github.com/Bai-Cute/big-blue-fish-desktop-pet>（代码 Apache-2.0），原始动画来自 <https://github.com/PC2005-cloud/dsh-pet>（代码 MIT）。
- **角色形象**：蓝色大肥鱼（鲸鱼娘原作：上善无形；女仆版二次设计：ZipZipPipe），采用 **CC BY-NC-SA 4.0** 协议授权（仅限个人非商业使用，分享须署名并以相同方式共享）。
- 仓库不直接分发大体积 `.webm` 动画文件，由 `pet/tools/fetch_assets.py` 按 `pet/assets/lock.json` 校验下载。

## 3. 词典、翻译与数据来源

- **CC-CEDICT**：CC BY-SA 4.0（<https://cc-cedict.org/>）
- **ECDICT**：MIT（<https://github.com/skywind3000/ECDICT>）
- **Unicode Emoji 数据**：Unicode License v3（见 `assets/emoji/LICENSE-unicode.txt`）
- **CNS11643 笔顺数据许可**：见 `assets/stroke/LICENSE-CNS11643.txt`
- **MTranServer**：Apache-2.0；翻译模型来自 Mozilla Firefox Translations（MPL-2.0）
- **DeepSeek API**：DeepSeek 为深度求索的商标，本项目与其无从属关系。
