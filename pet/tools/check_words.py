"""单词本数据层检查：全在临时目录，不碰真正的单词本。"""
import csv
import io
import pathlib
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from pet.text import Dictionary
from pet.words import (FORGOT, GOOD, KNOWN, LEARNING, VAGUE, WordBook, learning_points, sentence_with, split_senses)

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra)


tmp = pathlib.Path(tempfile.mkdtemp())
clk = [datetime(2026, 12, 1, 10)]
b = WordBook(tmp / "words.db", now=lambda: clk[0])


def day(n):
    clk[0] += timedelta(days=n)


a1 = b.add("address", "地址", "n.")
a2 = b.add("address", "处理", "vt.")
check("同词不同义各存一条", a1.id != a2.id and b.count() == 2)
check("重复收藏不新增", b.add("Address", "地址").id == a1.id and b.count() == 2)
check("空词空义不收", b.add("", "x") is None and b.add("x", "  ") is None)
check("收藏当天不用复习", b.due_count() == 0)
day(1)
check("次日到期", b.due_count() == 2)

w, m = b.review(a1.id, GOOD)
seq = [w.due]
w, m = b.review(a1.id, GOOD)
check("同一天答对两次只算一次", w.streak == 1 and not m, str(w.streak))
masters = []
for gap in (1, 3, 7):
    day(gap)
    w, m = b.review(a1.id, GOOD)
    masters.append((w.streak, w.state, m))
check("3 次但不满 14 天不算认识", masters[1][0] == 3 and masters[1][1] == LEARNING, str(masters))
check("满 14 天才认识", masters[2] == (4, LEARNING, False), str(masters))
day(14)
w, m = b.review(a1.id, GOOD)
check("跨满 14 天后答对即掌握", m and w.state == KNOWN, f"{w.state} {w.due}")
check("认识后隔 30 天抽查", w.due == (b.today() + timedelta(days=30)).isoformat(), w.due)
check("另一个义项不受影响", b.get(a2.id).state == LEARNING and b.get(a2.id).streak == 0)
day(30)
w, m = b.review(a1.id, GOOD)
check("抽查答对间隔拉长、不重复庆祝", not m and w.due == (b.today() + timedelta(days=60)).isoformat(), w.due)
day(60)
w, m = b.review(a1.id, FORGOT)
check("忘了退回学习中", w.state == LEARNING and w.streak == 0 and w.lapses == 1 and w.due == (b.today() + timedelta(days=1)).isoformat())
for g in (1, 3, 7):
    day(g)
    b.review(a1.id, GOOD)
day(14)
w, _ = b.review(a1.id, VAGUE)
check("模糊打断连续答对但不算忘", w.streak == 0 and w.state == LEARNING and w.lapses == 1)
old = b.get(a1.id)
b.review(a1.id, FORGOT)
b.restore(old)
check("撤销能完整还原", b.get(a1.id) == old)
b.delete(a1.id)
b.restore(old)
check("删除也能撤销", b.get(a1.id) == old)
b.set_state(a2.id, KNOWN)
check("手动标认识", b.get(a2.id).state == KNOWN and b.get(a2.id).due > b.today().isoformat())
b.set_state(a2.id, LEARNING)
check("改回学习中明天复习", b.get(a2.id).due == (b.today() + timedelta(days=1)).isoformat())
try:
    b.review(99999, GOOD)
    check("复习不存在的报错", False)
except KeyError:
    check("复习不存在的报错", True)

clk[0] = datetime(2027, 6, 1, 23, 30)
n = b.add("night", "夜")
clk[0] = datetime(2027, 6, 2, 2, 0)
check("凌晨 2 点还算前一天", n.id not in [x.id for x in b.due(99)])
clk[0] = datetime(2027, 6, 2, 5, 0)
check("早上 5 点到期", n.id in [x.id for x in b.due(99)])
clk[0] = datetime(2027, 5, 1, 10)
w, _ = b.review(n.id, GOOD)
check("系统时间被调回也不崩", w.streak == 1)
clk[0] = datetime(2027, 4, 1, 10)
check("时间倒退跨度为负不误判掌握", b.review(n.id, GOOD)[1] is False)
clk[0] = datetime(2027, 6, 2, 10)

