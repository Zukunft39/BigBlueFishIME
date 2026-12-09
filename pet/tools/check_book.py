"""收藏、单词本、复习的界面检查。用临时单词本，不联网，不碰剪贴板与配置。"""
import pathlib
import sys
import tempfile
import time
from datetime import datetime, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QMessageBox

from pet import book as bookmod
from pet import engines, winapi
from pet.window import CHEER, HAPPY, Pet
from pet.words import GOOD, KNOWN, LEARNING

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(f, ms=30000):
    end = time.monotonic() + ms / 1000
    while not f() and time.monotonic() < end:
        wait(30)
    return f()


tmp = pathlib.Path(tempfile.mkdtemp())
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
winapi.timer_1ms(True)
p = Pet(use_config=False, book_path=tmp / "words.db")
p.show()
P, B = p.panel, p.book
P.pinned = True
clk = [datetime(2026, 12, 1, 10)]
B.now = lambda: clk[0]
wait(800)

# ---- 面板收藏 ----
P.open_with("The committee postponed its decision to mitigate confounding effects.", p.geometry(), auto=True)
check("未译完时就能收藏", P.words.isVisible() and any(i.word == "mitigate" for i in P.words.items))
k = [i.word for i in P.words.items].index("mitigate")
P.words.stars[k].click()
w = B.rows()[0]
check("收藏存了例句与来源", w.word == "mitigate" and w.source == "文献" and w.example.startswith("The committee") and w.pos, f"{w.pos} {w.zh}")
check("星星变实心", P.words.stars[k].text() == "★")
wait(400)
check("桌宠高兴", HAPPY in [x.clip for x in (p.pending, p.player) if x])
until(lambda: P.job is None and P.out.toPlainText())
check("译完补上例句译文", "委员会" in B.get(w.id).example_zh, B.get(w.id).example_zh)
P.words.stars[k].click()
check("再点取消收藏", B.count() == 0 and P.words.stars[k].text() == "☆")
P.words.stars[k].click()
check("译完后收藏直接带译文", "委员会" in B.rows()[0].example_zh)
P.src.setPlainText("address")
check("单词列出多个义项各自有星", len(P.words.stars) >= 2, str(len(P.words.stars)))
P.words.stars[0].click()
P.words.stars[1].click()
check("同词两个义项都能收藏", len([x for x in B.rows() if x.word.lower() == "address"]) == 2)
check("换了原文不串例句", all(not x.example for x in B.rows() if x.word.lower() == "address"))
P.src.setPlainText("Rats were fed. The dose was attenuated twice.")
it = [i for i in P.words.items if i.word == "attenuate"]
check("段落里取对那一句", bool(it) and P._example(it[0])[1] == "The dose was attenuated twice.", str([i.word for i in P.words.items]))
P.cfg["examples"] = False
n0 = B.count()
P.words.stars[0].click()
check("关掉例句后不存例句", B.count() == n0 + 1 and B.rows()[0].example == "")
P.cfg["examples"] = True
P.src.setPlainText("我们必须减轻混杂效应的影响。")
P.submit()
until(lambda: P.job is None)
check("中文整句：从英文译文里挑词", len(P.words.items) > 0, P.out.toPlainText() + " | " + ",".join(i.word for i in P.words.items))
if P.words.items:
    for old in B.rows(text="mitigate"):  # 前面收藏过，先清掉，否则这一下是取消
        B.delete(old.id)
    P.words.sync(B)
    P.words.stars[0].click()
    w2 = B.rows()[0]
    check("写句存英文例句和中文原句", w2.source == "写句" and w2.example and w2.example_zh.startswith("我们"), f"{w2.word}: {w2.example} / {w2.example_zh}")
real = engines.deepseek, engines.load_key
engines.load_key = lambda *a: "k"
engines.deepseek = lambda t, k, opened=None: iter(["委员会推迟了。", "\n\n— 学习点 —\nput off · 短语 · 推迟 · 口语\n<b>x</b> · n. · 坏"])
P.set_engine("deepseek")
P.src.setPlainText("They put off the meeting.")
P.submit()
until(lambda: P.job is None)
check("学习点可收藏并标 AI", P.words.items and P.words.items[0].word == "put off" and "〔AI〕" in P.words.lines[0], str(P.words.lines))
P.words.stars[0].click()
check("学习点带说明和例句", B.rows()[0].note == "口语" and B.rows()[0].example == "They put off the meeting.")
engines.deepseek, engines.load_key = real
P.set_engine("local")
check("面板文字都按纯文本显示", all(x.textFormat() == Qt.TextFormat.PlainText for x in P.words.findChildren(QLabel)))
r = B.rows()[0]
B.review(r.id, GOOD)
P.src.setPlainText("They put off the meeting.")
from pet.words import Item
P.toggle(Item(r.word, r.zh))
check("有复习记录的不会误取消", B.get(r.id) is not None and "复习记录" in P.status.text())

