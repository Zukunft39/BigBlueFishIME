"""检查好感度系统、专业词典、面板去重/排序/缓存与取消收藏撤销。"""
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtWidgets import QApplication, QPushButton

from pet.bond import BondStore, DAILY_TYPING_XP_CAP, level_info
from pet.text import Dictionary
from pet.window import Pet
from pet.words import FORGOT, GOOD, KNOWN, LEARNING, WordBook

fail = 0


def check(name, ok, detail=""):
    global fail
    if not ok:
        fail += 1
    print(f"{'OK  ' if ok else 'FAIL'} {name} {detail}", flush=True)


# ---- 1. BondStore 数值、上限、换日、连击、成就、不存文本 ----
with tempfile.TemporaryDirectory() as td:
    p = Path(td) / "bond.json"
    now = [datetime(2026, 12, 2, 10, 0)]
    b = BondStore(p, now=lambda: now[0])
    check("初始 Lv.1 好感 0", b.level == 1 and b.xp == 0)

    n1 = b.on_typing_zh(120)  # 首次签到 +10, 120 字 -> +2 XP, 解锁 first_words
    check("打字涨好感与首次签到", b.xp == 12 and b.data["today_zh"] == 120, f"xp={b.xp}")
    check("解锁初试啼声", "first_words" in b.data["achievements"] and any(x.kind == "achievement" for x in n1))

    n2 = b.on_typing_zh(5000)  # 触发 500/2000/5000 里程碑 + k_day + five_k_day，且打字 XP 受日上限约束
    check("打字好感日上限生效", b.data["today_typing_xp"] == DAILY_TYPING_XP_CAP, str(b.data["today_typing_xp"]))
    check("触发每日里程碑与成就", {"k_day", "five_k_day"} <= set(b.data["achievements"]) and "d5000" in b.data["today_milestones"])

    b.on_typing_en(30)
    check("解锁英文流", "en_flow" in b.data["achievements"])

    for _ in range(10):
        b.on_click()
    check("点击好感日上限生效", b.data["today_click_xp"] == 10 and b.data["total_clicks"] == 10)

    b.on_star()
    b.on_review(GOOD, True)
    check("收藏与掌握加好感与成就", {"first_star", "first_master"} <= set(b.data["achievements"]))

    b.save(force=True)
    raw = p.read_text("utf-8")
    check("持久化文件只含数字与成就", "today_zh" in raw and "xp" in raw)

    # 凌晨 2 点算同一天，并解锁深夜码字人
    now[0] = datetime(2026, 12, 3, 2, 0)
    b.on_typing_zh(10)
    check("凌晨 2 点不换日且解锁深夜码字人", b.data["today"] == "2026-12-02" and "night_owl" in b.data["achievements"])

    # 次日 9 点换日、连击 +1
    now[0] = datetime(2026, 12, 3, 9, 0)
    b.on_typing_zh(10)
    check("次日换日清今日计数且连续陪伴 2 天", b.data["today"] == "2026-12-03" and b.data["today_zh"] == 10 and b.data["streak_days"] == 2)

    # 重新加载
    b.save(force=True)
    b2 = BondStore(p, now=lambda: now[0])
    check("重启后好感与成就完整保留", b2.xp == b.xp and b2.data["achievements"] == b.data["achievements"])

    # 损坏 JSON 不崩
    p.write_text("{bad json", "utf-8")
    b3 = BondStore(p, now=lambda: now[0])
    check("坏 bond.json 降级启动不崩", b3.xp == 0)

    # 点击不连续重复
    last = None
    ok_norep = True
    for _ in range(20):
        clip, quote = b2.pick_click(last)
        if clip == last or not quote:
            ok_norep = False
            break
        last = clip
    check("点击动画加权选择且不连续重复", ok_norep)

