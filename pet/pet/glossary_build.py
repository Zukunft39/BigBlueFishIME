"""合并释义表：输入法自带的 + CC-CEDICT + 专业词表 + 用户自己写的。自带的一条不改（用户明写的除外），只补没有的。"""
import gzip
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .ime import GLOSSARY, Glossary
from .paths import PET_ROOT, dict_convert_exe, installed_glossary_en

ROOT = PET_ROOT
TOOL = dict_convert_exe()
CEDICT = ROOT / "assets" / "cedict.gz"
DOMAIN = ROOT / "assets" / "domain-words.tsv"
MINE = ROOT / "data" / "my-words.tsv"
POS = "n. v. adj. adv. pron. prep. conj. num. m. part. int. phr.".split()
MAX_LEN, MAX_WORDS = 28, 4

Senses = list[tuple[str, str]]  # [(英文, 词性)]


def installed_path() -> Path:
    """输入法优先用这里的，没有才用自带的。"""
    return installed_glossary_en()


def current_path() -> Path:
    p = installed_path()
    return p if p.exists() else GLOSSARY


_FIELDS = re.compile(r"^(computing|computer|math|physics|chemistry|biology|medicine|medical|linguistics|grammar|statistics|"
                     r"software|internet|vulgar|obscene|slang|derog|pejorative|coll|neologism|euphemism|video games?|gaming|photography|music|art|film|finance|economics|of )", re.I)


def clean_text(s: str) -> str:
    """一条译文不能有制表符、竖线这些会破坏格式的字符。"""
    s = "".join(" " if c in "\t\r\n|" or unicodedata.category(c) in ("Cc", "Cf") else c for c in s)
    return re.sub(r"\s+", " ", s).strip()


# ---- CC-CEDICT ----
# 这些标注的义项不收：古旧、方言、专名、语法说明。粗俗、俚语、贬义照收
_BAD = re.compile(r"\b(archaic|old|dialect|Tw|Taiwan|Japanese|loanword|Buddhism|bound form|"
                  r"surname|given name|place name|county|prefecture|township|dynasty|abbr|interjection|particle|classifier|"
                  r"prefix|suffix|idiom|proverb|fig|lit|honorific|literary|onom)\b", re.I)
_META = re.compile(r"^(variant of|old variant|see |see also|also |same as|used in|used as|used for|CL:|erhua|abbr|equivalent of|"
                   r"refers? to|name of|title of|word used|expression|lit\.|fig\.|i\.e\.|e\.g\.|contrasted|opposite|etc|also written|short for)", re.I)


def clean_sense(raw: str) -> tuple[str, str] | None:
    """清成一条短译词；清不干净就返回 None，宁可不收。"""
    raw = raw.strip()
    label = re.match(r"\(([^)]*)\)", raw)
    if label and not _FIELDS.match(label[1]):  # 冷门领域的义项（内卷：胚胎学）丢了标注就是错的
        return None
    if _META.match(raw) or any(_BAD.search(m) for m in re.findall(r"\(([^)]*)\)", raw)):
        return None
    s = re.sub(r"\s*\([^()]*\)", "", raw).strip()
    s = re.sub(r"\s+", " ", s)
    if _META.match(s) or _BAD.search(s) and not re.search(r"\bold\b", s):
        return None
    pos = ""
    if s.startswith("to "):
        s, pos = s[3:].strip(), "v."
        if s.startswith("be "):
            pos = ""
    else:
        s = re.sub(r"^(a|an|the) ", "", s)
    # 只收普通英文：出现汉字、数字、括号残留、斜杠、省略号、大写开头（专名）都不要
    if not re.fullmatch(r"[a-z][a-z'’ -]*[a-z]", s) or len(s) > MAX_LEN or len(s.split()) > MAX_WORDS:
        return None
    if re.search(r"\b(sb|sth|one's|oneself|someone|something|etc|or|and)\b", s) or s in ("be", "to", "of", "it", "is"):
        return None
    return s, pos