# ---- 单词本窗口 ----
W = p.book_win
p.open_book()
wait(200)
check("列表条数", W.table.rowCount() == B.count())
W.search.setText("mitigate")
check("搜索", W.table.rowCount() == 1)
W.table.selectRow(0)
W.mark(KNOWN)
check("标为认识", B.rows(text="mitigate")[0].state == KNOWN)
W.table.selectRow(0)
W.delete()
check("删除", not B.rows(text="mitigate"))
W.undo()
check("撤销删除保留状态", B.rows(text="mitigate")[0].state == KNOWN)
W.search.setText("")
d = bookmod.EditDialog(B, None, W)
d.f["word"].setText("novel")
d.save()
check("手动添加缺中文不放行", "都要填" in d.msg.text() and d.result() == 0)
d.f["zh"].setText("新颖的")
d.save()
check("手动添加", B.find("novel", "新颖的").source == "手动")
d = bookmod.EditDialog(B, None, W)
d.f["word"].setText("novel")
d.f["zh"].setText("新颖的")
d.save()
check("重复添加有提示", "已经有" in d.msg.text())
W.export("csv", str(tmp / "a.csv"))
W.export("txt", str(tmp / "a.txt"))
check("导出", (tmp / "a.csv").read_bytes()[:3] == b"\xef\xbb\xbf" and (tmp / "a.txt").stat().st_size > 50)
W.export("csv", str(tmp / "没有这个目录" / "a.csv"))
check("导出失败有提示", "失败" in W.info.text(), W.info.text())
W.grab().save(str(tmp / "book.png"))

# ---- 复习 ----
R = p.review_win
R.begin()
check("没到期时说明今天没有", R.word is None and "没有" in R.head.text())
clk[0] += timedelta(days=1)
m = QMenu()
p.fill_menu(m)
n = B.due_count()
check("菜单显示待复习数量", any(a.text() == f"复习（{n}）" and a.isEnabled() for a in m.actions()), str(n))
R.begin()
first = R.word
QTest.keyClick(R, Qt.Key.Key_3)
check("没看答案不能打分", B.get(first.id).reviews == first.reviews and R.word.id == first.id)
check("看答案前背面是空的", R.back.text() == "")
QTest.keyClick(R, Qt.Key.Key_Space)
R.grab().save(str(tmp / "review.png"))
check("空格显示答案", first.word in R.back.text())
QTest.keyClick(R, Qt.Key.Key_3)
check("3 记得", B.get(first.id).reviews == first.reviews + 1 and R.word.id != first.id)
QTest.keyClick(R, Qt.Key.Key_Backspace)
check("撤销回到上一张", R.word.id == first.id and B.get(first.id) == first)
QTest.keyClick(R, Qt.Key.Key_Space)
QTest.keyClick(R, Qt.Key.Key_1)
check("忘了的排到最后再看一遍", R.queue[-1] == (first.id, False))
second = R.word
B.delete(second.id)
QTest.keyClick(R, Qt.Key.Key_Space)
QTest.keyClick(R, Qt.Key.Key_3)
check("复习途中被删的不崩", R.word is None or R.word.id != second.id)
B.restore(second)
lapses = B.get(first.id).lapses
for _ in range(60):
    if R.word is None:
        break
    QTest.keyClick(R, Qt.Key.Key_Space)
    QTest.keyClick(R, Qt.Key.Key_3)
check("一组能做完", R.word is None and "完成" in R.head.text())
check("再看一遍不计分", B.get(first.id).streak == 0 and B.get(first.id).lapses == lapses)
x = B.find("novel", "新颖的")
for gap in (1, 3, 7):
    clk[0] += timedelta(days=gap)
    B.review(x.id, GOOD)
clk[0] += timedelta(days=14)
x = B.get(x.id)
check("准备好差一次就掌握的词", x.state == LEARNING and x.streak >= 3, f"{x.state} {x.streak} {x.streak_from}")
R.begin()
for _ in range(60):
    if R.word is None:
        break
    hit = R.word.id == x.id
    QTest.keyClick(R, Qt.Key.Key_Space)
    QTest.keyClick(R, Qt.Key.Key_3)
    if hit:
        wait(250)
        check("掌握时桌宠庆祝", CHEER in [y.clip for y in (p.pending, p.player) if y])
check("界面里真的变成认识", B.get(x.id).state == KNOWN)
evil = B.add("<img src=x>", "<b>坏</b>", example="See <img src=x> here.", source="文献")
check("卡片内容已转义", all("<img" not in t for t in bookmod.card(evil)))
check("例句里的词加粗", "<b>postponed</b>" in bookmod.mark_word("It was postponed.", "postpone"))
check("找不到词也不崩", bookmod.mark_word("a <b>", "zzz") == "a &lt;b&gt;")

# ---- 打不开时不覆盖 ----
broken = tmp / "broken.db"
broken.write_bytes(b"garbage!" * 1000)
raw = broken.read_bytes()
q = Pet(use_config=False, book_path=broken)
m2 = QMenu()
q.fill_menu(m2)
check("单词本损坏：桌宠照常、收藏停用、文件不动", q.book is None and q.book_error and broken.read_bytes() == raw
      and any(q.book_error in a.text() for a in m2.actions()), q.book_error)
q.panel.src.setPlainText("postponed")
check("停用时星星点不了", q.panel.words.stars and not q.panel.words.stars[0].isEnabled())
q.slow.stop()
q._pause()

for n in ("book", "review"):
    if len(sys.argv) > 1:
        (pathlib.Path(sys.argv[1]) / f"{n}.png").write_bytes((tmp / f"{n}.png").read_bytes())
if len(sys.argv) > 1:
    P.open_with("address", p.geometry(), auto=False)
    P.grab().save(sys.argv[1] + "/panel.png")
p.quit()
winapi.timer_1ms(False)
print("失败", bad)
sys.exit(bool(bad))
