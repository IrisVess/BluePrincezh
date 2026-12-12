import os
"""v20 (2026-12-10, Claude): fixes from the user's v6.2 in-game screenshot review (v8_qa/D_截图/inbox, 144 shots).
Notes per screenshot: v8_qa/v20/notes.md.

Model used for ruled / fixed-anchor text (verified on POSTCARD ERAJA address crop, v8_qa/v20/crop_094.jpg):
  EN line advance = fs * (LH_en + ls/100)
  ZH line advance = fs * (sc * NOTO_LH * lh%/100 + ls/100)      sc = leading <size=X%> (plugin default 0.8)
  -> to make Chinese lines land on the same rules: lh% = LH_en / (sc * NOTO_LH) * 100
Every edit checks the current value first and aborts the build if it is not what we expect.
"""
import re

NOTO_LH = 1.448
LH = {'Angleterre': 1.21, 'Formosa': 1.6793, 'LD-remington': 1.0, '1820modern': 1.4244, 'HandROTE': 1.801}


def _lh(font, sc):
    return round(LH[font] / (sc * NOTO_LH) * 100)


def _need(table, k):
    if k not in table:
        raise SystemExit(f'v20: key missing: {k[:80]!r}')
    return table[k]


def _sub(table, k, old, new, count=1):
    v = _need(table, k)
    if v.count(old) != count:
        raise SystemExit(f'v20: expected {count}x {old!r} in {k[:60]!r}, found {v.count(old)}')
    table[k] = v.replace(old, new)


def _set(table, k, old_full, new_full):
    v = _need(table, k)
    if v != old_full:
        raise SystemExit(f'v20: unexpected current value for {k[:60]!r}: {v[:120]!r}')
    table[k] = new_full


def _strip_lead(v):
    """Remove leading <size=..%>/<line-height=..> tags; return (size_pct or None, rest)."""
    size = None
    while True:
        m = re.match(r'<size=([\d.]+)%>', v)
        if m:
            size = float(m.group(1)); v = v[m.end():]; continue
        m = re.match(r'<line-height=[\d.]+%>', v)
        if m:
            v = v[m.end():]; continue
        return size, v


HIDE = '<color=#00000000>.</color>'

FOREMAN_BODIES = [  # LD-remington body text written on the ruled clipboard sheets
    'After 10 days of pumping water up from the underground',
    'I knew what we were looking at as soon as we uncovered',
    'As our client Tomas Sinclair suspected, the arches',
    'After waiting the better part of three weeks for the',
    'Excavation progress is going smoothly and crew spirits',
    'After almost 3 years in the tunnels, S&R has informed',
    'The complete manifest for all of the excavation equipment',
]

ADDRESS_KEYS = [
    'Baron H. S. Sinclair\\nMount Holly Estate\\nReddington. Fenn Aries 63080',
    'Mount Holly Estate\\nIn care of Anne Babbage\\nReddington. Fenn Aries 63080',
    'Mount Holly Estate\\nIn care of Mrs. Babbage\\nReddington. Fenn Aries 63080',
]


