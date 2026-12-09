"""单词本数据：收藏、复习进度、导出、备份。一条记录 = 英文 + 一个中文义。"""
import csv
import html
import io
import re
import sqlite3
from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
LEARNING, KNOWN = "学习中", "认识"
FORGOT, VAGUE, GOOD = 1, 2, 3
STEPS = [1, 3, 7, 14, 30]        # 连续答对第 n 次之后隔几天
KNOWN_STEPS = [30, 60, 120]      # 认识之后的抽查
PASS_TIMES, PASS_DAYS = 3, 14    # 复习通过：至少 3 次、跨度满 14 天、都答对
DAY_START = 4                    # 凌晨 4 点才算新的一天，熬夜不乱
SCHEMA = 1


@dataclass
class Word:
    id: int
    word: str
    zh: str
    pos: str
    phonetic: str
    note: str
    source: str
    example: str
    example_zh: str
    state: str
    created: str
    due: str
    streak: int
    streak_from: str
    last_right: str
    reviews: int
    lapses: int


COLS = [f.name for f in fields(Word)]


def one_line(s: str, limit=1000) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:limit]


def day_of(t: datetime) -> date:
    return (t - timedelta(hours=DAY_START)).date()


class WordBook:
    """只由桌宠主线程使用。每个操作各自提交，断电最多丢当前这一下。"""

    def __init__(self, path: Path | None = None, now=datetime.now):
        self.path = path or DATA / "words.db"
        self.now = now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        v = self.db.execute("pragma user_version").fetchone()[0]
        if v > SCHEMA:  # 新版写的库，旧程序不碰
            raise RuntimeError("单词本是更新版本的程序写的，请升级桌宠")
        if self.db.execute("pragma quick_check").fetchone()[0] != "ok":
            raise RuntimeError("单词本文件损坏")
        if v == 0:
            with self.db:
                self.db.execute("""create table if not exists words(
                    id integer primary key autoincrement, word text not null collate nocase, zh text not null,
                    pos text not null, phonetic text not null, note text not null, source text not null,
                    example text not null, example_zh text not null, state text not null, created text not null,
                    due text not null, streak int not null, streak_from text not null, last_right text not null,
                    reviews int not null, lapses int not null, unique(word, zh))""")
                self.db.execute(f"pragma user_version={SCHEMA}")

    def close(self):
        self.db.close()

    # ---- 备份 ----
    def backup(self, keep=14):
        d = self.path.parent / "backup"
        d.mkdir(exist_ok=True)
        f = d / f"words-{self.today():%Y%m%d}.db"
        if not f.exists() and self.count():
            tmp = f.with_suffix(".tmp")
            tmp.unlink(missing_ok=True)
            b = sqlite3.connect(tmp)
            try:
                self.db.backup(b)
            finally:
                b.close()
            tmp.replace(f)
        for old in sorted(d.glob("words-*.db"))[:-keep]:
            old.unlink()

    # ---- 查 ----
    def today(self) -> date:
        return day_of(self.now())

    def _w(self, row) -> Word | None:
        return Word(**{c: row[c] for c in COLS}) if row else None

    def get(self, wid: int) -> Word | None:
        return self._w(self.db.execute("select * from words where id=?", (wid,)).fetchone())

    def find(self, word: str, zh: str) -> Word | None:
        return self._w(self.db.execute("select * from words where word=? and zh=?",
                                       (one_line(word), one_line(zh))).fetchone())

    def count(self) -> int:
        return self.db.execute("select count(*) from words").fetchone()[0]

    def rows(self, state="", text="", due=False) -> list[Word]:
        q, a = "select * from words where 1", []
        if state:
            q, a = q + " and state=?", [*a, state]
        if due:
            q, a = q + " and due<=?", [*a, self.today().isoformat()]
        if text.strip():
            t = text.strip()
            q += " and (instr(lower(word),lower(?)) or instr(zh,?) or instr(lower(example),lower(?)) or instr(example_zh,?))"
            a += [t] * 4
        return [self._w(r) for r in self.db.execute(q + " order by id desc", a)]

    def due(self, limit=10) -> list[Word]:
        """学习中的先来，拖得久的先来。"""
        return [self._w(r) for r in self.db.execute(
            "select * from words where due<=? order by state=?, due, id limit ?",
            (self.today().isoformat(), KNOWN, limit))]

    def due_count(self) -> int:
        return self.db.execute("select count(*) from words where due<=?", (self.today().isoformat(),)).fetchone()[0]

    # ---- 改 ----
    def add(self, word, zh, pos="", phonetic="", note="", source="", example="", example_zh="") -> Word | None:
        """收藏；已有就原样返回，不动它的复习进度。"""
        word, zh = one_line(word, 120), one_line(zh, 300)
        if not word or not zh:
            return None
        if old := self.find(word, zh):
            return old
        t = self.today()
        with self.db:
            self.db.execute(
                f"insert into words({','.join(COLS[1:])}) values({','.join('?' * (len(COLS) - 1))})",
                (word, zh, one_line(pos, 40), one_line(phonetic, 80), one_line(note, 300), one_line(source, 20),
                 one_line(example), one_line(example_zh), LEARNING, self.now().isoformat(timespec="seconds"),
                 (t + timedelta(days=1)).isoformat(), 0, "", "", 0, 0))
        return self.find(word, zh)

    def edit(self, wid: int, **kw) -> bool:
        """改文字；与另一条撞了（同词同义）返回 False。"""
        assert set(kw) <= {"word", "zh", "pos", "note", "example", "example_zh"}
        kw = {k: one_line(v) for k, v in kw.items()}
        if any(k in kw and not kw[k] for k in ("word", "zh")):
            return False
        try:
            with self.db:
                self.db.execute(f"update words set {','.join(k + '=?' for k in kw)} where id=?", (*kw.values(), wid))
            return True
        except sqlite3.IntegrityError:
            return False

    def delete(self, wid: int):
        with self.db:
            self.db.execute("delete from words where id=?", (wid,))

    def drop_examples(self):
        with self.db:
            self.db.execute("update words set example='', example_zh=''")

    def restore(self, w: Word):
        """原样写回（撤销用）。"""
        with self.db:
            self.db.execute(f"insert or replace into words({','.join(COLS)}) values({','.join('?' * len(COLS))})",
                            tuple(getattr(w, c) for c in COLS))

    def set_state(self, wid: int, state: str):
        t = self.today()
        days = KNOWN_STEPS[0] if state == KNOWN else 1
        with self.db:
            self.db.execute("update words set state=?, due=?, streak=0, streak_from='', last_right='' where id=?",
                            (state, (t + timedelta(days=days)).isoformat(), wid))

    def review(self, wid: int, grade: int) -> tuple[Word, bool]:
        """记一次复习。返回新记录和“这次是不是刚掌握”。"""
        w, t = self.get(wid), self.today()
        if w is None:
            raise KeyError(wid)
        w.reviews += 1
        mastered = False
        if grade == GOOD:
            if w.last_right != t.isoformat():  # 同一天答对多次只算一次
                w.streak += 1
                w.streak_from = w.streak_from or t.isoformat()
                w.last_right = t.isoformat()
            span = (t - date.fromisoformat(w.streak_from)).days
            if w.state == LEARNING and w.streak >= PASS_TIMES and span >= PASS_DAYS:
                w.state, w.streak, mastered = KNOWN, 0, True
                days = KNOWN_STEPS[0]
            elif w.state == KNOWN:
                days = KNOWN_STEPS[min(w.streak, len(KNOWN_STEPS) - 1)]
            else:
                days = STEPS[min(w.streak, len(STEPS)) - 1]
            w.due = (t + timedelta(days=days)).isoformat()
        else:  # 模糊、忘了都断了“都答对”
            if grade == FORGOT:
                w.lapses += 1
                w.state = LEARNING
            w.streak, w.streak_from, w.last_right = 0, "", ""
            w.due = (t + timedelta(days=1)).isoformat()
        with self.db:
            self.db.execute("update words set state=?,due=?,streak=?,streak_from=?,last_right=?,reviews=?,lapses=? where id=?",
                            (w.state, w.due, w.streak, w.streak_from, w.last_right, w.reviews, w.lapses, wid))
        return w, mastered

    # ---- 导出 ----
    def to_csv(self) -> str:
        out = io.StringIO()
        c = csv.writer(out, lineterminator="\r\n")
        c.writerow(["英文", "词性", "音标", "中文", "说明", "例句", "例句译文", "来源", "状态", "收藏时间", "下次复习", "复习次数", "忘记次数"])
        for w in self.rows():
            row = [w.word, w.pos, w.phonetic, w.zh, w.note, w.example, w.example_zh, w.source, w.state, w.created, w.due]
            # 以 = + - @ 开头会被表格软件当公式执行，前面加个单引号
            c.writerow([("'" + x if x[:1] in "=+-@" and x else x) for x in row] + [w.reviews, w.lapses])
        return "﻿" + out.getvalue()

    def to_anki(self) -> str:
        e = html.escape
        lines = ["#separator:tab", "#html:true", "#columns:正面\t背面"]
        for w in self.rows():
            front = e(w.word) + (f"<br><small>{e(w.example)}</small>" if w.example and not has_cjk(w.example) else "")
            back = [e(f"{w.pos} {w.zh}".strip()), e(f"/{w.phonetic}/") if w.phonetic else "", e(w.note),
                    e(w.example) if has_cjk(w.example) else "", e(w.example_zh)]
            lines.append(front + "\t" + "<br>".join(x for x in back if x))
        return "\n".join(lines) + "\n"


