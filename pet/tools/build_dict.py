"""ecdict.csv → data/dict.db。用法：python tools/build_dict.py <ecdict.csv>"""
import csv, pathlib, re, sqlite3, sys
csv.field_size_limit(10**7)
out = pathlib.Path(__file__).parent.parent / "assets" / "dict.db"; out.unlink(missing_ok=True)
db = sqlite3.connect(out)
db.execute("create table w(word text primary key collate nocase, phonetic text, zh text, tag text, rank int, lemma text) without rowid")
def rows():
    for r in csv.DictReader(open(sys.argv[1], encoding="utf-8")):
        if not r["translation"]: continue
        lem = next((p[2:] for p in r["exchange"].split("/") if p.startswith("0:")), None)
        if lem is None:  # was 这类没标原形，但释义写着“be的过去式”
            m = re.match(r"([A-Za-z]+)的(?:过去|现在|第三|复数|比较|最高)", r["translation"])
            lem = m and m.group(1)
        ranks = [int(r[k]) for k in ("frq", "bnc") if r[k] and r[k] != "0"]
        yield r["word"], r["phonetic"], r["translation"].replace(chr(92) + "r", "").replace(chr(92) + "n", chr(10)), r["tag"], min(ranks, default=0), lem
db.executemany("insert or ignore into w values(?,?,?,?,?,?)", rows()); db.commit(); db.execute("vacuum")
print(db.execute("select count(*) from w").fetchone(), out.stat().st_size >> 20, "MB")
