"""接大肥鱼输入法发来的事件，把刚打的中文变成值得学的英文词。只在内存里，不落盘。"""
import ctypes
import json
import os
import re
import struct
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .paths import (
    CONTAINER_MAGICS,
    PIPE_PREFIX,
    bundled_glossary_en,
    bundled_glossary_zh,
    installed_glossary_zh,
)
from .text import Dictionary
from .words import KNOWN, Item, WordBook, has_cjk

MAX_LINE = 64 * 1024
GLOSSARY = bundled_glossary_en()
GLOSSARY_ZH = bundled_glossary_zh()
EASY = 1500  # 词频排在这之前的英文太常见，不值得冒泡（精简模式缺省值）
_STOP_SINGLE = set("的了在是我你他她它这那有不也就都和与把被给让向从到对为以而但却又还再很太真好大小多少上下中里外前后个只条件次年月日时分秒吗呢吧啊呀哦嗯哈啦嘛着过得地")

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_a = ctypes.WinDLL("advapi32", use_last_error=True)
_k.CreateNamedPipeW.restype = wintypes.HANDLE
_k.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR] + [wintypes.DWORD] * 6 + [ctypes.c_void_p]
_k.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_k.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
_k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k.LocalFree.argtypes = [ctypes.c_void_p]
_k.CloseHandle.argtypes = [wintypes.HANDLE]
_k.OpenThread.restype = wintypes.HANDLE
_k.CancelSynchronousIo.argtypes = [wintypes.HANDLE]
_k.GetCurrentProcess.restype = wintypes.HANDLE
_a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
_a.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
_a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]


class _SA(ctypes.Structure):
    _fields_ = [("len", wintypes.DWORD), ("sd", ctypes.c_void_p), ("inherit", wintypes.BOOL)]