def has_cjk(s: str) -> bool:
    return bool(re.search(r"[㐀-鿿]", s))


# ---- 从词典与译文里切出可收藏的条目 ----
@dataclass
class Item:
    word: str
    zh: str
    pos: str = ""
    phonetic: str = ""
    note: str = ""
    seen: str = ""
    ai: bool = False


_POS = re.compile(r"^((?:(?:n|v|vt|vi|a|adj|adv|ad|prep|conj|pron|int|interj|art|num|aux|abbr|pl)\.[ &/]*)+)(.+)$")


def split_senses(entry) -> list[Item]:
    """词典的一条拆成几个义项，各自可收藏。"""
    out = []
    for line in entry.zh.split("\n"):
        line = line.strip()
        if not line:
            continue
        m = _POS.match(line)
        pos, zh = (m.group(1).strip(), m.group(2).strip()) if m else ("", line)
        out.append(Item(entry.word, zh, pos, entry.phonetic, seen=entry.seen))
    return out


def learning_points(output: str) -> list[Item]:
    """DeepSeek 译文后面的学习点：英文 · 词性 · 意思 · 用法。格式不对的行跳过。"""
    _, sep, tail = output.partition("— 学习点 —")
    out = []
    for line in tail.split("\n") if sep else []:
        p = [x.strip() for x in re.split(r"\s*·\s*", line.strip().lstrip("-•*0123456789.、) "))]
        if len(p) >= 3 and re.fullmatch(r"[A-Za-z][A-Za-z '’/()-]{0,60}", p[0]) and has_cjk(p[2]):
            out.append(Item(p[0], p[2], p[1], note=" · ".join(p[3:]), ai=True))
    return out[:8]


