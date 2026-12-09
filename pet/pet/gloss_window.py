"""“补充英文”窗口：用户自己的词表，存了就在后台重新合并并装给输入法。"""
import json
import sys

from PySide6.QtCore import QProcess, Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from . import glossary_build as gb

HELP = "一行一个：中文，按 Tab 或空格，再写英文；要写第二个就再按 Tab。这里写的优先级最高，可以改自带的。"


class GlossWindow(QWidget):
    updated = Signal()

    def __init__(self, mine=None, run=None):
        super().__init__()
        self.mine = mine or gb.MINE
        self.command = run or [sys.executable, "-X", "utf8", "-m", "pet.glossary_build"]
        self.setWindowTitle("大肥鱼输入法 · 补充英文")
        box = QVBoxLayout(self)
        tip = QLabel(HELP)
        tip.setWordWrap(True)
        box.addWidget(tip)
        row = QHBoxLayout()
        self.zh, self.en = QLineEdit(placeholderText="中文"), QLineEdit(placeholderText="英文（多个用 / 隔开，最多两个）")
        self.zh.returnPressed.connect(self.en.setFocus)
        self.en.returnPressed.connect(self.add)
        row.addWidget(self.zh, 1)
        row.addWidget(self.en, 2)
        row.addWidget(QPushButton("加上", clicked=self.add))
        box.addLayout(row)
        self.edit = QPlainTextEdit()
        self.edit.setTabChangesFocus(False)
        box.addWidget(self.edit, 1)
        self.msg = QLabel()
        self.msg.setTextFormat(Qt.TextFormat.PlainText)
        self.msg.setWordWrap(True)
        box.addWidget(self.msg)
        low = QHBoxLayout()
        self.save_b = QPushButton("保存并生效", clicked=self.save)
        self.off_b = QPushButton("恢复自带词表", clicked=self.restore)
        low.addWidget(self.save_b)
        low.addStretch(1)
        low.addWidget(self.off_b)
        box.addLayout(low)
        self.proc: QProcess | None = None
        self.loaded = ""
        self.resize(560, 460)

    def open(self, zh=""):
        if not self.isVisible():
            try:
                self.loaded = self.mine.read_text("utf-8") if self.mine.exists() else ""
                self.save_b.setEnabled(self.proc is None)
            except (OSError, UnicodeError):  # 读不了就别让人保存，免得把原来的盖掉
                self.loaded = ""
                self.save_b.setEnabled(False)
                self.msg.setText("词表读不了，先不能改")
            self.edit.setPlainText(self.loaded)
        self.zh.setText(zh)
        self.show()
        self.raise_()
        self.activateWindow()
        (self.en if zh else self.zh).setFocus()

    def add(self):
        zh, en = gb.clean_text(self.zh.text()), [gb.clean_text(x) for x in self.en.text().split("/") if x.strip()][:2]
        line = "\t".join([zh, *en])
        t = gb.parse_table(line)
        if zh not in t.words or not en:
            return self.msg.setText("中文和英文都要填")
        keep = [x for x in self.edit.toPlainText().split("\n") if zh not in gb.parse_table(x).words]  # 同一个词只留最新的
        while keep and not keep[-1].strip():
            keep.pop()
        self.edit.setPlainText("\n".join([*keep, line]) + "\n")
        self.edit.moveCursor(QTextCursor.MoveOperation.End)
        self.zh.clear()
        self.en.clear()
        self.zh.setFocus()
        self.save()

    def save(self):
        if self.proc or not self.save_b.isEnabled():
            return
        text = self.edit.toPlainText()
        try:
            self.mine.parent.mkdir(parents=True, exist_ok=True)
            if self.mine.exists():
                self.mine.with_suffix(".bak").write_bytes(self.mine.read_bytes())
            tmp = self.mine.with_suffix(".tmp")
            tmp.write_text(text, "utf-8", newline="\n")
            tmp.replace(self.mine)
        except OSError as e:
            return self.msg.setText(f"保存失败：{e.strerror}")
        self._run([])

    def restore(self):
        if self.proc:
            return
        if QMessageBox.question(self, "恢复自带", "撤下合并的英文词库，改回输入法自带的？你写的词表会保留，再点“保存并生效”就能装回来。"
                                ) == QMessageBox.StandardButton.Yes:
            self._run(["--restore"])

    def _run(self, args):
        """合并要几秒，放在另一个进程里，不卡桌宠的动画。"""
        self.msg.setText("正在合并…")
        self.save_b.setEnabled(False)
        self.off_b.setEnabled(False)
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(str(gb.ROOT))
        self.proc.finished.connect(self._done)
        self.proc.errorOccurred.connect(lambda e: self._done() if e == QProcess.ProcessError.FailedToStart else None)
        self.proc.start(self.command[0], [*self.command[1:], *args])

    def _done(self, *_):
        if self.proc is None:
            return
        out, self.proc = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace"), None
        self.save_b.setEnabled(True)
        self.off_b.setEnabled(True)
        try:
            r = json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            r = {"error": "合并程序没有跑起来"}
        if r.get("error"):
            return self.msg.setText("没有生效：" + r["error"])
        self.msg.setText(r["message"] + "".join("\n" + x for x in r.get("warnings", [])[:4]))
        self.updated.emit()
