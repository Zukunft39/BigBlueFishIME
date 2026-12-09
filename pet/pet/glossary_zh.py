"""英文模式的两张表：英→中释义、联想词。基础词表 + ECDICT + 专业词表 + 用户自己写的；基础表的第一个释义一条不改。"""
import re
import shutil
import sqlite3
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import glossary_build as gb
from .ime import GLOSSARY, GLOSSARY_ZH, Glossary
from .paths import CONTAINER_MAGICS, bundled_english_words, installed_english_words, installed_glossary_zh
from .text import DB

DOMAIN = gb.ROOT / "assets" / "domain-en.tsv"
WORDS = bundled_english_words()
MAX_ZH = 10
MAX_RANK = 60000
POS = {"a": "adj.", "ad": "adv.", "vt": "v.", "vi": "v.", "v": "v.", "n": "n.", "adj": "adj.", "adv": "adv.", "prep": "prep.",
       "conj": "conj.", "pron": "pron.", "int": "int.", "interj": "int.", "num": "num.", "pl": "n."}


def zh_path() -> Path:
    return installed_glossary_zh()


def words_path() -> Path:
    """BigBlueFishIME Server 启动时优先用这里的联想词表。"""
    return installed_english_words()


# ---- ECDICT ----
_SKIP = re.compile(r"人名|男子名|女子名|姓氏|[男女]名|地名|城市名|国家名|公司|商标|品牌|缩写|简称|同[a-zA-Z]|=|的(复数|过去|现在|第三人称|比较级|最高级|变形|名词)")
_NAME = re.compile(r"人名|[男女]子名|姓|地名|城市|首都|河|省|[州县市郡岛]|国家|公司|牌")  # 这些不进联想，占地方
_FORM = re.compile(r"(?:的|之)?(复数|过去式|过去分词|现在分词|第三人称|比较级|最高级)")


def clean_zh(raw: str) -> gb.Senses:
    """取第一条干净、够短的中文义；没有就不收。"""
    for line in raw.replace("\\n", "\n").split("\n"):
        line = line.strip()
        if line.startswith("[网络]") or line.startswith("abbr"):
            continue
        pos = ""
        if m := re.match(r"([a-z]{1,6})\.\s*(?:&\s*[a-z]+\.\s*)?", line):
            if m[1] not in POS:
                continue
            pos, line = POS[m[1]], line[m.end():]
        line = re.sub(r"[（(【\[〔<《][^）)】\]〕>》]*[）)】\]〕>》]", "", line)
        for part in re.split(r"[,，;；、/|]", line):
            part = gb.clean_text(part).strip(" .。:：…")
            if _SKIP.search(part) or not re.fullmatch("[㐀-鿿…]{1,%d}" % MAX_ZH, part):
                continue
            return [(part, pos)]
    return []


def read_ecdict(wanted: set[str], path: Path = DB) -> tuple[dict[str, gb.Senses], dict[str, int]]:
    """{英文: 释义}, {小写词: 词频名次}。只收有词频、有考试标注、标了计算机或数学的，或联想词表里有的；人名地名不收。"""
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    rows = db.execute("select word,zh,tag,rank,lemma from w").fetchall()
    db.close()
    ok = re.compile(r"[a-z][a-z'-]*[a-z]$")
    zh_of, out, ranks, forms, terms = {}, {}, {}, [], set()
    for word, zh, tag, rank, lemma in rows:
        if not ok.match(word):
            continue
        senses = clean_zh(zh or "")
        if senses:
            zh_of[word] = senses
        term = "[计]" in (zh or "") or "[数]" in (zh or "")  # 计算机、数学术语没有词频也收
        if 0 < rank <= MAX_RANK or tag or term or word in wanted:
            if senses and rank and not _NAME.search(zh):
                ranks[word] = rank
            elif senses and term and not rank:
                terms.add(word)
            if senses and not _FORM.search(zh[:30]):
                out[word] = senses
            elif lemma:
                forms.append((word, lemma.lower()))
    for word, lemma in forms:  # “go的过去式”：借原形的释义
        if lemma in zh_of and lemma != word:
            out.setdefault(word, zh_of[lemma])
    known = wanted | ranks.keys()
    for w in terms - wanted:  # 术语里混着拼错的词（vetilator）：与已知词只差一个字母、又不是它的复数的不要
        if "-" in w or len(w) < 5 or any(x in known and x + "s" != w and w + "s" != x for x in _edits(w)):
            out.pop(w, None)
        elif w in out:
            ranks[w] = MAX_RANK
    return out, ranks