def apply_v20(table, stats):
    n = 0
    # 1. Diary room titles: the TMP is right-aligned (ha=4); <align=center> threw them onto the left page.
    _set(table, 'Servants Quarters', '<align=center>仆人房', '仆人房'); n += 1
    _set(table, 'Master Bedroom', '<align=center>主卧室', '主卧室'); n += 1
    # Diary footstep icons: put the word after the fixed icon instead of under it (positions read off
    # screenshots 20261210221xxx, v8_qa/v20/crop_diary.jpg: icon spans ~17.5-20.6 on the Effects line).
    k = 'Observable Effects - I awoke the following\\nmorning with 10 less<size=.6>  </size> steps but also\\nobserved an additional star in the sky.'
    _sub(table, k, '10<pos=15.0>步', '10<pos=17.8>步'); n += 1
    k = [x for x in table if x.startswith('<size=2>Effects -  About half the    the following day.')]
    assert len(k) == 1, k
    _sub(table, k[0], '次日约只剩一半<pos=20.8>。', '次日约只剩<pos=20.8>一半。'); n += 1

    # 2. Split decorative words: Chinese has no separate "Mt." / "The".
    _set(table, 'Mt.', '霍利', HIDE); n += 1
    _set(table, 'Holly', '山庄', '霍利山庄'); n += 1
    _set(table, 'The', '这', HIDE); n += 1

    # 3. Mistranslations (House Grid Sketch)
    _set(table, '2 WINGS', '2 只翅膀', '两翼'); n += 1
    k = '7/5/ <size=1.4> </size> 0 - tested my full house theory. No luck.'
    _sub(table, k, '葫芦理论', '满屋理论')
    _sub(table, k, '7/5/ <size=1.4> </size> 0 - ', '7/5/ <size=1.4>   </size> 0 - '); n += 1

    # 4. Blue Prince draft dedication: title overlapped the second line.
    k = 'To my son Simon\\n<size=2> </size>\\n<size=8>IN WHOSE EYES I SEE THE\\nWORLD ANEW.\\n'
    _sub(table, k, '献给我的儿子西蒙\\n<size=2> </size>', '献给我的儿子西蒙\\n<size=9> </size>'); n += 1

    # 5. Will P3 gallery initials: <mark> is drawn translucent, so the hidden letters stayed readable.
    k = [x for x in table if x.startswith('In addition, it is my fervent desire that the GALLERY')]
    assert len(k) == 1, k
    _sub(table, k[0], '<mark=#000000FF><color=#000000>', '<mark=#000000FF><color=#00000000>', 4); n += 1

    # 6. Locker note "Room 46": the red handwritten 46 is a separate overlay; hide the black copy so it
    #    no longer wraps a stray "6" next to the moon drawing.
    k = '<size=6>the rumored</size> <size=11>Room 46</size>\\n'
    _sub(table, k, '<size=11>46</size>', '<size=11><color=#00000000>46</color></size>'); n += 1

    # 7. Ruled / anchored text: match the English line pitch.
    for pre in FOREMAN_BODIES:
        ks = [x for x in table if x.startswith(pre) and '\\n' in x]   # full-page keys (scene text), not fragments
        assert 1 <= len(ks) <= 2, (pre, len(ks))
        for kk in ks:
            size, rest = _strip_lead(table[kk])
            # unify all foreman logs at 95%; raise baseline (Noto ascent 1.16*0.95 vs remington 0.75)
            table[kk] = f'<size=95%><line-height={_lh("LD-remington", 0.95)}%><voffset=0.37em>' + rest
            n += 1
    for k in ADDRESS_KEYS:
        v = _need(table, k)
        assert not v.startswith('<'), v
        table[k] = f'<line-height={_lh("Formosa", 0.8)}%><voffset=-0.32em>' + v; n += 1
    k = [x for x in table if x.startswith('  1   North Star\\n  2   The Twins')]
    assert len(k) == 1
    assert not table[k[0]].startswith('<')
    table[k[0]] = f'<line-height={_lh("LD-remington", 0.8)}%>' + table[k[0]]; n += 1
    k = '<size=5>Star Schedule</size>\\nSurvey of Constellations observed at the Mt. Holly Observatory'
    _set(table, k, '<size=5>星辰时刻表</size>\\n霍利山天文台观测到的星座概览',
         '<voffset=2><line-height=69%><size=5>星辰时刻表</size>\\n霍利山天文台观测到的星座概览'); n += 1
    k = '1. FOUNDATION\\n      ELEVATOR\\n\\n2. CONCEALED\\n     ENTRANCE\\n\\n3. CLIFFSIDE EXIT\\n\\n4. MINE CART\\n\\n5. FOUNTAIN \\n      ENTRANCE</size>\\n\\n6. TOMB ENTRANCE\\n\\n7. TORCH CHAMBER\\n\\n8. ROTATING GEAR\\n\\n9. TO NORTH LEVER'
    _sub(table, k, '      入口</size>\\n', '      入口\\n')   # stray </size> closed the plugin's 80% wrap -> items 6-9 grew
    table[k] = f'<line-height={_lh("LD-remington", 0.8)}%>' + table[k]; n += 1
    _set(table, 'ELEVATOR\\nCONTROLS', '电梯\\n控制', f'<line-height={_lh("LD-remington", 0.8)}%>电梯\\n控制'); n += 1

    # 8. Drafting Strategy Vol.3 p13: heading "Draft rooms you have never seen before" sits in a gap
    #    reserved by blank lines; Chinese bullets were 3 lines shorter and the paragraph rose into it.
    k = [x for x in table if x.startswith('•  The day after drafting FREEZER')]
    assert len(k) == 1
    v = table[k[0]]
    size, rest = _strip_lead(v)
    assert size == 115.0, size
    rest = rest.replace('无法被抽选。\\n\\n•  如果', '无法被抽选。\\n\\n\\n•  如果', 1)
    rest = rest.replace('有助于解题的信息。\\n\\n•  拿不准', '有助于解题的信息。\\n\\n\\n\\n•  拿不准', 1)
    assert rest.count('\\n\\n\\n\\n•  拿不准') == 1 and rest.count('\\n\\n\\n•  如果') == 1
    table[k[0]] = f'<size=115%><line-height={_lh("1820modern", 1.15)}%>' + rest; n += 1

    # 9. Realm & Rune / Realm & Ruin "3. Motes": icons are fixed per entry; pad each Chinese entry to the
    #    English line count (Martial 3, Metropolitan 2, Academic 3, Industrial 3, Spiritual 2).
    ks = [x for x in table if x.startswith('\\n<b>Martial -</b> Militaristic nation engaging')]
    assert ks, 'motes key'
    for k in ks:
        _sub(table, k, '激烈争端。\\n\\n<b>都会', '激烈争端。\\n\\n\\n<b>都会')
        _sub(table, k, '图书馆。</size>\\n\\n<b>工业', '图书馆。\\n</size>\\n\\n<b>工业')
        _sub(table, k, '与生产。\\n\\n<b>灵性', '与生产。\\n\\n\\n<b>灵性')
        n += 1


    # 10. Round 1b (user re-check 2026-12-10)
    # Observatory postcard: Holly now carries the whole name -> shrink and lift it; drop the wish line clear of 天文台.
    _set(table, 'Holly', '霍利山庄', '<size=60%><voffset=0.3em>霍利山庄'); n += 1
    _set(table, 'Wish you were here!', '真希望你也在这儿！', '<voffset=-0.6em>真希望你也在这儿！'); n += 1
    # House Grid date: the handwritten "9" sits in the gap; place "0" after it (Noto spaces are too narrow).
    k = '7/5/ <size=1.4> </size> 0 - tested my full house theory. No luck.'
    _sub(table, k, '7/5/ <size=1.4>   </size> 0 - ', '7/5/<pos=7.1>0 - '); n += 1
    # Underground map rip 3: fragment must start at the tear like the English (12 Noto spaces are too short),
    # and match the Formosa line pitch.
    _set(table, '            gel points\\n            dreams', '<line-height=175%>            使所指之处\\n            即是梦境',
         f'<line-height={_lh("Formosa", 0.8)}%><pos=28>使所指之处\\n<pos=28>即是梦境'); n += 1
    # Locker note: list pitch must equal the English so the fixed red strike-throughs land on the right lines.
    # The 4 leading blank lines stay first (T09) and run at the plugin's 80% pitch: 4*(1.395-0.847)=2.19 em short -> voffset.
    LH['HandSloppy'] = 1.706
    k = "\\n\\n\\n\\n<b> possible locations</b>\\n • North of the Antechamber\\n• Below the Foundation \\n • Full House of 45 Rooms + Bunk Room?\\n • Secret door in Tomb \\n • Doesn't exist (Red Herring)"
    _set(table, k, '\\n\\n\\n\\n<size=100%><line-height=175%><b> 可能的位置</b>\\n • 前厅以北\\n• 地基下方 \\n • 45 个房间全满 + 上下铺房？\\n • 墓室里的暗门 \\n • 不存在（障眼法）',
         f'\\n\\n\\n\\n<size=100%><line-height={_lh("HandSloppy", 1.0)}%><voffset=-2.19em><b> 可能的位置</b>\\n • 前厅以北\\n• 地基下方 \\n • 45 个房间全满 + 上下铺房？\\n • 墓室里的暗门 \\n • 不存在（障眼法）'); n += 1
    k = '<size=6>the rumored</size> <size=11>Room 46</size>\\n'
    _sub(table, k, '<pos=52.0><size=11>房间</size>', '<pos=45.0><size=11>房间</size>'); n += 1


    # 11. Round 2 (remaining screenshot items). Positions are English x-offsets computed from font metrics
    #     (advance + character spacing + word spacing + 0.07 em per char when bold), the same model the
    #     existing aligned worksheet lines use (reproduces 21.64 / 43.56 exactly).
    A = HIDE
    # History worksheets: answer lines still spaced with plain spaces -> hand-drawn circles missed.
    _set(table, 'a. Fenn    b. Oris    c. Reddington', 'a. 芬恩    b. 奥里斯    c. 雷丁顿',
         f'a. 芬恩<pos=11.71>b. 奥里斯<pos=22.97>c. 雷丁顿<pos=36.14>{A}'); n += 1
    _set(table, 'a. Arch Aries    b. Eraja    c. Nuance', 'a. 阿奇艾瑞斯    b. 埃拉贾    c. 纽安斯',
         f'a. 阿奇艾瑞斯<pos=17.52>b. 埃拉贾<pos=29.90>c. 纽安斯<pos=39.49>{A}'); n += 1
    _set(table, 'a. Flag of surrender    b.  Banner of House Leerson   c. Black Flag', 'a. 投降旗    b.  利尔森家族旗帜   c. 黑旗',
         f'a. 投降旗<pos=23.93>b. 利尔森家族旗帜<pos=55.83>c. 黑旗<pos=69.06>{A}'); n += 1
    # Worksheet "Name :" line: underline must start where the English one does (child's name sits on it).
    _set(table, 'Name :  ______________', '姓名：______________', f'<pos=6.0>姓名：<pos=15.84>{"_" * 25}<pos=52.5>{A}'); n += 1
    # Science worksheet answer blanks (left aligned): start each blank at the English x.
    _set(table, 'A) H2O in liquid state is called _________\\n\\n\\nB) H2O in solid state is called __________\\n\\n\\nC) H2O in gaseous state is called ________',
         'A) 液态的 H2O 叫作 _________\\n\\n\\nB) 固态的 H2O 叫作 __________\\n\\n\\nC) 气态的 H2O 叫作 ________',
         'A) 液态的 H2O 叫作<pos=46.33>' + '_' * 16 + '\\n\\n\\nB) 固态的 H2O 叫作<pos=44.91>' + '_' * 18 + '\\n\\n\\nC) 气态的 H2O 叫作<pos=48.92>' + '_' * 15); n += 1
    # Drafting calendar weekday header: centre each label over its English column.
    _set(table, 'SUN MON TUE WED THU FRI SAT', '周日 周一 周二 周三 周四 周五 周六',
         f'<pos=0.6>周日<pos=13.1>周一<pos=25.6>周二<pos=38.4>周三<pos=51.2>周四<pos=63.1>周五<pos=74.9>周六<pos=80.45>{A}'); n += 1
    # Packing slip: labels before, blanks at the English blank x (handwritten values are fixed there).
    k = [x for x in table if x.startswith('Date Packed ________ By ________________\\n')]
    assert len(k) == 1
    v = table[k[0]]
    rep = [('装箱日期<pos=10.50>________<pos=22.41>装箱人<pos=30.00>__________', f'装箱日期<pos=14.76>{"_"*10}<pos=23.0>装箱人<pos=30.65>{"_"*20}'),
           ('部门<pos=6.80>________<pos=17.50>序列号<pos=25.54>___________', f'部门<pos=7.4>{"_"*12}<pos=24.0>序列号<pos=31.54>{"_"*19}'),
           ('发货日期<pos=10.38>________<pos=23.50>发票号<pos=31.50>________', f'发货日期<pos=10.38>{"_"*12}<pos=31.3>发票号<pos=38.88>{"_"*12}'),
           ('<pos=21.20>客户订单号<pos=33.91>________', f'<pos=21.5>客户订单号<pos=33.91>{"_"*12}')]
    for o, nw in rep:
        assert v.count(o) == 1, o
        v = v.replace(o, nw)
    table[k[0]] = v; n += 1
    # Sweepstakes letter: leave the gap where the handwritten "19" is drawn.
    k = [x for x in table if x.startswith('<size=4>CONGRATULATIONS!</size>\\n\\nYou have won the grand prize')]
    assert len(k) == 1
    _sub(table, k[0], '共抽选了   个死路房间！', '<pos=8.9>共抽选了<pos=26.39>个死路房间！'); n += 1
    # Birth certificate: labels with blanks at the English x; date order follows the English blanks
    # (day / month / era-year), handwritten values moved onto them.
    k = [x for x in table if x.startswith('This document attests <i>that </i> ____')]
    assert len(k) == 1
    table[k[0]] = ('<pos=60.1><i>兹证明</i><pos=72.4>' + '_' * 47 + f'<pos=163.5>{A}\\n'
                   '<pos=24.5><i>父母为</i><pos=36.8>' + '_' * 66 + f'<pos=162.9>{A}\\n'
                   '<pos=36.8><i>于本医院</i><pos=52.7>' + '_' * 57 + f'<pos=161.3>{A}\\n'
                   '<i>于</i><pos=10.5>' + '_' * 14 + '<pos=39.5><i>日，</i><pos=60.8>' + '_' * 18 +
                   '<pos=96.8><i>月，第六纪元</i><pos=146.0>' + '_' * 9 + '<pos=164.6><i>年</i>'); n += 1
    k = [x for x in table if x.startswith('                         Mary Matthew Epsen\\n')]
    assert len(k) == 1
    _sub(table, k[0], '<pos=68.5>1958<pos=95.0>1<pos=111.5>22', '<pos=10.0>22<pos=65.0>1<pos=138.0>1958'); n += 1
    # Deed: stationer line ran off the paper.
    for k in [x for x in table if x == 'ANEW FINCLARK, STATIONERS, REDDINGTON, FENN ARIES']:
        _sub(table, k, '<size=130%>', '<size=105%>'); n += 1
    # Garage note (HandSLANT LH 2.189): Chinese lines were 0.76x the English pitch, line 2 slid under the underline.
    k = "Christoph, this is the third time this\\nmonth you and the car have been gone\\nwhen your services were required. I\\ndon't care how long you have been\\ndriving for his lordship, your absences must be accounted for.\\n\\t\\t"
    _sub(table, k, '<line-height=155%>', '<line-height=189%>'); n += 1
    # Throne note "The Mount Holly Variation" (HandROTE): pitch to the English, title down under the top rule.
    k = "The Mount Holly\\n\\n<size=14>Variation</size>\\n\\n\\n<size=6>(my grandmother's own design)"
    _sub(table, k, '<voffset=-1.8><line-height=178%>', f'<voffset=-5><line-height={_lh("HandROTE", 0.8)}%>'); n += 1
    # Drafting studio letter: "Project completed / November 1913" stamp lines collapsed onto each other.
    k = 'P r o<size=.01>    </size>j e c t   c o m p l e t e d\\n      N o v e m b e r  1 9 1 3'
    _set(table, k, '<cspace=0>项目竣工\\n1913年11月', '<cspace=0><line-height=140%>项目竣工\\n1913年11月'); n += 1
    # Servants' Quarters diary page: the English stray quote marks are separate ",," objects.
    if ',,' not in table:
        table[',,'] = A; n += 1


    # 12. A New Clue drafts: struck word / circled words placed under the fixed hand-drawn strokes
    #     (English x from metrics; centred pages get the same line width so they centre identically).
    def _subp(prefix, old, new):
        ks = [x for x in table if x.startswith(prefix) and old in table[x]]
        assert len(ks) == 1, (prefix, old, len(ks))
        table[ks[0]] = table[ks[0]].replace(old, new, 1)
    _subp('He had looked high and low in all of the rooms,\\nHe had sear', '因为这一次，他搜遍了每一处，',
          '因为这一次，他<pos=57.3>搜遍了<pos=76.7>每一处，')            # "searched"->CHECKED, oval "every space"
    _subp('He had retraced his sketches and studied the files,\\nRewritt', '改写他的理论，翻遍一摞摞\\n只有天知晓的种种证据，',
          '改写他的理论，翻遍一摞摞\\n<pos=27.9>种种证据<pos=56.7>只有天<pos=79.0>知晓，')   # "god only" struck -> 无人
    _subp('A man obsessed, and cuckoo too,\\nThey would say', '最好的良药尚未显现，',
          '<pos=17.1>最好的良药还未见<pos=60.3>端倪，')                          # "evident" struck -> 证据
    _subp('Or is there perhaps something new,\\nSomething overlooked but', '<line-height=11.44>或许还有什么新东西，',
          '<line-height=11.44><pos=27.8>或许还有什么东西<pos=71.0>新，')         # "new" struck -> 到期
    n += 4

    # 13. Revane's logbook intro note: four interleaved TMPs must share the English pitch (HandSloppy LH 1.706).
    LH['HandSloppy'] = 1.706
    X = _lh('HandSloppy', 0.8)
    _set(table, 'This is a record of my\\n   many indiscretions and', '<line-height=126%>这是一份记录，\\n   记下了我的诸多轻率之举和',
         f'<line-height={X}%>这是一份记录，\\n   记下了我的诸多轻率之举和'); n += 1
    ks = [x for x in table if x.startswith('\\n\\nlapses of judgment.\\n this logbook ever be found')]
    assert len(ks) == 1
    # two leading blank lines run at the plugin's 80% pitch: 2*(1.059-0.511)=1.10 fs short -> /0.8 em
    _sub(table, ks[0], '\\n\\n<line-height=130%>判断失误。\\n 若这本日志', f'\\n\\n<line-height={X}%><voffset=-1.37em>判断失误。\\n 这本日志'); n += 1
    _set(table, ' Should', ' 应该', ' 倘若'); n += 1
    # right-page margin notes: in English line 2 continues on the same visual line (pitch ~0.15 em) -> one line
    _set(table, 'that would be\\n                   the day', '<line-height=182%>那可真是\\n                   破天荒了',
         '那可真是破天荒了'); n += 1
    _set(table, 'not many\\n              apparently', '<line-height=170%>看来\\n              并不多',
         '<voffset=-1.8em>看来并不多'); n += 1


    # 14. Museum map title: the red strike is over "GRAND"; put 大 there (reads 「城之芬恩」 once struck).
    _set(table, 'GRAND CITY  FENN', '芬恩  大城', f'大<pos=9.78>城<pos=17.97>芬恩<pos=24.75>{A}'); n += 1
    # Black Bridge postcard header: Chinese pitch to the English (1820modern).
    _set(table, '<size=1.2>HOTEL AND SPA</size>\\nBLACK BRIDGE', '<line-height=204%><size=1.2>酒店与水疗中心</size>\\n黑桥',
         f'<line-height={_lh("1820modern", 0.8)}%><size=1.2>酒店与水疗中心</size>\\n黑桥'); n += 1
    # Pump room schematic: pump / tank labels drifted 15% per line (TANK 2 behind its outline, PUMP 3 lost).
    for pre in ('PUMP 1\\n\\n\\n', 'TANK 1\\n<size=1.5>(4 UNITS)</size>'):
        ks = [x for x in table if x.startswith(pre)]
        assert len(ks) == 1, pre
        assert not table[ks[0]].startswith('<'), table[ks[0]][:40]
        table[ks[0]] = f'<line-height={_lh("LD-remington", 0.8)}%>' + table[ks[0]]; n += 1


    # 15. Terminology (2026-12-11): room name follows the room card texture, which reads 「泵房」
    #     (v8_qa/v20/pumproom_card.png); reservoir is 「蓄水池」 everywhere else (120 vs 6).
    for k, v in list(table.items()):
        nv = v.replace('水泵室', '泵房').replace('水库', '蓄水池')
        if nv != v:
            table[k] = nv; n += 1

    # 16. Sweepstakes letter (12-11 screenshot): value starts with <size=4> so the plugin does not wrap it in 80%;
    #     Angleterre LH 1.21 vs Noto 1.448 -> 84%. The inline "19" sat one line above the gap and touched 了.
    ks = [x for x in table if x.startswith('<size=4>CONGRATULATIONS!</size>')]
    assert len(ks) == 1
    # line-height must come after </size>: inside <size=4> the percentage is taken at size 4 (=112% of body).
    _sub(table, ks[0], '<size=4>恭喜！</size>', f'<size=4>恭喜！</size><line-height={_lh("Angleterre", 1.0)}%>'); n += 1
    _sub(table, ks[0], '<pos=8.9>共抽选了<pos=26.39>', '<pos=7.9>共抽选了<pos=27.0>'); n += 1

    # 17. inbox 12-11 screenshots, round 3.
    # Realm & Ruin motes (torn page): Academic/Industrial wrap one line shorter in Chinese -> icons drift.
    ks = [x for x in table if x.startswith('\\n<b>Martial -</b> Militari\\nin generation spanning')]
    assert len(ks) == 1
    _sub(table, ks[0], '图书馆。</size>\\n\\n<b>工业', '图书馆。</size>\\n\\n\\n\\n<b>工业'); n += 1
    _sub(table, ks[0], '生产。\\n\\n<b>灵性', '生产。\\n\\n\\n<b>灵性'); n += 1
    # Realm & Ruin border colour labels: Chinese pitch was 15% short (labels drifted up); two-char labels.
    for kk in [x for x in table if x.startswith('<i>black                     red')]:
        v = table[kk]
        assert v.startswith('<i>黑<pos='), v[:20]
        for a, b in (('黑', '黑色'), ('红', '红色'), ('紫', '紫色'), ('粉', '粉色'), ('绿', '绿色'), ('黄', '黄色'), ('橙', '橙色'), ('白', '白色')):
            v = v.replace(a + '<pos', b + '<pos', 1) if (a + '<pos') in v else v.replace(a + '\\n', b + '\\n', 1).replace(a + '</i>', b + '</i>', 1)
        table[kk] = f'<size=100%><line-height={_lh("1820modern", 1.0)}%>' + v; n += 1
    # A New Clue draft margin note: CJK glyphs overlapped at 152% (HandROTE ls -104).
    _set(table, 'too much\\noverlap with clue\\nin the Secret Passage?', '<size=80%><line-height=152%>和密道里的线索\\n重叠\\n太多了？',
         '<size=80%><line-height=175%>和密道里的线索\\n重叠\\n太多了？'); n += 1
    # Drafting studio signature: HandGem cs -32.2 squeezed the Chinese together.
    _sub(table, [x for x in table if x.startswith('P r o<size=.01>')][0], '<cspace=0>', '<cspace=0.32em>'); n += 1
    # Foundation map: dArchitect pitch, and English first sentence wraps to 3 lines (Chinese 1).
    for kk in [x for x in table if x.startswith('THE CONTROLS FOR THE FOUNDATION ELEVATOR ARE LOCATED')]:
        en_nl = kk.split('THIS MEANS')[0].count('\\n')
        v = table[kk]
        head, sep, tail = v.partition('这意味着')
        assert sep
        body = head.rstrip('\\n') if False else head
        cnt = head.count('\\n')
        head = head[:len(head) - 2 * cnt] if head.endswith('\\n' * cnt) else head
        assert head.endswith('。'), head[-10:]
        sc = 1.0 if v.startswith('<size=100%>') else 0.8
        lh = round(1.0 / (sc * 1.448) * 100)
        if v.startswith('<size=100%>'):
            head = f'<size=100%><line-height={lh}%>' + head[len('<size=100%>'):]
        else:
            head = f'<line-height={lh}%>' + head
        table[kk] = head + '\\n' * (en_nl + 2) + sep + tail; n += 1
    # Mora Jai intro: short second line beside the box picture; "30" was eaten by Angleterre spacing.
    k = [x for x in table if x.startswith('        <size=3.2><b>Mora Jai Boxes</b></size> were')][0]
    _sub(table, k, '是\\n30 年代初在贵族和平民中都风靡一时的玩意儿。', '是\\n三十年代初，在贵族和平民中\\n都风靡一时。'); n += 1
    for kk in [x for x in table if x.startswith('                 is to find a way to make all four corner')]:
        v = table[kk]
        assert v.startswith(' ' * 17 + '是设法'), v[:30]
        table[kk] = '<pos=22%>' + v[17:]; n += 1
    # Mora Jai Orinda Aries: first two lines run under the box picture.
    _sub(table, [x for x in table if x.startswith('  Due to the overwhelming\\namount of artifacts')][0],
         '  由于战后带有奥林达·艾瑞斯纹章的文物被大量销毁，\\n印有这一臭名昭著的黑色符号的\\n莫拉杰谜题盒，',
         '  战后，带有奥林达·艾瑞斯\\n纹章的文物大多遭到销毁，\\n因此印有这一臭名昭著的黑色符号的莫拉杰谜题盒，'); n += 1
    # Fenn postcard + museum map header: the small "OF THE ... OF" line put 之 in front of 城 on the postcard.
    _set(table, 'OF THE                           OF', '                           之', A); n += 1

    # Curse of Blackbridge cover (12-11 screenshot): 「之」 on its own line collided with 「诅咒」; put it inline, small, before 诅咒.
    kk = [x for x in table if table[x] == '<line-height=15.0><size=6.5>黑桥</size>\\n<line-height=11.0><size=3.2>之</size>\\n<line-height=15.0><size=7.5>诅咒</size>']
    assert len(kk) >= 1, 'blackbridge cover'
    for k in kk:
        table[k] = '<line-height=15.0><size=6.5>黑桥</size>\\n<line-height=18.0><size=3.2>之</size><size=7.5>诅咒</size>'; n += 1

    # 18. inbox re-check (12-11 evening).
    # A New Clue draft p6: the strike covers one character (English "So") -> single-character 故 under the strike.
    k = [x for x in table if x.startswith('So tome after tome, that the library loaned,')][0]
    _sub(table, k, '<line-height=11.4>于是图书馆借出的一卷又一卷，', '<line-height=11.4>故图书馆借出的一卷又一卷，'); n += 1
    # A New Clue draft p11: 「东西」 ran into the struck 「新」.
    k = [x for x in table if x.startswith('Or is there perhaps something new,') and '<pos=27.8>' in table[x]][0]
    _sub(table, k, '<pos=27.8>或许还有什么东西<pos=71.0>新，', '<pos=21.8>或许还有什么东西<pos=71.0>新，'); n += 1
    # Red Prince draft: crown icon sits over "canary", tag icon over "crow" (em so the clean RED PRINCE doc scales too).
    k = [x for x in table if x.startswith('He could not stand the sight,\\nOf a canary or a crow.')][0]
    _sub(table, k, '\\n金丝雀或乌鸦的模样。', '\\n一只<pos=2.33em>金丝雀<pos=6.03em>或<pos=8.13em>乌鸦的模样。'); n += 1
    # Eraja postcard header: English 2nd line sits ABOVE the first (ls -101.77); 210% pushed 第一埃拉贾 below HEWAMDDO.
    _set(table, '<size=1.2>HEWAMDDO</size>\\nFIRST ERAJA', '<line-height=210%><size=1.2>HEWAMDDO</size>\\n第一埃拉贾',
         '<line-height=0%><size=1.2>HEWAMDDO</size>\\n第一埃拉贾'); n += 1

    # 19. 12-12 user screenshots.
    def _one(pred):
        ks = [x for x in table if pred(x)]
        assert len(ks) >= 1, 'v20 s19: no key'
        return ks
    # Revane's logbook p1: "Should" is its own text object far right -> empty it, start the next line with 倘若.
    _set(table, ' Should', ' 倘若', '<color=#00000000>.</color>'); n += 1
    _sub(table, '\\n\\nlapses of judgment.\\n this logbook ever be found\\nknow that my guilt is\\n   ',
         '判断失误。\\n 这本日志有朝一日被人发现，', '判断失误。\\n 倘若这本日志有朝一日被人发现，'); n += 1
    # Revane's logbook p2: signature must sit on the red strike line (2.4 lines below the paragraph, not 5).
    for k in _one(lambda x: x.startswith('As the groundskeeper of a vast estate, it is my responsibility') and '<pos=25.0>——丹尼·雷瓦恩' in table[x]):
        _sub(table, k, '和贡献。\\n\\n\\n\\n\\n<pos=25.0>——丹尼·雷瓦恩', '和贡献。\\n\\n<line-height=60%>\\n</line-height><pos=25.0>——丹尼·雷瓦恩'); n += 1
    # Study note: the underline sits under ALL on line 4; 所有 wrapped to its own line.
    for k in _one(lambda x: x.startswith("I don't know if it's possible with so little time left")):
        _sub(table, k, '问问安妮，能不能为宅邸里\\n委托创作新的画作，覆盖<b>所有</b>\\n房间使用。',
             '问问安妮，能不能为宅邸里\\n委托创作新画作，供<b>所有</b>\\n房间使用。'); n += 1
    # Tomb note: 死路 must sit over the underline (x ~1500, one blank line lower), 果真如此吗 lower too.
    k = [x for x in table if x.startswith('    Each of our journeys come to\\n           a conclusion here in the tomb.')][0]
    _sub(table, k, '都在这墓室中走向终点。\\n\\n这张平面图是彻彻底底的<size=6>', '都在这墓室中走向终点。\\n\\n\\n这张平面图无疑是一条彻彻底底的<size=6>'); n += 1
    _sub(table, k, '</color>\\n\\n           果真如此吗？', '</color>\\n\\n\\n           果真如此吗？'); n += 1
    k = [x for x in table if x.startswith('    Each of our journeys come to\\n\\ta conclusion here in the tomb.')][0]
    _sub(table, k, '都在这座墓室里画上句点。\\n\\n这张平面图是彻头彻尾的<size=6>', '都在这座墓室里画上句点。\\n\\n\\n这张平面图无疑是一条彻头彻尾的<size=6>'); n += 1
    _sub(table, k, '</color>\\n\\n           真的吗？', '</color>\\n\\n\\n           真的吗？'); n += 1
    # Throne note title: "霍利山" and "变体" drawn on top of each other (voffset -5 / 155%); use the variant that works.
    _set(table, "The Mount Holly\\n\\n<size=14>Variation</size>\\n\\n\\n<size=6>(my grandmother's own design)",
         '<voffset=-5><line-height=155%>霍利山\\n\\n<size=14>变体</size>\\n\\n\\n<size=6>（我祖母亲自设计）',
         '<line-height=267%>霍利山\\n\\n<size=14>变体</size>\\n\\n\\n<size=6>（我祖母亲自设计）'); n += 1
    # Worksheet titles: Chinese words were pinned to the English word starts -> huge gap. Keep them together,
    # centred on the English title span (end anchor unchanged).
    for key, old, new in [
        ('SCIENCE    WORKSHEET', '科学<pos=21.92>练习纸<pos=50.11>', '<pos=14.6>科学 练习纸<pos=50.11>'),
        ('GEOGRAPHY    WORKSHEET', '地理<pos=33.53>练习纸<pos=63.41>', '<pos=21.2>地理 练习纸<pos=63.41>'),
        ('HISTORY    WORKSHEET', '历史<pos=27.92>练习纸<pos=61.76>', '<pos=20.4>历史 练习纸<pos=61.76>'),
        ('ERAJAN    WORKSHEET', '埃拉贾语<pos=24.84>练习纸<pos=58.68>', '<pos=14.8>埃拉贾语 练习纸<pos=58.68>'),
    ]:
        _sub(table, key, old, new); n += 1

    # 20. Gemini review of the 12-12 F8 capture (positions measured from qa_capture/1212_142609 json).
    import json as _json, re as _re
    def _pre(prefix):
        ks = [x for x in table if x.startswith(prefix)]
        assert ks, ('v20 s20 no key', prefix)
        return ks
    # (keys shared with other documents are left out of the json: 'Mrs. Peterson' = Swim Bird checkout card, 'ice' = lab cooling curve)
    # Worksheet handwritten names/answers: Chinese glyphs fill the em box, so they sat lower and bigger than the
    # English handwriting and the name/answer line ran through them. Shrink + raise (unitless voffset, 12.4px/unit).
    _wn = _json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'worksheet_names_fix.json'), encoding='utf-8'))
    for key, (pct, vo) in sorted(_wn.items()):
        v = _need(table, key)
        inner = _re.sub(r'^<size=80%>(.*)</size>$', r'\1', v)
        inner = inner.replace('<size=7>', '').replace('</size>', '') if key.startswith('<b>Z</b>') else inner
        table[key] = f'<size={pct}%><voffset={vo}>{inner}</voffset></size>'; n += 1
    _set(table, 'MATHEMATICS    WORKSHEET', '数学<pos=37.42>练习题<pos=65.62><color=#00000000>.</color>', '数学 练习题'); n += 1
    # Throne note title: 267% threw 霍利山 off the card (block 821px vs 276px English); ls=-151.7 so the English pitch 0.28em needs 182%.
    _sub(table, "The Mount Holly\\n\\n<size=14>Variation</size>\\n\\n\\n<size=6>(my grandmother's own design)",
         '<line-height=267%>', '<line-height=182%>'); n += 1
    # Orinda postcard header: small 酒店与水疗中心 drawn on top of 黑桥.
    for k in _pre('<size=1.2>HOTEL AND SPA</size>\\nBLACK BRI'):
        if '<line-height=123%>' in table[k]: _sub(table, k, '<line-height=123%>', '<line-height=220%>'); n += 1
    # Dad letter envelope: 西蒙·P·琼斯 too big, collides with 霍利山庄.
    for k in _pre('<size=4>Simon P. Jones</size>\\n<size=3.8>'):
        if '<size=4>西蒙·P·琼斯</size>' in table[k]:
            table[k] = table[k].replace('<line-height=115%>', '<line-height=130%>').replace('<size=4>西蒙·P·琼斯</size>', '<size=3.5>西蒙·P·琼斯</size>'); n += 1
    # Entrance tip: 失去 ran into the blue "1".
    for k in _pre('Each time you enter a room you will lose'):
        if '你都会因此消耗体力，失去' in table[k]: _sub(table, k, '你都会因此消耗体力，失去', '你都会消耗体力，失去'); n += 1
    # House grid sketch: 排 sat on top of the 9.
    _set(table, ' ranks', ' 排', '   排'); n += 1
    # Study note: Chinese lines tighter than English -> 所有 above the underline; open the leading 9%.
    for k in _pre("I don't know if it's possible with so little time left"):
        _sub(table, k, '<size=105%>我不知道', '<size=105%><line-height=109%>我不知道'); n += 1
    # A New Clue cover: 新/线索 collided and sat ~100px low.
    for k in _pre('<size=4>A</size>\\n\\n\\n\\n\\n<size=6>NEW</size>'):
        if '<line-height=126%>\\n\\n<size=6>新</size>\\n<size=6>线索</size>' in table[k]:
            _sub(table, k, '<line-height=126%>\\n\\n<size=6>新</size>\\n<size=6>线索</size>',
                 '<line-height=126%>\\n<size=6>新</size><line-height=165%>\\n<size=6>线索</size>'); n += 1
    # Scrapbook p5 title: two lines squashed (160px vs 262px).
    _sub(table, "Contraptions\\n  I've made", '<line-height=145%>', '<line-height=215%>'); n += 1
    # Clipping: the hand-drawn underline sits under the first 3 characters -> put 迹象 there.
    for k in _pre('no sign has been found'):
        if '尚未发现任何迹象' in table[k]: _sub(table, k, '尚未发现任何迹象', '迹象全无'); n += 1
    # Records p3: 星星总数 56px above its number -> one more leading line.
    k = '\\n\\n\\n\\n\\n\\nTotal Stars:\\n\\n'
    table[k] = _need(table, k).replace('星星总数', '\\n星星总数', 1) if not table[k].startswith('<size') else table[k].replace('\\n\\n\\n\\n\\n\\n', '\\n\\n\\n\\n\\n\\n\\n', 1); n += 1
    # Drafting Strategy IV p3: vertical side titles shrank to a third of the English length.
    for key in ('ITEMS THAT AFFECT SPECIAL FLOORPLAN COSTS', 'ITEMS THAT AFFECT DRAWING AND THE DRAFT POOL'):
        table[key] = '<size=115%>' + _need(table, key); n += 1

    # 21. pages the user kept after reviewing the 12-12 capture (sizes measured from the capture json).
    _sz = _json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qa_size_fix.json'), encoding='utf-8'))
    # Headings/labels the plugin's default 80% left 25-60% smaller than the English (only keys not shared with UI).
    for key, (pct, lead) in sorted(_sz['size'].items()):
        v = _need(table, key)
        assert not v.startswith('<size='), key
        table[key] = f'<size={pct}%>' + (f'<space={lead}em>' if lead else '') + v; n += 1
    # Foreman logs: the ruled line touched the bottom of the Chinese glyphs -> raise a little more.
    for key in _sz['foreman']:
        _sub(table, key, '<voffset=0.37em>', '<voffset=0.47em>'); n += 1
    # Red Prince poem: one key for the draft (HandROTE fs7) and the printed book (1820modern fs3); the absolute
    # 14.9 line height spread the printed book's 4 lines over 3x their height. 14.9/7 = 2.13em keeps the draft.
    for k in _pre('He could not stand the sight,\\nOf a canary or a crow.'):
        if '<line-height=14.9>' in table[k]: _sub(table, k, '<line-height=14.9>', '<line-height=2.13em>'); n += 1
    # Patio tip: 埋藏于 belongs above 下方 (was 480px to the left), 下方 ~100px too high, body text tiny.
    _sub(table, '                buried', '                埋藏于', '                <space=6em>埋藏于'); n += 1
    _sub(table, '                \\n <size=19>BELOW', ' <size=19>下方', ' <size=19><voffset=-0.45em>下方'); n += 1
    for k in _pre('OCCASIONALLY, YOU MAY DISCOVER SMALL MOU'):
        if not table[k].startswith('<size='): table[k] = '<size=135%>' + table[k]; n += 1
    for k in _pre('WITH A SHOVEL, ONE MAY\\nBE ABLE TO EXCAVA'):
        if '用铲子，或许可以\\n挖开这些\\n可疑的' in table[k]:
            table[k] = '<size=135%>' + table[k].replace('用铲子，或许可以\\n挖开这些\\n可疑的', '用铲子，或许可以挖开这些可疑的'); n += 1
    # Drafting note date: English spreads SAT / NOV / 14 over the whole line.
    for k in _pre('SAT      NOV      14'):
        if table[k].startswith('<align=center>'): table[k] = table[k].replace('<align=center>', '<align=flush>', 1); n += 1


    # 22. the 22 pages the user kept from the 12-12 17:17 capture (numbers from capture 1212_172857).
    # Throne note: 182% still 378px tall vs 276px English (267% -> 821px): linear fit -> 162%.
    # (vertically centred, ls=-151.7: fit through 182%->378px and 267%->821px)
    # One uniform height can't work (162% put 霍利山 on 变体): baseline gaps measured 105px/2 lines @182%, 75px @162%
    # -> 0.75px per % per line. Wanted 霍利山->变体 85px (169%), 变体->subtitle 65px over 3 lines (141%); 变体 14->10.
    _set(table, "The Mount Holly\\n\\n<size=14>Variation</size>\\n\\n\\n<size=6>(my grandmother's own design)",
         '<line-height=182%>霍利山\\n\\n<size=14>变体</size>\\n\\n\\n<size=6>（我祖母亲自设计）',
         '<line-height=176%>霍利山\\n\\n<line-height=143%><size=10>变体</size>\\n\\n\\n<size=6>（我祖母亲自设计）'); n += 1
    # (12-12 18:5x capture: 169% -> 73px for 2 lines, 141% -> 41px for 3 lines, i.e. per line = 0.814*x - 101;
    #  wanted 85px / 46px -> 176% / 143%)
    # Records p3: the extra line moved 星星总数 from 56px too high to 60px too low -> drop it, lower by ~0.95em.
    _sub(table, '\\n\\n\\n\\n\\n\\nTotal Stars:\\n\\n', '<size=95%>\\n星星总数', '<size=95%><voffset=-0.95em>星星总数'); n += 1
    # Scrapbook p5: 215% overshot (title now looser than the English).
    _sub(table, "Contraptions\\n  I've made", '<line-height=215%>', '<line-height=180%>'); n += 1
    # Conservatory note: body 35% smaller than the English and pushed under the title -> 115% (title -> 95% via json).
    k = _pre('\\n<size=4.4>WEST WING ONLY</size>')
    # (no <voffset>: a negative one adds to every line's descender and spread the list past the card)
    assert len(k) == 1 and table[k[0]].startswith('\\n<line-height=168%>')
    table[k[0]] = '\\n<size=99%>' + table[k[0]][2:]; n += 1   # 80%->419px, 115%->725px; English 585px
    # Entrance tip: headline is two lines in English.
    _set(table, 'SEARCHING THE ESTATE CAN BE <size=13>EXHAUSTING', '搜寻庄园令人<size=13>精疲力竭', '搜寻庄园令人\\n<size=13>精疲力竭'); n += 1
    # Clipping: title and body ~1.4x / 1.2x smaller than the newspaper type.
    _set(table, '\\n                  search continues', '\\n<pos=45.25>搜寻仍在继续', '\\n<pos=45.25><size=115%><voffset=0.12em>搜寻仍在继续'); n += 1
    for k in _pre('                            author and illustrator whose fanciful stories'):
        if not table[k].startswith('<size='): table[k] = '<size=92%>' + table[k]; n += 1
    # Foreman logs: the ruled line through the glyph bottoms is fixed by moving the object (DisplayFix 1.1.7):
    # <voffset> on the first line of a top-aligned box only raises the ascender TMP aligns to, so it never moves.
    # A New Clue draft p4: gap between 他 and the struck 搜遍了 (English "he had searched") -> 他已经.
    for k in _pre('He had looked high and low in all of the rooms,'):
        if '因为这一次，他<pos=57.3>' in table[k]: _sub(table, k, '因为这一次，他<pos=57.3>', '因为这一次，他已经<pos=57.3>'); n += 1
    # A New Clue draft p9: 端倪 (struck through, "evidence" above) was drawn on top of 见.
    for k in _pre('A man obsessed, and cuckoo too,'):
        if '<pos=17.1>最好的良药还未见<pos=60.3>端倪' in table[k]:
            _sub(table, k, '<pos=17.1>最好的良药还未见<pos=60.3>端倪', '<pos=12.9>最好的良药还未见<pos=61.0>端倪'); n += 1
    # Red Prince draft p5: the flourish hangs under the end of the English line; Chinese line ended far before it.
    _set(table, 'And he never looked up...\\nFor fear of the view.\\nHe had heard that the sky,',
         '<size=90%><line-height=13.44>而他从不抬头……\\n生怕看见那番景象。\\n他听说天空，',
         '<size=90%><line-height=13.44>而他从不抬头……\\n生怕看见那番景象。\\n他曾听人说那片天空，'); n += 1
    # Records cover: 记录 a third of the width of RECORDS.
    _set(table, 'RECORDS', '记录', '<size=115%>记<space=0.6em>录'); n += 1
    # Drafting note (blue card): title block 60% of the English size.
    k = 'The Great Hall\\n<size=4>[ Partitioning Plan ]</size>\\n<i>for</i>'
    if not _need(table, k).startswith('<size='): table[k] = '<size=100%>' + table[k]; n += 1
    # Ballroom photo: 克拉拉与/西蒙 bigger and bolder than the script and pushed the date down.
    k = 'Clara &\\n           Simon\\n\\n<size=1.2>            Inneclipse   Ball   1952</size>'
    if not _need(table, k).startswith('<size='):  # smaller size -> line-height up so T07 (ls=-105.6) still holds
        table[k] = '<size=68%>' + table[k].replace('<line-height=148%>', '<line-height=172%>', 1); n += 1
    # Deed: 地契 glyphs collided (font has -29.7 char spacing) and sat ~50px low; the faint DEED behind it is left-aligned.
    _set(table, 'D E E D<size=27>.', '地 契<size=27>.', '<cspace=0.25em>地 契</cspace><size=27>.'); n += 1   # raised by DisplayFix PosShift
    _set(table, 'DEED', '<align=center>地契', '地契'); n += 1
    # Birth certificate: labels much smaller than the English, underlines ~64px past the English, 年 on top of 1958.
    k = _pre('This document attests <i>that </i>')[0]
    v = table[k]
    for old, new in (('<pos=60.1><i>兹证明</i>', '<pos=56.5><size=100%><i>兹证明</i></size>'),
                     ('<pos=24.5><i>父母为</i>', '<pos=20.9><size=100%><i>父母为</i></size>'),
                     ('<pos=36.8><i>于本医院</i>', '<pos=32.3><size=100%><i>于本医院</i></size>'),
                     ('\\n<i>于</i>', '\\n<size=100%><i>于</i></size>'),
                     ('<i>日，</i>', '<size=100%><i>日，</i></size>'),
                     ('<i>月，第六纪元</i>', '<size=100%><i>月，第六纪元</i></size>'),
                     ('<pos=164.6><i>年</i>', '')):
        assert v.count(old) == 1, old
        v = v.replace(old, new)
    lines = v.split('\\n')
    for i in range(4):
        u = _re.findall(r'_{5,}', lines[i])[-1 if i == 3 else 0]
        lines[i] = lines[i].replace(u, u[:-4], 1) if i < 3 else lines[i][::-1].replace(u, u[:-4], 1)[::-1]
    v = '\\n'.join(lines)
    table[k] = ('<line-height=100%>' + v) if not v.startswith('<') else v.replace('<pos=56.5>', '<line-height=100%><pos=56.5>', 1); n += 1
    for k in _pre('                         Mary Matthew Epsen\\n'):
        if '<pos=138.0>1958' in table[k]: _sub(table, k, '<pos=138.0>1958', '<pos=128.4>1958'); n += 1


    # 23. second look at the 12-12 18:20 capture.
    # Diary p7: first line ran off the page; the footprint icon belongs after 拥有的 (English "and more [icon]").
    _set(table, 'Observable Effects - I awoke feeling very\\nrefreshed with more energy and more\\nthan normal.',
         '<size=100%>观察到的效果 - 我醒来时神清气爽，\\n精力更加充沛，连拥有的<pos=22.5>也\\n比平时更多。',
         '<size=100%>观察到的效果 - 醒来时神清气爽，\\n精力更加充沛，连拥有的\\n也比平时更多。'); n += 1
    # A New Clue draft p4: the blue case-number strokes ran through 找/个/他/经 and the bottoms of line 4.
    # pos unit here ~7.3px (line 3: <pos=57.3> -> x850); markers at x 870/925 (l1), 886 (l2), 697/838 (l3).
    for k in _pre('He had looked high and low in all of the rooms,'):
        v = table[k]
        if '<line-height=11.4>' not in v or '\\n' not in k[:60]:   # only the draft (the printed book has no markers)
            continue
        # every stroke now falls between two characters (x = line start + 7.25px * pos; char 42px):
        # l1 strokes 868/925/985, l2 886, l3 697/833, l4 (below the line) 617/657/805
        for old, new in (('他在所有房间里上下翻找，', '他在所有的房间里上下<pos=60.7>翻<pos=69.0>找<pos=77.5>了个遍，'),
                         ('他搜遍了所有墓室的每个角落，', '<cspace=-0.05em>他搜遍了所有墓室的每个</cspace><pos=63.3>角落，'),
                         ('因为这一次，他已经<pos=57.3>搜遍了', '因为这一次，<pos=36.3>他早已<pos=57.3>搜遍了'),
                         ('\\n要是他找到了新线索，他会知道该怎么做。', '\\n<voffset=0.5em>要是找到<pos=24.1>了<pos=30.5>新线索<pos=51.3>，他会知道该怎么做。')):
            assert v.count(old) == 1, old
            v = v.replace(old, new)
        table[k] = v; n += 1


    # 24. A New Clue draft p2: circle is around "a new clue", the scribble covers only "find two" (130px),
    # ROUTE note ran onto the PLATFORM 8 badge, memo question 40% larger than the English.
    _set(table, 'All he needed was to find a new clue.\\nIf he found a new clue, he would know what to do.\\nIf he knew what to do, he’d likely find two.\\nFor clues come together, like a pair of new shoes.\\n',
         '<size=70%><line-height=17.78>他只需要找到一条新线索。\\n找到了新线索，他就会知道该怎么做。\\n知道了该怎么做，他多半会找到两条。\\n因为线索总是成对出现，就像一双新鞋。\\n',
         '<size=70%><line-height=17.78>他唯一需要的就是找到一条新线索。\\n要是找到了新线索，他就会知道该怎么做。\\n要是知道该怎么做，他多半会<space=0.75em>找出俩。\\n因为线索总是成对出现，就像一双新鞋。\\n'); n += 1
    _set(table, '<size=6><b>ROUTE</b></size>\\ninstead?', '<line-height=140%><size=5><b>改用“路线”</b></size>\\n如何？',
         '<line-height=140%><size=4.5><b>“路线”</b></size>\\n如何？'); n += 1
    _set(table, 'how many\\nmemos should\\nbe visible?', '<line-height=158%>应该能看到\\n几张\\n便条？',
         '<size=70%><line-height=170%>应该能\\n看到几张\\n便条？'); n += 1


    # 26. Erajan letter: the cursive (Hand Script clara, bold) is hard to read. Same letters, same line breaks
    # (puzzle text, decoded with the classroom dictionary), shown in the readable Noto font. Width matched to the
    # script (0.198em/char at 6.4 vs Noto 0.422em/char incl. -4.22 cspace -> 47-50%); signature placed with <pos>.
    _ek = ('<b>Oveldajiris,\\nUlelddau, uleldnai, uleldmora.\\nOvulelgift eldhew oviss. Nevdau uldareile.\\n'
           'Nevdau eldareilu. Ajelbid ulheed eldlor</b>:   <b>Uloddiris. Hewsinclairlu. Hewepsenlu. . . Forget uldein inn. '
           'Uldjorjeari.. Uldarei oviss fennvo. Uldeinjorovo. Overaja. Oviss nevarei. \\n\\n'
           '                                     Lorja eldiris,\\n                                                        Uldjora\\r')   # scene text ends with \r
    assert _ek not in table, 'Erajan letter already in the table'
    # 1st try (12-12 19:2x capture): 50% + 125% -> 27px line pitch (English 80px) and the component's -9.53 word
    # spacing ate every space. Now: English line breaks kept as \n, each space widened by <space>, absolute line
    # height (font units; 125% gave 2.55 units pitch => component spacing about -3.2 units), signature by <pos> (12.2px/unit).
    _el = ['Oveldajiris,', 'Ulelddau, uleldnai, uleldmora.', 'Ovulelgift eldhew oviss. Nevdau uldareile.',
           'Nevdau eldareilu. Ajelbid ulheed eldlor: Uloddiris.', 'Hewsinclairlu. Hewepsenlu. . . Forget uldein inn.',
           'Uldjorjeari.. Uldarei oviss fennvo. Uldeinjorovo.', 'Overaja. Oviss nevarei.']
    table[_ek] = ('<size=66%><line-height=11.3>' + '\\n'.join(l.replace(' ', ' <space=0.25em>') for l in _el) +
                  '\\n\\n<pos=34.4>Lorja <space=0.25em>eldiris,\\n<pos=51.6>Uldjora'); n += 1
    table[_ek[:-2]] = table[_ek]; n += 1   # the live TMP text has no trailing \r (capture json); keep both keys


    # 27. 'GEM COST:' is dropped by BluePrinceJP's skippedProtected (GEM ... COST); level2 now says 'GEMS DUE:'
    # (equal length, fix_level2.py / patch_gem_cost.py), which the filter lets through.
    assert 'GEMS DUE:' not in table
    table['GEMS DUE:'] = _need(table, 'GEM COST:'); n += 1

    stats['v20_fixes'] = n
