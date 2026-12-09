"""单词本窗口与复习窗口。"""
import html
import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .words import FORGOT, GOOD, KNOWN, LEARNING, VAGUE, Word, WordBook, has_cjk

FILTERS = ["全部", "待复习", LEARNING, KNOWN]
HEAD = ["英文", "中文", "例句", "状态", "下次复习", "来源"]


def plain(text="") -> QLabel:
    """内容来自文献或 AI，一律按纯文本显示。"""
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    return w


class EditDialog(QDialog):
    def __init__(self, book: WordBook, w: Word | None, parent=None):
        super().__init__(parent)
        self.book, self.w = book, w
        self.setWindowTitle("编辑" if w else "手动添加")
        form = QFormLayout(self)
        g = lambda n: getattr(w, n) if w else ""
        self.f = {n: QLineEdit(g(n)) for n in ("word", "pos", "zh", "note")}
        for n in ("example", "example_zh"):
            self.f[n] = QPlainTextEdit(g(n))
            self.f[n].setFixedHeight(64)
            self.f[n].setTabChangesFocus(True)
        for n, label in (("word", "英文"), ("pos", "词性"), ("zh", "中文"), ("note", "说明"),
                         ("example", "例句"), ("example_zh", "例句译文")):
            form.addRow(label, self.f[n])
        self.msg = plain()
        form.addRow(self.msg)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        box.accepted.connect(self.save)
        box.rejected.connect(self.reject)
        form.addRow(box)
        self.resize(460, 0)

    def save(self):
        v = {n: (x.text() if isinstance(x, QLineEdit) else x.toPlainText()).strip() for n, x in self.f.items()}
        if not v["word"] or not v["zh"]:
            return self.msg.setText("英文和中文都要填")
        if self.w:
            ok = self.book.edit(self.w.id, **v)
        else:
            ok = self.book.find(v["word"], v["zh"]) is None and self.book.add(**v, source="手动") is not None
        if ok:
            self.accept()
        else:
            self.msg.setText("单词本里已经有这个词的同一个意思了")


