"""v8 (2026-12-07): translation fixes accepted from neon's v8 QA review (A terminology + C full-text review).
v12 (2026-12-09): P2 merged full-page keys (A/A'/B 12 groups = 13 exact level2 keys) + P3 Shrine L2465 segmented line-height.
v12c (2026-12-09):
  - Complete End-of-Day estate title combinations (END OF DAY | HISTORY Subtitle, all P x H x S from houselists.json)
  - Unify all hyphenated Randolph signatures to 「——伦道夫」
  - Unify all ADMIN KEY translations to 「管理员密钥」
  - Remove hardcoded Windows path for level2 self-check (env var / relative mount / fail-fast)

Called by fix_tsv.py right after v6_fixes, as the last text pass:
    import v8_fixes; v8_fixes.apply(globals())
"""
import json
import os
import re
import struct

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_level2():
    """Locate deployed level2 across machines (env var -> relative mount -> Windows default).
    Fails fast if not found so the byte-for-byte self-check is never silently skipped."""
    candidates = []
    env_l2 = os.environ.get('BLUE_PRINCE_LEVEL2')
    if env_l2:
        candidates.append(env_l2)
    env_game = os.environ.get('BLUE_PRINCE_GAME_DIR')
    if env_game:
        candidates.append(os.path.join(env_game, 'BLUE PRINCE_Data', 'level2'))
    # Relative mount layout (e.g. Claude's .../mnt/Blue Prince alongside .../mnt/!!!!!/_工作文件/tools)
    candidates.append(os.path.abspath(os.path.join(HERE, '..', '..', '..', 'Blue Prince', 'BLUE PRINCE_Data', 'level2')))
    # Windows Steam default
    candidates.append(r"e:\YOUXI\steamapps\common\Blue Prince\BLUE PRINCE_Data\level2")
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    raise SystemExit(
        "v8_fixes: cannot locate deployed level2 for byte-for-byte self-check.\n"
        "  Tried: " + ", ".join(candidates) + "\n"
        "  Set BLUE_PRINCE_LEVEL2 or BLUE_PRINCE_GAME_DIR and re-run."
    )


def _norm(k):
    k = k.replace('\r', '')
    while k.endswith('\\n'):
        k = k[:-2]
    while k.startswith('\\n'):
        k = k[2:]
    return k


def _unesc(s):
    return s.replace('\\r', '\r').replace('\\n', '\n').replace('\\t', '\t')


def apply(g):
    table = g['table']
    stats = g['stats']
    items = json.load(open(os.path.join(HERE, 'v8_accept.json'), encoding='utf-8'))

    by_norm = {}
    for k in table:
        by_norm.setdefault(_norm(k), []).append(k)

    n_main = n_sib = 0
    for it in items:
        en, old, new = it['en'], it['old'], it['new']
        if en not in table:
            raise SystemExit(f"v8_fixes: key missing (line {it['line']}): {en[:80]!r}")
        if table[en] != old:
            if table[en] == new:
                continue
            raise SystemExit(f"v8_fixes: value drifted (line {it['line']}): {en[:80]!r}\n  now: {table[en][:80]!r}\n  expected old: {old[:80]!r}")
        table[en] = new
        n_main += 1
        for k in by_norm.get(_norm(en), []):
            if k != en and table[k] == old:
                table[k] = new
                n_sib += 1
    stats['v8_text'] = n_main
    stats['v8_siblings'] = n_sib
    apply_rooms(table, stats)
    apply_v12(table, stats)
    apply_v12c(table, stats)
    apply_v12d(table, stats)
    apply_v13(table, stats)
    apply_v19_terminology(table, stats)


# Room names follow the room-card textures (what the player sees on the draft cards).
# Applied only to rows whose English key names that room. Order matters: Spare Terrace
# must give up 备用露台 before Spare Patio takes it.
ROOM_RULES = [
    (r"SPARE TERRACE", r"备用露天平台|备用露台|备用平台", "备用阳台"),
    (r"SPARE PATIO", r"备用天井", "备用露台"),
    (r"SPARE MASTER BEDROOM", r"备用主卧(?!室)", "备用主卧室"),
    (r"SPARE SECRET PASSAGE", r"备用密道", "备用秘密通道"),
    (r"SPARE VERANDA", r"备用走廊露台", "备用游廊"),
    (r"SPARE FOYER", r"备用门廊|备用前厅", "备用玄关"),
]


def apply_rooms(table, stats):
    n = 0
    for en_pat, old_pat, new in ROOM_RULES:
        ek = re.compile(r"(?<![A-Z'])" + en_pat + r"(?![A-Z])", re.I)
        oz = re.compile(old_pat)
        for k in table:
            if ek.search(k) and oz.search(table[k]):
                table[k] = oz.sub(new, table[k])
                n += 1
    stats['v8_room_names'] = n


