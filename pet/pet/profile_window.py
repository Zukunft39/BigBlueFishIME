"""小鱼档案窗口：展示好感度等级、今日与累计打字/学习统计、解锁动作与成就徽章。"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .bond import ACHIEVEMENTS, LEVEL_CLIPS, BondStore, level_info


class ProfileWindow(QWidget):
    preview_clip = Signal(str)

    def __init__(self, bond: BondStore, book=None):
        super().__init__()
        self.bond, self.book = bond, book
        self.setWindowTitle("大肥鱼输入法 · 小鱼档案")
        box = QVBoxLayout(self)
        box.setSpacing(10)

        self.head = QLabel()
        self.head.setTextFormat(Qt.TextFormat.PlainText)
        self.head.setStyleSheet("font-size: 16px; font-weight: bold;")
        box.addWidget(self.head)

        bar_row = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.xp_label = QLabel()
        self.xp_label.setTextFormat(Qt.TextFormat.PlainText)
        bar_row.addWidget(self.bar, 1)
        bar_row.addWidget(self.xp_label)
        box.addLayout(bar_row)

        stat_box = QGroupBox("陪伴统计（只记数字，不存打字内容）")
        grid = QGridLayout(stat_box)
        self.vals: dict[str, QLabel] = {}
        items = [
            ("today_zh", "今日中文"), ("today_en", "今日英文词"),
            ("today_reviews", "今日复习"), ("streak", "连续陪伴"),
            ("total_zh", "累计中文"), ("total_en", "累计英文词"),
            ("words", "单词本（掌握/总计）"), ("snacks", "小鱼干库存"),
            ("clicks", "互动点击"), ("quiz", "秒答 / 弹球最高连撞"),
        ]
        for idx, (k, label) in enumerate(items):
            r, c = divmod(idx, 2)
            lbl = QLabel(label + "：")
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            val = QLabel()
            val.setTextFormat(Qt.TextFormat.PlainText)
            val.setStyleSheet("font-weight: bold;")
            grid.addWidget(lbl, r, c * 2)
            grid.addWidget(val, r, c * 2 + 1)
            self.vals[k] = val
        box.addWidget(stat_box)

        unlock_box = QGroupBox("好感解锁动作（已解锁可点击试看）")
        unlock_row = QHBoxLayout(unlock_box)
        self.clip_btns: list[tuple[int, str, str, QPushButton]] = []
        for req, clip, label in LEVEL_CLIPS:
            b = QPushButton(f"Lv.{req} {label}")
            b.clicked.connect(lambda _=False, c=clip: self.preview_clip.emit(c))
            unlock_row.addWidget(b)
            self.clip_btns.append((req, clip, label, b))
        box.addWidget(unlock_box)

        ach_box = QGroupBox("成就徽章")
        ach_grid = QGridLayout(ach_box)
        self.ach_labels: dict[str, QLabel] = {}
        for idx, (aid, name, desc) in enumerate(ACHIEVEMENTS):
            r, c = divmod(idx, 3)
            w = QLabel(f"☆ {name}")
            w.setTextFormat(Qt.TextFormat.PlainText)
            w.setToolTip(desc)
            ach_grid.addWidget(w, r, c)
            self.ach_labels[aid] = w
        box.addWidget(ach_box)

        self.tip = QLabel("打字每满 100 字攒 1 颗小鱼干；摸头/挠肚皮/戳尾巴各有不同反应，不复习也不会掉好感。")
        self.tip.setTextFormat(Qt.TextFormat.PlainText)
        self.tip.setWordWrap(True)
        self.tip.setStyleSheet("color: palette(mid);")
        box.addWidget(self.tip)
        self.resize(500, 460)

    def showEvent(self, e):
        self.refresh()
        super().showEvent(e)

    def refresh(self):
        self.bond._rollover()
        d = self.bond.data
        lv, title, start, nxt = level_info(self.bond.xp)
        self.head.setText(f"Lv.{lv}  {title}")
        if nxt is None:
            self.bar.setRange(0, 1)
            self.bar.setValue(1)
            self.bar.setFormat("已满级")
            self.xp_label.setText(f"好感 {self.bond.xp}")
        else:
            self.bar.setRange(0, nxt - start)
            self.bar.setValue(self.bond.xp - start)
            self.bar.setFormat(f"{self.bond.xp - start} / {nxt - start}")
            self.xp_label.setText(f"好感 {self.bond.xp}")

        self.vals["today_zh"].setText(f"{d['today_zh']} 字")
        self.vals["today_en"].setText(f"{d['today_en']} 词")
        self.vals["today_reviews"].setText(f"{d['today_reviews']} 次")
        self.vals["streak"].setText(f"{d['streak_days']} 天")
        self.vals["total_zh"].setText(f"{d['total_zh']} 字")
        self.vals["total_en"].setText(f"{d['total_en']} 词")
        if self.book is not None:
            known = len(self.book.rows(state="认识"))
            self.vals["words"].setText(f"{known} / {self.book.count()}")
        else:
            self.vals["words"].setText(f"{d['total_mastered']} / {d['total_stars']}")
        self.vals["snacks"].setText(f"{d['snacks']} 颗（已喂 {d['total_feeds']}）")
        self.vals["clicks"].setText(f"{d['total_clicks']} 次")
        self.vals["quiz"].setText(f"答对 {d['total_quiz_ok']} / 连撞 {d['pinball_best']} 次")

        for req, _, label, b in self.clip_btns:
            ok = lv >= req
            b.setEnabled(ok)
            b.setText(f"▶ {label}" if ok else f"🔒 Lv.{req} {label}")

        unlocked = set(d["achievements"])
        for aid, name, _ in ACHIEVEMENTS:
            w = self.ach_labels[aid]
            if aid in unlocked:
                w.setText(f"★ {name}")
                w.setStyleSheet("color: #d98218; font-weight: bold;")
            else:
                w.setText(f"☆ {name}")
                w.setStyleSheet("color: palette(mid);")