class BookWindow(QWidget):
    changed = Signal()
    review = Signal()

    def __init__(self, book: WordBook, cfg: dict, save):
        super().__init__()
        self.book, self.cfg, self.deleted = book, cfg, []
        self.setWindowTitle("大肥鱼输入法 · 单词本")
        box = QVBoxLayout(self)
        top = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItems(FILTERS)
        self.filter.currentIndexChanged.connect(self.refresh)
        self.search = QLineEdit(placeholderText="搜索英文、中文、例句", clearButtonEnabled=True)
        self.search.textChanged.connect(self.refresh)
        self.go = QPushButton("开始复习", clicked=self.review.emit)
        top.addWidget(self.filter)
        top.addWidget(self.search, 1)
        top.addWidget(self.go)
        box.addLayout(top)
        self.table = QTableWidget(0, len(HEAD))
        self.table.setHorizontalHeaderLabels(HEAD)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        h = self.table.horizontalHeader()
        for i, w in enumerate((130, 200, 0, 64, 92, 56)):
            if w:
                self.table.setColumnWidth(i, w)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self.edit)
        box.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, fn in (("添加", self.add), ("编辑", self.edit), ("标为认识", lambda: self.mark(KNOWN)),
                         ("改回学习中", lambda: self.mark(LEARNING)), ("删除", self.delete), ("撤销删除", self.undo)):
            b = QPushButton(text, clicked=lambda _=False, fn=fn: fn())
            row.addWidget(b)
            if text == "撤销删除":
                self.undo_button = b
        row.addStretch(1)
        row.addWidget(QPushButton("导出表格", clicked=lambda: self.export("csv")))
        row.addWidget(QPushButton("导出 Anki", clicked=lambda: self.export("txt")))
        box.addLayout(row)
        last = QHBoxLayout()
        self.info = plain()
        last.addWidget(self.info, 1)
        keep = QCheckBox("收藏时保存例句")
        keep.setChecked(bool(cfg.get("examples", True)))
        keep.toggled.connect(lambda on: (cfg.__setitem__("examples", on), save()))
        last.addWidget(keep)
        last.addWidget(QPushButton("删除全部例句", clicked=self.drop_examples))
        box.addLayout(last)
        QShortcut(QKeySequence("Delete"), self.table, self.delete, context=Qt.ShortcutContext.WidgetShortcut)
        self.resize(900, 520)

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    def refresh(self):
        f = self.filter.currentText()
        self.shown = self.book.rows(f if f in (LEARNING, KNOWN) else "", self.search.text(), f == "待复习")
        self.table.setRowCount(len(self.shown))
        today = self.book.today().isoformat()
        for i, w in enumerate(self.shown):
            for j, t in enumerate((w.word, f"{w.pos} {w.zh}".strip(), w.example,
                                   w.state, "今天" if w.due <= today else w.due, w.source)):
                item = QTableWidgetItem(t)
                if j in (1, 2):
                    item.setToolTip(html.escape("\n".join(x for x in (t, w.example_zh if j == 2 else w.note) if x)))
                self.table.setItem(i, j, item)
        n = self.book.due_count()
        self.go.setText(f"开始复习（{n}）")
        self.go.setEnabled(n > 0)
        self.undo_button.setEnabled(bool(self.deleted))
        self.info.setText(f"共 {self.book.count()} 条，当前显示 {len(self.shown)} 条")

    def picked(self) -> list[Word]:
        return [self.shown[i] for i in sorted({x.row() for x in self.table.selectedIndexes()}) if i < len(self.shown)]

    def _done(self):
        self.refresh()
        self.changed.emit()

    def add(self):
        if EditDialog(self.book, None, self).exec():
            self._done()

    def edit(self, *_):
        if p := self.picked():
            if EditDialog(self.book, p[0], self).exec():
                self._done()

    def mark(self, state):
        for w in self.picked():
            if w.state != state:
                self.book.set_state(w.id, state)
        self._done()

    def delete(self):
        if p := self.picked():
            self.deleted = p
            for w in p:
                self.book.delete(w.id)
            self._done()
            self.info.setText(f"已删除 {len(p)} 条，可以点“撤销删除”")

    def undo(self):
        for w in self.deleted:
            if self.book.find(w.word, w.zh) is None:  # 删完又收藏了同一条，就不覆盖新的
                self.book.restore(w)
        self.deleted = []
        self._done()

    def drop_examples(self):
        if QMessageBox.question(self, "删除全部例句", "删除单词本里的全部例句和译文？单词和复习进度保留，例句不能恢复。\n"
                                "（data\\backup 里的旧备份仍含例句）") == QMessageBox.StandardButton.Yes:
            self.book.drop_examples()
            self._done()

    def export(self, ext, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "导出", f"单词本.{ext}", f"*.{ext}")
        if not path:
            return
        try:
            Path(path).write_text(self.book.to_csv() if ext == "csv" else self.book.to_anki(), "utf-8", newline="")
            self.info.setText(f"已导出到 {path}")
        except OSError as e:
            self.info.setText(f"导出失败：{e.strerror}")


def mark_word(sentence: str, word: str) -> str:
    """句中的词加粗，其余转义。词形变化按词干前缀粗略匹配。"""
    stem = word[:max(4, len(word) - 2)] if len(word) > 4 else word
    m = re.search(r"(?<![A-Za-z])" + re.escape(stem) + r"[A-Za-z]*", sentence, re.I)
    if not m:
        return html.escape(sentence)
    return f"{html.escape(sentence[:m.start()])}<b>{html.escape(m.group())}</b>{html.escape(sentence[m.end():])}"


def card(w: Word) -> tuple[str, str, str]:
    """返回 (提示语, 正面, 背面)，都是转义过的 HTML。"""
    e = html.escape
    sense = e(f"{w.pos} {w.zh}".strip())
    back = [f"<b>{e(w.word)}</b>" + (f"　/{e(w.phonetic)}/" if w.phonetic else ""), sense, e(w.note)]
    write = w.source in ("写句", "打字")
    if write and has_cjk(w.example_zh):
        ask, front, extra = "想一想英文怎么说", e(w.example_zh) + f"<br><br>{sense}", mark_word(w.example, w.word)
    elif not write and w.example and not has_cjk(w.example):
        ask, front, extra = "加粗的词是什么意思", mark_word(w.example, w.word), e(w.example_zh)
    else:
        ask, front, extra = "想一想英文怎么说", sense, ""
    return ask, front, "<br>".join(x for x in [*back, extra] if x)