# ==============================================================================
# v12 (2026-12-09): P2 A/A'/B merged full-page keys (12 groups = 13 exact keys)
#                   + P3 Shrine L2465 segmented <line-height>
# Every key in V12_MERGED_KEYS is verified byte-for-byte against deployed level2.
# ==============================================================================
V12_MERGED_KEYS = {
    # [A1] LAB LETTER 2 (pid=312414) — merges L1404 + L1190 + L4394 + L2415; keeps SWANSONG untouched
    "Hey Simon,\\n<size=1.5> </size> \\nIt's Randolph again.  In my last letter, I mentioned the terminal network but it completely slipped my mind to give you the network password so that you can log into it.\\n\\nEven with all off site connections disabled, you should still be able to use the local network to access different house-based functions from any terminal regardless of where it is located on the estate which you will likely find very useful.\\n\\nTHE NETWORK PASSWORD IS - \\n                        <size=3><b>SWANSONG</b>\\n</size>\\n\\n\\n           Happy hunting,\\n   <size=4>              Randolph\\n":
        "嘿，西蒙：\\n<size=1.5> </size> \\n又是我，伦道夫。  上封信里我提到了终端网络，却完全忘了告诉你网络密码，好让你登录进去。\\n\\n即使所有外部连接都已禁用，你仍然可以使用本地网络，从庄园中任何位置的任何终端访问宅邸的各项功能，你可能会发现这非常有用。\\n\\n网络密码是 - \\n                        <size=3><b>SWANSONG</b>\\n</size>\\n\\n\\n           祝寻宝愉快，\\n   <size=4>              伦道夫\\n",

    # [A2] LAB LETTER 3 (pid=308974) — merges L770 + L447
    "Simon,\\n<size=1.5> </size> \\nNot sure if you paid too much attention to the machine in the booth in the lab, but I figured I could save you some frustration if you've been fooling with it. This contraption is the central control for power lines that run externally from the house. In the past we've served as an emergency power source for the local community as we have modest hydroelectric capabilities with a steam turbine. \\n\\nIf you want to use it, you'll need to first turn on the turbine in the boiler room and utilize our steam ducts to connect the turbine to the lab. This isn’t required of course, and I can’t think of any reason in which you’d have to use the boiler to reach \\nROOM 46, but feel free to play around with it should you feel inclined to experiment.\\n\\n\\n\\n        <size=3>                     -Randolph":
        "西蒙：\\n<size=1.5> </size> \\n不知道你有没有留意过实验室隔间里的那台机器，不过如果你一直在摆弄它，我想我可以帮你省点烦恼。这台装置是从宅邸向外延伸的电力线路的中央控制器。过去，由于我们靠一台蒸汽涡轮机具备一定的水力发电能力，曾充当过本地社区的应急电源。 \\n\\n如果你想使用它，首先得打开锅炉房里的涡轮机，再利用我们的蒸汽管道把涡轮机和实验室连起来。当然，这并非必需，我也想不出有什么理由非得用锅炉才能到达\\n46号房，不过如果你有兴致做点实验，尽管随便摆弄。\\n\\n\\n\\n        <size=3>                     ——伦道夫",

    # [A3] LAB LETTER 4 (pid=309122) — merges L716 + salutation/signature + 10 blank lines for duct diagram
    "Simon,\\n<size=1.5> </size> \\nIn case it's useful to ya, here's a rough diagram of the STEAM DUCT SYSTEM. Due to the ever-changing nature of the rooms on the estate, we ended up building the duct system to be quite flexible and if you look along the ceiling in many rooms you will find many of them have been outfitted with steam ducts. \\nAs long as you align these rooms together in an uninterrupted string, power can be transferred from room to room, even if the Boiler Room and its intended destination are on opposite sides of the house.\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n<size=3>                        -Randolph":
        "西蒙：\\n<size=1.5> </size> \\n万一对你有用，这里有一张蒸汽管道系统的草图。由于庄园里的房间总是变来变去，我们最后把管道系统建得相当灵活，如果你留意许多房间的天花板，就会发现其中很多都装了蒸汽管道。\\n只要把这些房间连成一条不间断的链，动力就可以在房间之间传递，即使锅炉房和目标房间位于房子的两端也没问题。\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n<size=3>                        ——伦道夫",

    # [A4] LAB LETTER 6 (pid=314961, IMG_0473) — merges L996 + L674
    "Dear Simon, \\n<size=1.2> </size>\\nAfter giving it some thought, I've decided I'm going to continue helping you. I also just had a small chat with the probate lawyer and he assures me there's nothing in the baron's instructions that would preclude me from offering you my modest assistance. So let me tell you what I know.\\n\\nAbout a week before Sinclair died, something rather curious happened. A few lab assistants were called by Mrs. Babbage, the house manager, to remove several floorplans from Sinclair's Drafting Studio. Typically <b><i>all</i></b> of the unused floorplans are kept there and I have never heard of them being moved to another location, nor would I presume to guess the reason for such an action. I'm not sure which floorplans were removed or where they were moved to, save one, which I was instructed to remove myself.\\n":
        "亲爱的西蒙：\\n<size=1.2> </size>\\n仔细考虑之后，我决定继续帮助你。我刚才也和遗嘱认证律师简单聊了聊，他向我保证，男爵的指示里没有任何内容妨碍我向你提供一点微薄的帮助。那么，让我把我知道的告诉你吧。\\n\\n辛克莱去世前大约一周，发生了一件相当奇怪的事。管家巴贝奇太太叫了几个实验室助理，从辛克莱的绘图工作室里搬走了几张平面图。通常<b><i>所有</i></b>未使用的平面图都存放在那里，我从没听说过它们被转移到别处，也不敢妄猜这样做的原因。我不确定搬走的是哪些平面图，也不知道被搬到了哪里，只有一张例外——那一张是我奉命亲自搬走的。\\n",

    # [A5] LAB LETTER 11 (pid=309890) — merges L1657 + L1193; keeps exact 14 blank lines in <size=2.2> for staff list TMP
    "Simon,\\nIf I’m going to be mentioning members of the staff perhaps I should give you a brief introduction,\\n<size=2.2>\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n</size>\\nThere are a handful of other names among the various live-out and seasonal service staff, but due to their infrequent mention, I thought it best to omit them from this cursory introduction.\\n\\n<size=3>                            -Randolph":
        "西蒙：\\n既然我要提到几位员工，或许该先向你简单介绍一下，\\n<size=2.2>\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n</size>\\n在各类不住宿的员工和季节性服务人员中还有几个名字，但由于他们很少被提及，我想最好还是在这份简要介绍中略去。\\n\\n<size=3>                            ——伦道夫",

    # [A6a] LAB LETTER 13 Page 1 (pid=311804) — merges L774 + L4578 + Signature
    "Dear Simon,\\n<size=1> </size>\\nAs I’ve been running out of ideas of my own, yesterday I asked Kirk Darren if he had any additional security advice I could pass on and to my surprise he gave me an envelope and directed me to include it in my next correspondence to you. I did not ask him what it contained, so I’ll be very curious to hear from you after this is all over and find out whether or not it was of any use.\\n\\n             Until next time,\\n<size=3>                  Randolph":
        "亲爱的西蒙：\\n<size=1> </size>\\n由于我自己已经快想不出什么主意了，昨天我问柯克·达伦有没有什么别的安保建议可以转告你，没想到他给了我一个信封，让我在下次给你写信时附上。我没问他里面装的是什么，所以等这一切结束后，我会非常好奇地想听你说说，它到底有没有派上用场。\\n\\n             下次再见，\\n<size=3>                  伦道夫",

    # [A6b] LAB LETTER 13 Pages 2-7 (pids=307500,308898,310024,313961,318083,320387) — separate Signature TMP
    "Dear Simon,\\n<size=1> </size>\\nAs I’ve been running out of ideas of my own, yesterday I asked Kirk Darren if he had any additional security advice I could pass on and to my surprise he gave me an envelope and directed me to include it in my next correspondence to you. I did not ask him what it contained, so I’ll be very curious to hear from you after this is all over and find out whether or not it was of any use.\\n\\n             Until next time,\\n":
        "亲爱的西蒙：\\n<size=1> </size>\\n由于我自己已经快想不出什么主意了，昨天我问柯克·达伦有没有什么别的安保建议可以转告你，没想到他给了我一个信封，让我在下次给你写信时附上。我没问他里面装的是什么，所以等这一切结束后，我会非常好奇地想听你说说，它到底有没有派上用场。\\n\\n             下次再见，\\n",

    # [A7] LAB LETTER 14 (pid=317800) — merges L446 + salutation; keeps JoneS untouched
    "Simon,\\n<size=1> </size>\\nI can’t think of any reason you’d need to access the Server Administrator controls before I return, but your\\nfather has mentioned your interest in computers so I have a feeling you may be a bit more hands-on than\\nyour great uncle.\\n\\nYou'll find the Admin Terminal in Blackbridge Grotto, a small cavern sealed (much like the story) off of the east drive. I believe I've previously explained how to restore power to the grotto in one of my earlier letters. However, keep in mind that accessing the terminal requires an ADMIN KEY.\\n\\nUnfortunately, I won't be able to set one up for you until I return, but your ADMIN KEY will eventually be <b><size=3>JoneS</b></size> (first four letters of your family name) or if you prefer we could use a pseudonym. I'm sure we'll discuss it in greater detail when I return.\\n\\n<size=3>                              -Randolph":
        "西蒙：\\n<size=1> </size>\\n我想不出在我回来之前，你有什么理由需要使用服务器管理员控制功能，不过你\\n父亲提到过你对电脑很感兴趣，所以我有种感觉，你可能会比\\n你的叔公更喜欢亲自动手。\\n\\n管理终端位于黑桥岩洞，那是东车道旁一个被封闭起来的小洞穴（就像那个故事里一样）。我记得之前在某封信里已经讲过如何恢复岩洞的供电。不过请记住，使用终端需要一个管理员密钥（ADMIN KEY）。\\n\\n可惜在我回来之前没法帮你设置，但你的管理员密钥最终会是 <b><size=3>JoneS</b></size>（你姓氏的前四个字母），或者如果你愿意，我们也可以用一个化名。等我回来，我们再详细商量。\\n\\n<size=3>                              ——伦道夫",

    # [A8] LAB LETTER 15 (pid=308013) — merges L972 + L973 + salutation/signature
    "Simon,\\n<size=1> </size>\\nIf you do end up accessing the Admin controls in Blackbridge grotto, I’m sure you noticed the sealed circular door to the left of the terminal. As you likely have already concluded for yourself, this door can only be opened if three different microchips are inserted in the central pedestal. \\n\\nNormally, all three microchips are kept secured in three other locations, but I decided to make it easy for you and have left one of the microchips in the grotto for ready access. However, you will have to find <i>a new clue</i> or two to find the others.\\n\\n<size=3>                  \\n                    -Randolph":
        "西蒙：\\n<size=1> </size>\\n如果你最终进入了黑桥岩洞的管理员控制台，我想你一定注意到了终端左侧那扇密封的圆门。你很可能已经自己得出了结论：只有将三块不同的微芯片插入中央基座，这扇门才能打开。 \\n\\n通常，三块微芯片都分别保管在另外三个地方，但我决定给你行个方便，把其中一块留在了岩洞里，随手可取。不过，你得再找到一两条<i>新线索</i>才能找到其他几块。\\n\\n<size=3>                  \\n                    ——伦道夫",

    # [A'1] Revane's Logbook Page 2 (pid=308969, IMG_0471) — merges L881 + L1159 (+ "yet to come.") + L2420
    "As the groundskeeper of a vast estate, it is my responsibility to ensure the property remains well-maintained and beautiful all year round. From the many green rooms of the manor to the sprawling lawns, it is my duty to attend to every aspect of the grounds, ensuring they are orderly, presentable and accessible so that they may be appreciated by both guests and the family.\\n\\n\\nThis logbook, many years overdue, will serve as a record of some of my duties, discoveries and contributions I have made to the estate over the many years I have served here as groundskeeper and however many more are\\nyet to come.\\n\\n\\n                                     -Denny Revane\\n":
        "作为一座广阔庄园的园丁，我有责任确保这片地产一年四季都维护良好、美丽宜人。从宅邸里众多的绿色房间到绵延的草坪，我有义务照料庭院区的方方面面，确保它们井然有序、体面整洁、便于通行，让宾客和家人都能欣赏。\\n\\n\\n这本拖延多年的日志，将记录我在此担任园丁的这许多年里——以及往后不知还有多少年——为庄园所履行的部分职责、所做的发现和贡献。\\n\\n\\n                                     ——丹尼·雷瓦恩\\n",

    # [A'2] LIBRARY BOOK Page 1 (pids=313523, 318494) — merges L3164 + L2811 + L2812 + L2813 + L2814
    "<size=5>A HIDDEN HUE</size>\\nFrom prism pristine, three paths convene.\\nThree lines of light. Three shades foreseen.\\nThree colors to count, a sum of eighteen.\\nBut the one left hidden, remains to be seen.\\n":
        "<size=5>隐藏的色调</size>\\n纯净棱镜之中，三条路径汇聚。\\n三道光线。预见三种色调。\\n数出三种颜色，总和为十八。\\n但那隐藏的一种，仍有待揭晓。\\n",

    # [A'3] RED PRINCE DRAFT Page 7 (pid=319701) — merges L4642 + L2322 + L4555
    "  He couldn’t see beyond\\nthe red shade he was aware.\\n He never caught a glimpse,\\nOf the world I had to share.":
        "  他望不见\\n他所知晓的那抹红之外。\\n 他始终未能瞥见一眼，\\n那个我想与他分享的世界。",

    # [B1] BLACKRBIRDGE - ADMIN LOGS/description (pid=311726) — \r-free sibling of L18697
    "06-26-87 - LeeB\\nResuming operations.\\n\\n06-27-87 - ProvC\\nWelcome back Lee. I've been camping out of the old schoolhouse for the past month waiting for your return. It’s spacious, quiet, and should prove to be an effective base of operations, outside of the purview of the staff and the Baron.\\n":
        "06-26-87 - LeeB\\n恢复运行。\\n\\n06-27-87 - ProvC\\n欢迎回来，李。过去一个月我一直在旧校舍里扎营，等你回来。那里宽敞、安静，应该会是一个有效的行动基地，不在员工和男爵的视线范围之内。\\n",
}

