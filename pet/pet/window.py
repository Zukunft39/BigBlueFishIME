"""桌宠窗口：只有人物大小的透明小窗，动画 60 帧，移动按屏幕刷新率。"""
import json
import math
import os
import random
import sqlite3
import struct
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QCursor, QGuiApplication, QIcon, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
                               QMenu, QPushButton, QSpinBox, QSystemTrayIcon, QVBoxLayout, QWidget)

from . import autostart, dodge, glossary_build, grab, ime, winapi
from .bond import BondStore, Notice
from .chat_window import ChatWindow
from .clips import CLIPS as CLIPS_DIR, CROP, Player, frame_size
from .bubble import Bubble
from .gloss_window import GlossWindow
from .book import BookWindow, ReviewWindow
from .panel import Panel, edit_settings
from .profile_window import ProfileWindow
from .paths import word_states_path
from .words import FORGOT, LEARNING, WordBook, export_states

ROOT = Path(__file__).parent.parent
CONFIG = ROOT / "data" / "config.json"
HAPPY, CHEER, THINK = "点击回应-开心跃动", "工作状态-雀跃庆祝", "工作状态-思考冒泡"
EAT, SCARED, ANGRY, DIZZY = "吃Token", "被吓一跳", "点击回应-傲娇生气", "工作状态-垂头叹气冒汗"
IDLE, LOOK, DRAG = "待机呼吸休闲", "东张西望", "被鼠标拖拽悬空反馈"
YAWN, SLEEP, WAKE = "哈欠连天", "原地小憩沉眠", "打瞌睡被惊醒"
MEAL, WALK, FIREWORK = "吃午餐", "螃蟹走路", "放烟花"
SQUASH = "原地重力下蹲压缩"
TALENTS = ["三球抛接", "扑克魔术", "小提琴演奏", "吹气球", "优雅女仆舞"]
FOCUS_CLIPS = ["写代码", "原地专心玩魔方"]
QUIZ_FILLERS = ["推迟", "减轻", "妥协", "显著的", "微妙的", "迭代", "收敛", "启发式", "冗余", "并发", "脆弱的", "自发的"]
# 冒泡提示词档位：(显示名, 最多词数, 常见词阈值, 去重冷却秒, 是否含单字实词)
BUBBLE_MODES = {
    "more": ("较全（推荐，最多 6 词）", 6, 300, 180, True),
    "all": ("全部（不筛常见词，最多 8 词）", 8, 0, 60, True),
    "strict": ("精简（只冒较难词，最多 3 词）", 3, ime.EASY, 600, False),
}
EDGE_QUOTES = {
    "left": ["呜哇，撞到左边框转圈圈了……", "咚！左边的墙好硬，头晕……"],
    "right": ["哎呀，撞到右边框冒星星啦……", "天旋地转，差点飞出屏幕……"],
    "top": ["咚！撞到屏幕顶上头晕眼花……", "好痛，头顶冒星星啦……"],
    "bottom": ["啪叽！摔得晕乎乎的……", "哎哟，撞到任务栏转圈圈了……"],
}
CLICKS = [
    "点击回应-傲娇生气", "点击回应-元气挥手", "点击回应-害羞惊讶", "点击回应-开心跃动", "点击回应-挠痒咯咯笑",
    *TALENTS,
]
STAR_KEYS = ["alt+`", "alt+s", "alt+x", "f8", "ctrl+alt+s", "ctrl+alt+b"]
GRAB_KEYS = ["ctrl+alt+q", "alt+q", "alt+d", "f9"]
KEY_NAMES = {"alt+`": "ALT + `（Esc 下面的键）"}
SIZES = {"小": 180, "中": 240, "大": 320}  # 逻辑像素高度
DEFAULT_PHYSICS = {"max_speed": 5000, "bounce": 0.60, "drag": 0.22, "gravity": False, "g_accel": 2200}
FADE = 0.12
clock = time.perf_counter


