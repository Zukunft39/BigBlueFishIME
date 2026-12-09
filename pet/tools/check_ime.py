"""与大肥鱼输入法相连的检查：先用假 Server，再用真的 Rust 写线程。用独立管道名与临时单词本。"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from PySide6.QtCore import QEventLoop, QPointF, QTimer
from PySide6.QtWidgets import QApplication, QMenu

from pet import ime, winapi
from pet.text import Dictionary
from pet.window import HAPPY, Pet
from pet.words import KNOWN, WordBook

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(f, ms=4000):
    end = time.monotonic() + ms / 1000
    while not f() and time.monotonic() < end:
        wait(20)
    return f()


# ---- 解析与释义表 ----
P = ime.parse
check("认得三种事件", P(b'{"t":"commit","text":"a","sentence":true}') and P(b'{"t":"typing","on":true}') and P(b'{"t":"mode","english":false}'))
junk = [b"", b"x", b"[]", b"1", b'{"t":"commit"}', b'{"t":"commit","text":1,"sentence":true}', b'{"t":"typing","on":1}',
        b'{"t":"quit"}', b'{"t":[]}', b"\xff\xfe", b"[" * 5000, b'{"t":"commit","text":"' + b"a" * 2001 + b'","sentence":false}']
check("坏消息全丢", all(not P(x) for x in junk), str([x[:20] for x in junk if P(x)]))
g, d = ime.Glossary(), Dictionary()
check("查释义表", [x[0] for x in g.get("推迟")] == ["postpone", "delay"] and g.get("不存在的词呀") == [] and g.get("") == [])
for s, want in [("我们需要推迟会议", ["我们", "需要", "推迟", "会议"]), ("今天天气很好", ["今天", "天气很好"]), ("", []), ("abc123", [])]:
    check(f"切词 {s}", g.split(s) == want, str(g.split(s)))
t = time.perf_counter()
g.split("我们需要推迟会议因为数据还没有整理好" * 25)
check("长句切词不卡界面", time.perf_counter() - t < 0.15, f"{(time.perf_counter() - t) * 1000:.0f} ms")
try:
    f = pathlib.Path(tempfile.mkdtemp()) / "bad.qj"
    f.write_bytes(b"BBFIME\0\0" + b"\xff" * 200)
    ime.Glossary(f)
    check("坏释义表报错", False)
except Exception as e:
    check("坏释义表报错", isinstance(e, (OSError, ValueError, KeyError, ime.struct.error)), type(e).__name__)
tmp = pathlib.Path(tempfile.mkdtemp())
wb = WordBook(tmp / "p.db")
k = ime.Picker(g, d, wb)
r = k.pick([("我们需要推迟会议", True)], 0)
check("整句挑词：难的留下、太常见的不冒", [i.word for i, _ in r] == ["postpone"] and r[0][1] == "我们需要推迟会议", str([(i.zh, i.word) for i, _ in r]))
check("十分钟内不重复", k.pick([("推迟", False)], 300) == [])
check("十分钟后可以再冒", len(k.pick([("推迟", False)], 700)) == 1)
w = wb.add("mitigate", "减轻")
wb.set_state(w.id, KNOWN)
check("认识的不冒", "减轻" not in [i.zh for i, _ in k.pick([("减轻", False)], 2000)])
check("单字、标点、英文不冒", k.pick([("的", False), ("，", False), ("hello", False)], 3000) == [])
check("最多三个", len(k.pick([("敷衍", False), ("纠结", False), ("妥协", False), ("拖延", False), ("尴尬", False)], 4000)) == 3)

# ---- 管道 ----
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
winapi.timer_1ms(True)
name = rf"\\.\pipe\bigbluefish-pet-selftest-{os.getpid()}"
p = Pet(use_config=False, book_path=tmp / "w.db", pipe=name)
p.show()
p.move(700, 500)
wait(900)
B = p.book
m = QMenu()
p.fill_menu(m)
check("菜单写明还没连上", any("在等输入法" in a.text() for a in m.actions()))


def send(f, *lines):
    for x in lines:
        f.write((x if isinstance(x, bytes) else x.encode("utf-8")) + b"\n")


C = lambda s, sent="false": f'{{"t":"commit","text":"{s}","sentence":{sent}}}'
ON, OFF = '{"t":"typing","on":true}', '{"t":"typing","on":false}'
f = open(name, "wb", buffering=0)
send(f, '{"t":"mode","english":false}')
check("连上并显示中", until(lambda: p.ime_online and p.ime_english is False))
send(f, '{"t":"mode","english":true}')
check("切到英", until(lambda: p.ime_english is True))
send(f, ON, C("推迟"), OFF)
wait(700)
check("刚打完不急着冒泡", not p.bubble.isVisible())
check("停手后冒泡", until(lambda: p.bubble.isVisible()), str([i.word for i, _ in p.bubble.rows]))
check("气泡不抢焦点", not p.bubble.isActiveWindow())
p.bubble.grab().save(str(tmp / "bubble.png"))
send(f, ON)
check("又开始打字：气泡立刻收起", until(lambda: not p.bubble.isVisible(), 500))
send(f, OFF, ON, C("敷衍"), OFF, ON, C("妥协"), OFF, ON)
wait(2000)
check("连续打字时一直安静", not p.bubble.isVisible() and p.typing)
send(f, OFF)
check("停下来一起冒", until(lambda: p.bubble.isVisible()) and len(p.bubble.rows) == 2, str([i.zh for i, _ in p.bubble.rows]))
p.bubble.rows[0][1].click()
check("点星收藏", B.count() == 1 and B.rows()[0].source == "打字" and p.bubble.rows[0][1].text() == "★")
wait(300)
check("收藏后桌宠高兴", HAPPY in [x.clip for x in (p.pending, p.player) if x])
p.bubble.rows[0][1].click()
check("再点取消", B.count() == 0 and p.bubble.rows[0][1].text() == "☆")
x0 = p.bubble.x()
p._move(p.pos() + QPointF(-120, 0).toPoint())
check("气泡跟着桌宠走", p.bubble.x() < x0 - 60)
p.bubble.dismiss()
send(f, C("我们必须减轻混杂效应的影响", "true"))
until(lambda: p.bubble.isVisible())
if p.bubble.rows:
    p.bubble.rows[0][1].click()
    check("整句收藏带中文原句", B.rows()[0].example_zh == "我们必须减轻混杂效应的影响", B.rows()[0].word)
else:
    check("整句收藏带中文原句", False)
p.bubble.dismiss()
p.cfg["examples"] = False
send(f, C("他总是敷衍了事拖延进度", "true"))
until(lambda: p.bubble.isVisible())
if p.bubble.rows:
    p.bubble.rows[0][1].click()
    check("关掉例句后不存原句", B.rows()[0].example_zh == "", B.rows()[0].word)
p.cfg["examples"] = True
p.bubble.dismiss()
p.set_bubble(False)
send(f, C("尴尬"))
wait(2200)
check("关掉冒泡就不冒、也不攒着", not p.bubble.isVisible() and not p.commits)
p.set_bubble(True)
send(f, *junk[:10], b"\x00" * 50, C("犹豫"))
check("夹着坏消息也不断线", until(lambda: p.bubble.isVisible()) and p.ime_online)
p.bubble.dismiss()
# ---- 英文模式打的词 ----
kz = ime.Picker(g, d, WordBook(tmp / "z.db"))
check("没有英中表时不出错", kz.english("hello") is None and kz.words([("hello", None)]) == [])
kz.zh = ime.Glossary(ime.zh_path())
got = lambda s: (lambda i: i and (i.word, i.zh))(kz.english(s))
for s, want in (("hello", ("hello", "你好")), ("Hello", ("hello", "你好")), ("algorithms", ("algorithm", "算法")), ("went", ("go", "去")),
                ("running", ("running", "跑步")), ("zzqx", None), ("python", None)):
    check(f"英文词 {s}", got(s) == want, str(got(s)))
check("冒泡：难的冒、太常见的不冒、不重复", [i.word for i, _ in kz.pick([("the", None), ("postpone", None), ("postpone", None)], 0)] == ["postpone"])
x = kz.book.add("mitigate", kz.english("mitigate").zh)
kz.book.set_state(x.id, KNOWN)
check("认识的英文词不冒", kz.pick([("mitigate", None)], 5) == [])
check("坏的英文消息不认", all(not P(x) for x in (b'{"t":"word"}', b'{"t":"word","text":1}', b'{"t":"word","text":""}', b'{"t":"word","text":"a1"}',
      b'{"t":"word","text":"a b"}', b'{"t":"word","text":"a\\n"}', b'{"t":"word","text":"' + b"a" * 41 + b'"}')))
W = lambda s: f'{{"t":"word","text":"{s}"}}'
B0 = B.count()
send(f, ON, W("Reluctant"), OFF)
until(lambda: p.recent == [("Reluctant", None)])
p.star_recent()
r = p.bubble.rows
check("英文词：直接收藏，有中文义", B.count() == B0 + 1 and r and r[0][0].word == "reluctant" and r[0][1].text() == "★", p.bubble.note)
check("来源是打字，不带例句", B.rows()[0].source == "打字" and B.rows()[0].example_zh == "")
p.star_recent()
check("英文词：再按一次取消", B.count() == B0 and "取消" in p.bubble.note)
send(f, ON, W("inevitable"), OFF, ON, W("deteriorate"), OFF)
check("收的是最后打的那个", until(lambda: p.recent == [("deteriorate", None)]))
check("英文词也会冒泡", until(lambda: len(p.bubble.rows) == 2, 4000), str([i.word for i, _ in p.bubble.rows]))
send(f, ON, W("zzqx"), OFF)
until(lambda: p.recent == [("zzqx", None)])
p.star_recent()
check("查不到中文就说明、不收", "没有查到这个词的中文" in p.bubble.note and B.count() == B0)
send(f, ON, W("hello"), OFF, ON, C("坦然"), OFF)
check("切回中文后收的是中文", until(lambda: p.recent == [("坦然", False)]) and until(lambda: not p.typing))
p.bubble.dismiss()
p.calm.stop()
p.commits.clear()
# ---- 收藏快捷键 ----
from PySide6.QtCore import Qt
rows = lambda: [i.zh for i, _ in p.bubble.rows]
B0 = B.count()
send(f, ON, C("谨慎"), OFF)
until(lambda: p.recent == [("谨慎", False)])
p.star_recent()
check("一个词：直接收藏", B.find("cautious", "谨慎") is not None and "已收藏" in p.bubble.note and p.bubble.rows[0][1].text() == "★", p.bubble.note)
wait(2000)
check("收藏后不再自动冒同一个", rows() == ["谨慎"] and "已收藏" in p.bubble.note)
p.star_recent()
check("再按一次取消", B.count() == B0 and "取消" in p.bubble.note)
p.star_recent()
w = B.find("cautious", "谨慎")
B.review(w.id, 3)
p.star_recent()
check("有复习记录的不会误删", B.get(w.id) is not None and "复习记录" in p.bubble.note, p.bubble.note)
send(f, ON, C("我们需要推迟会议", "true"), OFF)
until(lambda: p.recent and p.recent[0][1])
n = B.count()
p.star_recent()
check("整句：列出来让点，常见词也列", rows() == ["我们", "需要", "推迟", "会议"] and B.count() == n and "点星" in p.bubble.note, str(rows()))
p.bubble.rows[3][1].click()
check("点哪个收哪个，带原句", B.rows()[0].zh == "会议" and B.rows()[0].example_zh == "我们需要推迟会议")
send(f, ON, C("推迟"), C("会议"), OFF)
until(lambda: len(p.recent) == 2)
p.star_recent()
check("一段拼音分两次选：算一起", rows() == ["推迟", "会议"], str(rows()))
send(f, ON)
until(lambda: p.typing)
p.star_recent()
check("正打着新的时，收的是上一次打的", rows() == ["推迟", "会议"])
send(f, C("坚持"), OFF)
until(lambda: p.recent == [("坚持", False)])
check("新打的换掉旧的", p.recent == [("坚持", False)])
send(f, C("放弃"))
check("没在组句时来的单独算一次", until(lambda: p.recent == [("放弃", False)]))
send(f, ON, C("大"), OFF)
until(lambda: p.recent == [("大", False)])
p.star_recent()
check("单独打的单字也能收", B.find("big", "大") is not None, str(rows()))
send(f, ON, C("今天天气很好"), OFF)
until(lambda: p.recent == [("今天天气很好", False)])
p.star_recent()
check("没有译词的长词拆开列", rows() == ["今天", "天气很好"], str(rows()))
send(f, ON, C("鑫淼焱"), OFF)
until(lambda: p.recent == [("鑫淼焱", False)])
n = B.count()
p.star_recent()
check("查不到就说查不到", "没有查到" in p.bubble.note and not p.bubble.rows and B.count() == n, p.bubble.note)
p.set_bubble(False)
send(f, ON, C("谦虚"), OFF)
until(lambda: p.recent == [("谦虚", False)])
wait(1800)
quiet = not p.bubble.isVisible()
p.star_recent()
check("关掉冒泡后快捷键照样能收", quiet and any(x.zh == "谦虚" for x in B.rows()))
p.set_bubble(True)
bk, p.book, p.book_error = p.book, None, "单词本文件损坏"
p.star_recent()
check("单词本打不开时说明原因", p.bubble.note == "单词本文件损坏")
p.book, p.book_error = bk, ""
pk, p.picker = p.picker, None
p.star_recent()
check("释义表没有时说明原因", "释义表" in p.bubble.note)
p.picker = pk
p.toggle()
p.star_recent()
check("桌宠藏着时气泡出现在鼠标旁", p.bubble.isVisible())
p.toggle()
check("气泡只有文字时也不抢焦点", not p.bubble.isActiveWindow())
m2 = QMenu()
p.fill_menu(m2)
check("菜单里有收藏", any("收藏刚打的词" in a.text() and a.isEnabled() for a in m2.actions()))
from pet import grab
for c in ("b", "`", "shift+b", "shift+`", "ctrl+", "ctrl+bb", "ctrl+é", "f12", "f0", "foo+b", ""):
    try:
        grab.parse_combo(c)
        check(f"坏快捷键不认 {c!r}", False)
    except (KeyError, ValueError):
        check(f"坏快捷键不认 {c!r}", True)
check("认得的写法", [grab.parse_combo(c) for c in ("alt+`", "f8", "ctrl+alt+s", "shift+f9")] == [(1, 0xC0), (0, 0x77), (3, 0x53), (4, 0x78)])
free = [c for c in ("ctrl+alt+shift+k", "ctrl+alt+shift+j", "ctrl+alt+shift+h") if (lambda h: (h.ok, h.stop())[0])(grab.Hotkey(c))]
check("注销后能马上再注册", len(free) == 3 and all((lambda h: (h.ok, h.stop())[0])(grab.Hotkey(c)) for c in free * 5))
k1, k2, k3 = free
p.hotkey, p.cfg["hotkey"] = grab.Hotkey(k1), k1
p.star_key, p.cfg["hotkey_star"] = grab.Hotkey(k2), k2
hits = []
real_star, p.star_recent = p.star_recent, lambda: hits.append(1)
check("换快捷键", p.set_hotkey("hotkey_star", k3) and p.cfg["hotkey_star"] == k3 and "已换成" in p.bubble.note, p.bubble.note)
u32 = grab._u
u32.PostThreadMessageW(p.star_key.tid, 0x312, 1, 0)
check("新的按下去有反应", until(lambda: hits == [1]))
taken = grab.Hotkey(k2)
check("旧的已经放开", taken.ok)
check("被占用时换回原来的并说明", not p.set_hotkey("hotkey_star", k2) and p.cfg["hotkey_star"] == k3 and p.star_key.ok and "占用" in p.bubble.note, p.bubble.note)
u32.PostThreadMessageW(p.star_key.tid, 0x312, 1, 0)
check("换回来的照样能用", until(lambda: hits == [1, 1]))
taken.stop()
check("两个功能不能用同一个键", not p.set_hotkey("hotkey_star", k1) and p.cfg["hotkey_star"] == k3 and p.hotkey.ok, p.bubble.note)
m3 = QMenu()
p.fill_menu(m3)
subs = {a.text(): a.menu() for a in m3.actions() if a.menu()}
check("菜单列出备选并勾着当前的", [a.text() for a in subs["收藏快捷键"].actions() if a.isChecked()] == [k3.upper().replace("+", " + ")]
      and len(subs["翻译快捷键"].actions()) >= 4)
p.star_recent = real_star
dummy = []
keep_dummy, grab._send_dummy = grab._send_dummy, lambda: dummy.append(1)
for c, want in ((k1.replace("+k", "+g"), 0), ("alt+shift+f7", 1)):
    h = grab.Hotkey(c)
    if h.ok:
        dummy.clear()
        got1 = []
        h.pressed.connect(lambda: got1.append(1))
        u32.PostThreadMessageW(h.tid, 0x312, 1, 0)
        until(lambda: got1)
        check(f"只有 Alt 的组合才补假键 {c}", len(dummy) == want)
    h.stop()
grab._send_dummy = keep_dummy
p.bubble.dismiss()
p.panel.open_with("hi", p.geometry(), auto=False)
p.panel.pinned = True
send(f, C("坦率"))
wait(2200)
check("翻译面板开着时不冒泡", not p.bubble.isVisible())
p.panel.dismiss()
f.close()
check("断开后清状态", until(lambda: not p.ime_online and p.ime_english is None and not p.recent))
p.star_recent()
check("断开后按快捷键说明没连上", "在等输入法" in p.bubble.note, p.bubble.note)
f = open(name, "wb", buffering=0)
send(f, '{"t":"mode","english":false}')
check("重新连上", until(lambda: p.ime_online and p.ime_english is False))
try:
    open(name, "wb", buffering=0).close()
    check("只接一个客户端", False)
except OSError:
    check("只接一个客户端", True)
f2 = ime.Listener(name)
check("同名管道被占时不冒充", until(lambda: f2.error != ""), f2.error)
try:
    f.write(b"a" * 300_000)
except OSError:
    pass
check("超长垃圾会断开", until(lambda: not p.ime_online))
f.close()
wait(300)
f = open(name, "wb", buffering=0)
p.stats.reset()
t = time.perf_counter()
while time.perf_counter() - t < 4:
    send(f, ON, C("推迟"), OFF)
    wait(15)
fps = p.stats.painted_keys / (time.perf_counter() - t)
check("狂打字时动画不掉帧", fps >= 58, f"{fps:.1f} 帧/秒")
f.close()
lt = p.listener.thread_
t = time.perf_counter()
p.quit()
check("退出时接收线程干净停下", not lt.is_alive(), f"{(time.perf_counter() - t) * 1000:.0f} ms")
wait(300)

q = Pet(use_config=False, book_path=tmp / "q.db", pipe=name)
wait(300)
f = open(name, "wb", buffering=0)
until(lambda: q.ime_online)
lt = q.listener.thread_
q.quit()
check("连着的时候退出也能停、管道随即释放", not lt.is_alive())
f.close()
q3 = ime.Listener(name)
wait(200)
check("退出后同名管道能重新开", q3.error == "", q3.error)
q3.stop()

# ---- 导出词状态 ----
from pet.words import KNOWN as K2, WordBook as WB, export_states, meanings, states_text
for zh, want in (("温和, 缓和, 减轻", ["温和", "缓和", "减轻"]), ("n. 住址；演说", ["住址", "演说"]), ("新颖的", ["新颖的", "新颖"]),
                 ("使混淆, 使狼狈", ["使混淆", "混淆", "使狼狈", "狼狈"]), ("发表(演说或讲话), 对付", ["发表", "对付"]), ("[计] 地址, 寻址", ["地址", "寻址"]),
                 ("推迟", ["推迟"]), ("abc", []), ("", [])):
    check(f"拆中文义 {zh!r}", meanings(zh) == want, str(meanings(zh)))
eb = WB(tmp / "e.db")
out = tmp / "sub" / "words.tsv"
a1 = eb.add("postpone", "推迟", example="秘密例句", example_zh="秘密", note="秘密说明")
a2 = eb.add("=evil\tx", "坏\n义")
eb.set_state(eb.add("address", "地址").id, K2)
check("导出", export_states(eb, out) and "L\tpostpone\t推迟\n" in out.read_text("utf-8") and "K\taddress\t地址\n" in out.read_text("utf-8"))
check("不含例句与说明", "秘密" not in out.read_text("utf-8"))
check("每行都是三列", all(x.startswith("#") or x.count("\t") == 2 for x in out.read_text("utf-8").splitlines()))
check("没变就不写", not export_states(eb, out) and not out.with_suffix(".tmp").exists())
(tmp / "dirx").mkdir()
check("写不了也不报错", export_states(eb, tmp / "dirx") is False)
for n in range(3000):
    eb.db.execute("insert into words select null,'w'||?,zh,pos,phonetic,note,source,example,example_zh,state,created,due,streak,streak_from,last_right,reviews,lapses from words where id=?", (n, a1.id))
eb.db.commit()
t = time.perf_counter()
export_states(eb, out)
check("三千词导出不卡界面", time.perf_counter() - t < 0.15, f"{(time.perf_counter() - t) * 1000:.0f} ms")
eb.close()
st = tmp / "live" / "words.tsv"
q4 = Pet(use_config=False, book_path=tmp / "q4.db", states=st)
check("启动就导出", st.exists())
from pet.words import Item
q4._bubble_star(Item("postpone", "推迟", "v."), "")
check("收藏后立刻导出", "L\tpostpone\t推迟\n" in st.read_text("utf-8"))
q4.book.set_state(q4.book.rows()[0].id, K2)
q4._book_changed()
check("标认识后立刻导出", "K\tpostpone\t推迟\n" in st.read_text("utf-8"))
q4.quit()
q5 = Pet(use_config=False, book_path=tmp / "q5.db")
check("测试用的不会导到真位置", q5.states is None)
q5.quit()

# ---- 真的 Rust 写线程（独立管道名，碰不到用户在打的字）----
from pet.paths import ime_home
tools_dir = pathlib.Path(os.environ.get("BIGBLUEFISH_SERVER_TEST_DIR") or (ime_home() / "target" / "release" / "deps"))
exes = sorted(tools_dir.glob("bbf_windows_server-*.exe"), key=lambda x: x.stat().st_mtime)
if not exes:
    print("跳过 Rust 写线程联调（未找到 bbf_windows_server-*.exe）")
    print("失败", bad)
    sys.exit(bool(bad))
live, wf = name + "-live", tmp / "lv" / "words.tsv"
wf.parent.mkdir()
env = dict(os.environ, BBF_PET_PIPE=live, BBF_PET_WORDS=str(wf))
run = subprocess.Popen([str(exes[-1]), "--exact", "pet_events::live_tests::pet_live", "--ignored", "--nocapture"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
t0 = time.perf_counter()
got, states = [], []


def listen():
    x = ime.Listener(live)
    x.event.connect(got.append)
    x.online.connect(states.append)
    return x


real = listen()
check("桌宠一开就连上，不用等打字", until(lambda: states == [True], 2500) and not [e for e in got if e["t"] == "commit"], f"{time.perf_counter() - t0:.1f} s")
check("连上先报模式", until(lambda: got[:1] == [{"t": "mode", "english": True}]), str(got[:1]))
until(lambda: len([e for e in got if e["t"] == "commit"]) >= 20, 4000)
check("20 条一条不少、顺序对、引号换行正确", [e["text"] for e in got if e["t"] == "commit"] == [f'推迟{i}\n"引号"' for i in range(20)])
while time.perf_counter() - t0 < 3:
    wait(20)
real.stop()
got.clear()
states.clear()
real = listen()
check("桌宠重启后自己连回来", until(lambda: states == [True], 1600))
check("重启后重报模式", until(lambda: got[:1] == [{"t": "mode", "english": True}]))
wf.write_text("L\tpostpone\t推迟\n", "utf-8")
check("重启后的第一条不丢", until(lambda: [e["text"] for e in got if e["t"] == "commit"] == ["重启后的第一条"], 3000), str(got))
until(lambda: run.poll() is not None, 20000)
check("读到词状态；20 万条灌进来也不阻塞", run.returncode == 0, run.stdout.read().decode("utf-8", "replace")[-300:] if run.returncode else "")
wait(300)
check("最后一条状态能到、探活消息不外露", got[-1] == {"t": "typing", "on": False} and all(e["t"] in ("commit", "typing", "mode") for e in got))
real.stop()

real = listen()
got.clear()
run = subprocess.Popen([str(exes[-1]), "--exact", "pet_events::live_tests::pet_live_resend", "--ignored", "--nocapture"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
for _ in range(4):
    wait(700)
    real.stop()
    real = listen()
until(lambda: run.poll() is not None, 15000)
wait(200)
texts = [e["text"] for e in got if e["t"] == "commit"]
nums = [int(x[1:-1]) for x in texts]
check("打字途中桌宠反复重启：顺序不乱、不重复", nums == sorted(set(nums)), str(len(nums)))
check("打字途中桌宠反复重启：只丢重启那一瞬的", len(nums) >= 60 - 4 * 22, f"收到 {len(nums)}/60")
check("重启后很快接上，尾巴不丢", nums[-1:] == [59], str(nums[-3:]))
if len(sys.argv) > 1:
    pathlib.Path(sys.argv[1]).write_bytes((tmp / "bubble.png").read_bytes())
winapi.timer_1ms(False)
print("失败", bad)
for x in (f2, real):
    x.stop()
sys.exit(bool(bad))
