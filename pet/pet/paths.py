"""BigBlueFishIME 桌宠统一路径与常量配置（无硬编码盘符）。"""
import os
from pathlib import Path

APP_NAME = "BigBlueFishIME"
AUTOSTART_NAME = "BigBlueFishPet"
CREDENTIAL_TARGET = "BigBlueFishIME/DeepSeek"
CANDIDATE_WINDOW_CLASS = "BigBlueFishCandidateWindow"
PIPE_PREFIX = r"\\.\pipe\bigbluefish-pet-"
TEST_DESKTOP_NAME = "BigBlueFishPetTest"

# 同时兼容 BigBlueFishIME 原生容器魔数与历史 .qj 容器魔数（只读兼容）
CONTAINER_MAGICS = (b"BBFIME\0\0", b"QINGJIAN")

PET_ROOT = Path(__file__).resolve().parent.parent


def ime_home() -> Path:
    """输入法安装/仓库根目录：优先读取 BIGBLUEFISH_HOME，否则默认 pet/ 的上级目录。"""
    env = os.environ.get("BIGBLUEFISH_HOME", "").strip()
    return Path(env) if env else PET_ROOT.parent


def local_data_dir() -> Path:
    """本机用户数据目录：%LOCALAPPDATA%\\BigBlueFishIME。"""
    base = os.environ.get("LOCALAPPDATA", "").strip()
    return Path(base) / APP_NAME if base else PET_ROOT / "data"


def downloads_dir() -> Path:
    return local_data_dir() / "downloads"


def installed_glossary_en() -> Path:
    return downloads_dir() / "glossaries" / "glossary-en.qj"


def installed_glossary_zh() -> Path:
    return downloads_dir() / "glossaries" / "glossary-zh.qj"


def installed_english_words() -> Path:
    return downloads_dir() / "english.qj"


def bundled_data_dir() -> Path:
    return ime_home() / "data" / "generated"


def bundled_glossary_en() -> Path:
    return bundled_data_dir() / "glossary-en.qj"


def bundled_glossary_zh() -> Path:
    return bundled_data_dir() / "glossary-zh.qj"


def bundled_english_words() -> Path:
    return bundled_data_dir() / "english.qj"


def word_states_path() -> Path | None:
    """导出给输入法 Server 读取的单词本状态文件：%LOCALAPPDATA%\\BigBlueFishIME\\pet\\words.tsv。"""
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if not local:
        return None
    return Path(local) / APP_NAME / "pet" / "words.tsv"


def dict_convert_exe() -> Path:
    """定位词库打包工具 bbf-dict-convert.exe（兼容旧名 dict-convert.exe）。"""
    env = os.environ.get("BIGBLUEFISH_DICT_CONVERT", "").strip()
    if env:
        return Path(env)
    candidates = [
        PET_ROOT / "runtime" / "bbf-dict-convert.exe",
        ime_home() / "bbf-dict-convert.exe",
        ime_home() / "target" / "release" / "bbf-dict-convert.exe",
        PET_ROOT / "runtime" / "dict-convert.exe",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]
