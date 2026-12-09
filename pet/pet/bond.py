"""桌宠好感度与日常陪伴统计：只记数字与成就，绝不保存任何打字内容。"""
import hashlib
import json
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .words import FORGOT, day_of

DATA = Path(__file__).parent.parent / "data"
BOND_FILE = DATA / "bond.json"

# (等级, 所需好感, 称号)
LEVELS: list[tuple[int, int, str]] = [
    (1, 0, "初次见面"),
    (2, 100, "桌面饭搭子"),
    (3, 300, "词库同桌"),
    (4, 700, "默契拍档"),
    (5, 1500, "键盘灵魂伴侣"),
    (6, 3000, "满级大肥鱼羁绊"),
]

# 每日打字字数里程碑（中文字 + 英文词）
DAILY_MILESTONES: list[tuple[int, str, str]] = [
    (500, "d500", "今天已经一起敲了 500 字啦，状态不错！"),
    (2000, "d2000", "今日达成 2,000 字，小鱼给你鼓鼓掌！"),
    (5000, "d5000", "今日突破 5,000 字！记得活动一下手腕～"),
]

# 成就定义：(id, 名称, 说明)
ACHIEVEMENTS: list[tuple[str, str, str]] = [
    ("first_words", "初试啼声", "通过大肥鱼输入法累计打出 100 字"),
    ("k_day", "千字斩", "单日累计打出 1,000 字"),
    ("five_k_day", "码字狂魔", "单日累计打出 5,000 字"),
    ("en_flow", "英文流", "单日英文模式打出 30 个词"),
    ("first_star", "拾词起航", "收藏第 1 个生词"),
    ("first_master", "真正掌握", "通过复习掌握第 1 个词"),
    ("streak_7", "七日之约", "连续陪伴 7 天"),
    ("night_owl", "深夜码字人", "凌晨 0:00–4:00 仍在敲字"),
    ("pet_lover", "摸鱼达人", "累计点击互动 50 次"),
    ("pinball", "桌面弹球大师", "单次抛扔连续撞击 3 面屏幕边界"),
    ("quiz_ace", "秒答达人", "气泡二选一小测累计答对 5 次"),
    ("feeder", "投喂官", "累计投喂小鱼干 10 次"),
    ("gourmet", "桌面美食家", "拖入 5 次文件给小鱼尝一口"),
    ("focus_master", "专注达人", "完成 1 次番茄钟伴读"),
]
ACH_MAP = {aid: (name, desc) for aid, name, desc in ACHIEVEMENTS}

FORTUNE_RANKS = [
    ("大吉", "今日运势拉满，写的代码一把过、思路一路顺！"),
    ("中吉", "稳中向好，适合攻克一个搁置已久的小难题～"),
    ("灵感吉", "今天容易冒出好点子，遇到灵感记得顺手记下来！"),
    ("摸鱼吉", "张弛有度才走得远，适当喝水摸鱼也有好运气～"),
]
FORTUNE_FALLBACK_WORDS = [
    ("converge", "收敛"), ("heuristic", "启发式的"), ("resilient", "有韧性的"),
    ("synergy", "协同效应"), ("serendipity", "意外惊喜"), ("lucid", "清晰明了的"),
    ("catalyst", "催化剂"), ("momentum", "势头，动量"), ("paradigm", "范式"),
]
DAILY_CHAT_XP_CAP = 16

# 好感等级解锁的专属动作：(最低等级, 素材名, 展示名)
LEVEL_CLIPS: list[tuple[int, str, str]] = [
    (2, "写代码", "写代码"),
    (3, "撸猫", "撸猫"),
    (4, "可爱宅舞", "可爱宅舞"),
    (5, "鲸鱼吐泡泡特效", "鲸鱼吐泡泡"),
]

# 公历节日问候：(月, 日) -> (节日名, 问候语)
HOLIDAYS: dict[tuple[int, int], tuple[str, str]] = {
    (1, 1): ("元旦", "新年快乐！新的一年也一起开心敲字学英语吧～"),
    (2, 14): ("情人节", "节日快乐！今天小鱼给你比个心～"),
    (6, 1): ("儿童节", "儿童节快乐！不管几岁都要保持好奇心哦～"),
    (10, 31): ("万圣节", "不给小鱼干就捣蛋！万圣节快乐～"),
    (12, 25): ("圣诞节", "圣诞快乐！愿你的桌面上永远有好运和好词～"),
    (12, 31): ("跨年夜", "一年最后一天啦，辛苦了！明年继续并肩作战～"),
}