check("改成重复的被拒", b.edit(a2.id, zh=old.zh) is False and b.get(a2.id).zh == "处理")
check("改成空的被拒", b.edit(a2.id, zh=" ") is False)
check("改译词", b.edit(a2.id, zh="应对；处理", note="address an issue") and b.get(a2.id).zh == "应对；处理")
for i in range(30):
    b.add(f"w{i}", "义")
day(1)
check("每组 10 个", len(b.due()) == 10 and b.due_count() > 10)
check("搜索", [x.word for x in b.rows(text="应对")] == ["address"] and b.rows(text="%") == [] and b.rows(text="'") == [])
check("按状态筛", all(x.state == LEARNING for x in b.rows(LEARNING)))

evil = b.add("=cmd|' /C calc'!A0", "<b>坏</b>\t换\n行", example="A <script> & b.", source="文献")
rows = list(csv.reader(io.StringIO(b.to_csv().lstrip("﻿"))))
check("CSV 防公式、行数对", len(rows) == b.count() + 1 and not any(c[:1] in ("=", "+", "@") for r in rows for c in r))
anki = b.to_anki().strip().split("\n")
check("Anki 转义、每行两列", len(anki) == b.count() + 3 and all(x.count("\t") == 1 for x in anki[3:]) and "<script>" not in b.to_anki())
check("CSV 带 BOM", b.to_csv().startswith("﻿"))
b.drop_examples()
check("一键删例句", all(not x.example for x in b.rows()))

for i in range(17):
    b.backup()
    day(1)
files = sorted((tmp / "backup").glob("words-*.db"))
check("每天一份、只留 14 份", len(files) == 14, str(len(files)))
c = sqlite3.connect(files[-1])
check("备份能打开且条数一致", c.execute("select count(*) from words").fetchone()[0] == b.count())
c.close()
total = b.count()
b.close()
b = WordBook(tmp / "words.db", now=lambda: clk[0])
check("重新打开数据还在", b.count() == total)
b.db.execute("pragma user_version=99")
b.close()
for name, prep in (("更新版本的库不打开", lambda: None), ("损坏的库不打开", lambda: (tmp / "words.db").write_bytes(b"not a db" * 500))):
    prep()
    before = (tmp / "words.db").read_bytes()
    try:
        WordBook(tmp / "words.db")
        check(name, False)
    except (RuntimeError, sqlite3.DatabaseError):
        check(name + "、也不改动它", (tmp / "words.db").read_bytes() == before)

d = Dictionary()
it = split_senses(d.look("analyses"))
check("词典义项拆开", len(it) >= 2 and it[0].word == "analysis" and it[0].pos == "n." and "分析" in it[0].zh, str([(x.pos, x.zh) for x in it]))
lp = learning_points("译文。\n\n— 学习点 —\npostpone · v. · 推迟 · postpone doing\n2. take place · 短语 · 发生\n乱七八糟\nfoo · v. · bar\n结构：主谓宾")
check("解析学习点、跳过坏行", [(x.word, x.zh, x.note) for x in lp] == [("postpone", "推迟", "postpone doing"), ("take place", "发生", "")], str(lp))
check("没有学习点", learning_points("只有译文") == [])
t = "We met. The vote was postponed, again. Done!"
check("取例句", sentence_with(t, "postponed") == "The vote was postponed, again.")
check("例句按整词找", sentence_with("Art is long. The artist left.", "art") == "Art is long.")
check("特殊字符不当正则", sentence_with("Use C++ here.", "C++") == "Use C++ here." and sentence_with(t, "(") == "")
print("失败", bad)
sys.exit(bool(bad))