SHRINE_L2465_KEY = "          the  \\n<size=10>Blessing</size> \\n         <size=3.4> of the"
SHRINE_L2465_OLD = "<line-height=260%>          ……的  \\n<size=10>祝福</size> \\n         <size=3.4>来自"
SHRINE_L2465_NEW = "<line-height=9.00>          \\n<line-height=8.75><size=10>祝福</size> \\n<line-height=5.20>         <size=3.4>赐自</size>"


def apply_v12(table, stats):
    # 1. Fail-fast self-check: every merged key must exist byte-for-byte in deployed level2
    level2_path = _find_level2()
    l2_bytes = open(level2_path, 'rb').read()
    missing = []
    for ek in V12_MERGED_KEYS:
        raw_b = _unesc(ek).encode('utf-8')
        needle = struct.pack('<I', len(raw_b)) + raw_b
        if needle not in l2_bytes:
            missing.append(ek[:70])
    if missing:
        raise SystemExit(f"v12_fixes: {len(missing)} merged key(s) NOT found byte-for-byte in {level2_path}: {missing}")

    n_added = 0
    for ek, zh in V12_MERGED_KEYS.items():
        table[ek] = zh
        n_added += 1
    stats['v12_merged_keys'] = n_added

    # 2. P3 Shrine L2465 segmented <line-height> (240% on L1-L2, 140% on L3)
    if SHRINE_L2465_KEY not in table:
        raise SystemExit("v12_fixes: Shrine L2465 key missing from table")
    cur = table[SHRINE_L2465_KEY]
    if cur != SHRINE_L2465_OLD and cur != SHRINE_L2465_NEW:
        raise SystemExit(f"v12_fixes: Shrine L2465 value drifted: {cur!r}")
    table[SHRINE_L2465_KEY] = SHRINE_L2465_NEW
    target_norm = _norm(SHRINE_L2465_KEY)
    n_shrine = 1
    for k in list(table.keys()):
        if k != SHRINE_L2465_KEY and _norm(k) == target_norm and table[k] == SHRINE_L2465_OLD:
            table[k] = SHRINE_L2465_NEW
            n_shrine += 1
    stats['v12_shrine_lh'] = n_shrine


# ==============================================================================
# v12c (2026-12-09):
#   1. Complete End-of-Day estate title matrix (END OF DAY | HISTORY Subtitle)
#      Covers ALL P x H x S combinations (10,080) built by FSM 332961 BuildString.
#   2. Unify all hyphenated Randolph signatures to 「——伦道夫」.
#   3. Unify all ADMIN KEY translations to 「管理员密钥」.
# ==============================================================================
EOD_PREFIX_ZH = {
    "": "",
    # Default prefixes (GO 65761)
    "Abandoned": "废弃的", "Baronial": "男爵级", "Charming": "迷人的", "Cozy": "舒适的",
    "Cramped": "局促的", "Grand": "宏伟的", "Humble": "简朴的", "Impressive": "气派的",
    "Lavish": "奢华的", "Mid-sized": "中等", "Opulent": "富丽的", "Ordinary": "普通",
    "Palatial": "宫殿般的", "Perfect": "完美的", "Pitiful": "寒酸的", "Pitiful ": "寒酸的",
    "Prosaic": "平淡无奇的", "Quaint": "别致的", "Respectable": "体面的", "Resplendent": "金碧辉煌的",
    "Rustic": "乡村", "Sizeable": "宽敞的", "Small": "小", "Snug Little": "温馨小巧的", "Stately": "庄严的",
    # Special prefixes (GO 33544)
    "Academic": "学术", "Archaeological": "考古", "Architect's": "建筑师的", "Clockwork": "发条",
    "Corporate": "企业", "Crimson": "绯红", "Dreamy": "梦幻", "East Facing": "朝东的",
    "Garden": "花园", "Her Ladyship's": "夫人的", "Noteworthy": "引人注目的", "Perplexing": "令人困惑的",
    "Red": "红色", "Royal": "皇家", "Sacred": "神圣", "Scarlet": "猩红",
    "Sports": "运动", "Temporal": "时间", "West Facing": "朝西的",
}