class ReviewWindow(QWidget):
    graded = Signal(int, bool)  # 打分、是否刚掌握
    closed = Signal()

    def __init__(self, book: WordBook):
        super().__init__()
        self.book = book
        self.setWindowTitle("大肥鱼输入法 · 复习")
        box = QVBoxLayout(self)
        self.head, self.ask = plain(), plain()
        self.front, self.back = QLabel(), QLabel()
        for x in (self.front, self.back):
            x.setTextFormat(Qt.TextFormat.RichText)
            x.setWordWrap(True)
            x.setAlignment(Qt.AlignmentFlag.AlignCenter)
            x.setStyleSheet("font-size: 17px;")
        for x in (self.head, self.ask):
            x.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.head)
        box.addWidget(self.ask)
        box.addWidget(self.front, 2)
        box.addWidget(self.back, 3)
        row = QHBoxLayout()
        self.show_b = QPushButton("看答案（空格）", clicked=self.reveal)
        self.grades = {g: QPushButton(t, clicked=lambda _=False, g=g: self.grade(g))
                       for g, t in ((FORGOT, "1 忘了"), (VAGUE, "2 模糊"), (GOOD, "3 记得"))}
        for b in (self.show_b, *self.grades.values()):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)
        box.addLayout(row)
        self.tip = plain("空格看答案　1 忘了　2 模糊　3 记得　Backspace 撤销　Esc 结束")
        self.tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.tip)
        self.resize(560, 400)

    def begin(self):
        self.queue = [(w.id, True) for w in self.book.due()]  # (编号, 是否计分)
        self.total, self.history, self.mastered = len(self.queue), [], 0
        self.next()
        self.show()
        self.raise_()
        self.activateWindow()

    def next(self):
        self.word = None
        while self.queue and self.word is None:  # 复习途中在单词本里删掉的跳过
            self.word = self.book.get(self.queue[0][0])
            if self.word is None:
                self.queue.pop(0)
        self.open = False
        on = self.word is not None
        self.show_b.setVisible(on)
        for b in self.grades.values():
            b.setVisible(False)
        self.back.setText("")
        if not on:
            left = self.book.due_count()
            self.head.setText("这一组完成了" if self.total else "今天没有要复习的词")
            self.ask.setText("")
            self.front.setText(f"新掌握 {self.mastered} 个" if self.mastered else "")
            self.back.setText(f"还有 {left} 个，按空格再来一组" if left else "按 Esc 关闭")
            return
        again = "" if self.queue[0][1] else "（再看一遍，不计分）"
        self.head.setText(f"还剩 {len(self.queue)} 张{again}")
        ask, front, self.answer = card(self.word)
        self.ask.setText(ask)
        self.front.setText(front)

    def reveal(self):
        if self.word and not self.open:
            self.open = True
            self.back.setText(self.answer)
            self.show_b.hide()
            for b in self.grades.values():
                b.show()

    def grade(self, g):
        if not (self.word and self.open):
            return
        before = self.book.get(self.word.id)
        if before is None:
            return self.next()
        snapshot = list(self.queue)
        wid, counted = self.queue.pop(0)
        done = False
        if counted:
            _, done = self.book.review(wid, g)
            self.mastered += done
        if g == FORGOT:
            self.queue.append((wid, False))
        self.history.append((before, snapshot, done))
        self.next()
        self.graded.emit(g, done)

    def undo(self):
        if not self.history:
            return
        before, self.queue, done = self.history.pop()
        if self.book.get(before.id):
            self.book.restore(before)
        self.mastered -= done
        self.next()
        self.closed.emit()  # 让外面刷新待复习数量

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self.close()
        elif k == Qt.Key.Key_Backspace:
            self.undo()
        elif k in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.word:
                self.reveal()
            elif self.book.due_count():
                self.begin()
        elif Qt.Key.Key_1 <= k <= Qt.Key.Key_3:
            self.grade(k - Qt.Key.Key_0)

    def closeEvent(self, e):
        self.closed.emit()
        super().closeEvent(e)
