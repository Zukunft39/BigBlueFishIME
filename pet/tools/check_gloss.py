"""英文词库合并与“补充英文”窗口的检查。全在临时目录，不碰装给青简的那份。"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from pet import glossary_build as gb
from pet.ime import GLOSSARY, Glossary

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


tmp = pathlib.Path(tempfile.mkdtemp())
real = gb.installed_path()
stamp = (real.exists(), real.stat().st_mtime_ns if real.exists() else 0)
C = gb.clean_sense
for raw, want in (("to postpone", ("postpone", "v.")), ("word stock", ("word stock", "")), ("a deadline", ("deadline", "")), ("(computing) screenshot", ("screenshot", "")),
                  ("(embryology) to involute", None), ("to give sb a hand", None), ("variant of 词", None), ("Beijing", None), ("CL:个[ge4]", None), ("(archaic) thou", None),
                  ("very long explanation of something here", None), ("see also foo", None), ("sexual intercourse", ("sexual intercourse", "")), ("(vulgar) damn", ("damn", "")), ("(slang) to chill", ("chill", "v.")), ("(derog.) fool", ("fool", "")), ("(old) thou", None), ("12 o'clock", None), ("", None), ("to be reliable", ("be reliable", "")),
                  ("pen/pencil", None), ("leave (a place)", ("leave", ""))):
    check(f"清理 {raw!r}", C(raw) == want, str(C(raw)))
ced = tmp / "c.txt"
ced.write_text("# c\n詞庫 词库 [ci2 ku4] /word stock/lexicon/third/\n北京 北京 [Bei3 jing1] /beijing/\n坏行\n的 的 [de5] /of/\n靠譜 靠谱 [kao4 pu3] /reliable/\n", "utf-8")
check("读 CC-CEDICT", gb.read_cedict(ced) == {"词库": [("word stock", ""), ("lexicon", "")], "靠谱": [("reliable", "")]}, str(gb.read_cedict(ced)))
t = gb.parse_table("\ufeff# 注释\n桌宠\tdesktop pet\n内卷 rat race\n推迟\tv. put off\tn. delay\t第三个\n\n只有中文\nabc\tdef\n词\t中文\n坏|词\ta|b\tc\n长\t" + "x" * 80 + "\n大模型    large model\n")
check("自己的词表：各种写法", t.words.get("桌宠") == [("desktop pet", "")] and t.words.get("内卷") == [("rat race", "")]
      and t.words.get("推迟") == [("put off", "v."), ("delay", "n.")] and t.words.get("大模型") == [("large model", "")], str(t.words))
check("坏行报出来、不影响别的", len(t.errors) == 4 and all("第" in e for e in t.errors), str(t.errors))
check("会破坏格式的字符清掉", all("|" not in s and "\t" not in s for v in t.words.values() for s, _ in v) and gb.clean_text("a\t|b\x00\u200bc\n") == "a b c", gb.clean_text("a\t|b\x00\u200bc\n"))
check("没有词表不算错", gb.read_table(tmp / "none.tsv") == gb.Table())
(tmp / "bin.tsv").write_bytes(b"\xff\xfe\x00")
check("词表坏了报出来", gb.read_table(tmp / "bin.tsv").errors != [])
base = {"周边": [("periphery", "n.")], "开源协议": [("open source license", "n.")], "推迟": [("postpone", "v."), ("delay", "v.")], "贴图": [("sticker", "n.")]}
m = gb.merge(base, {"词库": [("word stock", "")], "周边": [("x", "")]}, gb.parse_table("周边\tmerchandise\n开源协议\topen-source licenses\n推迟\tput off\n词库\tlexicon"), gb.parse_table("贴图\ttexture\n桌宠\tdesktop pet"))
check("不同的加作第二个，第一个不动", m.words["周边"] == [("periphery", "n."), ("merchandise", "")])
check("只差连字符单复数的不重复加", m.words["开源协议"] == base["开源协议"])
check("已有两个的不动", m.words["推迟"] == base["推迟"])
check("专业词表先于通用词典", m.words["词库"] == [("lexicon", "")])
check("自己写的最大", m.words["贴图"] == [("texture", "")] and m.words["桌宠"] == [("desktop pet", "")])
check("不改传进来的原表", base["贴图"] == [("sticker", "n.")])

out, mine = tmp / "g" / "glossary-en.qj", tmp / "mine.tsv"
mine.write_text("桌宠\tmy pet\n火星文词\tmartian\n", "utf-8")
full = gb.build(out, mine)
g = Glossary(out)
bundled = gb.all_entries(Glossary(GLOSSARY))
new = gb.all_entries(g)
touched = [w for w, s in bundled.items() if new[w] != s]
check("露骨词照收", g.get("性交易") != [] or g.get("色情狂") != [] or any("sex" in x for w in full.added["CC-CEDICT"] for x, _ in full.words[w]))
check("自带的第一个英文全部没变", all(new[w][0] == s[0] for w, s in bundled.items()))
check("动过的只有加第二个的那些", sorted(touched) == sorted(full.added["第二个英文"]), str(len(touched)))
check("补进来的查得到", g.get("词库") and g.get("桌宠") == [("my pet", "")] and g.get("火星文词") == [("martian", "")] and g.get("靠谱"))
check("规模", len(new) > len(bundled) + 25000, f"{len(bundled)} → {len(new)}")
mine.write_text("", "utf-8")
gb.build(out, mine)
check("删掉自己写的就恢复", Glossary(out).get("火星文词") == [] and Glossary(out).get("桌宠") == [("desktop pet", "")])
from pet.paths import bundled_data_dir, ime_home
cli = pathlib.Path(os.environ.get("BIGBLUEFISH_CLI") or (ime_home() / "target" / "release" / "bigbluefish-cli.exe"))
dict_file = bundled_data_dir() / "dict.qj"
if cli.exists() and dict_file.exists():
    run = subprocess.Popen([str(cli), "--dict", str(dict_file), "--general-dict", "none", "--glossary", str(out), "--limit", "2"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=tmp)
    run.stdin.write(b"ciku\n")
    run.stdin.flush()
    t0, said = time.time(), b""
    while "词库".encode() not in said and time.time() - t0 < 20:
        said += run.stdout.readline()
    check("引擎读得了，查得到词库", b"lexicon" in said, said.decode("utf-8", "replace").strip()[-60:])
    for k in range(3):
        mine.write_text(f"火星文词\tmartian{k}\n", "utf-8")
        gb.build(out, mine)
        check(f"引擎正映射着时也能更新 {k}", Glossary(out).get("火星文词") == [(f"martian{k}", "")])
    run.stdin.write(b"ciku\n")
    run.stdin.flush()
    t0, said = time.time(), b""
    while b"lexicon" not in said and time.time() - t0 < 10:
        said += run.stdout.readline()
    check("更新后引擎手上那份仍能查、不崩", b"lexicon" in said and run.poll() is None)
    gb.uninstall(out)
    check("映射着时也能撤下", not out.exists())
    run.kill()
    run.wait()
    time.sleep(0.3)
    gb.build(out, mine)
    check("放手后旧文件清干净", gb.aside(out) == [] and out.exists(), str(list(out.parent.iterdir())))
else:
    mine.write_text("火星文词\tmartian2\n", "utf-8")
    gb.build(out, mine)
keep = out.read_bytes()
with open(out, "rb"):  # 这样打开的不许别人改名，等于被占死
    try:
        mine.write_text("火星文词\tlocked\n", "utf-8")
        gb.build(out, mine)
        check("被占死时报错、旧的完好、不留垃圾", False)
    except RuntimeError as e:
        check("被占死时报错、旧的完好、不留垃圾", "占着" in str(e) and out.read_bytes() == keep and [x.name for x in out.parent.iterdir()] == [out.name])
# 不能覆盖但能改名的系统：让开再放
P, real_replace = pathlib.Path, pathlib.Path.replace
calls = []


def once(self, target):
    calls.append(self.name)
    if len(calls) == 1:
        raise PermissionError
    return real_replace(self, target)


pathlib.Path.replace = once
new = tmp / "g" / "n.tmp"
new.write_bytes(b"new")
gb.put(new, out)
check("不能覆盖时先让开再放", out.read_bytes() == b"new" and len(gb.aside(out)) == 1 and gb.aside(out)[0].read_bytes() == keep)
calls.clear()


def twice(self, target):
    calls.append(self.name)
    if len(calls) <= 2:
        raise PermissionError
    return real_replace(self, target)


pathlib.Path.replace = twice
new.write_bytes(b"newer")
try:
    gb.put(new, out)
    check("让开后还是放不上：把旧的放回去", False)
except PermissionError:
    check("让开后还是放不上：把旧的放回去", out.read_bytes() == b"new")
pathlib.Path.replace = real_replace
new.unlink(missing_ok=True)
mine.write_text("火星文词\tmartian2\n", "utf-8")
gb.build(out, mine)
check("旧文件下次顺手清掉", gb.aside(out) == [] and out.read_bytes() == keep)
tool, gb.TOOL = gb.TOOL, tmp / "no.exe"
try:
    gb.build(out, mine)
    check("打包失败不动旧的", False)
except OSError:
    check("打包失败不动旧的", out.read_bytes() == keep)
gb.TOOL = tool
r0, gb.all_entries_real = gb.all_entries, gb.all_entries
gb.all_entries = lambda g: {**r0(g), "多出来": []} if "Temp" in str(getattr(g, "_", "")) else (lambda d: (d.pop("推迟", None), d)[1])(r0(g))
try:
    gb.pack({"推迟": [("postpone", "v.")]}, out)
    check("打包后对不上就不用", False)
except RuntimeError as e:
    check("打包后对不上就不用", "对不上" in str(e) and out.read_bytes() == keep)
gb.all_entries = r0

# ---- 窗口 ----
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pet import winapi
from pet.gloss_window import GlossWindow

app = QApplication([])
app.setQuitOnLastWindowClosed(False)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(f, ms=20000):
    end = time.monotonic() + ms / 1000
    while not f() and time.monotonic() < end:
        wait(20)
    return f()


fake = tmp / "fake.py"
fake.write_text("import json,sys;print('杂音');print(json.dumps({'message':'已生效 '+' '.join(sys.argv[1:]),'warnings':['第 3 行看不懂']},ensure_ascii=False))", "utf-8")
mw = tmp / "w" / "my.tsv"
w = GlossWindow(mw, [sys.executable, "-X", "utf8", str(fake)])
ups = []
w.updated.connect(lambda: ups.append(1))
w.open("词库")
check("带着词打开", w.zh.text() == "词库" and w.isVisible())
w.en.setText("")
w.add()
check("没填英文不放行", "都要填" in w.msg.text() and not mw.exists())
w.en.setText("lexicon / word bank / third")
QTest.keyClick(w.en, Qt.Key.Key_Return)
check("加上就存盘", mw.read_text("utf-8") == "词库\tlexicon\tword bank\n", repr(mw.read_text("utf-8")))
check("合并时按钮不能点", not w.save_b.isEnabled())
check("合并完报结果和坏行", until(lambda: ups == [1]) and "已生效" in w.msg.text() and "第 3 行" in w.msg.text(), w.msg.text())
w.zh.setText("词库")
w.en.setText("lexicon")
w.add()
until(lambda: len(ups) == 2)
check("同一个词只留最新的", mw.read_text("utf-8") == "词库\tlexicon\n" and mw.with_suffix(".bak").read_text("utf-8").startswith("词库\tlexicon\tword"))
w.close()
mw.write_text("外面改的\tchanged\n", "utf-8")
w.open()
check("重新打开读最新的", "外面改的" in w.edit.toPlainText())
w.close()
mw.write_bytes(b"\xff\xfe\xff")
w.open()
w.save()
check("词表读不了时不许覆盖", mw.read_bytes() == b"\xff\xfe\xff" and not w.save_b.isEnabled(), w.msg.text())
w.close()
mw.write_text("", "utf-8")
for name, cmd in (("程序不存在", [str(tmp / "no.exe")]), ("程序报错", [sys.executable, "-c", "raise SystemExit(3)"]),
                  ("程序说没成", [sys.executable, "-X", "utf8", "-c", "import json;print(json.dumps(dict(error=chr(25171)+chr(21253))))"])):
    w2 = GlossWindow(tmp / "w2.tsv", cmd)
    w2.open()
    w2.save()
    check(f"{name}：说没有生效、按钮恢复", until(lambda: w2.proc is None, 8000) and "没有生效" in w2.msg.text() and w2.save_b.isEnabled(), w2.msg.text())
    w2.close()
env = dict(os.environ, LOCALAPPDATA=str(tmp / "la"))
r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pet.glossary_build"], capture_output=True, env=env, cwd=gb.ROOT)
j = json.loads(r.stdout.decode("utf-8").splitlines()[-1])
placed = tmp / "la" / "BigBlueFishIME" / "downloads" / "glossaries" / "glossary-en.qj"
check("命令行能装", "已生效" in j.get("message", "") and placed.exists() and Glossary(placed).get("词库"), str(j)[:120])
r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pet.glossary_build", "--restore"], capture_output=True, env=env, cwd=gb.ROOT)
check("命令行能撤", not placed.exists() and "恢复" in r.stdout.decode("utf-8"))

# ---- 桌宠 ----
from pet.window import Pet

winapi.timer_1ms(True)
p = Pet(use_config=False, book_path=tmp / "b.db", pipe=rf"\\.\pipe\bbf-gloss-{os.getpid()}")
p.gloss_win.mine, p.gloss_win.command = tmp / "p.tsv", [sys.executable, "-X", "utf8", str(fake)]
p.show()
wait(800)
p.recent = [("鑫淼焱", False)]
p.star_recent()
from PySide6.QtWidgets import QPushButton
b = [x for x in p.bubble.card.findChildren(QPushButton) if "补充英文" in x.text()]
check("查不到英文时气泡里有补充按钮", len(b) == 1 and "没有查到" in p.bubble.note)
b[0].click()
until(lambda: p.gloss_win.isVisible(), 2000)  # 气泡按钮在下一拍才执行
check("点了就带着这个词打开窗口", p.gloss_win.isVisible() and p.gloss_win.zh.text() == "鑫淼焱" and not p.bubble.isVisible())
old_path, gb.current_path = gb.current_path, lambda: out
p.gloss_win.en.setText("x")
p.gloss_win.add()
until(lambda: p.gloss_win.proc is None)
check("生效后桌宠改用新表", p.picker.g.get("火星文词") == [("martian2", "")])
gb.current_path = lambda: tmp / "none.qj"
p._gloss_updated()
check("新表读不了就继续用手上的", p.picker.g.get("火星文词") == [("martian2", "")])
gb.current_path = old_path
p.gloss_win.close()
p.stats.reset()
t0 = time.perf_counter()
job = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "pet.glossary_build"], stdout=subprocess.DEVNULL, env=env, cwd=gb.ROOT)
until(lambda: job.poll() is not None, 30000)
el = time.perf_counter() - t0
check("合并时动画不掉帧", p.stats.painted_keys / el >= 58, f"{p.stats.painted_keys / el:.1f} 帧/秒，合并用 {el:.1f} 秒")
p.quit()
winapi.timer_1ms(False)
check("真正装给输入法的那份没被碰", stamp == (real.exists(), real.stat().st_mtime_ns if real.exists() else 0))
print("失败", bad)
sys.exit(bool(bad))