ZONE_QUOTES = {
    "head": ["摸摸头好舒服～", "嘿嘿，再多摸两下嘛～", "被表扬的感觉真好！"],
    "belly": ["哈哈哈肚皮好痒！", "别挠啦，笑得气泡都要冒出来了～", "救命哈哈哈要翻肚皮啦！"],
    "tail": ["喂！鱼尾不能随便捏啦！", "突、突然戳这边干嘛……", "哼，再戳尾巴就生气了哦！"],
}

DAILY_TYPING_XP_CAP = 60
DAILY_CLICK_XP_CAP = 10
DAILY_TRANS_XP_CAP = 20

CLICKS_SHY = ["点击回应-傲娇生气", "点击回应-害羞惊讶"]
CLICKS_WARM = ["点击回应-开心跃动", "点击回应-挠痒咯咯笑", "点击回应-元气挥手"]
ALL_CLICKS = CLICKS_SHY + CLICKS_WARM

CLICK_QUOTES = {
    "点击回应-傲娇生气": ["别老戳我啦，好好打字！", "哼，再戳就不帮你记单词了！", "喂！鱼鳍很痒的！"],
    "点击回应-害羞惊讶": ["哇，吓我一跳！", "突、突然点我干嘛……", "诶？是在叫我吗？"],
    "点击回应-开心跃动": ["嘿嘿，今天也在认真码字呢！", "贴贴！加油加油～", "被夸奖的感觉真好！"],
    "点击回应-挠痒咯咯笑": ["哈哈哈好痒！", "别挠啦，笑得气泡都要冒出来了～", "再挠我就要翻肚皮啦！"],
    "点击回应-元气挥手": ["嗨！需要查词随时叫我～", "元气满满，继续冲！", "我在呢，一直陪着你！"],
}


@dataclass
class Notice:
    kind: str   # "level" | "achievement" | "milestone"
    text: str
    clip: str = "工作状态-雀跃庆祝"


def level_info(xp: int) -> tuple[int, str, int, int | None]:
    """返回 (等级, 称号, 当前级起始XP, 下一级所需XP或None)。"""
    cur = LEVELS[0]
    nxt = None
    for i, lv in enumerate(LEVELS):
        if xp >= lv[1]:
            cur = lv
            nxt = LEVELS[i + 1][1] if i + 1 < len(LEVELS) else None
        else:
            break
    return cur[0], cur[2], cur[1], nxt


def _default_state(today: str) -> dict:
    return {
        "xp": 0,
        "total_zh": 0,
        "total_en": 0,
        "total_commits": 0,
        "total_stars": 0,
        "total_reviews": 0,
        "total_mastered": 0,
        "total_translates": 0,
        "total_clicks": 0,
        "streak_days": 0,
        "last_active_day": "",
        "today": today,
        "today_zh": 0,
        "today_en": 0,
        "today_reviews": 0,
        "today_typing_xp": 0,
        "today_click_xp": 0,
        "today_trans_xp": 0,
        "today_chat_xp": 0,
        "zh_rem": 0,
        "en_rem": 0,
        "snacks": 2,
        "snack_rem": 0,
        "total_feeds": 0,
        "total_quiz_ok": 0,
        "pinball_best": 0,
        "total_files": 0,
        "total_pomodoros": 0,
        "total_chats": 0,
        "today_milestones": [],
        "achievements": [],
        "history": {},
    }