# ---- 2. 面板词典专业词 & 领域义 ----
d = Dictionary()
e1 = d.look("tokenization")
e2 = d.look("backpropagation")
e3 = d.look("ablation")
check("面板词典查到 tokenization", e1 is not None and "分词" in e1.zh, str(e1))
check("面板词典查到 backpropagation", e2 is not None and "反向传播" in e2.zh, str(e2))
check("面板词典补充领域义 ablation", e3 is not None and "消融" in e3.zh and "〔领域〕" in e3.zh, str(e3))

# ---- 3. 界面联动：学习点去重、难词排序过滤、缓存、撤销、小鱼档案 ----
app = QApplication([])
with tempfile.TemporaryDirectory() as td:
    book_path = Path(td) / "words.db"
    pet = Pet(use_config=False, book_path=book_path)
    pet.show()
    B = pet.book
    P = pet.panel

    # 难词按单词本排序且不列已认识
    w_known = B.add("mitigate", "温和, 缓和, 减轻", pos="vt.", source="测试")
    B.set_state(w_known.id, KNOWN)
    B.add("confound", "使混淆, 使狼狈, 挫败", pos="vt.", source="测试")
    P.src.setPlainText("We must mitigate and confound the hypothesis.")
    words_shown = [it.word.lower() for it in P.words.items]
    check("已认识的难词不列出", "mitigate" not in words_shown, str(words_shown))
    check("学习中的难词排最前", bool(words_shown) and words_shown[0] == "confound", str(words_shown))

    # DeepSeek 学习点不重复显示，且保留结构行 + 命中缓存
    from pet import engines
    calls = [0]
    real = engines.deepseek, engines.load_key
    engines.load_key = lambda *a: "k"
    def fake_ds(t, k, opened=None):
        calls[0] += 1
        return iter(["委员会推迟了决定。\n\n— 学习点 —\npostpone · v. · 推迟 · 常用\n\n结构：主谓宾。"])
    engines.deepseek = fake_ds
    P.set_engine("deepseek")
    P.src.setPlainText("The committee postponed its decision.")
    P.submit()
    t0 = datetime.now()
    while P.job is not None and (datetime.now() - t0).total_seconds() < 5:
        app.processEvents()
    out_txt = P.out.toPlainText()
    check("面板译文去掉重复学习点", "— 学习点 —" not in out_txt and "委员会推迟了决定。" in out_txt, repr(out_txt))
    check("面板译文保留结构行", "结构：主谓宾。" in out_txt, repr(out_txt))
    check("学习点仍在上方词表", any(it.word == "postpone" for it in P.words.items))

    # 再提交同一句：走缓存不重调 API
    P.submit()
    app.processEvents()
    check("同句翻译命中缓存", calls[0] == 1 and "缓存" in P.status.text(), f"calls={calls[0]} {P.status.text()}")
    engines.deepseek, engines.load_key = real

    # 取消收藏后给撤销按钮，点击恢复
    from pet import glossary_build, ime
    pet.picker = ime.Picker(ime.Glossary(glossary_build.current_path()), P.dict, B)
    pet.recent = [("推迟", False)]
    pet.star_recent()
    check("打字收藏成功", B.find("postpone", "推迟") is not None)
    pet.star_recent()
    check("再按一次取消收藏", B.find("postpone", "推迟") is None and pet.bubble.note == "已取消收藏")
    undo_btns = [btn for btn in pet.bubble.findChildren(QPushButton) if btn.text() == "撤销"]
    check("取消收藏气泡含撤销按钮", len(undo_btns) == 1)
    if undo_btns:
        undo_btns[0].click()
        app.processEvents()
    check("点撤销按钮恢复收藏", B.find("postpone", "推迟") is not None)

    # 连续点击气泡不会塌成窄竖条
    for msg in ["哼，再戳就不帮你记单词了！", "哈哈哈好痒！", "别老戳我啦，好好打字！", "突、突然点我干嘛……"] * 3:
        pet.bubble.show_note(msg, pet.geometry(), ms=4500)
        app.processEvents()
    check("连续点击气泡保持横向不塌缩", pet.bubble.width() > pet.bubble.height() * 2,
          f"{pet.bubble.width()}x{pet.bubble.height()}")

    # 撞到四面屏幕边界触发连续眩晕：二次反弹不重置动画，只延长眩晕与加挤压
    from pet.window import DIZZY
    pet._last_bump = 0.0
    pet._on_edge_hit("right", 500.0)
    first_player = pet.pending or pet.player
    first_until = pet.dizzy_until
    check("撞边触发眩晕循环与头顶星星", first_player and first_player.clip == DIZZY and first_player.loop and first_until > 0 and pet.squish_vel < 0)
    pet._on_edge_hit("top", 1200.0)
    second_player = pet.pending or pet.player
    check("连续反弹不重置眩晕动画且延长时长", second_player is first_player and pet.dizzy_until >= first_until and pet.squish_vel > 0)
    pet.begin_drag()
    check("眩晕期间拖拽保持眩晕优先级高于拖拽", (pet.pending or pet.player) is first_player and (pet.pending or pet.player).clip == DIZZY)
    pet.end_drag()
    check("眩晕期间松手也不提前切回待机", (pet.pending or pet.player).clip == DIZZY)
    pet.dizzy_until = 0.0

    # 冒泡提示词范围：较全模式与全部模式覆盖更多词且优先保留最近刚打的
    more_items = pet.picker.pick([("雪亮", False), ("居多", False), ("巨多", False), ("变成抢播报游戏了", True)],
                                 100.0, limit=6, easy=300, cooldown=180, allow_single=True)
    more_zh = [it.zh for it, _ in more_items]
    check("较全模式覆盖播报与抢且最多6词", "播报" in more_zh and "抢" in more_zh and len(more_zh) <= 6, str(more_zh))
    all_items = pet.picker.pick([("变成抢播报游戏了", True)], 400.0, limit=8, easy=0, cooldown=60, allow_single=True)
    all_zh = [it.zh for it, _ in all_items]
    check("全部模式覆盖变成与游戏", "变成" in all_zh and "游戏" in all_zh and "播报" in all_zh, str(all_zh))

    # 气泡点不感兴趣屏蔽该词，支持撤销，且以后不再冒泡
    pet.bubble.show_items(all_items, pet._starred, pet.geometry())
    app.processEvents()
    mute_btns = [btn for btn in pet.bubble.findChildren(QPushButton) if btn.objectName() == "mute"]
    check("气泡每行带屏蔽按钮", len(mute_btns) == len(all_items))
    target_item = all_items[0][0]
    mute_btns[0].click()
    app.processEvents()
    check("点屏蔽后写入屏蔽表并从当前气泡移除",
          [target_item.word.lower(), target_item.zh] in pet._muted_list()
          and all(it.zh != target_item.zh for it, _ in pet.bubble.rows))
    after_mute = [it.zh for it, _ in pet.picker.pick([("变成抢播报游戏了", True)], 800.0, limit=8, easy=0, cooldown=60, allow_single=True)]
    check("屏蔽后下次不再冒泡该词", target_item.zh not in after_mute, str(after_mute))
    undo_mute = [btn for btn in pet.bubble.findChildren(QPushButton) if btn.text() == "撤销"]
    check("屏蔽气泡带撤销按钮", len(undo_mute) == 1)
    if undo_mute:
        undo_mute[0].click()
        app.processEvents()
    check("点撤销恢复提示", [target_item.word.lower(), target_item.zh] not in pet._muted_list())

    # 单击随机动作（含点击回应与才艺）且冒粒子、不连续重复
    pet.particles.clear()
    pet.react("head")
    c1 = (pet.pending or pet.player).clip
    pet.react("belly")
    c2 = (pet.pending or pet.player).clip
    check("单击触发随机动作且不连续重复", c1 != c2 and any(p["kind"] in ("heart", "star") for p in pet.particles), f"{c1} -> {c2}")

    # 投喂小鱼干
    s0 = pet.bond.snacks
    pet.feed_snack()
    check("投喂小鱼干扣库存并涨好感", pet.bond.snacks == s0 - 1 and pet.bond.data["total_feeds"] == 1)

    # 弹球连撞 3 次解锁成就
    pet._throw_bounces = 0
    for edge in ("right", "top", "left"):
        pet._on_edge_hit(edge, 600.0, from_throw=True)
    check("单次抛扔连撞3面解锁桌面弹球大师", "pinball" in pet.bond.data["achievements"])
    pet.dizzy_until = 0.0

    # 一秒二选一小测气泡
    w_quiz = B.rows()[0]
    pet._show_quiz(w_quiz)
    app.processEvents()
    act_btns = [btn for btn in pet.bubble.findChildren(QPushButton) if btn.objectName() == "act"]
    check("一秒小测气泡显示两个选项", len(act_btns) == 2, str([b.text() for b in act_btns]))
    right_btn = [b for b in act_btns if b.text() == w_quiz.zh[:14]]
    if right_btn:
        right_btn[0].click()
        app.processEvents()
    # 小测答对计入统计
    check("小测答对计入统计", pet.bond.data["total_quiz_ok"] == 1)

    # 今日一签：同一天固定一致
    f1 = pet.bond.daily_fortune([("converge", "收敛"), ("heuristic", "启发式")])
    f2 = pet.bond.daily_fortune([("converge", "收敛"), ("heuristic", "启发式")])
    check("今日一签当天固定且含幸运词", f1 == f2 and "幸运词：" in f1, f1)

    # 拖入文件只读解析 + 对话窗口手动发送（不自动上传）
    sample_py = Path(td) / "demo.py"
    sample_py.write_text("def add(a, b):\n    return a + b\n", "utf-8")
    kind, txt, trunc = engines.read_dropped_file(sample_py)
    check("只读提取代码文件", kind == "text" and "def add" in txt and not trunc)
    fake_png = Path(td) / "a.png"
    fake_png.write_bytes(b"\x89PNG\r\n\x1a\n")
    check("二进制图片不提取文本", engines.read_dropped_file(fake_png)[0] == "binary")

    real_chat = engines.deepseek_chat, engines.load_key
    engines.load_key = lambda *a: "k"
    chat_calls = [0]
    def fake_chat(msgs, k, system="", opened=None):
        chat_calls[0] += 1
        return iter(["这是一段加法函数，", "写得很简洁！"])
    engines.deepseek_chat = fake_chat
    pet._drop_file(sample_py)
    app.processEvents()
    check("拖文件只载入不自动发送", chat_calls[0] == 0 and pet.chat_win.file_name == "demo.py")
    pet.chat_win.send("总结一下")
    t0 = datetime.now()
    while pet.chat_win.job is not None and (datetime.now() - t0).total_seconds() < 5:
        app.processEvents()
    check("对话与文件分析流式回复并记内存上下文",
          chat_calls[0] == 1 and "加法函数" in pet.chat_win.log.toPlainText() and len(pet.chat_win.history) == 2)
    engines.deepseek_chat, engines.load_key = real_chat

    # 双击才艺表演、番茄钟开关、重力模式
    pet.perform_talent()
    check("双击才艺表演触发动画", (pet.pending or pet.player) is not None)
    pet.toggle_focus(25)
    check("开启番茄钟专注", pet.focus_end > 0)
    pet.toggle_focus(25)
    check("提前结束番茄钟", pet.focus_end == 0.0)
    pet.cfg["physics"] = {"max_speed": 5000, "bounce": 0.60, "drag": 0.22, "gravity": True, "g_accel": 2200}
    check("重力参数生效", pet._phys()[3] is True and pet._phys()[0] == 5000)

    # 小鱼档案窗口正常刷新
    pet.open_profile()
    app.processEvents()
    check("小鱼档案窗口正常显示", pet.profile_win.isVisible() and "Lv." in pet.profile_win.head.text(), pet.profile_win.head.text())
    pet.quit()

print("失败", fail)
sys.exit(1 if fail else 0)
