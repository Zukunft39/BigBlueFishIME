"""翻译面板：原文、词典、译文。词典当场出，译文后补。"""
import threading

from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QVBoxLayout, QWidget)

from . import engines
from .text import MAX_CHARS, Dictionary, clean, is_chinese, is_word
from .words import KNOWN, learning_points, sentence_with, split_senses

ENGINES = {"local": "本地", "deepseek": "DeepSeek"}
STYLE = """
QWidget#card { background: palette(window); border: 1px solid palette(mid); border-radius: 10px; }
QPlainTextEdit { border: none; background: transparent; }
QPlainTextEdit#src { background: palette(base); border-radius: 6px; padding: 4px; }
QPushButton { padding: 3px 12px; border: 1px solid palette(mid); border-radius: 6px; background: palette(button); }
QPushButton:checked { background: #2f6fde; color: white; border-color: #2f6fde; }
QPushButton:disabled { color: palette(mid); }
"""


class Job(QObject):
    """一次翻译。界面只认最新的那个，旧的来了也不理。"""
    piece = Signal(object, str)
    ended = Signal(object, str)

    def __init__(self, text, engine, server, key):
        super().__init__()
        self.text, self.engine, self.server, self.key = text, engine, server, key
        self.cancelled, self.resp = False, None

    def start(self):
        self.thread_ = threading.Thread(target=self._run, daemon=True, name="translate")
        self.thread_.start()

    def _run(self):
        error = ""
        try:
            it = (self.server.translate(self.text) if self.engine == "local"
                  else engines.deepseek(self.text, self.key, opened=self._opened))
            for s in it:
                if self.cancelled:
                    return
                self.piece.emit(self, s)
        except engines.EngineError as e:
            error = str(e)
        except Exception as e:
            error = f"出错了（{type(e).__name__}）"
        if not self.cancelled:
            self.ended.emit(self, error)

    def _opened(self, resp):
        self.resp = resp

    def cancel(self):
        self.cancelled = True


class WordList(QScrollArea):
    """一行一个义项，前面的星点一下收藏，再点一下取消。"""
    toggled = Signal(object)

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QScrollArea, QWidget#rows { background: transparent; } QPushButton { border: none; padding: 0 4px; "
                           "background: transparent; font-size: 16px; color: #e8a33d; }")
        self.head, self.items, self.lines, self.stars = "", [], [], []

    def fill(self, head, items, book):
        self.head, self.items, self.lines, self.stars = head, list(items), [], []
        body = QWidget(objectName="rows")
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 2, 0, 2)
        box.setSpacing(1)
        if head:
            box.addWidget(_plain(head))
            self.lines.append(head)
        for it in self.items:
            name = "" if head else it.word + (f"（{it.seen}）" if it.seen and it.seen.lower() != it.word.lower() else "") + "  "
            line = name + f"{it.pos} {it.zh}".strip() + (f"　{it.note}" if it.note else "") + ("　〔AI〕" if it.ai else "")
            star = QPushButton(focusPolicy=Qt.FocusPolicy.NoFocus)
            star.setFixedWidth(28)
            star.clicked.connect(lambda _=False, it=it: self.toggled.emit(it))
            row = QHBoxLayout()
            row.addWidget(star)
            row.addWidget(_plain(line), 1)
            box.addLayout(row)
            self.stars.append(star)
            self.lines.append(line)
        box.addStretch(1)
        self.setWidget(body)
        self.sync(book)
        self.setVisible(bool(self.lines))
        self.setFixedHeight(min(body.sizeHint().height() + 4, 190))

    def sync(self, book):
        for it, star in zip(self.items, self.stars):
            on = book is not None and book.find(it.word, it.zh) is not None
            star.setText("★" if on else "☆")
            star.setEnabled(book is not None)

    def toPlainText(self):
        return "\n".join(self.lines)


def _plain(text):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    return w