# ---- 手写的 ----
@dataclass
class Table:
    words: dict[str, gb.Senses] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def read_domain(path: Path = DOMAIN) -> Table:
    t = Table()
    for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        en, *cells = [gb.clean_text(x) for x in line.split("\t")]
        senses = []
        for c in cells[:2]:
            head, _, rest = c.partition(" ")
            senses.append((rest, head) if head in gb.POS and rest else (c, ""))
        if not re.fullmatch(r"[A-Za-z][A-Za-z'-]*", en) or not senses or not all(s for s, _ in senses):
            t.errors.append(f"第 {n} 行看不懂：{line[:30]}")
            continue
        t.words[en] = senses
    return t


def reverse(mine: gb.Table) -> dict[str, gb.Senses]:
    """用户写的“中文 → 英文”反过来；只要单个英文词。"""
    out: dict[str, gb.Senses] = {}
    for zh, senses in mine.words.items():
        for en, pos in senses:
            if re.fullmatch(r"[A-Za-z][A-Za-z'-]{0,39}", en):
                got = out.setdefault(en, [])
                if len(got) < 2:
                    got.append((zh, pos))
    return out


# ---- 联想词表 ----
def read_words(path: Path = WORDS) -> dict[str, tuple[str, int]]:
    """{小写编码: (写法, 词频)}"""
    b = path.read_bytes()
    if b[:8] not in CONTAINER_MAGICS or struct.unpack_from("<H", b, 8)[0] != 1:
        raise ValueError("联想词表格式不认识")
    sec = {}
    for i in range(struct.unpack_from("<H", b, 12)[0]):
        tag, _, off, size = struct.unpack_from("<4sIQQ", b, 32 + 24 * i)
        sec[tag] = (off, size)
    text = sec[b"TEXT"][0]
    off, size = sec[b"ENTR"]
    out = {}
    for i in range(size // 16):
        c, w, f, cl, wl = struct.unpack_from("<IIIHH", b, off + 16 * i)
        out[b[text + c:text + c + cl].decode()] = (b[text + w:text + w + wl].decode(), f)
    return out


def _edits(w: str):
    """一次敲错能到的写法：漏、多、错一个字母，或相邻颠倒。"""
    az = "abcdefghijklmnopqrstuvwxyz"
    for i in range(len(w) + 1):
        a, b = w[:i], w[i:]
        if b:
            yield a + b[1:]
            for c in az:
                yield a + c + b[1:]
        if len(b) > 1:
            yield a + b[1] + b[0] + b[2:]
        for c in az:
            yield a + c + b


def typo_zone(base: dict[str, tuple[str, int]], ranks: dict[str, int], top=3000) -> set[str]:
    """常用词敲错一个字母的样子：生僻词若落在这里就不加进联想，免得挡住纠正（teh → the）。"""
    common = [w for w, r in ranks.items() if r <= top and w in base]
    return {x for w in common for x in _edits(w)}


# ---- 合并 ----
@dataclass
class Merged:
    senses: dict[str, gb.Senses]
    words: dict[str, tuple[str, int]]
    added: dict[str, int]
    errors: list[str]


def merge(base: dict[str, gb.Senses], words: dict[str, tuple[str, int]], ecdict, ranks, domain: Table, mine: dict[str, gb.Senses],
          zone: set[str]) -> Merged:
    out, n = dict(base), {"ECDICT": 0, "专业词表": 0, "第二个释义": 0, "自己写的": len(mine), "联想词": 0}
    for en, s in domain.words.items():
        k = en.lower()
        if k not in out:
            out[k] = s
            n["专业词表"] += 1
        elif k in base and len(base[k]) == 1 and s[0][0] != base[k][0][0] and s[0][0] not in base[k][0][0]:
            out[k] = [base[k][0], s[0]]
            n["第二个释义"] += 1
    for en, s in ecdict.items():
        if en not in out:
            out[en] = s
            n["ECDICT"] += 1
    for en, s in mine.items():
        out[en.lower()] = s
    # 联想：写法与词频都不动自带的；新加的排在自带的后面
    w2 = dict(words)
    for en in [*domain.words, *mine]:
        w2.setdefault(en.lower(), (en, 2600))  # 用得上的词，排在中间
    starts = {w[:i] for w in words for i in range(4, len(w) + 1)}
    for en in ranks:
        # 前几个字母像是常用词敲错的也不加：敲 untill 时会被补全成 untilled，挡住 until
        if en in out and en not in w2 and len(en) >= 4 and not any(en[:i] in zone and en[:i] not in starts for i in range(4, len(en) + 1)) and en not in zone:
            w2[en] = (en, 1)
    n["联想词"] = len(w2) - len(words)
    return Merged(out, w2, n, domain.errors)


def _pack(kind: str, tsv: str, made: str, name: str, check):
    """打包后读回来核对，对得上才返回内容。"""
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / (Path(made).stem + ".tsv")
        src.write_text(tsv, "utf-8", newline="\n")
        args = ["--language", "zh"] if kind == "glossary" else []
        r = subprocess.run([str(gb.TOOL), "--out-dir", d, "pack", kind, *args, "--input", str(src), "--name", name,
                            "--license", "CC-BY-SA-4.0", "--attribution", "BigBlueFishIME; ECDICT (MIT)", "--source", "https://github.com/skywind3000/ECDICT"],
                           capture_output=True, creationflags=0x08000000, timeout=120)
        out = Path(d) / made
        if r.returncode or not out.exists():
            raise RuntimeError("打包失败：" + r.stderr.decode("utf-8", "replace")[-200:])
        if not check(out):
            raise RuntimeError("打包后对不上，没有使用")
        return out.read_bytes()


def put(data: bytes, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(data)
    gb.put(tmp, out)


def make(mine: Path = gb.MINE) -> Merged:
    words = read_words()
    ecdict, ranks = read_ecdict(set(words)) if DB.exists() else ({}, {})
    return merge(gb.all_entries(Glossary(GLOSSARY_ZH)), words, ecdict, ranks, read_domain(), reverse(gb.read_table(mine)),
                 typo_zone(words, ranks))


def build(zh_out: Path, words_out: Path, mine: Path = gb.MINE) -> Merged:
    """两张都打好、核对过再一起换上。"""
    m = make(mine)
    tsv = "".join(w + "\t" + "\t".join(f"{p} {s}" if p else s for s, p in m.senses[w]) + "\n" for w in sorted(m.senses))
    a = _pack("glossary", tsv, "glossary-zh.qj", "英汉释义表（BigBlueFishIME + ECDICT + 自制）", lambda f: gb.all_entries(Glossary(f)) == m.senses)
    tsv = "".join(f"{w}\t{c}\t{f}\n" for c, (w, f) in sorted(m.words.items()))
    b = _pack("wordlist", tsv, "english.qj", "英文词表（BigBlueFishIME + ECDICT + 自制）", lambda f: read_words(f) == m.words)
    put(a, zh_out)
    put(b, words_out)
    return m


def uninstall(zh_out: Path, words_out: Path):
    for p in (zh_out, words_out):
        gb.uninstall(p)