EOD_HOUSE_ZH = {
    "": "宅子",
    # Default houses (GO 65761)
    "Bungalow": "平房", "Chateau": "府邸", "Cottage": "农舍",
    "Manor": "庄园", "Project": "工程", "Villa": "别墅",
    # Special houses (GO 33544)
    "Athletic Center": "体育中心", "Banquet Hall": "宴会厅", "Bed & Breakfast": "民宿",
    "Campus": "校园", "Castle": "城堡", "Cathedral": "大教堂", "Concert Hall": "音乐厅",
    "Dreamhouse": "梦想之家", "Excavation Site": "发掘现场", "Hotel": "酒店",
    "House of Cogs": "齿轮之屋", "House of Games": "游戏之屋", "Hunting Lodge": "狩猎小屋",
    "Inn": "旅馆", "Jigsaw House": "拼图之屋", "Menagerie": "动物园", "Museum": "博物馆",
    "Schoolhouse": "校舍", "Shopping Center": "购物中心", "University": "大学", "Warehouse": "仓库",
}

EOD_SUFFIX_ZH = {
    "": "",
    "of Dreams": "梦中的",
    "of Fire & Ice": "冰与火的",
    "of Games": "游戏的",
    "of Prayers": "祈祷的",
    "of Tomorrow": "明日的",
    "of Unfathomable Riches": "藏有无尽财富的",
    "of the Dead": "亡者的",
}


def _compose_eod_zh(p, h, s):
    pz = EOD_PREFIX_ZH[p]
    hz = EOD_HOUSE_ZH[h]
    sz = EOD_SUFFIX_ZH[s]
    # Avoid redundant phrasing (e.g. "游戏的"+"游戏之屋", "梦中的"+"梦想之家")
    if sz == "游戏的" and hz == "游戏之屋":
        sz = ""
    if sz == "梦中的" and hz == "梦想之家":
        sz = ""
    # Avoid double "的" when suffix modifier precedes an adjective ending in "的"
    if sz.endswith("的") and pz.endswith("的") and len(pz) >= 3:
        pz = pz[:-1]
    # Subtitle (pid=317570) is Center-aligned (m_HorizontalAlignment=2): zero trailing space on ALL rows
    return f"<nobr>{sz}{pz}{hz}"


def apply_v12c(table, stats):
    # 1. Regenerate ALL 10,080 End-of-Day estate title combinations uniformly (overwriting old-style rows)
    hl_path = os.path.join(HERE, 'houselists.json')
    hl = json.load(open(hl_path, encoding='utf-8'))
    p_all = sorted(set(hl['PREFIX NAMES65761']) | set(hl['PREFIX NAMES33544']))
    h_all = sorted(set(hl['HOUSE NAMES65761']) | set(hl['HOUSE NAMES33544']))
    s_all = sorted(set(hl['SUFFIX NAMES33544']))
    for x in p_all:
        assert x in EOD_PREFIX_ZH, f"v12c: unmapped EOD prefix {x!r}"
    for x in h_all:
        assert x in EOD_HOUSE_ZH, f"v12c: unmapped EOD house {x!r}"
    for x in s_all:
        assert x in EOD_SUFFIX_ZH, f"v12c: unmapped EOD suffix {x!r}"

    n_eod_new = 0
    n_eod_upd = 0
    for p in p_all:
        for h in h_all:
            for s in s_all:
                k = f"<nobr>{p} {h} {s}"
                val = _compose_eod_zh(p, h, s)
                if k not in table:
                    n_eod_new += 1
                elif table[k] != val:
                    n_eod_upd += 1
                table[k] = val
    stats['v12c_eod_new'] = n_eod_new
    stats['v12c_eod_unified'] = n_eod_upd

    # 2. Unify all hyphenated Randolph signatures to 「——伦道夫」
    rand_re = re.compile(r'(?<!—)[—-]\s*(伦道夫)')
    n_rand = 0
    for k, v in table.items():
        if 'Randolph' in k and '伦道夫' in v:
            nv = rand_re.sub(r'——\1', v)
            if nv != v:
                table[k] = nv
                n_rand += 1
    stats['v12c_randolph_sig'] = n_rand

    # 3. Unify all ADMIN KEY translations to 「管理员密钥」
    n_ak = 0
    for k, v in table.items():
        if '管理员钥匙' in v and 'admin key' in k.lower():
            table[k] = v.replace('管理员钥匙', '管理员密钥')
            n_ak += 1
    stats['v12c_admin_key'] = n_ak

# ==============================================================================
# v12d (2026-12-09): User-approved P2 C-class 4 new translations
#   (THE WILL p.2/p.3, BUNK JOUNRAL p.5 left, LAB LETTER 16)
# Every key is verified byte-for-byte against deployed level2.
# ==============================================================================
V12D_C_TRANSLATIONS = {
    # [C1] THE WILL - DOC / Page 2 (IMG_0472) (pids=[309230])
    'Thirdly, to my faithful valet, <size=5>Hartley Ruota</size>, I hereby gift to him the lake house in Trinsdale as a small measure of gratitude for his many years of unwavering loyalty and devoted service. I direct that my executor take such steps as are necessary to  transfer ownership of the said lakehouse to Hartley Ruota and should use all reasonable efforts to persuade him to accept the same.\\n\\n\\nFurthermore, to my late cousin Tillynn’s two children, <size=5>Courtney Ferrine</size> and <size=5>Rygard Ferrine</size>, who have sometimes been impulsive and hasty in their actions, I grant to each a cuckoo clock set eternally on the sacred hour, for only time will tell when they are ready to slow down enough to appreciate the gifts bestowed upon them with the patience and wisdom that comes with maturity.\\n\\n\\nIn the case that <size=5>Lionel Epsen</size> should return from his travels abroad, or in the event that any of his heirs should present themselves, I bequeath to him or them, as the case may be, the diary and its related key, which formerly belonged to his sister, Clara Epsen, which I have kept in her room and beside her grave, respectively (and respectfully).\\n':
        '其三，予本人忠心耿耿之贴身男仆<size=5>哈特利·鲁奥塔</size>，本人特将特林斯代尔之湖畔别墅相赠，以聊表对其多年来矢志不渝的忠诚与尽心侍奉的些许谢意。本人指示遗嘱执行人采取一切必要步骤，将上述湖畔别墅之所有权过户予哈特利·鲁奥塔，并应尽一切合理努力劝说其接受此赠与。\\n\\n\\n此外，予本人已故表亲蒂琳之二位子女——<size=5>考特尼·费林</size>与<size=5>里加德·费林</size>，鉴于二人行事时有冲动急躁之举，本人谨各赐布谷鸟钟一座，指针永恒定格于神圣时刻；盖唯有时间方能证明，二人何时能放缓脚步，以成熟所带来的耐心与智慧，珍视世间所赐之礼。\\n\\n\\n倘若<size=5>莱昂内尔·埃普森</size>日后自海外游历归来，或其名下任何继承人现身相认，本人谨视情形将原本属于其妹克拉拉·埃普森之日记本及相应钥匙遗赠予彼等；此二物现由本人分别（且怀着敬意）妥善安放于其生前卧室与墓碑之侧。\\n',
    # [C2] THE WILL - DOC / Page 3 (pids=[308126])
    'In addition, it is my fervent desire that the GALLERY, along with all the artwork contained within be bestowed upon the <size=5>Reddington Museum of Art</size>, including the sculptures, exhibits and the entire collection of drawings by Christopher Manson, comprised of four pieces entitled Think, Ponder, Realize, and Ruminate<size=1> </size>. This generous donation shall be made one year hence, following the date of my earthly departure <i>(when it will be removed from Mount Holly’s draft pool.)</i>\\n\\n\\n\\nMoreover, to the <size=5>Grand Cathedral of Eraja</size>, I bequeath eight stone statues, sculpted in the likeness of the eight Ajeran Angels: Orinda, Lydia, Rynna, Joya, Dauja, Veia, Mila, and Draxus. These sculpted figures have been in the Sinclair tomb for multiple generations, and, even though there has been much debate over their natural numeric order, they have nevertheless remained steadfast in their safeguarding of our family’s secrets. \\nI trust they will continue to provide the Cathedral of Eraja \\nthat same level of stewardship.\\n':
        '此外，本人殷切期盼将画廊连同其内所藏全部艺术品一并捐赠予<size=5>雷丁顿艺术博物馆</size>，其中包括所有雕塑、展品以及克里斯托弗·曼森的全套画作——该系列共含四幅作品，题为《思考》、《思索》、《领悟》与《沉思》<size=1> </size>。此项慷慨捐赠将于本人辞世满一年后生效<i>（届时该房间亦将自霍利山的抽选池中移除。）</i>\\n\\n\\n\\n再者，予<size=5>埃拉扬大教堂</size>，本人谨遗赠八尊石像，其皆依八位阿杰拉天使之形貌雕琢而成，依次为：奥林达、莉迪亚、琳娜、乔娅、道娅、维娅、米拉与德拉克苏斯。此八尊石像已在辛克莱家族墓室中矗立数代，纵然世人对其自然次序多有争论，它们仍始终坚定如一地守护着本族之秘。 \\n本人深信，它们今后亦将为埃拉扬大教堂 \\n尽到同样忠实的守护之责。\\n',
    # [C3] BUNK JOUNRAL (红字儿童日记) / Page 5 左页 (IMG_0480/0481) (pids=[308943, 313230])
    'I dont neEd Any \\n presInts becUse          \\n    i have my\\n  brothers  book because he wont stop   ritInG ':
        '我才不要任何 \\n 礼物因为\\n    我拿了我\\n  哥哥的书，因为他\\n  老是不停地写 ',
    # [C4] LAB LETTER 16 / Page 1 (收发室第 16 封实验信) (pids=[312317])
    'Simon,\\n<size=1> </size>\\nI’m honestly very impressed with the number of experiments you’ve been successful in executing. I certainly wasn’t expecting to write this many letters when I started our correspondence! Frankly, I’m not quite sure what other advice I can offer in the blind without knowing directly what the challenges are you currently face on the estate. For all I know, you’ve long since reached Room 46 and are just continuing your unaccompanied exploration, stag, happy and free of the maids and staff crowding the halls and getting in your way. I can’t say I blame you and I’m sure the other members of the household are quite enjoying their extended vacation.\\n\\nSpeaking strictly for myself, however, I can not wait to get back and begin working with you directly. Helping you through these letters has only whetted my imagination and to be candid, our collaboration in this correspondence has reminded me so much of working with Mary. I know she’s proud of you.\\n\\n             Until the day I return,\\n<size=3>                      Randolph':
        '西蒙：\\n<size=1> </size>\\n老实说，你能成功完成这么多实验，真让我刮目相看。当初开始给你写信时，我可完全没想到会写上这么多封！说真的，在不知道你目前在庄园里具体面临哪些难题的情况下，我也不知道还能凭空给你什么别的建议。没准你早就抵达46号房了，现在只是独自一人继续四处探索，自在惬意，也不用被走廊里来来往往的女仆和员工碍着脚。这我倒完全能理解，而且我相信宅邸里的其他工作人员也正好好享受着他们的长假呢。\\n\\n不过就我个人而言，我已经迫不及待想回去直接与你共事了。通过这些信件协助你，反而更勾起了我的想象力；坦白说，我们借由书信往来一同协作的感觉，让我格外怀念当年和玛丽共事的日子。我知道她一定会为你感到骄傲的。\\n\\n             直到我归来那一天，\\n<size=3>                      伦道夫',
}


