"""文本清理、语言判断、本地词典。"""
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

DB = Path(__file__).parent.parent / "assets" / "dict.db"
DOMAIN_EN = Path(__file__).parent.parent / "assets" / "domain-en.tsv"
MAX_CHARS = 5000
COMMON = 2500  # 词频排在这之前的不算难词
_LIG = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "­": "", "​": "", "﻿": "", " ": " "}


def _load_domain(path: Path = DOMAIN_EN) -> dict[str, tuple[str, list[str]]]:
    """读取手写英→中专业与兴趣词表，供面板词典补充缺失词与领域义。"""
    out: dict[str, tuple[str, list[str]]] = {}
    if not path.exists():
        return out
    try:
        for line in path.read_text("utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = [p.strip() for p in s.split("\t") if p.strip()]
            if len(parts) >= 2:
                word, senses = parts[0], parts[1:]
                key = word.lower()
                if key in out:
                    cur = out[key][1]
                    for x in senses:
                        if x not in cur:
                            cur.append(x)
                else:
                    out[key] = (word, list(senses))
    except OSError:
        pass
    return out


@dataclass
class Entry:
    word: str      # 原形
    seen: str      # 文中的写法
    phonetic: str
    zh: str
    tag: str
    rank: int


class Dictionary:
    """每个线程各开各的连接；只读。"""

    def __init__(self, path: Path = DB, domain_path: Path = DOMAIN_EN):
        self.db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        self.domain = _load_domain(domain_path)

    def _row(self, w: str):
        return self.db.execute("select word,phonetic,zh,tag,rank,lemma from w where word=?", (w,)).fetchone()

    def has(self, w: str) -> bool:
        return self._row(w) is not None or w.lower() in self.domain

    def look(self, seen: str) -> Entry | None:
        w = seen.strip().strip(".,;:!?\"'()[]“”‘’").replace("’", "'")
        if not w:
            return None
        row = self._row(w) or (self._row(w[:-2]) if w.endswith("'s") else None)
        dom = self.domain.get(w.lower()) or (self.domain.get(w[:-2].lower()) if w.endswith("'s") else None)
        if row is None:
            if dom:
                return Entry(dom[0], w, "", "\n".join(dom[1]), "domain", 0)
            return None
        if row[5] and row[5].lower() != row[0].lower():
            row = self._row(row[5]) or row
        zh = row[2]
        dom = dom or self.domain.get(row[0].lower())
        if dom:
            extra = [f"{s}〔领域〕" for s in dom[1] if s.split()[-1] not in zh]
            if extra:
                zh = "\n".join(extra) + "\n" + zh
        return Entry(row[0], w, row[1] or "", zh, row[3] or "", row[4])

    def hard_words(self, text: str, limit=8) -> list[Entry]:
        out: dict[str, Entry] = {}
        for m in re.finditer(r"[A-Za-z][A-Za-z'’-]{2,}", text):
            e = self.look(m.group())
            # 没有词频的多是生僻词或专名；句中大写开头的当专名跳过
            proper = m.group()[0].isupper() and m.start() > 0 and text[max(0, m.start() - 2):m.start()] not in (". ", "? ", "! ")
            if e and not proper and (e.rank == 0 or e.rank > COMMON) and "gk" not in e.tag.split():
                out.setdefault(e.word.lower(), e)
        return list(out.values())[:limit]


def clean(s: str, d: Dictionary | None = None) -> str:
    """合并 PDF 的硬换行和断词，空行当段落保留。"""
    for a, b in _LIG.items():
        s = s.replace(a, b)
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")

    def join(m):
        a, b = m.group(1), m.group(2)
        # 行末连字符：合起来是词就合，否则保留连字符（state-of-\nthe-art）
        return a + b if d is None or d.has(a + b) else f"{a}-{b}"

    s = re.sub(r"([A-Za-z]+)[-‐]\n[ \t]*([a-z]+)", join, s)
    paras = []
    for p in re.split(r"\n[ \t]*\n+", s):
        p = re.sub(r"[ \t]*\n[ \t]*", "\n", p.strip())
        p = re.sub(r"(?<=[㐀-鿿，。；：！？、])\n(?=[㐀-鿿])", "", p)
        p = re.sub(r"\s+", " ", p)
        if p:
            paras.append(p)
    return "\n\n".join(paras)


def is_chinese(s: str) -> bool:
    """汉字一个顶一个英文词：中文里夹几个英文术语仍算中文，反之亦然。"""
    zh = len(re.findall(r"[㐀-鿿]", s))
    return zh > len(re.findall(r"[A-Za-z]+", s)) * 1.5


def is_word(s: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z'’-]*(?: [A-Za-z'’-]+){0,2}[.,;:!?]?", s.strip()))
