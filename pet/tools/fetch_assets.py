"""下载锁定版本的动画，按 git blob 哈希校验。用法：python tools/fetch_assets.py"""
import hashlib, json, pathlib, sys, urllib.parse, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).parent.parent
OUT = ROOT / "assets" / "clips"; LOCK = ROOT / "assets" / "lock.json"
OUT.mkdir(parents=True, exist_ok=True)
REPO = "Bai-Cute/big-blue-fish-desktop-pet"; BASE = "code/BigBlueFish.Windows/assets/fish/"
WANT = ["待机呼吸休闲", "东张西望", "点击回应-傲娇生气", "点击回应-元气挥手", "点击回应-害羞惊讶",
        "点击回应-开心跃动", "点击回应-挠痒咯咯笑", "被鼠标拖拽悬空反馈"]
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "generic-client"}), timeout=120).read()
if LOCK.exists():
    lock = json.loads(LOCK.read_text("utf-8"))
else:
    sha = json.loads(get(f"https://api.github.com/repos/{REPO}/commits/HEAD"))["sha"]
    tree = json.loads(get(f"https://api.github.com/repos/{REPO}/git/trees/{sha}?recursive=1"))["tree"]
    blobs = {t["path"]: t["sha"] for t in tree}
    miss = [n for n in WANT if BASE + n + ".webm" not in blobs]
    if miss:
        print("缺", miss); print([p[len(BASE):] for p in blobs if p.startswith(BASE) and "compat" not in p]); sys.exit(1)
    lock = {"repo": REPO, "commit": sha, "files": {n: blobs[BASE + n + ".webm"] for n in WANT}}
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=1), "utf-8")
for n, want in lock["files"].items():
    f = OUT / (n + ".webm")
    data = f.read_bytes() if f.exists() else get(f"https://raw.githubusercontent.com/{REPO}/{lock['commit']}/" + urllib.parse.quote(BASE + n + ".webm"))
    if hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() != want: sys.exit(f"校验失败：{n}")
    f.write_bytes(data); print("OK", n, len(data))