def apply_v12d(table, stats):
    level2_path = _find_level2()
    l2_bytes = open(level2_path, 'rb').read()
    missing = []
    for ek in V12D_C_TRANSLATIONS:
        raw_b = _unesc(ek).encode('utf-8')
        if struct.pack('<I', len(raw_b)) + raw_b not in l2_bytes:
            missing.append(ek[:70])
    if missing:
        raise SystemExit(f'v12d_fixes: {len(missing)} key(s) NOT found in {level2_path}: {missing}')
    for ek, zh in V12D_C_TRANSLATIONS.items():
        table[ek] = zh
    stats['v12d_c_translations'] = len(V12D_C_TRANSLATIONS)


# ==============================================================================
# v13 (2026-12-09):
#   1. Security Glossary 100% coverage: all 41 missing '* <Term>' entries +
#      all 29 missing UPPERCASE '<TERM>' definition titles + fix 'TERMINAL'.
#   2. All 16 Computer System selection-arrow (▶) menus: exact <pos=...>
#      horizontal alignment + unitless <line-height=...> vertical alignment
#      matching rasteroids SDF (0.8896 * fs -> 1.78 @ fs=2.0, 1.42 @ fs=1.6).
#   3. Pantry Note (both 7-\n scene key 308939 and 9-\n HAND key):
#      align line 1 right after 布里奇特， (<pos=17.20>) and align line 5
#      五十 [footsteps] 步 with zero hole/overlap (<pos=36.05>).
#   4. Bunk Journal Page 6 (L715, pid=315643): unitless <line-height=2.06>
#      so fixed strikethrough ____________ (pid=307312) strikes dead-center
#      through line 11 「我也不愿换成别的样子，」 instead of 「——西蒙」.
#   5. Bunk Journal Page 2 (L2819 + L2442): fix duplicated 「今天」 and 3-line
#      balance matching English layout.
#   6. Remaining global icon/column slots: PRESS      TO BEGIN & PREFIX      SUFFIX.
# ==============================================================================
V13_GLOSSARY_STAR = {
    '* Addition': '* 扩建',
    '* Adjoining': '* 相邻',
    '* Allowance': '* 零用钱',
    '* Archived Floorplan': '* 已归档平面图',
    '* Bedroom': '* 卧室',
    '* Blackprint': '* 黑图',
    '* Blessing': '* 祝福',
    '* Call it a Day': '* 收工',
    '* Checked Item': '* 寄存物品',
    '* Color': '* 颜色',
    '* Contraption': '* 装置',
    '* Dead End': '* 死路',
    '* Directory': '* 名录',
    '* Dirigiblocks': '* 飞艇方块',
    '* Dirt': '* 泥土',
    '* Drafting': '* 抽选',
    '* Drafting (Type)': '* 抽选（类型）',
    '* Draft Pool': '* 抽选池',
    '* Draw': '* 抽取',
    '* Mechanical': '* 机械',
    '* Network': '* 网络',
    '* Outer Room': '* 外屋',
    '* Permanent': '* 永久',
    '* Power Source': '* 动力源',
    '* Puzzle': '* 谜题',
    '* Rank': '* 排',
    '* Rarity': '* 稀有度',
    '* Redraw': '* 重抽',
    '* Red Room': '* 红色房间',
    '* Reset': '* 重置',
    '* Sanctum': '* 圣所',
    '* Security Locked': '* 安保锁定',
    '* Shop': '* 商店',
    '* Sigil': '* 纹章',
    '* Special Floorplan': '* 特殊平面图',
    '* Special Item': '* 特殊物品',
    '* Spread': '* 散布',
    '* Stars': '* 星星',
    '* Terminal': '* 终端',
    '* Trophy': '* 奖杯',
    '* Underground': '* 地下区域',
}

V13_GLOSSARY_UPPER = {
    'ADDITION': '扩建',
    'ADJOINING': '相邻',
    'ARCHIVED FLOORPLAN': '已归档平面图',
    'BLACKPRINT': '黑图',
    'CHECKED ITEM': '寄存物品',
    'CONTRAPTION': '装置',
    'DEAD END': '死路',
    'DRAFTING': '抽选',
    'DRAFTING (TYPE)': '抽选（类型）',
    'DRAFT POOL': '抽选池',
    'EAST WING': '东翼',
    'ESTATE': '庄园',
    'EXHAUST': '耗尽',
    'GOLD (COINS)': '金币（硬币）',
    'GROUNDS': '庭院',
    'KEYCARD DOOR': '门禁卡门',
    'MECHANICAL': '机械',
    'NETWORK': '网络',
    'PERMANENT': '永久',
    'POWER SOURCE': '动力源',
    'PUZZLE': '谜题',
    'RESET': '重置',
    'SECURITY LOCKED': '安保锁定',
    'SIGIL': '纹章',
    'SPECIAL FLOORPLAN': '特殊平面图',
    'SPECIAL ITEM': '特殊物品',
    'TERMINAL': '终端',
    'UNDERGROUND': '地下区域',
    'WEST PATH': '西侧小径',
    'WEST WING': '西翼',
}

