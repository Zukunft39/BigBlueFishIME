# BigBlueFishIME 架构说明

## 总体结构

```text
任意 Windows 应用
   │ TSF COM (ITfTextInputProcessor)
   ▼
bigbluefish_tsf.dll (apps/windows/tsf)
   │ 命名管道 \\.\pipe\bigbluefish-<SID>-<SessionId>（本用户 SID + 映像路径校验）
   ▼
bigbluefish-server.exe (apps/windows/server)
   ├── bbf-core / bbf-dictionary / bbf-translate / bbf-learning / bbf-lm / bbf-neural
   ├── bbf-render + bamboo-slip（分层自绘候选窗、状态条、符号面板、键位提示）
   ├── 读 %APPDATA%\BigBlueFishIME\config.toml（热加载，由 bigbluefish-settings.exe 编辑）
   └── pet_events（长度 64 有界队列 + 独立写线程，永不阻塞打字）
          │ 命名管道 \\.\pipe\bigbluefish-pet-<SID>（单向 JSON Lines）
          │ 轮询 %LOCALAPPDATA%\BigBlueFishIME\pet\words.tsv（桌宠导出，Server 只读）
          ▼
     大肥鱼桌宠 (pet/，Python 3.13 + PySide6)
          ├── words.db（SQLite 单词本，仅桌宠写）
          ├── dict.db（ECDICT 离线查词）
          ├── MTranServer（127.0.0.1 本地离线翻译）
          └── DeepSeek API（仅用户手动触发，密钥存 Windows 凭据管理器 BigBlueFishIME/DeepSeek）
```

## 系统标识与隔离设计

BigBlueFishIME 使用完全独立的 Windows 系统标识，可与任何其他 TSF 输入法共存互不干扰：

| 项目 | 值 |
|---|---|
| TSF COM CLSID | `{A7B3E410-8C52-4F6D-9B1A-3E7C902D4F18}` |
| TSF Language Profile GUID | `{D4E91A72-6F03-4A8B-B52C-91E40C8F3A26}` |
| CandidateList UIElement GUID | `{7C84F219-2B3E-4D7A-8E51-6A9D3F1C0B42}` |
| DisplayAttribute GUID | `{5F2A9184-9D6C-4E3B-A147-8C2E6B0D5A93}` |
| TSF ↔ Server 管道 | `\\.\pipe\bigbluefish-<SID>-<SessionId>` |
| Server ↔ 桌宠管道 | `\\.\pipe\bigbluefish-pet-<SID>` |
| 候选窗窗口类名 | `BigBlueFishCandidateWindow` |
| 漫游配置目录 | `%APPDATA%\BigBlueFishIME` |
| 本机缓存/日志/词库目录 | `%LOCALAPPDATA%\BigBlueFishIME` |
| 单词本状态同步文件 | `%LOCALAPPDATA%\BigBlueFishIME\pet\words.tsv` |
| 机器级图标路径 | `%ProgramData%\BigBlueFishIME\bigbluefish.ico` |
| 凭据管理器条目 | `BigBlueFishIME/DeepSeek` |
| 开机自启注册表项 | `HKCU\...\Run\BigBlueFishPet` |

## 桌宠事件协议（JSON Lines）

管道由桌宠创建（SDDL 仅允许当前用户，拒绝远程），由 Server 主动连接并校验管道所有者 SID：

| JSON 消息 | 含义 |
|---|---|
| `{"t":"commit","text":"…","sentence":bool}` | 中文模式上屏文字 |
| `{"t":"word","text":"…"}` | 英文模式上屏词典收录单词 |
| `{"t":"typing","on":bool}` | 组句开始/结束状态（不含内容） |
| `{"t":"mode","english":bool}` | 中英模式切换 |
| `{"t":"ping"}` | 心跳探活（桌宠忽略） |

## 二进制词库容器（`crates/bbf-format`）

- 写入魔数：`BBFIME\0\0`（8 字节），版本 `1`，8 字节对齐零拷贝 mmap 读取。
- 读取兼容：同时识别 `BBFIME\0\0` 与历史 `.qj` 魔数 `QINGJIAN`，确保既有词库文件无需强制重转即可平滑加载。
