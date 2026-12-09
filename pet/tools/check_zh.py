"""英文模式两张表的检查。全在临时目录，不碰正式数据目录。"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from pet import glossary_build as gb, glossary_zh as gz
from pet.ime import GLOSSARY_ZH, Glossary

bad = 0


def check(name, ok, extra=""):
    global bad
    bad += not ok
    print("OK  " if ok else "FAIL", name, extra, flush=True)


for raw, want in (("n. 删节, 删节本", [("删节", "n.")]), ("[网络] 乱写", []), ("abbr. 某某", []), ("n. 阿伯拉德（法国哲学家）", [("阿伯拉德", "n.")]),
                  ("n. 人名", []), ("a. 冒险性的", [("冒险性的", "adj.")]), ("[化] 曝气器; 曝气装置", [("曝气器", "")]), ("", []), ("n. abc", []),
                  ("vt. & vi. 跑", [("跑", "v.")]), ("n. 这个释义实在是太长太长太长了", [])):
    check(f"清中文义 {raw!r}", gz.clean_zh(raw) == want, str(gz.clean_zh(raw)))
t = gz.read_domain()
check("专业词表每行都看得懂", not t.errors and len(t.words) > 350, f"{len(t.words)} {t.errors[:2]}")
tmp = pathlib.Path(tempfile.mkdtemp())
mine = tmp / "mine.tsv"
mine.write_text("独一词\tqzword\n词库\tlexicon\n短语\ttwo words\n", "utf-8")
zh, en = tmp / "a" / "glossary-zh.qj", tmp / "english.qj"
m = gz.build(zh, en, mine)
base, words = gb.all_entries(Glossary(GLOSSARY_ZH)), gz.read_words()
got, got_w = gb.all_entries(Glossary(zh)), gz.read_words(en)
own = {"qzword", "lexicon"}
check("自带的第一个释义一条不变（自己写的除外）", all(got[k][0] == v[0] for k, v in base.items() if k not in own))
check("自带的联想词与词频一条不变", all(got_w[k] == v for k, v in words.items()))
check("自己写的优先、能联想", got["lexicon"] == [("词库", "")] and got["qzword"] == [("独一词", "")] and "qzword" in got_w and "two words" not in got)
for w, z in (("shader", "着色器"), ("overfitting", "过拟合"), ("isekai", "异世界题材"), ("vue", "前端框架"), ("backpropagation", "反向传播")):
    check(f"专业词 {w}", got[w][0][0] == z and w in got_w)
check("已有的词加第二个意思", [x for x, _ in got["transformer"]] == ["变压器", "Transformer 模型"])
check("拼错的不进来", not {"teh", "adn", "untilled", "vetilator", "decimla", "woude"} & (got_w.keys() - words.keys()))
check("联想词里新加的都有释义", all(k in got for k in got_w.keys() - words.keys()))
check("释义里没有制表符和竖线", not any(c in s for v in got.values() for s, _ in v for c in "\t|"))
keep = zh.read_bytes(), en.read_bytes()
real, gz._pack = gz._pack, lambda kind, *a: (_ for _ in ()).throw(RuntimeError("x")) if kind == "wordlist" else real(kind, *a)
try:
    gz.build(zh, en, tmp / "none.tsv")
    check("第二张打不成：两张都不换", False)
except RuntimeError:
    check("第二张打不成：两张都不换", keep == (zh.read_bytes(), en.read_bytes()))
gz._pack = real
real_path, gb.installed_path, gb.MINE = gb.installed_path, lambda: tmp / "q" / "glossaries" / "glossary-en.qj", mine
r = gb.main([])
check("一次保存两个方向都生效", "英→中" in r.get("message", "") and gz.zh_path().exists() and gz.words_path().exists(), str(r)[:120])
gb.main(["--restore"])
check("恢复自带时全撤下", not gz.zh_path().exists() and not gz.words_path().exists() and not gb.installed_path().exists())
gb.installed_path = real_path
print("失败", bad)
sys.exit(bool(bad))