V13_COMPUTER_MENUS = {
    # 1. GLOSSARY/buttons (1) (pid=312274, rasteroids fs=1.2)
    'A-D       E-L       M-S       T-Z       Return to Network Menu':
        'A-D<pos=7.91>E-L<pos=15.83>M-S<pos=23.74>T-Z<pos=31.65>返回网络菜单',
    # 2. Network Menu (UNLOCKED, fs=2.0)
    '1. Staff Services\\n\\n2. Remote Terminal Access\\n\\n3. Electronic Mail\\n\\n4. Data Transfers\\n\\n5. Glossary of Terms\\n\\n6. Log Out':
        '<line-height=1.78>1. 员工服务\\n\\n2. 远程终端访问\\n\\n3. 电子邮件\\n\\n4. 数据传输\\n\\n5. 术语表\\n\\n6. 注销',
    # 3. Network Menu (LOCKED, pid=311074, fs=2.0)
    '1. Staff Services\\n\\n2. Remote Terminal Access\\n\\n3. Electronic Mail\\n\\n4. Data Transfers\\n\\n5. Glossary (Locked during House Tour)\\n\\n6. Log Out':
        '<line-height=1.78>1. 员工服务\\n\\n2. 远程终端访问\\n\\n3. 电子邮件\\n\\n4. 数据传输\\n\\n5. 术语表（宅邸参观期间锁定）\\n\\n6. 注销',
    # 4. BOMB - Set Unlock Date/exit (pid=310341, fs=1.6)
    'confirm     back':
        '确认<pos=11.97>返回',
    # 5. REMOTE - BRIDGE/buttons (pid=317999, fs=2.0)
    'YES         NO':
        '是<pos=15.91>否',
    # 6. LAB - Confirm/buttons (pid=311885, fs=2.0)
    'START EXPERIMENT      RETURN TO LAB MENU':
        '开始实验<pos=27.46>返回实验室菜单',
    # 7. HSS - MAIN MENU/buttons 1993 (pid=308449, fs=2.0)
    '1987       1988        1989        1990\\n\\n1991        1992        1993\\n\\n\\n\\n\\n\\n                        Exit':
        '<line-height=1.78>1987 <pos=8.26>1988 <pos=17.01>1989 <pos=25.76>1990\\n\\n1991 <pos=8.35>1992 <pos=17.10>1993\\n\\n\\n\\n\\n\\n<pos=11.83>退出',
    # 8. HSS - MAIN MENU/buttons 1994 (pid=317825, fs=2.0)
    '1987       1988        1989        1990\\n\\n1991        1992        1993        1994\\n\\n\\n\\n\\n \\n                        Exit':
        '<line-height=1.78>1987 <pos=8.26>1988 <pos=17.01>1989 <pos=25.76>1990\\n\\n1991 <pos=8.35>1992 <pos=17.10>1993 <pos=25.85>1994\\n\\n\\n\\n\\n \\n<pos=11.83>退出',
    # 9. HSS - 1987/cull/EXIT & 1993/CULL/EXIT (pid=312983, 310616, fs=2.0)
    '\\n                        Exit':
        '<line-height=1.78>\\n<pos=11.83>退出',
    # 10. HSS - 1987/cull/buttons (pid=316429, fs=2.0)
    '2 -  09 - 10:59 AM  - LIBRARY\\n\\n\\n2 -  09 - 12:01 PM   - ENTRANCE\\n\\n\\n2 -  10 - 4:22 PM     - SECURITY\\n\\n':
        '<line-height=1.78>2 -  09 - 上午 10:59  - 图书馆\\n\\n\\n2 -  09 - 下午 12:01   - 入口\\n\\n\\n2 -  10 - 下午 4:22     - 安保室\\n\\n',
    # 11. STAFF S - Order Estimate/buttons (pid=311974, fs=2.0)
    'Approve Order\\n\\nGo Back':
        '<line-height=1.78>批准订单\\n\\n返回',
    # 12. STAFF S - Custom Order/reposition parent/buttons (pid=309024, fs=2.0)
    'Submit a CUSTOM REQUEST\\n\\nGo Back\\n':
        '<line-height=1.78>提交自定义请求\\n\\n返回\\n',
    # 13. BLACKRBIRDGE - MAIN MENU/buttons (pid=319381, fs=2.0)
    'Network Settings\\n\\n\\n\\nAdmin Logs\\n\\nData Files':
        '<line-height=1.78>网络设置\\n\\n\\n\\n管理员日志\\n\\n数据文件',
    # 14. BLACKRBIRDGE - USER DATABASE/buttons (pid=310680, fs=2.0)
    '<b>MoorR</b> <size=1.7>[ADMIN ACCESS]</size>\\n\\n<b>ThomK</b> <size=1.7>[ADMIN ACCESS]</size>\\n\\n<b>BabbA</b> <size=1.7>[PERSONNEL ACCESS]</size>\\n\\n<b>RuotH</b> <size=1.7>[KEY EXPIRED]</size>\\n\\n<b>RevaD</b> <size=1.7>[KEY EXPIRED]</size>\\n\\n<size=1.2>+ three additional delisted admin keys':
        '<line-height=1.78><b>MoorR</b> <size=1.7>[管理员权限]</size>\\n\\n<b>ThomK</b> <size=1.7>[管理员权限]</size>\\n\\n<b>BabbA</b> <size=1.7>[人事权限]</size>\\n\\n<b>RuotH</b> <size=1.7>[密钥已过期]</size>\\n\\n<b>RevaD</b> <size=1.7>[密钥已过期]</size>\\n\\n<size=1.2>+ 另有三个已除名的管理员密钥',
    # 15. BLACKRBIRDGE - ADMIN LOGS/buttons (1) (pid=318945, fs=1.6)
    '     \\n\\n\\n\\nReturn to Menu':
        '<line-height=1.42>     \\n\\n\\n\\n返回菜单',
    # 16. BLACKRBIRDGE - - offsite connection/buttons (pid=319586, fs=2.0)
    '\\n\\n\\n\\nReturn to Mail Settings':
        '<line-height=1.78>\\n\\n\\n\\n返回邮件设置',
}

_PANTRY_ZH = (
    '<pos=14.60>请在周五之前\\n'
    '再买些水果，因为我们刚刚得知，\\n'
    '下周可能会有一位额外的客人\\n'
    '来探索这座宅邸。\\n'
    '我觉得每天走上五十<pos=36.05>步就足够，\\n'
    '所以平均分配最为理想<size=3><b>：</b></size>\\n\\n\\n\\n\\n\\n\\n\\n\\n'
    '随信附上的钱应该足够支付费用，\\n'
    '但请把订单找回的零钱带回来，\\n'
    '放在食品储藏室里。'
)