class Stats:
    """验收用：记录真正画出来的动画帧。"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.start, self.shown, self.skipped, self.starved = clock(), 0, 0, 0
        self.paints, self.moves, self.switch = [], [], []
        self.painted_keys = 0


class Pet(QWidget):
    def __init__(self, use_config=True, book_path=None, pipe=None, states=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.use_config, self.cfg = use_config, {"size": "中", "still": False, "engine": "local", "hotkey": "ctrl+alt+q",
                                             "hotkey_star": "alt+`"}
        if use_config and CONFIG.exists():
            try:
                loaded = json.loads(CONFIG.read_text("utf-8"))
                if isinstance(loaded, dict):
                    self.cfg.update(loaded)
            except (ValueError, OSError):
                pass
        if self.cfg["size"] not in SIZES:
            self.cfg["size"] = "中"
        self.stats = Stats()
        self.record = not use_config  # 平时不攒统计，免得内存越用越多
        self.image: QImage | None = None
        self.old: QImage | None = None
        self.last_key = None
        self.fade_at = 0.0
        self.player: Player | None = None
        self.pending: Player | None = None
        self.pending_at = self.epoch = 0.0
        self.last_click = None
        self.press: QPoint | None = None
        self.grab_at = QPoint()
        self.dragging = False
        self.trail: list[tuple[float, QPointF]] = []
        self.vel, self.posf, self.last_tick = QPointF(), QPointF(), clock()
        self.tilt = self.tilt_target = 0.0
        self.squish = self.squish_vel = 0.0
        self._last_bump = 0.0
        self.dizzy_until = 0.0
        self.particles: list[dict] = []
        self._throw_bounces = 0
        self.sleeping = False
        self._next_zzz = 0.0
        self.stroll_target: int | None = None
        self.facing_left = False
        self.next_stroll = clock() + random.uniform(180, 300)
        self._last_active = clock()
        self._meal_done: set[str] = set()
        self._holiday_day = ""
        self.focus_end = 0.0
        self.focus_total = 1500.0
        self._flow_log: list[tuple[float, int]] = []
        self._last_flow_bonus = 0.0
        self._dbl_until = 0.0
        self.next_look = clock() + random.uniform(40, 90)
        self.next_idle_talk = clock() + random.uniform(210, 390)
        self.auto_hidden = False
        self.home: QPoint | None = None  # 让路前的位置；None 表示没在让
        self.goal: QPoint | None = None  # 正在挪去哪
        self.clear_since = self.next_dodge = 0.0
        self.bond = BondStore(None if use_config else False)
        self._notices: list[Notice] = []
        self._session_start = self._session_last = 0.0
        self._rest_reminded = False
        self._en_burst = 0
        self._reminded_day = ""
        self._started_at = clock()
        self._apply_size()
        self._restore_pos()
        self._setup_book(book_path, states)
        self.profile_win = ProfileWindow(self.bond, self.book)
        self.profile_win.preview_clip.connect(self._preview_clip)
        self.chat_win = ChatWindow(self.bond)
        self.chat_win.started.connect(lambda: self._feel(THINK))
        self.chat_win.finished.connect(self._chat_done)
        self._setup_translate()
        self._setup_ime(pipe)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(3)
        self.slow = QTimer(self)
        self.slow.timeout.connect(self._check_fullscreen)
        self.slow.start(1000)

    # ---- 尺寸与位置 ----
    def _has_clip(self, name: str) -> bool:
        return (CLIPS_DIR / f"{name}.webm").exists()

    def _base_clip(self) -> str:
        """当前常驻底层动作优先级：眩晕 > 拖拽 > 睡觉 > 散步 > 待机。"""
        if clock() < self.dizzy_until:
            return DIZZY
        if self.dragging:
            return DRAG
        if self.sleeping and self._has_clip(SLEEP):
            return SLEEP
        if self.stroll_target is not None and self._has_clip(WALK):
            return WALK
        return IDLE

    def _preview_clip(self, name: str):
        if self._has_clip(name) and not self.dragging:
            self._stop_stroll()
            self.sleeping = False
            self._feel(name)

    def spawn_particles(self, kind: str, count: int = 5):
        """生成纯矢量漂浮粒子：heart（摸头/投喂）、star（答对/节日）、zzz（睡觉）。"""
        for _ in range(count):
            if kind == "zzz":
                self.particles.append({
                    "kind": "zzz",
                    "x": self.width() * 0.62 + random.uniform(-6, 6),
                    "y": self.height() * 0.22,
                    "vx": random.uniform(10, 22),
                    "vy": random.uniform(-34, -22),
                    "life": 0.0,
                    "max": 1.8,
                    "size": random.uniform(9, 13),
                })
            else:
                self.particles.append({
                    "kind": kind,
                    "x": self.width() * 0.5 + random.uniform(-self.width() * 0.16, self.width() * 0.16),
                    "y": self.height() * 0.24 + random.uniform(-8, 12),
                    "vx": random.uniform(-35, 35),
                    "vy": random.uniform(-85, -45),
                    "life": 0.0,
                    "max": random.uniform(0.9, 1.35),
                    "size": random.uniform(7, 11),
                })
        self.wake()

    def _stop_stroll(self, resume_idle: bool = False):
        if self.stroll_target is None:
            return
        self.stroll_target = None
        self.facing_left = False
        if resume_idle and not self.dragging and clock() >= self.dizzy_until:
            self.play(IDLE, loop=True)
        self.save()

    def _wake_from_sleep(self, play_wake: bool = True):
        if not self.sleeping:
            return
        self.sleeping = False
        self._last_active = clock()
        if play_wake and self._has_clip(WAKE) and not self.dragging and clock() >= self.dizzy_until:
            self._feel(WAKE)

    def _apply_size(self):
        dpr = self.devicePixelRatioF()
        self.scale = SIZES[self.cfg["size"]] * dpr / (CROP[3] - CROP[1])
        w, h = frame_size(self.scale)
        bottom = self.y() + self.height()
        self.setFixedSize(round(w / dpr), round(h / dpr))
        if self.image is not None:  # 改大小时脚下不动
            self.move(self.x(), bottom - self.height())
        self.play(self._base_clip(), loop=True)

    def _area(self):
        s = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        return s.availableGeometry()

    def _restore_pos(self):
        p = self.cfg.get("pos")
        ok = isinstance(p, list) and len(p) == 2 and all(isinstance(v, int) for v in p)
        if ok and QGuiApplication.screenAt(QPoint(p[0] + self.width() // 2, p[1] + self.height() // 2)):
            self.move(p[0], p[1])
        else:
            a = QGuiApplication.primaryScreen().availableGeometry()
            self.move(a.right() - self.width() - 40, a.bottom() - self.height() + 1)

    def save(self):
        if not self.use_config:
            return
        at = self.home or self.pos()  # 让路是临时的，不记成新位置
        self.cfg["pos"] = [at.x(), at.y()]
        CONFIG.parent.mkdir(exist_ok=True)
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.cfg, ensure_ascii=False), "utf-8")
        tmp.replace(CONFIG)

    # ---- 动画 ----
    def play(self, name: str, loop=False):
        """先在后台备好几帧再切，旧动画照常播，切换不黑、不卡。拖拽与眩晕跳过慢前奏直入循环段。"""
        if self.pending:
            self.pending.stop()
        trim = (1.25, 8.0) if name == DRAG else (2.20, 4.85) if name == DIZZY else None
        self.pending, self.pending_at = Player(name, self.scale, loop, trim=trim), clock()

    def _advance(self, now: float) -> bool:
        changed = False
        need = 2 if (self.pending and self.pending.clip in (DRAG, DIZZY)) else 6
        if self.pending and self.pending.ready(need):
            if self.player:
                self.player.stop()
            self.old, self.fade_at = self.image, now
            self.player, self.pending, self.epoch = self.pending, None, now
            if self.record:
                self.stats.switch.append(now - self.pending_at)
        p = self.player
        if p:
            if p.error:
                raise RuntimeError(f"动画 {p.clip} 解码失败：{p.error}")
            img, skipped, starved = p.take(now - self.epoch)
            if img is not None:
                self.image, changed = img, True
                self.stats.shown += 1
                self.stats.skipped += skipped
            if starved:
                self.stats.starved += 1
            if p.finished() and not self.pending:
                self.play(self._base_clip(), loop=True)
        return changed or self.old is not None

    def _can_freeze(self) -> bool:
        return (self.cfg["still"] and self.image is not None and not self.pending and not self.dragging
                and self.old is None and self.vel.isNull() and self.goal is None
                and self.stroll_target is None and not self.particles and not self.sleeping
                and self.tilt == 0.0 and self.squish == 0.0 and clock() >= self.dizzy_until
                and (self.player is None or self.player.clip in (IDLE, LOOK)))

    def _animate_physics(self, dt: float) -> bool:
        """拖拽/甩抛的惯性倾斜、撞墙眩晕摇晃、Q 弹挤压、散步位移与粒子更新。"""
        now = clock()
        dizzy_left = max(0.0, self.dizzy_until - now)
        if self.dragging:
            t = [p for p in self.trail if now - p[0] < 0.08]
            if len(t) >= 2 and t[-1][0] - t[0][0] > 0.008:
                vx = (t[-1][1].x() - t[0][1].x()) / (t[-1][0] - t[0][0])
                self.tilt_target = max(-14.0, min(14.0, -vx / 110.0))
            else:
                self.tilt_target = 0.0
        elif not self.vel.isNull():
            self.tilt_target = max(-14.0, min(14.0, -self.vel.x() / 130.0))
        elif dizzy_left > 0.0:
            self.tilt_target = math.sin(now * 9.0) * 5.5 * min(1.0, dizzy_left / 0.8)
        else:
            self.tilt_target = 0.0
        old_t, old_s = self.tilt, self.squish
        self.tilt += (self.tilt_target - self.tilt) * min(1.0, dt * 15.0)
        if abs(self.tilt) < 0.08 and abs(self.tilt_target) < 0.08:
            self.tilt = 0.0
        if self.squish != 0.0 or self.squish_vel != 0.0:
            self.squish_vel += (-180.0 * self.squish - 16.0 * self.squish_vel) * dt
            self.squish = max(-0.14, min(0.14, self.squish + self.squish_vel * dt))
            if abs(self.squish) < 0.002 and abs(self.squish_vel) < 0.01:
                self.squish = self.squish_vel = 0.0
        # 摸鱼散步平滑移动
        if self.stroll_target is not None:
            dx = self.stroll_target - self.x()
            if abs(dx) <= 2 or self.dragging or self.typing or self.goal is not None:
                self._stop_stroll(resume_idle=not self.dragging)
            else:
                step = max(1, round(55 * dt))
                self._move(QPoint(self.x() + (step if dx > 0 else -step), self.y()))
        # 睡觉时定时冒 Zzz 粒子
        if self.sleeping and now >= self._next_zzz:
            self._next_zzz = now + 1.25
            self.spawn_particles("zzz", 1)
        # 更新粒子
        had_p = bool(self.particles)
        if self.particles:
            alive = []
            for p in self.particles:
                p["life"] += dt
                if p["life"] < p["max"]:
                    p["x"] += p["vx"] * dt
                    p["y"] += p["vy"] * dt
                    if p["kind"] != "zzz":
                        p["vy"] += 40.0 * dt
                    alive.append(p)
            self.particles = alive
        return dizzy_left > 0.0 or had_p or abs(self.tilt - old_t) > 0.01 or abs(self.squish - old_s) > 0.001

    def tick(self):
        now = clock()
        dt, self.last_tick = min(now - self.last_tick, 0.05), now
        self._glide(dt)
        self._dodge(now, dt)
        phys = self._animate_physics(dt)
        if self._can_freeze():  # 静止模式：停在当前帧，不解码
            if self.player:
                self.player.stop()
                self.player = None
            self.timer.setInterval(100)
            return
        if self._advance(now) or phys:
            self.update()
        # 眩晕时间结束后回到拖拽（仍在拖）或待机
        if self.dizzy_until > 0.0 and now >= self.dizzy_until:
            self.dizzy_until = 0.0
            cur = self.pending or self.player
            if cur and cur.clip == DIZZY:
                self.play(DRAG if self.dragging else IDLE, loop=True)
        if (self.player and self.player.clip == IDLE and not self.pending
                and not self.dragging and not self.typing and not self.sleeping
                and self.stroll_target is None and now > self.next_look):
            self.next_look = now + random.uniform(40, 90)
            unlocked = [c for _, c, _ in self.bond.unlocked_clips() if self._has_clip(c)]
            if self.use_config and unlocked and random.random() < 0.35:
                self.play(random.choice(unlocked))
            else:
                self.play(LOOK)
        self.timer.setInterval(self._next_interval())

    def _next_interval(self) -> int:
        """要移动或过渡时按屏幕刷新率走，否则睡到下一帧该画的时刻。"""
        if (not self.vel.isNull() or self.old is not None or self.goal is not None
                or self.stroll_target is not None or self.particles
                or self.tilt != 0.0 or self.squish != 0.0 or clock() < self.dizzy_until):
            return 3
        due = self.player.next_at() if self.player else None
        if due is None:
            return 4
        wait = int((self.epoch + due - clock()) * 1000) + 1
        return max(1, min(wait, 4 if self.pending else 17))

    def paintEvent(self, _):
        if self.image is None:
            return
        now = clock()
        q = QPainter(self)
        transformed = self.tilt != 0.0 or self.squish != 0.0 or self.facing_left
        if transformed:
            q.save()
            q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            cx = self.width() * 0.5
            if self.facing_left:
                q.translate(cx, 0)
                q.scale(-1.0, 1.0)
                q.translate(-cx, 0)
            if self.squish != 0.0:
                q.translate(cx, self.height())
                q.scale(1.0 + self.squish, 1.0 - self.squish)
                q.translate(-cx, -self.height())
            if self.tilt != 0.0:
                py = self.height() * 0.25
                q.translate(cx, py)
                q.rotate(self.tilt)
                q.translate(-cx, -py)
        k = min(1.0, (now - self.fade_at) / FADE) if self.old is not None else 1.0
        if k < 1.0:
            # 两层都是预乘透明，用相加混合才不会中途变透
            q.setOpacity(1 - k)
            q.drawImage(self.rect(), self.old)
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            q.setOpacity(k)
        else:
            self.old = None
        q.drawImage(self.rect(), self.image)
        if transformed:
            q.restore()
        if now < self.dizzy_until:
            self._draw_dizzy(q, now)
        if self.particles:
            self._draw_particles(q)
        if self.focus_end > now:
            self._draw_focus_bar(q, now)
        self._badge(q)
        q.end()
        if self.record:
            key = self.image.cacheKey()
            if key != self.last_key:  # 只数真正画到窗口上的不同画面
                self.last_key = key
                self.stats.painted_keys += 1
                self.stats.paints.append(now)

    # ---- 单词本 ----
    def _setup_book(self, path, states=None):
        self.book, self.book_error, self.tray = None, "", None
        # 只有正式运行才导出给输入法；测试要自己给路径
        self.states = states or (word_states_path() if self.use_config and not path else None)
        try:
            if self.use_config or path:
                self.book = WordBook(path)
                self.book.backup()
        except (RuntimeError, sqlite3.Error, OSError) as e:
            # 打不开就停用收藏，绝不新建一个空的盖上去
            self.book_error = str(e) if isinstance(e, RuntimeError) else f"单词本打不开（{type(e).__name__}）"
            if self.book and not isinstance(e, OSError):
                self.book = None
        if self.book:
            self.day = self.book.today()
            self.book_win = BookWindow(self.book, self.cfg, self.save)
            self.book_win.changed.connect(self._book_changed)
            self.book_win.review.connect(self.start_review)
            self.review_win = ReviewWindow(self.book)
            self.review_win.graded.connect(self._graded)
            self.review_win.closed.connect(self._book_changed)
            self._export()

    def open_book(self):
        self.book_win.show()
        self.book_win.raise_()
        self.book_win.activateWindow()

    def open_profile(self):
        self.profile_win.refresh()
        self.profile_win.show()
        self.profile_win.raise_()
        self.profile_win.activateWindow()

    def start_review(self):
        self.review_win.begin()

    def _graded(self, grade, mastered):
        self._queue_notices(self.bond.on_review(grade, mastered))
        if mastered:
            self._feel(CHEER)
        elif grade != FORGOT and not self.review_win.word and self.review_win.total:
            self._feel(HAPPY)  # 一组做完才高兴一下，不每张都跳
        self._book_changed()

    def _queue_notices(self, notices: list[Notice]):
        if notices:
            self._notices.extend(notices)
            if self.profile_win.isVisible():
                self.profile_win.refresh()

    def _pop_notice(self) -> bool:
        """在不打字、空闲时播报一条好感/成就/里程碑祝贺。"""
        if not self._notices or not self.cfg.get("interact", True):
            return False
        if self.typing or self.dragging or not self.isVisible() or self.panel.isVisible():
            return False
        n = self._notices.pop(0)
        self._feel(n.clip)
        self.bubble.show_note(n.text, self.geometry(), ms=6500)
        return True

    def _feel(self, clip):
        if self.isVisible() and not self.dragging:
            self.wake()
            self.play(clip)

    def _export(self):
        if self.book and self.states:
            export_states(self.book, self.states)

    def _book_changed(self):
        if self.book is None:
            return
        self._export()
        if self.book_win.isVisible():
            self.book_win.refresh()
        self.panel.words.sync(self.book)
        self.bubble.sync(self._starred)
        self.update_tip()

    def update_tip(self):
        if self.tray:
            n = self.book.due_count() if self.book else 0
            self.tray.setToolTip(f"大肥鱼输入法：{n} 个词待复习" if n else "大肥鱼输入法")

    # ---- 输入法联动 ----
    def _setup_ime(self, pipe):
        self.bubble = Bubble()
        self.bubble.toggled.connect(self._bubble_star)
        self.bubble.muted.connect(self._bubble_mute)
        self.ime_online = self.typing = False
        self.ime_english: bool | None = None
        self.commits: list[tuple[str, bool | None]] = []  # 第二项：是不是整句；英文模式打的英文词是 None
        self.recent: list[tuple[str, bool | None]] = []  # 最近一次打的（一段拼音可能分几次选完），收藏快捷键用
        self.recent_new = True
        self.star_key = None
        self.picker = self.listener = None
        self.gloss_win = GlossWindow()
        self.gloss_win.updated.connect(self._gloss_updated)
        self.bubble.asked.connect(self.gloss_win.open)
        self.calm = QTimer(self)  # 停手一会儿才冒泡
        self.calm.setSingleShot(True)
        self.calm.timeout.connect(self._speak)
        if not (self.use_config or pipe):
            return
        try:
            self.picker = ime.Picker(ime.Glossary(glossary_build.current_path()), self.panel.dict, self.book)
            self.picker.zh = ime.Glossary(ime.zh_path())
            self._sync_muted()
        except (OSError, ValueError, KeyError, struct.error):
            pass  # 输入法未安装或词表缺失：不冒泡，其余照常
        self.listener = ime.Listener(pipe)
        self.listener.event.connect(self._ime_event)
        self.listener.online.connect(self._ime_state)
        if self.use_config:
            self.star_key = self._hotkey("hotkey_star", "alt+`")
            self.star_key.pressed.connect(self.star_recent)

    def _gloss_updated(self):
        self._queue_notices(self.bond.on_gloss())
        if self.picker:
            try:
                self.picker.g = ime.Glossary(glossary_build.current_path())
                self.picker.zh = ime.Glossary(ime.zh_path())
            except (OSError, ValueError, KeyError, struct.error):
                pass  # 读不了就继续用手上这份

    def _ime_state(self, on):
        self.ime_online = on
        if not on:
            self.typing, self.ime_english = False, None
            self.commits.clear()
            self.recent.clear()
        self.update()

    def _ime_event(self, e):
        if e["t"] == "mode":
            self.ime_english = e["english"]
            self.update()
        elif e["t"] == "typing":
            self.typing = e["on"]
            self.recent_new = True
            self._last_active = clock()
            if self.typing:
                self._wake_from_sleep(play_wake=True)
                self._stop_stroll(resume_idle=True)
                self.next_dodge = 0.0
                self.calm.stop()
                self.bubble.dismiss()
            elif self.commits:
                self.calm.start(1500)
        else:
            now = clock()
            if now - self._session_last > 300:
                self._session_start = now
                self._rest_reminded = False
            self._session_last = now
            if e["t"] == "commit":
                zh_n = sum(1 for c in e["text"] if "\u3400" <= c <= "\u9fff")
                self._queue_notices(self.bond.on_typing_zh(zh_n))
                if zh_n > 0:
                    self._flow_log.append((now, zh_n))
                self._en_burst = 0
            else:
                self._queue_notices(self.bond.on_typing_en(1))
                self._flow_log.append((now, 1))
                self._en_burst += 1
            self._flow_log = [(t, n) for t, n in self._flow_log if now - t <= 60.0]
            got = (e["text"], e["sentence"] if e["t"] == "commit" else None)
            # 同一段拼音里分几次选的算一次；没在组句时来的（点候选、联想词）各算一次
            keep = [] if self.recent_new else self.recent[-9:]
            self.recent = [*keep, got]
            self.recent_new = not self.typing
            if not (self.cfg.get("bubble", True) and self.picker):
                return
            self.commits = [*self.commits[-9:], got]
            if not self.typing:
                self.calm.start(1500)

    def _draw_focus_bar(self, q: QPainter, now: float):
        """番茄钟专注进度极细光条，画在脚下不挡画面。"""
        ratio = max(0.0, min(1.0, 1.0 - (self.focus_end - now) / max(1.0, self.focus_total)))
        w = max(40, int(self.width() * 0.56))
        x = (self.width() - w) // 2
        y = self.height() - 5
        q.save()
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor(0, 0, 0, 90))
        q.drawRoundedRect(QRect(x, y, w, 4), 2, 2)
        q.setBrush(QColor("#4ea8ff"))
        q.drawRoundedRect(QRect(x, y, max(4, int(w * ratio)), 4), 2, 2)
        q.restore()

    def _draw_particles(self, q: QPainter):
        """纯矢量绘制爱心、星星与睡觉 Zzz 粒子，零字体回退，保持 60 帧。"""
        q.save()
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        for p in self.particles:
            alpha = max(0.0, 1.0 - p["life"] / p["max"])
            x, y, sz = p["x"], p["y"], p["size"]
            if p["kind"] == "heart":
                c = QColor("#ff6b9a")
                c.setAlphaF(alpha)
                q.setPen(Qt.PenStyle.NoPen)
                q.setBrush(c)
                path = QPainterPath()
                path.moveTo(x, y + sz * 0.4)
                path.cubicTo(x - sz * 0.9, y - sz * 0.35, x - sz * 0.45, y - sz * 0.95, x, y - sz * 0.25)
                path.cubicTo(x + sz * 0.45, y - sz * 0.95, x + sz * 0.9, y - sz * 0.35, x, y + sz * 0.4)
                q.drawPath(path)
            elif p["kind"] == "star":
                c = QColor("#ffd859")
                c.setAlphaF(alpha)
                q.setPen(Qt.PenStyle.NoPen)
                q.setBrush(c)
                pts = [QPointF(x + math.cos(k * math.pi / 4) * (sz * 0.65 if k % 2 == 0 else sz * 0.25),
                               y + math.sin(k * math.pi / 4) * (sz * 0.65 if k % 2 == 0 else sz * 0.25))
                       for k in range(8)]
                q.drawPolygon(QPolygonF(pts))
            else:  # zzz
                c = QColor("#8ab4ff")
                c.setAlphaF(alpha * 0.9)
                q.setPen(QPen(c, 2.0))
                q.setBrush(Qt.BrushStyle.NoBrush)
                s = sz * 0.45
                q.drawPolyline(QPolygonF([QPointF(x - s, y - s), QPointF(x + s, y - s),
                                          QPointF(x - s, y + s), QPointF(x + s, y + s)]))
        q.restore()

    def _draw_dizzy(self, q: QPainter, now: float):
        """撞到边界后在头顶画转圈的金色眩晕星星与光环（纯矢量多边形，避免字体回退卡顿）。"""
        left = self.dizzy_until - now
        fade = min(1.0, left / 0.5)
        cx, cy = self.width() * 0.5, self.height() * 0.14
        rx, ry = self.width() * 0.19, self.height() * 0.045
        q.save()
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        ring = QColor("#ffd859")
        ring.setAlphaF(0.45 * fade)
        q.setPen(QPen(ring, 1.8))
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawEllipse(QPointF(cx, cy), rx, ry)
        q.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            ang = now * 5.6 + i * (2 * math.pi / 3)
            sx = cx + math.cos(ang) * rx
            sy = cy + math.sin(ang) * ry
            depth = 0.65 + 0.35 * math.sin(ang)
            r_out = max(5.0, self.height() * 0.036 * depth)
            r_in = r_out * 0.38
            pts = []
            for k in range(8):
                a = k * (math.pi / 4) + now * 3.0
                r = r_out if k % 2 == 0 else r_in
                pts.append(QPointF(sx + math.cos(a) * r, sy + math.sin(a) * r))
            c = QColor("#ffe066" if i != 1 else "#fff4b8")
            c.setAlphaF(min(1.0, depth * fade))
            q.setBrush(c)
            q.drawPolygon(QPolygonF(pts))
        q.restore()

    def _speak(self):
        commits, self.commits = self.commits, []
        if self.typing or self.dragging or not self.isVisible() or self.panel.isVisible() or not self.picker:
            return
        mode = self.cfg.get("bubble_mode", "more" if self.use_config else "strict")
        _, limit, easy, cooldown, allow_single = BUBBLE_MODES.get(mode, BUBBLE_MODES["more"])
        if items := self.picker.pick(commits, clock(), limit=limit, easy=easy, cooldown=cooldown, allow_single=allow_single):
            self.bubble.show_items(items, self._starred, self.geometry())
            return
        if self._pop_notice():
            return
        now = clock()
        if self.cfg.get("interact", True) and self.focus_end <= now:
            flow_n = sum(n for t, n in self._flow_log if now - t <= 60.0)
            if flow_n >= 150 and now - self._last_flow_bonus > 300:
                self._last_flow_bonus = now
                self._flow_log.clear()
                self._queue_notices(self.bond.on_flow_bonus())
                self._feel(CHEER)
                self.spawn_particles("star", 6)
                self.bubble.show_note(f"心流连击！1 分钟连敲 {flow_n} 字，奖励 +2 颗小鱼干！", self.geometry(), ms=6000)
                return
            if self._session_start and not self._rest_reminded and now - self._session_start >= 2700:
                self._rest_reminded = True
                self._feel(THINK)
                self.bubble.show_note("已经连续打字 45 分钟啦，喝口水歇歇手腕吧～", self.geometry(), ms=7000)
            elif self._en_burst >= 5:
                n = self._en_burst
                self._en_burst = 0
                self._feel(HAPPY)
                self.bubble.show_note(f"英文模式连打了 {n} 个词，手感很流畅呀！", self.geometry(), ms=5500)

    def star_recent(self):
        """收藏刚打的：只有一个词就直接收，再按一次取消；几个词就列出来让用户点。"""
        self.calm.stop()
        self.commits.clear()  # 同样的词不再自动冒一遍
        say = lambda note, items=(): self.bubble.show_items(items, self._starred, self._anchor(), note)
        if self.book is None:
            return say(self.book_error or "单词本没有打开")
        if self.picker is None:
            return say("找不到输入法的释义表")
        if not self.recent:
            return say("还没收到刚打的词" if self.ime_online else "在等输入法，打几个字就会连上")
        items = self.picker.words(self.recent)
        if not items:
            word, kind = self.recent[-1]
            if kind is None:
                return say("没有查到这个词的中文")
            return self.bubble.show_items((), self._starred, self._anchor(), "刚打的内容没有查到英文",
                                          ask=word if len(word) <= 12 else "")
        if len(items) > 1:
            return say("点星收藏", items)
        item, sentence = items[0]
        old = self.book.find(item.word, item.zh)
        self._bubble_star(item, sentence)
        now = self.book.find(item.word, item.zh)
        if now is None and old is not None:
            def _undo(w=old):
                if self.book and self.book.find(w.word, w.zh) is None:
                    self.book.restore(w)
                    self._book_changed()
                    say("已撤销取消，词还在单词本里", items)
            self.bubble.show_items(items, self._starred, self._anchor(), "已取消收藏", action=("撤销", _undo))
        elif now is None:
            say("已取消收藏", items)
        elif old is None:
            say("已收藏，明天开始复习", items)
        else:
            say("早就收藏了，已有复习记录", items)

    def _starred(self, item) -> bool:
        return self.book is not None and self.book.find(item.word, item.zh) is not None

    def _muted_list(self) -> list[list[str]]:
        raw = self.cfg.get("muted")
        if not isinstance(raw, list):
            return []
        return [x for x in raw if isinstance(x, list) and len(x) == 2 and all(isinstance(v, str) for v in x)]

    def _sync_muted(self):
        if self.picker is not None:
            self.picker.muted = {(w.lower(), zh) for w, zh in self._muted_list()}

    def _bubble_mute(self, item):
        key = [item.word.lower(), item.zh]
        cur = self._muted_list()
        if key not in cur:
            cur.append(key)
            self.cfg["muted"] = cur
            self._sync_muted()
            self.save()
        before = list(self.bubble.items_data)
        rest = [(i, s) for i, s in before if not (i.word.lower() == key[0] and i.zh == key[1])]

        def _undo(k=key, prev=before):
            self.cfg["muted"] = [x for x in self._muted_list() if x != k]
            self._sync_muted()
            self.save()
            self.bubble.show_items(prev, self._starred, self._anchor(), f"已恢复提示 {item.zh}")

        self.bubble.show_items(rest, self._starred, self._anchor(),
                               f"已屏蔽 {item.zh}，以后不再提示", action=("撤销", _undo))

    def _clear_muted(self):
        self.cfg["muted"] = []
        self._sync_muted()
        self.save()
        self.bubble.show_note("已清空屏蔽词，相关词汇会恢复提示", self._anchor(), ms=4500)

    def _bubble_star(self, item, sentence):
        if self.book is None:
            return
        old = self.book.find(item.word, item.zh)
        if old is None:
            keep = sentence if self.cfg.get("examples", True) else ""
            self.book.add(item.word, item.zh, item.pos, item.phonetic, "", "打字", "", keep)
            key = [item.word.lower(), item.zh]
            cur = self._muted_list()
            if key in cur:
                self.cfg["muted"] = [x for x in cur if x != key]
                self._sync_muted()
                self.save()
            self._queue_notices(self.bond.on_star())
            self._feel(HAPPY)
        elif not old.reviews:
            self.book.delete(old.id)
        self._book_changed()

    def set_autostart(self, on):
        if not autostart.set_enabled(on):
            self.bubble.show_items((), self._starred, self._anchor(), "开机自启没有设置成功")

    def set_bubble(self, on):
        self.cfg["bubble"] = on
        if not on:
            self.commits.clear()
            self.calm.stop()
            self.bubble.dismiss()
        self.save()

    def _badge(self, q):
        if self.ime_online and self.ime_english is not None:
            r = QRect(self.width() // 2 - 12, self.height() - 22, 24, 20)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            q.setOpacity(0.85)
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(QColor("#2f6fde"))
            q.drawRoundedRect(r, 6, 6)
            q.setPen(QColor("white"))
            q.drawText(r, Qt.AlignmentFlag.AlignCenter, "英" if self.ime_english else "中")

    # ---- 翻译 ----
    def _setup_translate(self):
        self.panel = Panel(self.cfg, self.save, self.book)
        self.panel.collected.connect(self._panel_collected)
        self.panel.changed.connect(self._book_changed)
        self.panel.started.connect(self._eat)
        self.panel.finished.connect(self._fed)
        self.grabber = grab.Grabber()
        self.grabber.done.connect(self._grabbed)
        self.hotkey = None
        if self.use_config:
            self.hotkey = self._hotkey("hotkey", "ctrl+alt+q")
            self.hotkey.pressed.connect(self.grabber.start)

    def _panel_collected(self):
        self._queue_notices(self.bond.on_star())
        self._feel(HAPPY)

    def set_hotkey(self, name: str, combo: str) -> bool:
        """换快捷键，当场生效；被别的软件占着就换回原来的。"""
        attr, slot = {"hotkey": ("hotkey", self.grabber.start), "hotkey_star": ("star_key", self.star_recent)}[name]
        was, old = str(self.cfg[name]), getattr(self, attr)
        if combo == was and old and old.ok:
            return True
        other = self.star_key if attr == "hotkey" else self.hotkey
        if other and other.ok and (other.mod, other.vk) == grab.parse_combo(combo):
            self.bubble.show_items((), self._starred, self._anchor(), f"{combo.upper()} 已经用在另一个功能上了")
            return False
        if old:
            old.stop()
        new = grab.Hotkey(combo)
        if not new.ok:
            new = grab.Hotkey(was)
        else:
            self.cfg[name] = combo
        new.pressed.connect(slot)
        setattr(self, attr, new)
        self.save()
        done = self.cfg[name] == combo
        note = f"已换成 {combo.upper()}" if done else f"{combo.upper()} 被别的软件占用，仍用 {was.upper()}"
        self.bubble.show_items((), self._starred, self._anchor(), note)
        return done

    def _key_menu(self, m: QMenu, title: str, name: str, choices):
        sub = m.addMenu(title)
        group = QActionGroup(sub)
        now = str(self.cfg[name])
        for c in [*choices, *([] if now in choices else [now])]:
            a = QAction(KEY_NAMES.get(c, c.upper().replace("+", " + ")), group)
            a.setCheckable(True)
            a.setChecked(c == now)
            a.triggered.connect(lambda _=False, c=c: self.set_hotkey(name, c))
            sub.addAction(a)

    def _hotkey(self, name: str, default: str) -> grab.Hotkey:
        try:
            return grab.Hotkey(str(self.cfg[name]))
        except (KeyError, TypeError, IndexError, ValueError):  # 配置里写坏了就用缺省的
            self.cfg[name] = default
            return grab.Hotkey(default)

    def _grabbed(self, text: str):
        if text.strip():
            self.panel.open_with(text, self._anchor(), auto=True)
        else:  # 没选中：把剪贴板里的文字填进去，等用户按回车
            self.paste()

    def paste(self):
        m = QGuiApplication.clipboard().mimeData()
        files = any(u.isLocalFile() for u in m.urls())
        self.panel.open_with("" if files else m.text(), self._anchor(), auto=False)
        if files:
            self.panel.status.setText("剪贴板里是文件，为免弄丢没有取词。请先复制要翻译的文字")

    def _anchor(self) -> QRect:
        return self.geometry() if self.isVisible() else QRect(QCursor.pos(), QSize(1, 1))

    def _eat(self):
        if self.isVisible() and not self.dragging:
            self.wake()
            self.play(EAT)

    def _fed(self, how: str):
        if how == "ok":
            self._queue_notices(self.bond.on_translate())
        if not self.isVisible() or self.dragging:
            return
        now = (self.pending or self.player)
        if now and now.clip == EAT:
            self.play(SCARED if how == "error" else IDLE, loop=how != "error")

    def _chat_done(self, how: str):
        if how == "ok":
            self._queue_notices(self.bond.on_chat())
        if not self.isVisible() or self.dragging:
            return
        now = (self.pending or self.player)
        if now and now.clip == THINK:
            self.play(SCARED if how == "error" else self._base_clip(), loop=how != "error")

    def open_chat(self):
        self.chat_win.open_chat()

    def dragEnterEvent(self, e):
        m = e.mimeData()
        has_file = m.hasUrls() and any(u.isLocalFile() for u in m.urls())
        if has_file or (m.hasText() and not m.hasUrls()):
            e.setDropAction(Qt.DropAction.CopyAction)  # 只复制/只读，绝不改动原文件
            e.accept()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        m = e.mimeData()
        files = [Path(u.toLocalFile()) for u in m.urls() if u.isLocalFile()] if m.hasUrls() else []
        e.setDropAction(Qt.DropAction.CopyAction)
        e.accept()
        if files:
            QTimer.singleShot(0, lambda f=files[0]: self._drop_file(f))
        else:
            text = m.text()
            # 等拖放过程结束再开窗，免得卡住对方软件
            QTimer.singleShot(0, lambda: self.panel.open_with(text, self._anchor(), auto=True))

    def _drop_file(self, path: Path):
        self._last_active = clock()
        self._wake_from_sleep(play_wake=False)
        self._stop_stroll(resume_idle=False)
        self._feel(EAT)
        line, notices = self.bond.on_file_taste(path.suffix)
        self._queue_notices(notices)
        kind, msg = self.chat_win.attach_file(path)
        if kind in ("text", "docx", "pdf"):
            self.bubble.show_note(line, self._anchor(), ms=5000)
        elif kind in ("pdf_empty", "error"):
            self.bubble.show_note(msg, self._anchor(), ms=6000)
        else:
            self.bubble.show_note(line, self._anchor(), ms=5000)

    def _on_edge_hit(self, edge: str, speed: float, from_throw: bool = False):
        """撞到电脑屏幕四面边界时的连续眩晕：重复反弹只延长眩晕并加挤压，不重置动画。"""
        self.squish_vel = -1.8 if edge in ("left", "right") else 2.0
        if speed < 260:
            return
        now = clock()
        if from_throw:
            self._throw_bounces += 1
            self._queue_notices(self.bond.on_pinball(self._throw_bounces))
        self.dizzy_until = max(self.dizzy_until, now + 2.6)
        self.wake()
        cur = self.pending or self.player
        if not (cur and cur.clip == DIZZY):
            self.play(DIZZY, loop=True)
        if now - self._last_bump >= 2.0:
            self._last_bump = now
            if self.use_config and self.cfg.get("interact", True) and not self.typing and not self.panel.isVisible():
                self.bubble.show_note(random.choice(EDGE_QUOTES[edge]), self.geometry(), ms=3500)

    # ---- 移动 ----
    def _phys(self) -> tuple[int, float, float, bool, int]:
        """返回 (抛扔速度上限 px/s, 四边反弹弹性, 空气阻尼保留率, 是否开重力, 重力加速度)。"""
        p = self.cfg.get("physics") if isinstance(self.cfg.get("physics"), dict) else {}
        try:
            ms = max(1500, min(8000, int(p.get("max_speed", DEFAULT_PHYSICS["max_speed"]))))
        except (TypeError, ValueError):
            ms = DEFAULT_PHYSICS["max_speed"]
        try:
            bn = max(0.20, min(0.95, float(p.get("bounce", DEFAULT_PHYSICS["bounce"]))))
        except (TypeError, ValueError):
            bn = DEFAULT_PHYSICS["bounce"]
        try:
            dr = max(0.02, min(0.80, float(p.get("drag", DEFAULT_PHYSICS["drag"]))))
        except (TypeError, ValueError):
            dr = DEFAULT_PHYSICS["drag"]
        grav = bool(p.get("gravity", DEFAULT_PHYSICS["gravity"]))
        try:
            ga = max(800, min(4500, int(p.get("g_accel", DEFAULT_PHYSICS["g_accel"]))))
        except (TypeError, ValueError):
            ga = DEFAULT_PHYSICS["g_accel"]
        return ms, bn, dr, grav, ga

    def edit_physics(self):
        ms, bn, dr, grav, ga = self._phys()
        d = QDialog()
        d.setWindowTitle("大肥鱼输入法 · 抛扔手感与重力设置")
        d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        box = QVBoxLayout(d)
        form = QFormLayout()
        s_speed = QSpinBox()
        s_speed.setRange(1500, 8000)
        s_speed.setSingleStep(250)
        s_speed.setSuffix(" px/s")
        s_speed.setValue(ms)
        s_bounce = QDoubleSpinBox()
        s_bounce.setRange(0.20, 0.95)
        s_bounce.setSingleStep(0.05)
        s_bounce.setDecimals(2)
        s_bounce.setValue(bn)
        s_drag = QDoubleSpinBox()
        s_drag.setRange(0.02, 0.80)
        s_drag.setSingleStep(0.02)
        s_drag.setDecimals(2)
        s_drag.setValue(dr)
        c_grav = QCheckBox("开启桌面重力（松手自然落向屏幕底边）")
        c_grav.setChecked(grav)
        s_ga = QSpinBox()
        s_ga.setRange(800, 4500)
        s_ga.setSingleStep(200)
        s_ga.setSuffix(" px/s²")
        s_ga.setValue(ga)
        form.addRow("抛扔速度上限：", s_speed)
        form.addRow("四边反弹弹性：", s_bounce)
        form.addRow("空气阻尼（每秒保留率，越大越滑）：", s_drag)
        form.addRow(c_grav)
        form.addRow("重力加速度：", s_ga)
        box.addLayout(form)
        tip = QLabel("保存后当场生效，直接甩两下即可试手感，不用重启桌宠。")
        tip.setStyleSheet("color: palette(mid);")
        box.addWidget(tip)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        reset = QPushButton("恢复默认")
        reset.clicked.connect(lambda: (
            s_speed.setValue(DEFAULT_PHYSICS["max_speed"]),
            s_bounce.setValue(DEFAULT_PHYSICS["bounce"]),
            s_drag.setValue(DEFAULT_PHYSICS["drag"]),
            c_grav.setChecked(DEFAULT_PHYSICS["gravity"]),
            s_ga.setValue(DEFAULT_PHYSICS["g_accel"]),
        ))
        btns.addButton(reset, QDialogButtonBox.ButtonRole.ResetRole)
        btns.accepted.connect(d.accept)
        btns.rejected.connect(d.reject)
        box.addWidget(btns)
        if d.exec():
            self.cfg["physics"] = {
                "max_speed": s_speed.value(),
                "bounce": round(s_bounce.value(), 2),
                "drag": round(s_drag.value(), 2),
                "gravity": c_grav.isChecked(),
                "g_accel": s_ga.value(),
            }
            self.save()
            if c_grav.isChecked():
                a = self._area()
                if self.y() < a.bottom() - self.height() + 1:
                    self.posf = QPointF(self.pos())
                    self.vel = QPointF(0.0, 20.0)
                    self.wake()

    def _glide(self, dt: float):
        if self.dragging or self.vel.isNull():
            return
        _, bounce, drag, grav, ga = self._phys()
        a = self._area()
        if grav:
            self.vel.setY(self.vel.y() + ga * dt)
        self.posf += self.vel * dt
        self.vel.setX(self.vel.x() * (drag ** dt))
        if not grav:
            self.vel.setY(self.vel.y() * (drag ** dt))
        x, y = self.posf.x(), self.posf.y()
        right, bottom = a.right() - self.width() + 1, a.bottom() - self.height() + 1
        hit_edge, hit_speed = "", 0.0
        if x < a.left():
            hit_edge, hit_speed = "left", abs(self.vel.x())
            self.vel.setX(-self.vel.x() * bounce)
        elif x > right:
            hit_edge, hit_speed = "right", abs(self.vel.x())
            self.vel.setX(-self.vel.x() * bounce)
        if y < a.top():
            if abs(self.vel.y()) >= hit_speed:
                hit_edge, hit_speed = "top", abs(self.vel.y())
            self.vel.setY(-self.vel.y() * bounce)
        elif y > bottom:
            if abs(self.vel.y()) >= hit_speed:
                hit_edge, hit_speed = "bottom", abs(self.vel.y())
            if grav and abs(self.vel.y()) < 160:
                self.vel.setY(0.0)
                self.vel.setX(self.vel.x() * 0.75)
            else:
                self.vel.setY(-self.vel.y() * bounce)
        self.posf = QPointF(max(a.left(), min(x, right)), max(a.top(), min(y, bottom)))
        self._move(self.posf.toPoint())
        if hit_edge:
            self._on_edge_hit(hit_edge, hit_speed, from_throw=True)
        settled = (abs(self.vel.x()) < 25 and abs(self.vel.y()) < 25
                   and (not grav or self.posf.y() >= bottom - 1))
        if settled:
            self.vel = QPointF()
            cur = self.pending or self.player
            if cur and cur.clip == DRAG:
                if grav and self._has_clip(SQUASH):
                    self.play(SQUASH)
                else:
                    self.play(IDLE, loop=True)
                self.squish_vel = 0.9
            self.save()

    def _dodge(self, now: float, dt: float):
        """打字时候选窗压过来就让到最近的空处，打完回原位。"""
        if self.dragging or self.press is not None or not self.vel.isNull():
            return
        if now >= self.next_dodge and (self.typing or self.home is not None):
            self.next_dodge = now + 0.05
            cand = dodge.candidate_rect() if self.cfg.get("dodge", True) else None
            if cand is not None:
                self.clear_since = now
                at = QRect(self.goal or self.pos(), self.size())
                if dodge.body(at).intersects(cand):
                    base = self.home or self.pos()
                    step = dodge.escape(QRect(base, self.size()), cand, self._area())
                    if step is not None and not step.isNull():
                        self.home, self.goal = base, base + step
            elif self.home is not None and (not self.typing or not self.cfg.get("dodge", True)) and now - self.clear_since > 0.6:
                self.goal = self.home
        if self.goal is not None:
            left = QPointF(self.goal - self.pos())
            k = 1 - 0.000001 ** dt  # 先快后慢，约 0.2 秒到位
            step = left * k
            if abs(left.x()) + abs(left.y()) < 3:
                self._move(self.goal)
                if self.goal == self.home:
                    self.home = None
                self.goal = None
            else:
                one = lambda v: round(v) or (1 if v > 0 else -1 if v < 0 else 0)
                self._move(self.pos() + QPoint(one(step.x()), one(step.y())))

    def _stay(self):
        """用户动手了：就以现在的位置为准，不再回去。"""
        self.home = self.goal = None

    def _go_home(self):
        if self.home is not None:
            self.move(self.home)
        self._stay()

    def _move(self, p: QPoint):
        if p != self.pos():
            self.move(p)
            if self.bubble.isVisible():
                self.bubble.place(self.geometry())
            if self.record:
                self.stats.moves.append(clock())

    def wake(self):
        self.timer.setInterval(3)

    def begin_drag(self):
        self.dragging, self.vel = True, QPointF()
        self._throw_bounces = 0
        self._last_active = clock()
        self._wake_from_sleep(play_wake=False)
        self._stop_stroll(resume_idle=False)
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.bubble.dismiss()
        self.wake()
        cur = self.pending or self.player
        if clock() < self.dizzy_until:
            if not (cur and cur.clip == DIZZY):
                self.play(DIZZY, loop=True)
        else:
            self.play(DRAG, loop=True)

    def end_drag(self):
        self.dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.posf = QPointF(self.pos())
        now = clock()
        t = [p for p in self.trail if now - p[0] < 0.1]
        self.vel = QPointF()
        max_speed, _, _, grav, _ = self._phys()
        if len(t) >= 2 and t[-1][0] - t[0][0] > 0.01:
            v = (t[-1][1] - t[0][1]) / (t[-1][0] - t[0][0])
            self.vel = QPointF(max(-max_speed, min(max_speed, v.x())), max(-max_speed, min(max_speed, v.y())))
        if grav and self.vel.isNull():
            a = self._area()
            if self.y() < a.bottom() - self.height() + 1:
                self.vel = QPointF(0.0, 20.0)
        if abs(self.vel.x()) + abs(self.vel.y()) < 350 and not (grav and not self.vel.isNull()):
            if now >= self.dizzy_until:
                self.play(IDLE, loop=True)
            self.squish_vel = 0.8
        self.save()

    def _click_zone(self, pos: QPointF) -> str:
        rx = pos.x() / max(1, self.width())
        ry = pos.y() / max(1, self.height())
        if ry < 0.40:
            return "head"
        if ry <= 0.72 and 0.25 <= rx <= 0.75:
            return "belly"
        return "tail"

    def react(self, zone: str | None = None):
        self.wake()
        self._last_active = clock()
        self._stop_stroll(resume_idle=False)
        if self.sleeping:
            self._wake_from_sleep(play_wake=True)
            if self.use_config and self.cfg.get("interact", True) and not self.typing and not self.panel.isVisible():
                self.bubble.show_note("唔……被叫醒啦，揉揉眼睛～", self.geometry(), ms=4000)
            return
        pool = [c for c in CLICKS if self._has_clip(c)]
        if self.use_config:
            pool += [c for _, c, _ in self.bond.unlocked_clips() if self._has_clip(c) and c not in pool]
        choices = [c for c in pool if c != self.last_click] or pool
        name = random.choice(choices)
        self.last_click = name
        self.play(name)
        if name in TALENTS:
            self.spawn_particles("star", 5)
            quote = random.choice(["看我表演一个绝活！", "怎么样，厉害吧～", "锵锵！才艺时间到！"])
        else:
            if zone == "head":
                self.spawn_particles("heart", 4)
            _, quote = self.bond.pick_zone_click(zone or "belly", None)
        notices = self.bond.on_click()
        self._queue_notices(notices)
        if self.use_config and self.cfg.get("interact", True) and not self.typing and not self.panel.isVisible():
            if not self._pop_notice():
                self.bubble.show_note(quote, self.geometry(), ms=4500)

    def feed_snack(self):
        ok, notices = self.bond.on_feed_snack()
        if not ok:
            self.bubble.show_note("小鱼干吃完啦，每打满 100 字会再攒 1 颗哦～", self._anchor(), ms=4500)
            return
        self._last_active = clock()
        self._wake_from_sleep(play_wake=False)
        self._stop_stroll(resume_idle=False)
        self._feel(EAT)
        self.spawn_particles("heart", 6)
        self._queue_notices(notices)
        if self.profile_win.isVisible():
            self.profile_win.refresh()
        if not self._pop_notice():
            self.bubble.show_note(f"嗷呜！小鱼干好好吃～ +6 好感（余 {self.bond.snacks} 颗）", self._anchor(), ms=4500)

    def _show_quiz(self, word):
        """空闲 1 秒二选一小测，不强迫、答错不扣分。"""
        others = [w.zh for w in self.book.rows() if w.zh != word.zh] if self.book else []
        distractor = random.choice(others) if others else random.choice([x for x in QUIZ_FILLERS if x != word.zh])
        choices = [(word.zh, True), (distractor, False)]
        random.shuffle(choices)

        def _answer(ok: bool, w=word):
            notices = self.bond.on_quiz(ok)
            self._queue_notices(notices)
            if ok:
                self._feel(CHEER)
                self.spawn_particles("star", 6)
                if not self._pop_notice():
                    self.bubble.show_note(f"答对啦！{w.word} = {w.zh}（+4 好感）", self.geometry(), ms=4500)
            else:
                self.bubble.show_note(f"没关系，{w.word} 是「{w.zh}」～", self.geometry(), ms=5000)

        actions = [(zh[:14], lambda ok=ok: _answer(ok)) for zh, ok in choices]
        self.bubble.show_note(f"一秒小测：{word.word} 是什么意思？", self.geometry(), actions=actions, ms=12000)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.MiddleButton:
            self.paste()
        if e.button() == Qt.MouseButton.LeftButton:
            self.vel = QPointF()
            self._stay()
            self.press, self.trail = e.globalPosition().toPoint(), []
            self.grab_at = self.press - self.pos()

    def mouseMoveEvent(self, e):
        if self.press is None:
            return
        g = e.globalPosition()
        if not self.dragging and (g.toPoint() - self.press).manhattanLength() > 3:
            self.begin_drag()
        if self.dragging:
            self.trail = [*self.trail[-30:], (clock(), g)]
            target = g.toPoint() - self.grab_at
            a = self._area()
            right, bottom = a.right() - self.width() + 1, a.bottom() - self.height() + 1
            now = clock()
            # 拖到无相邻屏幕的外边界时直接触发眩晕（优先级高于拖拽）
            hit = ""
            if target.x() < a.left() and QGuiApplication.screenAt(QPoint(a.left() - 2, target.y() + self.height() // 2)) is None:
                hit = "left"
            elif target.x() > right and QGuiApplication.screenAt(QPoint(a.right() + 2, target.y() + self.height() // 2)) is None:
                hit = "right"
            elif target.y() < a.top() and QGuiApplication.screenAt(QPoint(target.x() + self.width() // 2, a.top() - 2)) is None:
                hit = "top"
            elif target.y() > bottom and QGuiApplication.screenAt(QPoint(target.x() + self.width() // 2, a.bottom() + 2)) is None:
                hit = "bottom"
            if hit:
                self._on_edge_hit(hit, 400.0)
            self._move(target)

    def perform_talent(self):
        """双击随机才艺表演。"""
        self._last_active = clock()
        self._wake_from_sleep(play_wake=False)
        self._stop_stroll(resume_idle=False)
        pool = [c for c in TALENTS if self._has_clip(c)] + [c for _, c, _ in self.bond.unlocked_clips() if self._has_clip(c)]
        if not pool:
            return self.react("head")
        clip = random.choice(pool)
        self._feel(clip)
        self.spawn_particles("star", 5)

    def draw_fortune(self):
        """今日一签 + 幸运英语词。"""
        pool = [(w.word, w.zh) for w in self.book.rows()] if self.book else None
        text = self.bond.daily_fortune(pool)
        self._feel(CHEER)
        self.spawn_particles("star", 6)
        self.bubble.show_note(text, self._anchor(), ms=9000)

    def ask_focus(self):
        """弹窗自定义专注时长（1–240 分钟），并记住上次选的时长。"""
        d = QDialog()
        d.setWindowTitle("大肥鱼输入法 · 自定义专注时长")
        d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        box = QVBoxLayout(d)
        form = QFormLayout()
        spin = QSpinBox()
        spin.setRange(1, 240)
        spin.setSingleStep(5)
        spin.setSuffix(" 分钟")
        last = self.cfg.get("focus_minutes", 25)
        spin.setValue(last if isinstance(last, int) and 1 <= last <= 240 else 25)
        form.addRow("专注时长：", spin)
        box.addLayout(form)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(d.accept)
        btns.rejected.connect(d.reject)
        box.addWidget(btns)
        if d.exec():
            mins = spin.value()
            self.cfg["focus_minutes"] = mins
            self.save()
            self.toggle_focus(mins)

    def toggle_focus(self, minutes: int = 25):
        now = clock()
        if self.focus_end > now:
            self.focus_end = 0.0
            self.update()
            self.bubble.show_note("已提前结束本次专注，辛苦啦～", self._anchor(), ms=4000)
            return
        self._wake_from_sleep(play_wake=False)
        self._stop_stroll(resume_idle=False)
        self.focus_total = minutes * 60.0
        self.focus_end = now + self.focus_total
        clips = [c for c in FOCUS_CLIPS if self._has_clip(c)]
        if clips and not self.cfg["still"]:
            self._feel(random.choice(clips))
        self.update()
        self.bubble.show_note(f"开始专注 {minutes} 分钟！期间小鱼会保持安静陪你～", self._anchor(), ms=5000)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.press is None:
            return
        self.press = None
        if self.dragging:
            self.end_drag()
        else:
            self.react(self._click_zone(e.position()))

    # ---- 菜单 ----
    def fill_menu(self, m: QMenu):
        m.clear()
        m.addAction(self.bond.menu_summary(), self.open_profile)
        snacks = self.bond.snacks
        m.addAction(f"投喂小鱼干（余 {snacks} 颗）", self.feed_snack).setEnabled(snacks > 0)
        m.addAction("今日一签", self.draw_fortune)
        now = clock()
        if self.focus_end > now:
            left = int(self.focus_end - now)
            m.addAction(f"结束专注（剩余 {left // 60:02d}:{left % 60:02d}）", self.toggle_focus)
        else:
            fmenu = m.addMenu("陪我专注")
            for mins, label in ((15, "15 分钟"), (25, "25 分钟（番茄钟）"), (45, "45 分钟"), (60, "60 分钟")):
                fmenu.addAction(label, lambda _=False, n=mins: self.toggle_focus(n))
            fmenu.addSeparator()
            fmenu.addAction("自定义时长…", self.ask_focus)
        m.addSeparator()
        m.addAction("和大肥鱼聊天 / 分析文件…", self.open_chat)
        key = str(self.cfg["hotkey"]).upper() if not self.hotkey or self.hotkey.ok else "快捷键被占用"
        m.addAction(f"翻译选中的文字：{key}").setEnabled(False)
        m.addAction("翻译剪贴板", self.paste)
        if self.book:
            n = self.book.due_count()
            m.addAction(f"复习（{n}）" if n else "复习（今天没有）", self.start_review).setEnabled(n > 0)
            m.addAction("单词本", self.open_book)
        else:
            m.addAction(self.book_error or "单词本未启用").setEnabled(False)
        m.addAction("补充英文…", lambda: self.gloss_win.open())
        m.addAction("翻译设置…", lambda: edit_settings())
        m.addSeparator()
        self._key_menu(m, "收藏快捷键", "hotkey_star", STAR_KEYS)
        self._key_menu(m, "翻译快捷键", "hotkey", GRAB_KEYS)
        sizes = m.addMenu("大小")
        group = QActionGroup(sizes)
        for name in SIZES:
            a = QAction(name, group)
            a.setCheckable(True)
            a.setChecked(name == self.cfg["size"])
            a.triggered.connect(lambda _=False, n=name: self.set_size(n))
            sizes.addAction(a)
        still = m.addAction("静止模式（省电）")
        still.setCheckable(True)
        still.setChecked(self.cfg["still"])
        still.toggled.connect(self.set_still)
        interact = m.addAction("互动与自言自语")
        interact.setCheckable(True)
        interact.setChecked(bool(self.cfg.get("interact", True)))
        interact.toggled.connect(lambda on: (self.cfg.__setitem__("interact", on), self.save()))
        stroll = m.addAction("空闲摸鱼散步")
        stroll.setCheckable(True)
        stroll.setChecked(bool(self.cfg.get("stroll", True)))
        stroll.toggled.connect(lambda on: (self.cfg.__setitem__("stroll", on), self._stop_stroll(True) if not on else None, self.save()))
        m.addAction("抛扔手感与重力设置…", self.edit_physics)
        if self.listener:
            key = str(self.cfg["hotkey_star"]).upper() if not self.star_key or self.star_key.ok else "快捷键被占用"
            m.addAction(f"收藏刚打的词：{key}", self.star_recent)
            state = self.listener.error or ("已连上大肥鱼输入法" if self.ime_online else "在等输入法，打几个字就会连上")
            m.addAction(state).setEnabled(False)
            talk = m.addAction("打字后冒泡")
            talk.setCheckable(True)
            talk.setChecked(bool(self.cfg.get("bubble", True)))
            talk.toggled.connect(self.set_bubble)
            bmode = m.addMenu("冒泡提示词范围")
            bgroup = QActionGroup(bmode)
            cur_mode = self.cfg.get("bubble_mode", "more" if self.use_config else "strict")
            for k, (label, *_) in BUBBLE_MODES.items():
                a = QAction(label, bgroup)
                a.setCheckable(True)
                a.setChecked(k == cur_mode)
                a.triggered.connect(lambda _=False, k=k: (self.cfg.__setitem__("bubble_mode", k), self.save()))
                bmode.addAction(a)
            bmode.addSeparator()
            n_muted = len(self._muted_list())
            bmode.addAction(f"清空已屏蔽词（{n_muted}）", self._clear_muted).setEnabled(n_muted > 0)
            away = m.addAction("打字时给候选窗让路")
            away.setCheckable(True)
            away.setChecked(bool(self.cfg.get("dodge", True)))
            away.toggled.connect(lambda on: (self.cfg.__setitem__("dodge", on), self.save()))
        m.addSeparator()
        boot = m.addAction("开机自动启动")
        boot.setCheckable(True)
        boot.setChecked(autostart.enabled())
        boot.toggled.connect(self.set_autostart)
        m.addAction("隐藏 / 显示", self.toggle)
        m.addAction("退出", self.quit)

    def set_size(self, name):
        self._go_home()
        self.cfg["size"] = name
        self.wake()
        self._apply_size()
        self.save()

    def set_still(self, on):
        self.cfg["still"] = on
        self.wake()
        if on and self.pending and self.pending.clip == LOOK:  # 正要东张西望就别看了
            self.pending.stop()
            self.pending = None
        if not on and self.player is None:
            self.play(IDLE, loop=True)
        self.save()

    def contextMenuEvent(self, e):
        self.menu = QMenu()
        self.fill_menu(self.menu)
        self.menu.popup(e.globalPos())

    def _pause(self):
        self.timer.stop()
        self._go_home()
        self.bubble.dismiss()
        self.hide()
        for p in (self.player, self.pending):
            if p:
                p.stop()
        self.player = self.pending = self.old = None
        self.vel, self.dragging, self.press = QPointF(), False, None

    def _resume(self):
        self.show()
        self.play(IDLE, loop=True)
        self.last_tick = clock()
        self.timer.start(3)

    def toggle(self):
        self.auto_hidden = False
        if self.isVisible():
            self._pause()
        else:
            self._resume()

    def _check_fullscreen(self):
        if self.record:
            return
        self.bond.save()
        if self.book and self.book.today() != self.day:  # 换日：刷新数量、做当天备份
            self.day = self.book.today()
            self.book.backup()
            self._book_changed()
        full = winapi.fullscreen_active()
        if full and self.isVisible() and not self.dragging:
            self.auto_hidden = True
            self._pause()
        elif not full and self.auto_hidden:
            self.auto_hidden = False
            self._resume()
        if full or not self.isVisible() or self.dragging or self.typing or self.panel.isVisible() or self.bubble.isVisible():
            return
        now = clock()
        # 番茄钟倒计时完成
        if self.focus_end > 0.0:
            if now >= self.focus_end:
                self.focus_end = 0.0
                self._queue_notices(self.bond.on_pomodoro_done())
                self._feel(FIREWORK if self._has_clip(FIREWORK) else CHEER)
                self.spawn_particles("star", 10)
                self.update()
                self.bubble.show_note(f"专注 {max(1, round(self.focus_total / 60))} 分钟完成！起来喝口水吧～ +20 好感 +3 颗小鱼干",
                                      self.geometry(), ms=9000)
                return
            self.update()  # 刷新底部专注进度条
            return  # 专注期间安静陪伴，不弹闲聊/散步/小测
        if self._notices and now - self._session_last > 2.0:
            self._pop_notice()
            return
        # 每日一次温和待复习提醒（仅正式运行）
        if self.use_config and self.book and now - self._started_at > 8.0:
            today = self.book.today().isoformat()
            if self._reminded_day != today:
                self._reminded_day = today
                due = self.book.due_count()
                if due > 0:
                    self._feel(THINK)
                    self.bubble.show_note(
                        f"今天有 {due} 个词待复习，花一两分钟看看吧～",
                        self.geometry(),
                        action=("开始复习", lambda: (self.bubble.dismiss(), self.start_review())),
                        ms=10000,
                    )
                    return
        # 深夜自动犯困睡觉（23:30–04:00 且空闲满 3 分钟）
        dt_now = self.bond.now()
        late = (dt_now.hour == 23 and dt_now.minute >= 30) or dt_now.hour < 4
        if (self.use_config and late and not self.sleeping and not self.cfg["still"]
                and now - self._last_active >= 180 and self._has_clip(SLEEP)):
            self._stop_stroll(resume_idle=False)
            self.sleeping = True
            self._next_zzz = now + 1.5
            self.play(YAWN if self._has_clip(YAWN) else SLEEP, loop=not self._has_clip(YAWN))
            return
        if self.sleeping:
            return
        # 节日问候（当天一次）
        today_str = self.bond.today_str()
        if self.use_config and self.cfg.get("interact", True) and self._holiday_day != today_str and now - self._started_at > 5.0:
            self._holiday_day = today_str
            if hol := self.bond.today_holiday():
                self._feel(FIREWORK if self._has_clip(FIREWORK) else CHEER)
                self.spawn_particles("star", 8)
                self.bubble.show_note(hol[1], self.geometry(), ms=9000)
                return
        # 饭点提醒（午饭 12:00–13:00，晚饭 18:00–19:00，各一次）
        meal_key = f"{today_str}-lunch" if dt_now.hour == 12 else (f"{today_str}-dinner" if dt_now.hour == 18 else "")
        if (self.use_config and self.cfg.get("interact", True) and meal_key and meal_key not in self._meal_done
                and now - self._started_at > 15.0):
            self._meal_done.add(meal_key)
            if self._has_clip(MEAL) and not self.cfg["still"]:
                self._feel(MEAL)
            self.bubble.show_note("到饭点啦，记得按时吃饭，小鱼陪你干饭～", self.geometry(), ms=7500)
            return
        # 空闲摸鱼散步
        if (self.use_config and self.cfg.get("stroll", True) and not self.cfg["still"]
                and self.stroll_target is None and self.goal is None and now >= self.next_stroll
                and now - self._last_active > 30 and self._has_clip(WALK)):
            self.next_stroll = now + random.uniform(180, 320)
            a = self._area()
            max_x = a.right() - self.width() + 1
            step = random.randint(120, 220) * random.choice((-1, 1))
            tx = max(a.left(), min(self.x() + step, max_x))
            if abs(tx - self.x()) >= 40:
                self.stroll_target = tx
                self.facing_left = tx < self.x()
                self.play(WALK, loop=True)
                return
        # 空闲自言自语 / 一秒二选一小测（学习版）
        if self.use_config and self.cfg.get("interact", True) and now > self.next_idle_talk:
            self.next_idle_talk = now + random.uniform(210, 390)
            word = None
            if self.book:
                learning = self.book.rows(state=LEARNING)
                if learning and random.random() < 0.7:
                    word = random.choice(learning)
            if word is not None and random.random() < 0.55:
                if not self.cfg["still"]:
                    self._feel(THINK)
                self._show_quiz(word)
            else:
                if not self.cfg["still"]:
                    self._feel(THINK)
                self.bubble.show_note(self.bond.idle_line(word), self.geometry(), ms=6000)

    def quit(self):
        self.save()
        self.bond.save(force=True)
        self._pause()
        self.panel.dismiss()
        self.panel.server.stop()
        self.calm.stop()
        self.profile_win.close()
        self.chat_win.close()
        if self.listener:
            self.listener.stop()
        if self.book:
            self.book_win.close()
            self.review_win.close()
            self.gloss_win.close()
            self.book.close()
            self.book = None
        for k in (self.hotkey, self.star_key):
            if k:
                k.stop()
        QApplication.quit()


def make_tray(pet: Pet) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(QIcon(str(ROOT / "assets" / "icon.png")), pet)
    pet.tray = tray
    pet.update_tip()
    tray.menu = QMenu()
    pet.fill_menu(tray.menu)
    tray.menu.aboutToShow.connect(lambda: pet.fill_menu(tray.menu))
    tray.setContextMenu(tray.menu)
    tray.activated.connect(
        lambda r: pet.toggle() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()
    return tray