class Panel(QWidget):
    collected = Signal()
    changed = Signal()
    started = Signal()
    finished = Signal(str)  # ok / error / cancel

    def __init__(self, cfg: dict, save, book=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.cfg, self.save_cfg, self.book = cfg, save, book
        self.session, self.done_text = [], ""  # 这段原文里收藏了哪些、译文（译完才有）
        self.cache: dict[tuple[str, str], str] = {}  # 本次运行内的翻译缓存，避免重复请求
        self.server, self.dict = engines.LocalServer(), Dictionary()
        self.job: Job | None = None
        self.jobs: list[Job] = []  # 线程没结束前留着引用，免得对象在别的线程里被销毁
        self.pinned = False
        self.grip: QPoint | None = None
        self._moved = False
        card = QWidget(self, objectName="card")
        card.setStyleSheet(STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        box = QVBoxLayout(card)
        box.setContentsMargins(12, 10, 12, 10)

        top = QHBoxLayout()
        group = QButtonGroup(self)
        self.buttons = {}
        for k, name in ENGINES.items():
            b = QPushButton(name, checkable=True, checked=k == self.engine, focusPolicy=Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, k=k: self.set_engine(k))
            group.addButton(b)
            top.addWidget(b)
            self.buttons[k] = b
        self.where = QLabel()
        top.addWidget(self.where, 1)
        pin = QPushButton("固定", checkable=True, focusPolicy=Qt.FocusPolicy.NoFocus)
        pin.toggled.connect(lambda on: setattr(self, "pinned", on))
        close = QPushButton("✕", focusPolicy=Qt.FocusPolicy.NoFocus)
        close.clicked.connect(self.dismiss)
        top.addWidget(pin)
        top.addWidget(close)
        box.addLayout(top)

        self.src = QPlainTextEdit(objectName="src", placeholderText="粘贴英文或中文，按回车翻译（Shift+回车换行）")
        self.src.setFixedHeight(84)
        self.src.installEventFilter(self)
        self.src.textChanged.connect(self._edited)
        self.words = WordList()
        self.words.toggled.connect(self.toggle)
        self.out = QPlainTextEdit(readOnly=True)
        self.status = QLabel()
        self.status.setWordWrap(True)
        for w in (self.src, self.words, self.out, self.status):
            box.addWidget(w)
        box.setStretchFactor(self.out, 1)
        row = QHBoxLayout()
        self.go = QPushButton("翻译", clicked=self.submit)
        self.copy = QPushButton("复制译文", clicked=self._copy)
        row.addWidget(self.go)
        row.addWidget(self.copy)
        row.addStretch(1)
        row.addWidget(QLabel("Alt+数字 收藏　Ctrl+Enter 复制　Esc 收起"))
        row.addWidget(QSizeGrip(self))
        box.addLayout(row)
        QShortcut(QKeySequence("Esc"), self, self.dismiss)
        QShortcut(QKeySequence("Ctrl+Return"), self, self._copy)
        QShortcut(QKeySequence("Ctrl+Enter"), self, self._copy)
        for i in range(9):
            QShortcut(QKeySequence(f"Alt+{i + 1}"), self, lambda i=i: self._star_index(i))
        sz = self.cfg.get("panel_size")
        if isinstance(sz, list) and len(sz) == 2 and all(isinstance(v, int) for v in sz):
            self.resize(max(360, min(sz[0], 1000)), max(320, min(sz[1], 900)))
        else:
            self.resize(460, 440)
        self._show_where()
        self.words.hide()

    @property
    def engine(self) -> str:
        return self.cfg.get("engine") if self.cfg.get("engine") in ENGINES else "local"

    def set_engine(self, k: str):
        self.cfg["engine"] = k
        self.save_cfg()
        self.buttons[k].setChecked(True)
        self._cancel()
        self.out.clear()
        self._show_where()
        self._hint()

    def _show_where(self):
        self.where.setText("  内容不出本机" if self.engine == "local" else "  内容会发给 DeepSeek")

    def _hint(self):
        if self.src.toPlainText().strip():
            self.status.setText("按回车翻译" if self.engine == "local" else "按回车才会发送给 DeepSeek")
        else:
            self.status.setText("")

    # ---- 打开 ----
    def open_with(self, text: str, anchor: QRect, auto: bool):
        """`auto`：用户明确选中或拖来的，本地引擎直接译；DeepSeek 一律等回车。"""
        self._cancel()
        self.out.clear()
        self.src.setPlainText(clean(text[:MAX_CHARS * 2], self.dict)[:MAX_CHARS])
        self._place(anchor)
        self.show()
        self.raise_()
        self.activateWindow()
        self.src.setFocus()
        self.src.selectAll()
        if len(text) > MAX_CHARS:
            self.status.setText(f"内容太长，只取了前 {MAX_CHARS} 个字符")
        elif auto and self.engine == "local" and self.src.toPlainText().strip():
            self.submit()

    def _place(self, anchor: QRect):
        p = self.cfg.get("panel_pos")
        if isinstance(p, list) and len(p) == 2 and all(isinstance(v, int) for v in p):
            s = QGuiApplication.screenAt(QPoint(p[0] + self.width() // 2, p[1] + self.height() // 2))
            if s is not None:
                a = s.availableGeometry()
                x = max(a.left(), min(p[0], a.right() - self.width()))
                y = max(a.top(), min(p[1], a.bottom() - self.height()))
                self.move(x, y)
                return
        s = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        a = s.availableGeometry()
        x = anchor.left() - self.width() - 8
        if x < a.left():
            x = anchor.right() + 8
        x = max(a.left(), min(x, a.right() - self.width()))
        y = max(a.top(), min(anchor.bottom() - self.height(), a.bottom() - self.height()))
        self.move(x, y)

    def _rank_items(self, items):
        """难词按单词本排序：学习中排前，已认识的不列。"""
        if self.book is None:
            return items
        kept = []
        for it in items:
            old = self.book.find(it.word, it.zh)
            if old and old.state == KNOWN:
                continue
            kept.append((0 if old else 1, it))
        kept.sort(key=lambda x: x[0])
        return [it for _, it in kept]

    def _edited(self):
        text = self.src.toPlainText().strip()
        self._cancel()
        items, head = [], ""
        self.session, self.done_text = [], ""
        if text and not is_chinese(text):
            e = self.dict.look(text) if is_word(text) else None
            if e:
                head = f"{e.word}" + (f"（{e.seen}）" if e.seen.lower() != e.word.lower() else "") + (
                    f"  /{e.phonetic}/" if e.phonetic else "")
                items = split_senses(e)
            else:
                items = self._rank_items([split_senses(w)[0] for w in self.dict.hard_words(text) if split_senses(w)])
        self.words.fill(head, items, self.book)
        self._hint()

    # ---- 翻译 ----
    def submit(self):
        text = self.src.toPlainText().strip()[:MAX_CHARS]
        if not text:
            return
        self._cancel()
        self.out.clear()
        cached = self.cache.get((self.engine, text))
        if cached is not None:
            self.out.setPlainText(cached)
            self.status.setText("已从本次缓存读取（未重新请求）")
            self._translated(text)
            self.finished.emit("ok")
            return
        self.job = Job(text, self.engine, self.server, engines.load_key() if self.engine == "deepseek" else "")
        self.job.piece.connect(self._piece)
        self.job.ended.connect(self._ended)
        self.status.setText("翻译中…" if self.engine == "deepseek" or self.server.proc else "正在启动本地翻译…")
        self.started.emit()
        self.job.start()
        self.jobs = [j for j in self.jobs if j.thread_.is_alive()] + [self.job]

    def _piece(self, job, s):
        if job is not self.job:
            return
        c = self.out.textCursor()
        c.movePosition(c.MoveOperation.End)
        c.insertText(s)
        self.status.setText("翻译中…")

    def _ended(self, job, error):
        if job is not self.job:
            return
        self.job = None
        self.status.setText(error or ("译文来自本地模型，专业术语可能不准" if job.engine == "local" else "译文由 AI 生成，可能有误"))
        if not error:
            raw = self.out.toPlainText()
            if raw.strip():
                if len(self.cache) >= 64:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[(job.engine, job.text)] = raw
            self._translated(job.text)
        self.finished.emit("error" if error else "ok")

    # ---- 收藏 ----
    def _translated(self, src: str):
        """译完：补上学习点（并从译文框里去掉重复的学习点段落）；中文原文则从英文译文里挑词；补例句译文。"""
        raw = self.out.toPlainText()
        head, sep, tail = raw.partition("— 学习点 —")
        self.done_text = head.strip()
        points = learning_points(raw)
        if sep:
            struct_lines = [ln.strip() for ln in tail.splitlines() if ln.strip().startswith(("结构：", "结构:"))]
            shown = self.done_text + ("\n\n" + "\n".join(struct_lines) if struct_lines else "")
            self.out.setPlainText(shown)
        names = {p.word.lower() for p in points}
        if is_chinese(src):
            rest = self._rank_items([split_senses(e)[0] for e in self.dict.hard_words(self.done_text) if split_senses(e)])
        else:
            rest = [] if is_word(src) else self.words.items
            if is_word(src):
                points, rest = [p for p in points], self.words.items
        items = points + [i for i in rest if i.word.lower() not in names or self._has(i)]
        if [(i.word, i.zh) for i in items] != [(i.word, i.zh) for i in self.words.items]:
            self.words.fill("" if points else self.words.head, items, self.book)
        for wid in self.session:
            w = self.book.get(wid) if self.book else None
            if w and w.example and not w.example_zh:
                self.book.edit(wid, example_zh=self._zh_for(w.example))

    def _has(self, it) -> bool:
        return self.book is not None and self.book.find(it.word, it.zh) is not None

    def _zh_for(self, sentence: str) -> str:
        """只有整段就是这一句时，译文才对得上。"""
        src = " ".join(self.src.toPlainText().split())
        return self.done_text if sentence and sentence == src else ""

    def _example(self, it) -> tuple[str, str, str]:
        src = self.src.toPlainText().strip()
        if is_chinese(src):
            ex = sentence_with(self.done_text, it.seen or it.word)
            return "写句", ex, (src if ex and " ".join(self.done_text.split()) == ex else "")
        if is_word(src):
            return "文献", "", ""
        ex = sentence_with(src, it.seen or it.word)
        return "文献", ex, self._zh_for(ex)

    def toggle(self, it):
        if self.book is None:
            return
        old = self.book.find(it.word, it.zh)
        if old is None:
            source, ex, ex_zh = self._example(it)
            if not self.cfg.get("examples", True):
                ex = ex_zh = ""
            w = self.book.add(it.word, it.zh, it.pos, it.phonetic, it.note, source, ex, ex_zh)
            if w:
                self.session.append(w.id)
                self.status.setText(f"已收藏 {w.word}，明天开始复习")
                self.collected.emit()
        elif old.reviews:
            self.status.setText("这个词已有复习记录，要删请到单词本里删")
        else:
            self.book.delete(old.id)
            self.status.setText(f"已取消收藏 {old.word}")
        self.words.sync(self.book)
        self.changed.emit()

    def _cancel(self):
        if self.job:
            self.job.cancel()
            self.job = None
            self.finished.emit("cancel")

    def _star_index(self, idx: int):
        if 0 <= idx < len(self.words.items):
            self.toggle(self.words.items[idx])

    def _copy(self):
        t = self.done_text or self.out.toPlainText().split("— 学习点 —")[0].strip()
        if t:
            QGuiApplication.clipboard().setText(t)
            self.status.setText("已复制")

    def dismiss(self):
        self._cancel()
        if self.isVisible():
            sz = [self.width(), self.height()]
            if self.cfg.get("panel_size") != sz:
                self.cfg["panel_size"] = sz
                self.save_cfg()
        self.hide()

    # ---- 交互 ----
    def eventFilter(self, obj, e):
        if obj is self.src and e.type() == e.Type.KeyPress and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self._copy()
                return True
            if not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.submit()
                return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e):
        if not self.src.hasFocus() and not e.modifiers() and Qt.Key.Key_1 <= e.key() <= Qt.Key.Key_9:
            self._star_index(e.key() - Qt.Key.Key_1)
            return
        super().keyPressEvent(e)

    def changeEvent(self, e):
        if e.type() == e.Type.ActivationChange and not self.isActiveWindow() and not self.pinned and self.isVisible():
            # 输入法候选窗、右键菜单不抢激活，不会误收
            self.dismiss()
        super().changeEvent(e)

    def mousePressEvent(self, e):
        self.grip = e.globalPosition().toPoint() - self.pos()
        self._moved = False

    def mouseMoveEvent(self, e):
        if self.grip is not None:
            self._moved = True
            self.move(e.globalPosition().toPoint() - self.grip)

    def mouseReleaseEvent(self, _):
        if self.grip is not None and self._moved:
            self.cfg["panel_pos"] = [self.x(), self.y()]
            self.save_cfg()
        self.grip = None
        self._moved = False


def edit_settings(parent=None):
    d = QDialog(parent)
    d.setWindowTitle("翻译设置")
    box = QVBoxLayout(d)
    box.addWidget(QLabel("DeepSeek API 密钥（存进 Windows 凭据管理器，不写入文件）"))
    edit = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
    edit.setPlaceholderText("已保存，留空则不改" if engines.load_key() else "sk-…")
    box.addWidget(edit)
    clear = QPushButton("删除已保存的密钥")
    clear.clicked.connect(lambda: (engines.save_key(""), edit.setPlaceholderText("已删除")))
    box.addWidget(clear)
    ok = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    ok.accepted.connect(d.accept)
    ok.rejected.connect(d.reject)
    box.addWidget(ok)
    d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    if d.exec() and edit.text().strip():
        engines.save_key(edit.text().strip())