def read_cedict(path: Path = CEDICT) -> dict[str, Senses]:
    out: dict[str, Senses] = {}
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            m = re.match(r"(\S+) (\S+) \[([^\]]*)\] /(.*)/\s*$", line)
            if not m or m[3][:1].isupper():  # 拼音大写开头的是专名
                continue
            word = m[2]
            if not re.fullmatch("[㐀-鿿]{2,8}", word):
                continue
            got = out.setdefault(word, [])
            for raw in m[4].split("/"):
                for part in raw.split(";"):
                    s = clean_sense(part)
                    if s and len(got) < 2 and s[0] not in [x for x, _ in got]:
                        got.append(s)
    return {w: s for w, s in out.items() if s}


# ---- 手写的词表 ----
@dataclass
class Table:
    words: dict[str, Senses] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def parse_table(text: str) -> Table:
    """一行 `中文<TAB>[词性. ]英文[<TAB>第二个]`；几个空格当制表符也认。坏行记下来告诉用户，不影响其他行。"""
    t = Table()
    for n, line in enumerate(text.lstrip("﻿").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cells = [clean_text(x) for x in re.split(r"\t| {2,}|　", line.strip()) if x.strip()]
        if len(cells) == 1 and (m := re.match(r"([㐀-鿿]+)\s+(.+)$", cells[0])):
            cells = [m[1], clean_text(m[2])]
        if len(cells) < 2 or not re.search("[㐀-鿿]", cells[0]) or not re.search("[A-Za-z]", cells[1]):
            t.errors.append(f"第 {n} 行看不懂：{line.strip()[:30]}")
            continue
        senses: Senses = []
        for c in cells[1:3]:
            head, _, rest = c.partition(" ")
            senses.append((rest, head) if head in POS and rest else (c, ""))
        if any(len(s) > 60 for s, _ in senses):
            t.errors.append(f"第 {n} 行太长：{line.strip()[:30]}")
            continue
        t.words[cells[0]] = senses
    return t


def read_table(path: Path) -> Table:
    try:
        return parse_table(path.read_text("utf-8"))
    except FileNotFoundError:
        return Table()
    except (OSError, UnicodeError) as e:
        return Table(errors=[f"{path.name} 读不了（{type(e).__name__}）"])


# ---- 合并 ----
def all_entries(g: Glossary) -> dict[str, Senses]:
    import struct
    out = {}
    for i in range(g.n):
        w = g._key(i).decode("utf-8")
        _, first, _, count = struct.unpack_from("<IIHH", g.b, g.ent + 12 * i)
        senses = []
        for j in range(first, first + count):
            t, _, p, tl, _, pl, _ = struct.unpack_from("<IIIHHHH", g.b, g.sens + 20 * j)
            senses.append((g.b[g.text + t:g.text + t + tl].decode("utf-8"), g.b[g.text + p:g.text + p + pl].decode("utf-8")))
        out[w] = senses
    return out


def same(a: str, b: str) -> bool:
    """只差连字符、空格、单复数的算同一个。"""
    k = lambda s: re.sub(r"[^a-z]", "", s.lower()).rstrip("s")
    return k(a) == k(b)


@dataclass
class Merged:
    words: dict[str, Senses]
    added: dict[str, list[str]]  # 来源 → 补进来的词
    errors: list[str]


def merge(base: dict[str, Senses], cedict: dict[str, Senses], domain: Table, mine: Table) -> Merged:
    words, added = dict(base), {"CC-CEDICT": [], "专业词表": [], "第二个英文": [], "自己写的": []}
    for name, table in (("专业词表", domain.words), ("CC-CEDICT", cedict)):  # 专业词表先占，比通用词典准
        for w, s in table.items():
            if w not in words:
                words[w] = s
                added[name].append(w)
    for w, s in domain.words.items():  # 自带只有一个、意思又不同的，领域的加作第二个，第一个不动
        old = words[w]
        if w in base and len(old) == 1:
            for x in s:
                if not same(x[0], old[0][0]):
                    words[w] = [old[0], x]
                    added["第二个英文"].append(w)
                    break
    for w, s in mine.words.items():  # 用户明写的最大，可以改自带的
        words[w] = s
        added["自己写的"].append(w)
    return Merged(words, added, domain.errors + mine.errors)


def pack(words: dict[str, Senses], out: Path):
    """用内置打包工具生成二进制词表，打完读回来逐条核对，对得上才算数。"""
    with tempfile.TemporaryDirectory() as d:
        tsv = Path(d) / "glossary-en.tsv"
        with open(tsv, "w", encoding="utf-8", newline="\n") as f:
            for w in sorted(words):
                f.write(w + "\t" + "\t".join(f"{p} {s}" if p else s for s, p in words[w]) + "\n")
        r = subprocess.run([str(TOOL), "--out-dir", d, "pack", "glossary", "--language", "en", "--input", str(tsv),
                            "--name", "英语释义表（BigBlueFishIME + CC-CEDICT + 自制）", "--license", "CC-BY-SA-4.0",
                            "--attribution", "BigBlueFishIME; CC-CEDICT (MDBG)", "--source", "https://cc-cedict.org/"],
                           capture_output=True, creationflags=0x08000000, timeout=120)
        made = Path(d) / "glossary-en.qj"
        if r.returncode or not made.exists():
            raise RuntimeError("打包失败：" + r.stderr.decode("utf-8", "replace")[-200:])
        back = all_entries(Glossary(made))
        if back != words:
            bad = [w for w in words if back.get(w) != words[w]][:3]
            raise RuntimeError(f"打包后对不上，没有使用：{bad}")
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        shutil.copyfile(made, tmp)
        put(tmp, out)


def put(new: Path, out: Path):
    """换上新文件。输入法把旧文件映射在内存里时不能覆盖，但可以改名让开；让开的等它放手后再删。"""
    tidy(out)
    try:
        new.replace(out)
    except PermissionError:
        try:
            move_aside(out)
        except OSError:
            new.unlink(missing_ok=True)
            raise RuntimeError("词库文件正被别的程序占着，等会儿再试") from None
        try:
            new.replace(out)
        except OSError:
            aside(out)[-1].replace(out)  # 换不上就把旧的放回去
            raise


def aside(out: Path) -> list[Path]:
    return sorted(out.parent.glob(out.stem + ".*.old"), key=lambda p: int(p.suffixes[-2][1:]))


def move_aside(out: Path):
    used = [int(p.suffixes[-2][1:]) for p in aside(out)]
    out.rename(out.with_name(f"{out.stem}.{max(used, default=0) + 1}.old"))


def tidy(out: Path):
    for p in aside(out):
        try:
            p.unlink()
        except OSError:
            pass  # 还映射着，下次再删


def uninstall(out: Path):
    tidy(out)
    if out.exists():
        try:
            out.unlink()
        except PermissionError:
            move_aside(out)


def build(out: Path, mine: Path = MINE, use_cedict=True) -> Merged:
    """总是从基础词表重新合并，不在合并结果上叠加，所以删掉一行自己写的也会生效。"""
    m = merge(all_entries(Glossary(GLOSSARY)), read_cedict() if use_cedict and CEDICT.exists() else {},
              read_table(DOMAIN), read_table(mine))
    pack(m.words, out)
    return m


def main(args: list[str]) -> dict:
    from . import glossary_zh
    try:
        out = installed_path()
        if "--restore" in args:
            uninstall(out)
            glossary_zh.uninstall(glossary_zh.zh_path(), glossary_zh.words_path())
            return {"message": "已恢复自带的英文词表"}
        m = build(out)
        z = glossary_zh.build(glossary_zh.zh_path(), glossary_zh.words_path())
        n = {k: len(v) for k, v in m.added.items()}
        return {"message": f"已生效：中→英 {len(m.words)} 条、英→中 {len(z.senses)} 条，其中自己写的 {n['自己写的']} 条", "warnings": m.errors + z.errors, "added": n, "english": z.added}
    except Exception as e:  # 结果要给界面看，什么错都得说清楚
        return {"error": f"{e}" if isinstance(e, RuntimeError) else f"{type(e).__name__}：{e}"}


if __name__ == "__main__":
    import json
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