class BondStore:
    """只存纯数值统计和成就 ID，不存任何文本内容。`path=False` 表示仅内存运行（测试用）。"""

    def __init__(self, path: Path | bool | None = None, now=datetime.now):
        self.now = now
        self.path: Path | None = None if path is False else (path or BOND_FILE)
        self.data = _default_state(self.today_str())
        self._dirty = False
        if self.path and self.path.exists():
            try:
                loaded = json.loads(self.path.read_text("utf-8"))
                if isinstance(loaded, dict):
                    for k in self.data:
                        if k in loaded and type(loaded[k]) is type(self.data[k]):
                            self.data[k] = loaded[k]
            except (ValueError, OSError):
                pass
        self._rollover()

    def today_str(self) -> str:
        return day_of(self.now()).isoformat()

    def _rollover(self):
        t = self.today_str()
        if self.data["today"] != t:
            prev = self.data["today"]
            if self.data["today_zh"] or self.data["today_en"] or self.data["today_reviews"]:
                hist = self.data["history"]
                hist[prev] = {
                    "zh": self.data["today_zh"],
                    "en": self.data["today_en"],
                    "reviews": self.data["today_reviews"],
                }
                for old_k in sorted(hist)[:-14]:
                    del hist[old_k]
            self.data["today"] = t
            self.data["today_zh"] = 0
            self.data["today_en"] = 0
            self.data["today_reviews"] = 0
            self.data["today_typing_xp"] = 0
            self.data["today_click_xp"] = 0
            self.data["today_trans_xp"] = 0
            self.data["today_chat_xp"] = 0
            self.data["today_milestones"] = []
            self._dirty = True

    def _touch_active(self, notices: list[Notice]):
        self._rollover()
        t = self.today_str()
        last = self.data["last_active_day"]
        if last == t:
            return
        try:
            gap = (date.fromisoformat(t) - date.fromisoformat(last)).days if last else 0
        except ValueError:
            gap = 0
        self.data["streak_days"] = (self.data["streak_days"] + 1) if gap == 1 else 1
        self.data["last_active_day"] = t
        self._add_xp(10, notices)  # 每日首次互动/打字签到
        if self.data["streak_days"] >= 7:
            self._unlock("streak_7", notices)

    def _add_xp(self, amount: int, notices: list[Notice]):
        if amount <= 0:
            return
        old_lv = level_info(self.data["xp"])[0]
        self.data["xp"] += amount
        self._dirty = True
        new_lv, title, _, _ = level_info(self.data["xp"])
        if new_lv > old_lv:
            notices.append(Notice("level", f"好感度升到 Lv.{new_lv}「{title}」啦！"))

    def _unlock(self, aid: str, notices: list[Notice]):
        if aid in ACH_MAP and aid not in self.data["achievements"]:
            self.data["achievements"].append(aid)
            self._dirty = True
            name, desc = ACH_MAP[aid]
            notices.append(Notice("achievement", f"解锁成就「{name}」：{desc}"))

    def _check_typing_milestones(self, notices: list[Notice]):
        today_total = self.data["today_zh"] + self.data["today_en"]
        total_all = self.data["total_zh"] + self.data["total_en"]
        if total_all >= 100:
            self._unlock("first_words", notices)
        if today_total >= 1000:
            self._unlock("k_day", notices)
        if today_total >= 5000:
            self._unlock("five_k_day", notices)
        if self.data["today_en"] >= 30:
            self._unlock("en_flow", notices)
        if 0 <= self.now().hour < 4:
            self._unlock("night_owl", notices)
        for threshold, key, msg in DAILY_MILESTONES:
            if today_total >= threshold and key not in self.data["today_milestones"]:
                self.data["today_milestones"].append(key)
                self._dirty = True
                notices.append(Notice("milestone", msg))

    def on_typing_zh(self, char_count: int) -> list[Notice]:
        if char_count <= 0:
            return []
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_zh"] += char_count
        self.data["today_zh"] += char_count
        self.data["total_commits"] += 1
        self.data["zh_rem"] += char_count
        self.data["snack_rem"] += char_count
        if self.data["snack_rem"] >= 100:
            self.data["snacks"] += self.data["snack_rem"] // 100
            self.data["snack_rem"] %= 100
        gain = self.data["zh_rem"] // 50
        self.data["zh_rem"] %= 50
        if gain > 0:
            allow = max(0, DAILY_TYPING_XP_CAP - self.data["today_typing_xp"])
            add = min(gain, allow)
            self.data["today_typing_xp"] += add
            self._add_xp(add, notices)
        self._check_typing_milestones(notices)
        self._dirty = True
        return notices

    def on_typing_en(self, word_count: int = 1) -> list[Notice]:
        if word_count <= 0:
            return []
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_en"] += word_count
        self.data["today_en"] += word_count
        self.data["total_commits"] += 1
        self.data["en_rem"] += word_count
        self.data["snack_rem"] += word_count
        if self.data["snack_rem"] >= 100:
            self.data["snacks"] += self.data["snack_rem"] // 100
            self.data["snack_rem"] %= 100
        gain = self.data["en_rem"] // 10
        self.data["en_rem"] %= 10
        if gain > 0:
            allow = max(0, DAILY_TYPING_XP_CAP - self.data["today_typing_xp"])
            add = min(gain, allow)
            self.data["today_typing_xp"] += add
            self._add_xp(add, notices)
        self._check_typing_milestones(notices)
        self._dirty = True
        return notices

    def on_click(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_clicks"] += 1
        allow = max(0, DAILY_CLICK_XP_CAP - self.data["today_click_xp"])
        add = min(2, allow)
        if add > 0:
            self.data["today_click_xp"] += add
            self._add_xp(add, notices)
        if self.data["total_clicks"] >= 50:
            self._unlock("pet_lover", notices)
        self._dirty = True
        return notices

    def on_star(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_stars"] += 1
        self._add_xp(5, notices)
        self._unlock("first_star", notices)
        self._dirty = True
        return notices

    def on_review(self, grade: int, mastered: bool) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_reviews"] += 1
        self.data["today_reviews"] += 1
        self._add_xp(1 if grade == FORGOT else 3, notices)
        if mastered:
            self.data["total_mastered"] += 1
            self._add_xp(25, notices)
            self._unlock("first_master", notices)
        self._dirty = True
        return notices

    def on_translate(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_translates"] += 1
        allow = max(0, DAILY_TRANS_XP_CAP - self.data["today_trans_xp"])
        add = min(2, allow)
        if add > 0:
            self.data["today_trans_xp"] += add
            self._add_xp(add, notices)
        self._dirty = True
        return notices

    def on_gloss(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self._add_xp(8, notices)
        self._dirty = True
        return notices

    def on_feed_snack(self) -> tuple[bool, list[Notice]]:
        """投喂 1 颗小鱼干，返回 (是否成功, 通知列表)。"""
        if self.data["snacks"] <= 0:
            return False, []
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["snacks"] -= 1
        self.data["total_feeds"] += 1
        self._add_xp(6, notices)
        if self.data["total_feeds"] >= 10:
            self._unlock("feeder", notices)
        self._dirty = True
        return True, notices

    def on_pinball(self, bounces: int) -> list[Notice]:
        notices: list[Notice] = []
        if bounces > self.data["pinball_best"]:
            self.data["pinball_best"] = bounces
            self._dirty = True
        if bounces >= 3:
            self._unlock("pinball", notices)
        return notices

    def on_quiz(self, correct: bool) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        if correct:
            self.data["total_quiz_ok"] += 1
            self._add_xp(4, notices)
            if self.data["total_quiz_ok"] >= 5:
                self._unlock("quiz_ace", notices)
            self._dirty = True
        return notices

    def on_file_taste(self, ext: str) -> tuple[str, list[Notice]]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_files"] += 1
        if self.data["total_files"] >= 5:
            self._unlock("gourmet", notices)
        self._dirty = True
        e = ext.lower()
        if e in (".py", ".rs", ".js", ".ts", ".c", ".cpp", ".cs", ".java", ".go", ".html", ".css"):
            line = "代码味的零食，嘎嘣脆！需要我帮你看看吗？"
        elif e == ".pdf":
            line = "好厚一本 PDF，啃得牙酸，但可以帮你一起读！"
        elif e in (".doc", ".docx", ".md", ".txt"):
            line = "闻起来是文字的香气～"
        elif e in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"):
            line = "好香的像素块！不过我暂时只能看纯文字文件哦～"
        elif e in (".zip", ".7z", ".rar"):
            line = "哇，压缩包好硬，咬不动啦！"
        else:
            line = "嗷呜，尝了一口，味道好特别！"
        return line, notices

    def on_pomodoro_done(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_pomodoros"] += 1
        self.data["snacks"] += 3
        self._add_xp(20, notices)
        self._unlock("focus_master", notices)
        self._dirty = True
        return notices

    def on_flow_bonus(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["snacks"] += 2
        self._add_xp(8, notices)
        self._dirty = True
        return notices

    def on_chat(self) -> list[Notice]:
        notices: list[Notice] = []
        self._touch_active(notices)
        self.data["total_chats"] += 1
        allow = max(0, DAILY_CHAT_XP_CAP - self.data["today_chat_xp"])
        add = min(2, allow)
        if add > 0:
            self.data["today_chat_xp"] += add
            self._add_xp(add, notices)
        self._dirty = True
        return notices

    def daily_fortune(self, pool: list[tuple[str, str]] | None = None) -> str:
        """按当天日期生成固定“今日一签”+ 幸运英语词。"""
        self._rollover()
        seed = int.from_bytes(hashlib.md5(self.data["today"].encode()).digest()[:4], "little")
        rank, msg = FORTUNE_RANKS[seed % len(FORTUNE_RANKS)]
        words = pool if pool else FORTUNE_FALLBACK_WORDS
        word, zh = words[(seed >> 4) % len(words)]
        return f"【今日一签 · {rank}】幸运词：{word}（{zh}）\n{msg}"

    @property
    def snacks(self) -> int:
        return self.data["snacks"]

    def unlocked_clips(self) -> list[tuple[int, str, str]]:
        lv = self.level
        return [(req, clip, label) for req, clip, label in LEVEL_CLIPS if lv >= req]

    def today_holiday(self) -> tuple[str, str] | None:
        t = self.now()
        return HOLIDAYS.get((t.month, t.day))

    def pick_zone_click(self, zone: str, last_click: str | None) -> tuple[str, str]:
        """分区点击：head 摸头、belly 挠肚皮、tail 戳尾巴/边缘，且保证不连续重复同一动作。"""
        if zone == "head":
            pool = ["点击回应-开心跃动", "点击回应-元气挥手"]
        elif zone == "belly":
            pool = ["点击回应-挠痒咯咯笑", "点击回应-开心跃动"]
        else:
            pool = CLICKS_SHY
        choices = [c for c in pool if c != last_click] or pool
        clip = random.choice(choices)
        quote = random.choice(ZONE_QUOTES.get(zone, CLICK_QUOTES[clip]))
        return clip, quote

    def save(self, force: bool = False):
        if not self.path or (not self._dirty and not force):
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), "utf-8")
            tmp.replace(self.path)
            self._dirty = False
        except OSError:
            pass

    @property
    def xp(self) -> int:
        return self.data["xp"]

    @property
    def level(self) -> int:
        return level_info(self.xp)[0]

    @property
    def title(self) -> str:
        return level_info(self.xp)[1]

    def today_total(self) -> int:
        self._rollover()
        return self.data["today_zh"] + self.data["today_en"]

    def menu_summary(self) -> str:
        lv, title, _, _ = level_info(self.xp)
        return f"Lv.{lv} {title} · 好感 {self.xp} · 今日 {self.today_total()} 字"

    def pick_click(self, last_click: str | None) -> tuple[str, str]:
        """根据好感等级加权选点击动画，并返回一句短台词。"""
        lv = self.level
        pool = [c for c in ALL_CLICKS if c != last_click]
        if lv <= 2:
            weights = [3 if c in CLICKS_SHY else 1 for c in pool]
        elif lv == 3:
            weights = [1 for _ in pool]
        else:
            weights = [1 if c in CLICKS_SHY else 4 for c in pool]
        clip = random.choices(pool, weights=weights, k=1)[0]
        quote = random.choice(CLICK_QUOTES[clip])
        return clip, quote

    def idle_line(self, learning_word=None) -> str:
        """空闲时的轻量自言自语：优先温和提一个在学的词，或播报今日陪伴状态。"""
        self._rollover()
        candidates: list[str] = []
        if learning_word is not None:
            candidates.append(f"还记得「{learning_word.word}」吗？—— {learning_word.zh}")
            candidates.append(f"小鱼悄悄提醒：{learning_word.word} = {learning_word.zh}")
        today = self.today_total()
        if today > 0:
            candidates.append(f"今天已经一起敲了 {today} 字啦，继续保持节奏～")
        if self.data["streak_days"] >= 2:
            candidates.append(f"已经连续一起陪伴第 {self.data['streak_days']} 天啦！")
        lv = self.level
        if lv <= 2:
            candidates.extend(["有什么不懂的词，拖给我就能吃掉翻译哦。", "随时可以按快捷键让我查词～"])
        else:
            candidates.extend(["累了的话记得伸个懒腰，我帮你看守桌面。", "遇到好词别忘了顺手收藏呀～"])
        return random.choice(candidates)
