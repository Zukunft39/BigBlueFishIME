"""桌宠头边的小气泡：刚打的词和英文，点星收藏。不抢焦点，过一会儿自己收起。"""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

SHOW_MS = 8000


class Bubble(QWidget):
    toggled = Signal(object, str)
    muted = Signal(object)  # 点不感兴趣屏蔽该词
    asked = Signal(str)  # 要给这个词补英文

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.rows, self.items_data, self.note = [], [], ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSizeConstraint(QVBoxLayout.SizeConstraint.SetFixedSize)
        self.card = None
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self._expire)

    def show_items(self, items, starred, anchor: QRect, note="", ask="", action=None, actions=None, ms=SHOW_MS):
        if self.card:
            self.layout().removeWidget(self.card)
            self.card.hide()
            self.card.setParent(None)
            self.card.deleteLater()
        self.card = QWidget(objectName="card")
        self.card.setStyleSheet(
            "QWidget#card { background: palette(window); border: 1px solid palette(mid); border-radius: 10px; }"
            "QPushButton { border: none; background: transparent; color: #e8a33d; font-size: 16px; padding: 0 2px; }"
            "QPushButton#act { color: #2f6fde; font-size: 13px; padding: 2px 8px; border: 1px solid #2f6fde; border-radius: 5px; }"
            "QPushButton#act:hover { background: #2f6fde; color: white; }"
            "QPushButton#mute { color: #8a8a8a; font-size: 13px; padding: 0; }"
            "QPushButton#mute:hover { color: #d9534f; }")
        box = QVBoxLayout(self.card)
        box.setContentsMargins(8, 6, 10, 6)
        box.setSpacing(3)
        self.rows = []
        self.items_data = list(items)
        self.note = note
        btns = list(actions) if actions else ([action] if action else [])
        if note or btns:
            head_row = QHBoxLayout()
            head_row.setSpacing(6)
            if note:
                head = QLabel(note)
                head.setTextFormat(Qt.TextFormat.PlainText)
                max_w = 220 if items else 260
                if head.fontMetrics().horizontalAdvance(note) > max_w:
                    head.setWordWrap(True)
                    head.setFixedWidth(max_w)
                head_row.addWidget(head, 1)
            if btns and len(btns) == 1:
                label, cb = btns[0]
                btn = QPushButton(label, objectName="act", focusPolicy=Qt.FocusPolicy.NoFocus)
                btn.clicked.connect(lambda _=False, cb=cb: QTimer.singleShot(0, cb))
                head_row.addWidget(btn)
            box.addLayout(head_row)
            if len(btns) > 1:
                act_row = QHBoxLayout()
                act_row.setSpacing(6)
                for label, cb in btns:
                    btn = QPushButton(label, objectName="act", focusPolicy=Qt.FocusPolicy.NoFocus)
                    btn.clicked.connect(lambda _=False, cb=cb: QTimer.singleShot(0, cb))
                    act_row.addWidget(btn)
                act_row.addStretch(1)
                box.addLayout(act_row)
        if ask:
            b = QPushButton("＋ 补充英文", focusPolicy=Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda: QTimer.singleShot(0, lambda: (self.dismiss(), self.asked.emit(ask))))
            box.addWidget(b)
        for item, sentence in items:
            star = QPushButton("★" if starred(item) else "☆", focusPolicy=Qt.FocusPolicy.NoFocus)
            star.setFixedSize(24, 22)
            star.clicked.connect(lambda _=False, i=item, s=sentence: self.toggled.emit(i, s))
            label = QLabel(f"{item.zh}　{item.word}" + (f"　{item.pos}" if item.pos else ""))
            label.setTextFormat(Qt.TextFormat.PlainText)
            mute = QPushButton("×", objectName="mute", focusPolicy=Qt.FocusPolicy.NoFocus)
            mute.setToolTip("不感兴趣，以后不再提示")
            mute.setFixedSize(20, 20)
            mute.clicked.connect(lambda _=False, i=item: QTimer.singleShot(0, lambda i=i: self.muted.emit(i)))
            row = QHBoxLayout()
            row.setSpacing(4)
            row.addWidget(star, 0, Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(label, 1, Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(mute, 0, Qt.AlignmentFlag.AlignVCenter)
            box.addLayout(row)
            self.rows.append((item, star))
        self.layout().addWidget(self.card)
        self.place(anchor)
        self.show()
        self.timer.start(ms)

    def show_note(self, note: str, anchor: QRect, action=None, actions=None, ms=SHOW_MS):
        self.show_items((), lambda _: False, anchor, note=note, action=action, actions=actions, ms=ms)

    def place(self, anchor: QRect):
        if self.card:
            self.card.adjustSize()
        self.layout().activate()
        sz = self.sizeHint()
        self.resize(sz)
        a = (QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        x = max(a.left(), min(anchor.center().x() - sz.width() // 2, a.right() - sz.width()))
        y = anchor.top() - sz.height() - 4
        if y < a.top():
            y = min(anchor.bottom() + 4, a.bottom() - sz.height())
        self.move(QPoint(x, y))

    def sync(self, starred):
        for item, star in self.rows:
            star.setText("★" if starred(item) else "☆")

    def _expire(self):
        if self.underMouse():  # 正看着、要点，就再等等
            self.timer.start(1500)
        else:
            self.dismiss()

    def dismiss(self):
        self.timer.stop()
        self.hide()
        self.rows, self.items_data, self.note = [], [], ""