V13_LAYOUT_FIXES = {
    # Pantry Note (scene pid=308939, 7-\n variant)
    '        Please pick up some\\nmore fruit BEFORE FRIDAY AS WE HAVE JUST BEEN INFORMED THAT WE MAY HAVE  AN EXTRA GUEST EXPLORING THE HOUSE NEXT WEEK.  FIFTY    STEPS\\nSHOULD BE MORE THAN ENOUGH SO I THINK AN EVEN SPREAD \\nWOULD BE IDEAL<size=3><b>:</b></size>\\n\\n\\n\\n\\n\\n\\nTHE ENCLOSED AMOUNT SHOULD COVER EXPENSES BUT PLEASE BRING BACK ANY CHANGE FROM THE ORDER AND LEAVE IT IN THE PANTRY.':
        _PANTRY_ZH,
    # Pantry Note (HAND 9-\n wrapped variant)
    '        Please pick up some\\nmore fruit BEFORE FRIDAY AS WE HAVE JUST BEEN INFORMED THAT WE MAY HAVE  AN EXTRA GUEST EXPLORING THE HOUSE NEXT WEEK.  FIFTY    STEPS\\nSHOULD BE MORE THAN ENOUGH SO I THINK AN EVEN SPREAD \\nWOULD BE IDEAL<size=3><b>:</b></size>\\n\\n\\n\\n\\n\\n\\n\\n\\nTHE ENCLOSED AMOUNT SHOULD\\nCOVER EXPENSES BUT PLEASE\\nBRING BACK ANY CHANGE FROM\\nTHE ORDER AND LEAVE IT IN THE\\nPANTRY.':
        _PANTRY_ZH,
    # Bunk Journal Page 6 (pid=315643, TypeMessy fs=1.2 ls=52.6 ps=-9.4 vs fixed strikethrough pid=307312)
    # Verified on 192104_1.jpg: 2.06 landed 5-14px above strikethrough; 2.14 hits dead-center through line 11.
    "<b><size=1.5>Today is a good day</size></b> because today, my\\nbrother returns from college and I get to finally\\nreturn to him the book I took from him a long,\\nlong time ago.\\n\\nHopefully you find it as hilarious as I do,\\n   I honestly have no idea how we survived\\n    sharing a room!\\n\\n          All things being said,                 \\n      I wouldn't have it any other way,\\n        I still would rather have had a sister, \\n\\n    Congrats on the diploma and welcome home! \\n                            -Simon":
        '<line-height=2.14><b><size=1.5>今天是个好日子</size></b>，因为今天我的\\n哥哥从大学回来了，我终于可以\\n把很久很久以前从他那里拿走的书\\n还给他了。\\n\\n希望你也觉得它和我觉得的一样好笑，\\n   说真的，我都不知道我们俩当年是怎么\\n    熬过同住一个房间的日子的！\\n\\n          话虽如此，                 \\n        我也不愿换成别的样子，\\n        不过我还是更想要个姐妹，\\n\\n    恭喜你拿到毕业证书，欢迎回家！\\n                            ——西蒙',
    # Bunk Journal Page 2 (L2819 + L2442)
    'HERBIE is mean and really <size=7>stupid</size>\\n  and today is a ':
        '赫比又坏\\n  又真<size=6>蠢</size>\\n  而且今天是',
    'good day because\\n  I THREW away his \\n   airplane. ':
        '个好日子，因为\\n  我把他的\\n   飞机扔掉了。 ',
    # Bunk Journal Page 4 left (fix duplicated 「去」 before right page 「星期五去公园」)
    'TODAY is a good day because I got my brother in trouble for reading my private journal without my permission and writing mean things in it too. He also threw my model airplane in the bushes outside but I got it back and IF HE DOES it again he will NOT get to go to ':
        '今天是好日子，因为我让哥哥挨骂了，他没经过我允许就偷看我的私人日记，还在上面写坏话。他还把我的模型飞机扔到外面的灌木丛里，不过我把它找回来了，要是他再这样，他就别想 ',
    # Bunk Journal Page 5 right (fix typo-looking 「虽燃」 -> 「虽然」)
    "about me and today is a good day because i  \\n     know he cries \\n    when he can't \\nfind his book even     \\n     thoE he is \\n older. he is a crybaby":
        '说我，今天是个好日子因为我\\n     知道他会哭\\n    只要他找不到\\n他的书\\n     虽然他\\n比我大。他是个爱哭鬼',
    # Mail Room Red Note (Denny Revane, pid=308904, dArchitect fs=6.0 ls=-6.22 -> <line-height=5.93> matches ruled lines!)
    'please RETURN ALL CORRESPONDENCE AND PACKAGES ADDRESSED TO  DENNY REVANE TO SENDER\\nAS HE NO LONGER IS\\nEMPLOYED WITH OUR STAFF.\\n':
        '<line-height=5.93>请将所有寄给丹尼·雷瓦恩的\\n信件和包裹全部退回寄件人，\\n因为他已不再\\n是我们的员工。\\n',
    'please RETURN ALL CORRESPONDENCE AND PACKAGES ADDRESSED TO  DENNY REVANE TO SENDER\\nAS HE KNOW LONGER IS\\nEMPLOYED WITH OUR STAFF.\\n':
        '<line-height=5.93>请将所有寄给丹尼·雷瓦恩的\\n信件和包裹全部退回寄件人，\\n因为他已不再\\n是我们的员工。\\n',
    # Mail Room Red Note hidden micro-text (pid=316994/315844/313531, ls=-55/-50 -> 195% avoids vertical overlap)
    'DID THEY EVER PROVE HE WAS\\nTHE ONE THAT STOLE THE MAIL':
        '<line-height=195%>他们有没有证明过\\n偷信的就是他',
    '   DID THEY EVER PROVE HE WAS THE\\nONE THAT STOLE THE BARONS MAIL':
        '<line-height=195%>   他们最后有没有证实\\n偷男爵信件的人就是他？',
    # Shrine Offering Popup (pid=314924, 1820modern fs=1.9 h=1): flush-left right up to [coins] at 23.14!
    'Making an offering of\\n<size=1.7>may result in the bestowal\\nof a <color=#FF9CEE>beneficial blessing </color>that will last for several days.':
        '如果你向神龛献上任意数量的\\n<size=1.7>就有可能获得\\n<color=#FF9CEE>有益的祝福</color>，效力将持续数天。',
    # Shrine Blessing Popup: YOU HAVE RECEIVED (pid=312729, unique ha=4 right-aligned, en_x=32.79 -> center-pad!)
    'YOU HAVE RECEIVED':
        '你收到了<space=12.43><color=#00000000>.</color>',
    # Shrine Blessing Popup: BLESSING DURATION: (pid=307961, ha=2 centered -> remove wrong SNAP <pos=19.89>!)
    'BLESSING DURATION:    ':
        '祝福持续时间：',
    # Shrine General Blessing Description (pid=310593/317577, 3-line wrap so 「获得 5」 sits right next to [♦] on line 3!)
    ' After you draft a <color=#CD1616>RED ROOM</color>, if \\n<size=1> </size>you have at least 5 different ranks containing <color=#CD1616>RED ROOMS</color>, gain <size=2.6>5 \\n':
        ' 抽选一间<color=#CD1616>红色房间</color>后，\\n<size=1> </size>如果你至少在 5 个不同的排中\\n<pos=17.50>拥有<color=#CD1616>红色房间</color>，即可获得 <size=2.6>5 \\n',
    # Global icon/column slots
    'PRESS      TO BEGIN':
        '<pos=38.80>按<pos=105.40>键开始',
    'PREFIX      SUFFIX':
        '前缀<pos=297.73>后缀',
    # T12 live FONTTRACE hit (Security Inventory terminal)
    '1 WIND-UP KEY\\n':
        '1 发条钥匙\\n',
    '1 WIND-UP KEY':
        '1 发条钥匙',
    '2 WIND-UP KEYS\\n':
        '2 发条钥匙\\n',
    '3 WIND-UP KEYS\\n':
        '3 发条钥匙\\n',
    # v13b: Mail Room Packing Slip Staff notice (pid=319298/321157, LD-remington fs=3.0 ls=25.58)
    # Fix BOTH vertical drift (<line-height=3.15> -> 3.764 vs EN 3.767) so bottom dates/invoice/order#
    # sit dead-on underlines, AND horizontal <pos=...> so 11-5 never overlaps 装箱人!
    "Date Packed ________ By ________________\\nDept.  __________ Ser. No _______________\\n\\nITEMS INCLUDED IN THIS ORDER:\\n\\n   ______\\n\\n   ______\\n\\n   ______\\n\\n   ______\\n\\n  ______\\n\\n\\nShipped __________ Invoice No __________\\n                      Customer's Order No __________":
        "<line-height=3.15>装箱日期<pos=10.50>________<pos=22.41>装箱人<pos=30.00>__________\\n部门<pos=6.80>________<pos=17.50>序列号<pos=25.54>___________\\n\\n本订单所含物品：\\n\\n   ______\\n\\n   ______\\n\\n   ______\\n\\n   ______\\n\\n  ______\\n\\n\\n发货日期<pos=10.38>________<pos=23.50>发票号<pos=31.50>________\\n<pos=21.20>客户订单号<pos=33.91>________",
    # v13b: Mail Room.prefab Red Letter memo (\r trailing key) + DCPOWER inc.
    '<size=4>Only six of the notorious “red letters” were addressed to HERBERT S. Sinclair.\\r':
        '<size=4>在臭名昭著的“红信”中，只有六封是寄给赫伯特·S·辛克莱的。\\r',
    'DCPOWER inc.':
        'D.C. 电力公司',
    # v13b: Mail Room Packing Slip FSM (331004) missing packer names
    'Landry Willis': '兰德里·威利斯',
    'Rebecca Gladstone': '丽贝卡·格拉德斯通',
    'Miles': '迈尔斯',
    'Mike Karns': '迈克·卡恩斯',
    'Gibson Smith': '吉布森·史密斯',
    'Liz': '莉兹',
    'Attilio Di Gaeta': '阿蒂利奥·迪加埃塔',
    'Davi D. Pellino': '戴维·D·佩利诺',
    'Franklin T. Rickshaw': '富兰克林·T·里克肖',
    'Abigal Brunsfield': '阿比盖尔·布伦斯菲尔德',
    'Ren  Williams': '伦·威廉姆斯',
    'Bo Richards': '博·理查兹',
    'Christine Thompson': '克里斯汀·汤普森',
    # v13d: 实验室终端 [选择A]/[选择B] 标题重叠（pid=311930, m_characterSpacing=-16.4 & m_wordSpacing=-17.55）
    # 必须用 <cspace=0.05> 抵消负字距，且去掉括号内空格避免负词距倒退导致文字互相压在一起
    '[ s e l e c t  A ]                                [ s e l e c t  B ]':
        '<cspace=0.05>[选择A]<pos=29.42>[选择B]',
    # v13d: 同类高负字距组件批量修复（全场景 m_characterSpacing <= -13 排查）
    'WA G E R   5 ': '<cspace=0.05>下注5',
    'WA G E R   2 0 ': '<cspace=0.05>下注20',
    'WA G E R   1 0 0 ': '<cspace=0.05>下注100',
    'P r o<size=.01>    </size>j e c t   c o m p l e t e d\\n      N o v e m b e r  1 9 1 3':
        '<cspace=0>项目竣工\\n1913年11月',
    '<size=10>B</size> E N  Y': '<cspace=0>本尼',
    'F<size=12>o m r i c ': '<cspace=0>福姆里克',
    'A RJE': '<cspace=0>阿杰',
    'PREV PAGE': '<cspace=0>上一页',
    'NEXT PAGE': '<cspace=0>下一页',
    'FINAL EXAM': '<cspace=0>期末考试',
    'Special Cost\\nBypassed': '<cspace=0><line-height=155%>特殊费用\\n已免除',
}