def sentence_with(text: str, seen: str) -> str:
    """取出包含这个词的那一句当例句；找不到返回空。"""
    for s in re.split(r"(?<=[.!?。！？])\s+|(?<=[。！？])|\n+", text):
        if re.search(r"(?<![A-Za-z])" + re.escape(seen) + r"(?![A-Za-z])", s, re.I):
            return one_line(s)
    return ""


# ---- 导出给输入法 ----
def meanings(zh: str) -> list[str]:
    """把一条中文义拆成能和候选词对上的几个：“vt. 温和, 缓和, 减轻” → 温和、缓和、减轻。"""
    zh = re.sub(r"[（(\[【〔][^）)\]】〕]*[）)\]】〕]", "", zh)
    out = []
    for x in re.split(r"[,，;；、/|·\s]+", zh):
        x = re.sub(r"^[^\u3400-\u9fff]+|[^\u3400-\u9fff]+$", "", x)
        for y in (x, x[:-1] if len(x) > 2 and x[-1] in "的地" else "", x[1:] if len(x) > 2 and x[0] == "使" else ""):
            if y and y not in out:
                out.append(y)
    return out


def states_text(rows: list[Word]) -> str:
    """一行一条 `L|K<TAB>英文<TAB>中文义`，只有词和状态，没有例句。"""
    lines = ["# 桌宠单词本导出给 BigBlueFishIME，自动生成，改了也会被覆盖"]
    for w in rows:
        en = one_line(w.word).replace("\t", " ")
        for zh in meanings(w.zh):
            lines.append(f"{'K' if w.state == KNOWN else 'L'}\t{en}\t{zh}")
    return "\n".join(lines) + "\n"


def export_states(book: "WordBook", path: Path) -> bool:
    """内容没变就不写；先写临时文件再换名，输入法不会读到半截。"""
    text = states_text(book.rows())
    try:
        if path.exists() and path.read_text("utf-8") == text:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(text, "utf-8", newline="\n")
        tmp.replace(path)
        return True
    except (OSError, UnicodeError):
        return False  # 导不出去只是候选窗里少颗星，不影响单词本