def my_sid() -> str:
    token = wintypes.HANDLE()
    if not _a.OpenProcessToken(_k.GetCurrentProcess(), 8, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        buf, n = ctypes.create_string_buffer(256), wintypes.DWORD()
        if not _a.GetTokenInformation(token, 1, buf, 256, ctypes.byref(n)):
            raise ctypes.WinError(ctypes.get_last_error())
        s = ctypes.c_void_p()
        if not _a.ConvertSidToStringSidW(ctypes.c_void_p.from_buffer(buf), ctypes.byref(s)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.wstring_at(s.value)
        finally:
            _k.LocalFree(s)
    finally:
        _k.CloseHandle(token)


def pipe_name() -> str:
    return f"{PIPE_PREFIX}{my_sid()}"


class Listener(QObject):
    """命名管道的接收端：只许本人访问、拒绝网络来客、同名管道已被占就不开。"""
    event = Signal(dict)
    online = Signal(bool)

    def __init__(self, name: str | None = None):
        super().__init__()
        self.name = name or pipe_name()
        self.error, self.halt = "", False
        self.thread_ = threading.Thread(target=self._run, daemon=True, name="ime-events")
        self.thread_.start()

    def stop(self):
        """叫停接收线程：它多半阻塞在等连接或读管道上，要取消那个系统调用。"""
        self.halt = True
        h = _k.OpenThread(1, False, self.thread_.native_id)
        end = time.monotonic() + 2
        while self.thread_.is_alive() and time.monotonic() < end:
            if h:
                _k.CancelSynchronousIo(h)
            self.thread_.join(0.02)
        if h:
            _k.CloseHandle(h)

    def _run(self):
        try:
            sid, sd = my_sid(), ctypes.c_void_p()
            # 所有者写明是本人，Server 按它核对；只有本人一条权限
            if not _a.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    f"O:{sid}D:P(A;;GA;;;{sid})", 1, ctypes.byref(sd), None):
                raise ctypes.WinError(ctypes.get_last_error())
            sa = _SA(ctypes.sizeof(_SA), sd, False)
            # 只进、独占首个实例；字节流、拒绝远程
            pipe = _k.CreateNamedPipeW(self.name, 0x1 | 0x80000, 0x8, 1, 0, 65536, 0, ctypes.byref(sa))
            _k.LocalFree(sd)
            if pipe in (None, wintypes.HANDLE(-1).value):
                raise ctypes.WinError(ctypes.get_last_error())
        except OSError as e:
            self.error = f"收不到输入法的消息（{e.winerror}）"
            return
        buf, n = ctypes.create_string_buffer(16384), wintypes.DWORD()
        while not self.halt:
            if not _k.ConnectNamedPipe(pipe, None) and ctypes.get_last_error() != 535:
                _k.DisconnectNamedPipe(pipe)
                if not self.halt:
                    time.sleep(0.2)
                continue
            if self.halt:
                break
            self.online.emit(True)
            rest = b""
            while not self.halt and _k.ReadFile(pipe, buf, len(buf), ctypes.byref(n), None) and n.value:
                *lines, rest = (rest + buf.raw[:n.value]).split(b"\n")
                for line in lines:
                    if (e := parse(line)) is not None:
                        self.event.emit(e)
                if len(rest) > MAX_LINE:
                    break
            _k.DisconnectNamedPipe(pipe)
            if not self.halt:
                self.online.emit(False)
        _k.CloseHandle(pipe)


def parse(line: bytes) -> dict | None:
    """只认这几种、字段类型都对的；别的一律丢。"""
    try:
        v = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(v, dict):
        return None
    ok = {"commit": isinstance(v.get("text"), str) and isinstance(v.get("sentence"), bool) and len(v.get("text") or "") <= 2000,
          "word": isinstance(v.get("text"), str) and re.fullmatch(r"[A-Za-z'-]{1,40}", v["text"]) is not None,
          "typing": isinstance(v.get("on"), bool), "mode": isinstance(v.get("english"), bool)}
    return v if isinstance(v.get("t"), str) and ok.get(v["t"]) else None


def zh_path() -> Path:
    """英→中释义表，和输入法一样：合并/下载的优先。"""
    p = installed_glossary_zh()
    return p if p.exists() else GLOSSARY_ZH


class Glossary:
    """大肥鱼输入法的汉英/英汉释义表，只读。整个读进内存，不映射文件，免得更新时换不掉。"""

    def __init__(self, path: Path = GLOSSARY):
        b = path.read_bytes()
        if b[:8] not in CONTAINER_MAGICS or struct.unpack_from("<H", b, 8)[0] != 1:
            raise ValueError("释义表格式不认识")
        sec = {}
        for i in range(struct.unpack_from("<H", b, 12)[0]):
            tag, _, off, size = struct.unpack_from("<4sIQQ", b, 32 + 24 * i)
            if off + size > len(b):
                raise ValueError("释义表不完整")
            sec[tag] = (off, size)
        self.b, self.text = b, sec[b"TEXT"][0]
        self.ent, size = sec[b"ENTR"]
        self.sens = sec[b"SENS"][0]
        self.n = size // 12

    def _key(self, i):
        start, _, n, _ = struct.unpack_from("<IIHH", self.b, self.ent + 12 * i)
        return self.b[self.text + start:self.text + start + n]

    def get(self, word: str) -> list[tuple[str, str]]:
        """[(英文, 词性)]；条目按 UTF-8 字节序排好，二分。"""
        k, lo, hi = word.encode("utf-8"), 0, self.n
        while lo < hi:
            mid = (lo + hi) // 2
            if self._key(mid) < k:
                lo = mid + 1
            else:
                hi = mid
        if lo >= self.n or self._key(lo) != k:
            return []
        _, first, _, count = struct.unpack_from("<IIHH", self.b, self.ent + 12 * lo)
        out = []
        for j in range(first, first + count):
            t, _, p, tl, _, pl, _ = struct.unpack_from("<IIIHHHH", self.b, self.sens + 20 * j)
            out.append((self.b[self.text + t:self.text + t + tl].decode("utf-8"),
                        self.b[self.text + p:self.text + p + pl].decode("utf-8")))
        return out

    def split(self, text: str) -> list[str]:
        """按释义表切词：词数最少的切法，同样多时取最长词更长的。"""
        out = []
        for run in _runs(text[:400]):
            n = len(run)
            best = [(0, 0, 0)] + [None] * n  # (代价, -最长平方和, 上一处)
            for j in range(1, n + 1):
                for i in range(max(0, j - 8), j):
                    w = run[i:j]
                    if len(w) > 1 and not self.get(w):
                        continue
                    cost = (best[i][0] + (1 if len(w) > 1 else 1.1), best[i][1] - len(w) ** 2, i)
                    if best[j] is None or cost[:2] < best[j][:2]:
                        best[j] = cost
            words, j = [], n
            while j:
                i = best[j][2]
                words.append(run[i:j])
                j = i
            out += reversed(words)
        return out


def _runs(text: str):
    run = ""
    for c in text + " ":
        if "\u3400" <= c <= "\u9fff":
            run += c
        elif run:
            yield run
            run = ""


class Picker:
    """从刚打的内容里挑最多 3 个值得看一眼的词。"""

    def __init__(self, glossary: Glossary, d: Dictionary, book: WordBook | None):
        self.g, self.d, self.book = glossary, d, book
        self.zh: Glossary | None = None  # 英→中，英文模式打的词用
        self.seen: dict[str, float] = {}
        self.muted: set[tuple[str, str]] = set()  # 用户点“不感兴趣”屏蔽的 (英文小写, 中文义)

    def english(self, text: str) -> Item | None:
        """英文模式打的词：释义用候选窗里那一条；变形的意思与原形相同就收原形。"""
        if self.zh is None:
            return None
        w = text if self.zh.get(text) else text.lower()
        senses = self.zh.get(w)
        if not senses or not has_cjk(senses[0][0]):
            return None
        zh, pos = senses[0]
        e = self.d.look(w)
        if e and e.word.lower() != w.lower():
            lemma = self.zh.get(e.word.lower())
            if lemma and lemma[0][0] == zh:
                w, pos = e.word.lower(), lemma[0][1]
        return Item(w, zh, pos, e.phonetic if e and e.word.lower() == w.lower() else "")

    def pick(self, commits: list[tuple[str, bool | None]], now: float, limit=3,
             easy: int = EASY, cooldown: float = 600, allow_single: bool = False) -> list[tuple[Item, str]]:
        """返回 [(条目, 所在的中文句子)]。冷却期内冒过的不再冒；已认识的不冒；在学的优先，其次最近刚打的。"""
        self.seen = {k: t for k, t in self.seen.items() if now - t < cooldown}
        found: dict[str, tuple[int, int, Item, str]] = {}
        order = 0
        for text, sentence in commits:
            if sentence is None:
                item = self.english(text)
                if item is None or item.word in self.seen or (item.word.lower(), item.zh) in self.muted:
                    continue
                old = self.book.find(item.word, item.zh) if self.book else None
                e = self.d.look(item.word)
                if not (old and old.state == KNOWN) and (old or easy <= 0 or not e or not 0 < e.rank <= easy):
                    order += 1
                    found[item.word] = (0 if old else 1, -order, item, "")
                continue
            words = self.g.split(text) if sentence or len(text) > 4 else [text]
            if len(words) == 1 and not self.g.get(words[0]):
                words = self.g.split(text)
            for w in words:
                if (len(w) < 2 and (not allow_single or w in _STOP_SINGLE)) or w in self.seen or not has_cjk(w):
                    continue
                for en, pos in self.g.get(w)[:1]:
                    if (en.lower(), w) in self.muted:
                        continue
                    old = self.book.find(en, w) if self.book else None
                    if old and old.state == KNOWN:
                        continue
                    e = self.d.look(en)
                    if not old and easy > 0 and " " not in en and e and 0 < e.rank <= easy:
                        continue
                    ph = e.phonetic if e and e.word.lower() == en.lower() else ""
                    order += 1
                    found[w] = (0 if old else 1, -order, Item(en, w, pos, ph), text if sentence else "")
        top = sorted(found.items(), key=lambda kv: (kv[1][0], kv[1][1]))[:limit]
        for w, _ in top:
            self.seen[w] = now
        return [(item, sent) for _, (_, _, item, sent) in top]

    def words(self, commits: list[tuple[str, bool | None]], limit=6) -> list[tuple[Item, str]]:
        """用户主动要收藏时列出刚打的词：不管常不常见、认不认识；单字只在单独打它时才算。"""
        out: dict[str, tuple[Item, str]] = {}
        for text, sentence in commits:
            if sentence is None:
                if item := self.english(text):
                    out[item.word] = item, ""
                continue
            whole = not sentence and bool(self.g.get(text))
            for w in [text] if whole else self.g.split(text):
                if w in out or not has_cjk(w) or (len(w) < 2 and not (whole and len(commits) == 1)):
                    continue
                for en, pos in self.g.get(w)[:1]:
                    e = self.d.look(en)
                    ph = e.phonetic if e and e.word.lower() == en.lower() else ""
                    out[w] = Item(en, w, pos, ph), "" if whole else text
        return list(out.values())[:limit]