def apply_v13(table, stats):
    for ek, zh in V13_GLOSSARY_STAR.items():
        table[ek] = zh
    for ek, zh in V13_GLOSSARY_UPPER.items():
        table[ek] = zh
    for ek, zh in V13_COMPUTER_MENUS.items():
        table[ek] = zh
    for ek, zh in V13_LAYOUT_FIXES.items():
        table[ek] = zh
    stats['v13_glossary_star'] = len(V13_GLOSSARY_STAR)
    stats['v13_glossary_upper'] = len(V13_GLOSSARY_UPPER)
    stats['v13_computer_menus'] = len(V13_COMPUTER_MENUS)
    stats['v13_layout_fixes'] = len(V13_LAYOUT_FIXES)


def apply_v19_terminology(table, stats):
    """v19 / v19c (2026-12-10, 用户定名 + Claude v19b 审核定稿):
    1. Grounds 规则：
       - Grounds 作区域名/地图名 → 「户外区」（独立键 + 全表「庭院区」→「户外区」+ 道具说明 estate and grounds → 庄园及户外区），
         绝不误伤室内 Courtyard「庭院」。
       - grounds 作普通名词 / groundskeeper → 按语境译（蓝途王子手稿诗句保持原「在宅邸里，在庭院中，」；
         雷瓦恩解雇通知 maintenance of the grounds → 「对庄园场地三心二意的照料与维护」，groundskeeper → 「园丁」，与雷瓦恩日志全书一致）。
    2. Ajeran（独立词，区别于 Eraja / Ajera）全表统一为「阿杰兰」（AN AJERAN → 阿杰兰人）。
    3. Eraja / Erajan 统一词根为「埃拉贾」（Erajan 按语境译「埃拉贾语 / 埃拉贾 / 埃拉贾人」）。
    """
    n_grounds = 0
    n_eraja = 0

    # 1. Grounds 作区域名 -> 户外区；普通名词/groundskeeper 按语境处理
    for gk, gv in [
        ('Grounds', '户外区'),
        ('The Grounds', '户外区'),
        ('GROUNDS', '户外区'),
        ('* Grounds', '* 户外区'),
    ]:
        if table.get(gk) != gv:
            table[gk] = gv
            n_grounds += 1

    for k, v in list(table.items()):
        new_v = v
        if '庭院区' in new_v:
            new_v = new_v.replace('庭院区', '户外区')
        elif re.search(r'\bgrounds\b', k, re.I) and not re.search(r'\bcourtyard\b', k, re.I):
            # 道具说明（游戏机制区域名 estate and grounds -> 庄园及户外区）
            if '在庄园及庭院中' in new_v:
                new_v = new_v.replace('在庄园及庭院中', '在庄园及户外区中')
            # 雷瓦恩解雇通知（普通名词 grounds -> 庄园场地，groundskeeper -> 园丁）
            if '对庭院三心二意的投入与维护' in new_v:
                new_v = new_v.replace('对庭院三心二意的投入与维护', '对庄园场地三心二意的照料与维护')
            if '担任庭院管理员' in new_v:
                new_v = new_v.replace('担任庭院管理员', '担任园丁')
        if new_v != v:
            table[k] = new_v
            n_grounds += 1

    # 2. Ajeran 统一为「阿杰兰」（独立词，与国名 Eraja「埃拉贾」/ 纪元名 Ajera「阿杰拉」区分）
    n_ajeran = 0
    for ak, av in [
        ('AN AJERAN', '阿杰兰人'),
        ('AN AJERAN data has been', '阿杰兰人的数据已'),
        ('AN AJERAN data has been\\n', '阿杰兰人的数据已\\n'),
    ]:
        if ak in table and table[ak] != av:
            table[ak] = av
            n_ajeran += 1

    for k, v in list(table.items()):
        if re.search(r'\bajerans?\b', k, re.I) and not re.search(r'\bajera\b', k, re.I):
            if '阿杰拉' in v:
                table[k] = v.replace('阿杰拉', '阿杰兰')
                n_ajeran += 1

    # 3. 统一词根：埃拉扬 -> 埃拉贾（保留「语/人/的」等语境后缀）；单独标签 ERAJAN -> 埃拉贾语
    for ek, ev in [
        ('ERAJAN', '埃拉贾语'),
        ('ERAJAN data has been', '埃拉贾语的数据已'),
        ('ERAJAN data has been\\n', '埃拉贾语的数据已\\n'),
    ]:
        if ek in table and table[ek] != ev:
            table[ek] = ev
            n_eraja += 1

    for k, v in list(table.items()):
        if '埃拉扬' in v:
            table[k] = v.replace('埃拉扬', '埃拉贾')
            n_eraja += 1

    stats['v19_grounds_unified'] = n_grounds
    stats['v19_eraja_unified'] = n_eraja
    stats['v19_ajeran_unified'] = n_ajeran
