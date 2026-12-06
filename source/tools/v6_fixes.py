r"""v6 fixes (2026-12-06 screenshots: 有问题2.docx + 新建文件夹.zip).

Called by fix_tsv.py as the last pass before the table is written:
    import v6_fixes; v6_fixes.apply(globals())

Three parts, all deterministic and derived from the base snapshot + scene metadata:
  1. TEXT   - corrected translations (word order, wrong fragments, untranslated rows).
  2. ICON   - explicit icon-gap templates: '{}' marks the k-th English icon gap of that line.
              The text after a marker starts where the icon ends; the text before it is
              right-aligned so it ends where the icon starts (no hole, no overlap).
  3. SNAP   - generic pass over every other <pos> row: text that precedes an icon gap is
              moved right so it ends at the icon (the "用 ... 💧" hole bug).
Every layout is reported in g['stats']; layouts that cannot fit raise, so the build stops.
"""
import difflib
import json
import os
import re

GAP_RE = re.compile(r' {3,}')
LIST_ITEM = re.compile(r'^[a-dA-D]\.\s')


def _plain(s):
    return re.sub(r'<[^>]+>', '', s)


class Ctx:
    def __init__(self, g):
        self.g = g
        self.wen = g['width_en_em']
        self.wzh = g['width_zh_em']
        self.by = g['by_esc']
        self.INV = g['INV_DOT']

    def en_x(self, st, prefix):
        return self.wen(st['font'], prefix, st['cs'], st['ws'], st['style'], st['size']) * st['size']

    def zh_w(self, st, s):
        return self.wzh(st['font'], s, st['cs'], st['ws'], st['style'], st['size']) * st['size']

    def icon_gaps(self, st, el, trailing=False):
        """Unitless [start, end] of every icon gap (run of >=3 spaces between visible text) on an English line."""
        out = []
        for m in GAP_RE.finditer(el):
            pre = el[:m.start()]
            if pre.count('<') > pre.count('>'):
                continue
            before = _plain(pre).strip()
            after = _plain(el[m.end():]).replace('\\t', '').strip()
            if not before:
                continue  # leading indent
            if not after and not trailing:
                continue
            out.append((self.en_x(st, el[:m.start()]), self.en_x(st, el[:m.end()]), before, after))
        return out


def layout_line(c, st, el, zt, key=''):
    """Lay out one Chinese line template zt ('{}' = icon gap) against English line el."""
    n = zt.count('{}')
    gaps = c.icon_gaps(st, el, trailing=True)
    if len(gaps) != n:
        raise SystemExit(f'v6 ICON: {key[:60]!r}: template has {n} gaps, English line has {len(gaps)}: {el!r}')
    segs = zt.split('{}')
    starts = [None] * len(segs)
    widths = [c.zh_w(st, s) for s in segs]
    for k in range(1, len(segs)):
        starts[k] = gaps[k - 1][1]
    # right-align each segment that precedes a gap
    for k in range(len(segs) - 1):
        lo = 0.0 if k == 0 else starts[k]
        want = gaps[k][0] - widths[k]
        if k == 0:
            starts[0] = max(0.0, want)
        else:
            starts[k] = max(lo, want)
        end = starts[k] + widths[k]
        if end > gaps[k][0] + 0.35 * st['size']:
            raise SystemExit(f'v6 ICON: {key[:60]!r}: segment {segs[k]!r} ({widths[k]:.1f}) overflows into icon at {gaps[k][0]:.1f}')
    out = ''
    for k, s in enumerate(segs):
        if s == '':
            continue  # empty segment: the icon itself starts/ends the line, no <pos> needed
        out += f'<pos={starts[k]:.2f}>' + s if (k > 0 or starts[k] > 0.05) else s
    if st['h'] in (2, 4):  # keep the centred / right-aligned line exactly as wide as the English one
        w_vis = c.en_x(st, el.replace('\\t', '').rstrip(' '))
        last_end = starts[-1] + widths[-1] if segs[-1] else gaps[-1][1]
        dot = 0.25 * st['size']
        if last_end < w_vis - 0.3:
            out += f'<pos={max(last_end, w_vis - dot):.2f}>{c.INV}'
    return out



def rel_line(c, st, items):
    """Centred line built from positions relative to the line centre (unitless).
    items: ('R', end, text) right-aligned to end; ('L', start, text); ('C', a, b, text) centred in [a, b].
    Returns the line with absolute <pos> values and a transparent anchor so the centre stays put."""
    placed = []
    for it in items:
        w = c.zh_w(st, it[-1])
        if it[0] == 'R':
            a = it[1] - w
        elif it[0] == 'L':
            a = it[1]
        else:
            if w > it[2] - it[1] + 0.05:
                raise SystemExit(f'v6 REL: {it[-1]!r} ({w:.1f}) does not fit between {it[1]} and {it[2]}')
            a = (it[1] + it[2]) / 2 - w / 2
        placed.append((a, a + w, it[-1]))
    for (a0, b0, t0), (a1, b1, t1) in zip(placed, placed[1:]):
        if a1 < b0 - 0.05:
            raise SystemExit(f'v6 REL: {t0!r} overlaps {t1!r}')
    half = max(max(abs(a), abs(b)) for a, b, _ in placed) + 0.5
    dot = 0.25 * st['size']
    out = ''.join(f'<pos={half + a:.2f}>{t}' for a, b, t in placed)
    return out + f'<pos={2 * half - dot:.2f}>{c.INV}'

# --------------------------------------------------------------------------------------------
# 1. TEXT: corrected translations
# --------------------------------------------------------------------------------------------
TEXT = {
    # basement reservoir buttons: 'raise'/'lower' were typewriter fragments ('将蓄' / '将')
    'rais': '升',
    'raise': '升高',
    'raise ': '升高 ',
    'lowe': '降',
    'lower': '降低',
    # King's Flag (B2): runtime text is the \r-free version; the table only had the half split at \r
    '<size=2>Choose a color.</size>\\n\\nRooms of the chosen color are more\\nlikely to be drawn while drafting today.\\n':
        '<size=2>选择一种颜色。</size>\\n\\n今天抽选时，所选颜色的房间\\n会更容易被抽到。\\n',
        # 待办 4/5: one name per room. Foyer = 玄关 (前厅 is the Antechamber), Her Ladyship's Chamber = 夫人寝室
    # History of Orindia title page (C12): one title in one size instead of 奥(大)/林迪亚/之(小)/历(巨)/史
    '<size=6>the</size>\\n\\n\\n<size=9>H</size>istory\\n\\nof  <size=13>O</size><size=9>rindia\\n':
        '<line-height=182%><size=6></size>\\n\\n\\n<size=9>奥林迪亚史</size>\\n\\n\\n',
    'Foyer': '玄关',
    'Her Ladyships Chamber': '夫人寝室',
    'FOYER CODE': '玄关密码',
    'FOYER CODE data has been': '玄关密码的数据已',
    'FOYER CODE data has been\\n': '玄关密码的数据已\\n',
    # (USE KEY ###, B6: the plugin skips ^USE KEY( \d+)?$ on purpose - needs an equal-length rename in level2.)
}

# In-sentence term fixes: (key prefix, old, new); each must hit at least one row, or the build stops.
VALUE_SUB = [
    ('The foyer leads to doors you trust, <br>', '门厅通往', '玄关通往'),
    ('Simon, <br>Last weekend, I started making a list of Upgrade disks I knew of.', '夫人的寝室', '夫人寝室'),
]

# Bookshop / Redd. Herald clipping "A New Clue" (B10). The first 8-9 English lines are a narrow column beside
# the photo, so the Chinese keeps explicit short lines there (checked against the English column in apply()).
NEWS_V2_KEY = ('It should come as no surprise that\\nthe latest book from local author\\nMarion Marigold is breaking literary\\n'
    'records and making headlines even\\nin absentia. The release of her new\\nbook, "A New Clue", comes only \\n'
    'fourteen months after the distressful\\nreport of the author\'s mysterious\\nand unexplained disappearance.\\n'
    '     Her current publisher has issued a statement debunking the conspiracy theories surrounding the book\'s recent '
    'announcement stating "The writing of the book was completed and well into the editing stages many months before '
    '[the disappearance]."  In addition, the publisher has revealed that all of the proceeds from first edition sales of '
    '"A New Clue" will be going to LASTING HOPE, a non-profit organization that aims to provide resources and intel in the '
    'investigations of missing persons. Still, the timing and  conveniently mysterious title of Marigold\'s third book has '
    'left many cynics denouncing the book and her disappearance as a cheap publicity stunt. Detective Bon Margle, who\\n'
    'many theorize may have been the inspiration for "A New Clue", was quoted only saying that the book was '
    '"unintentionally accurate."\\n     Regardless of their opinions, fans, pundits and cynics alike were standing together, '
    'elbow to elbow in bookshop queues this morning eager to get their hands on what may\\n   very likely be the last words '
    'ever published by the missing author.\\n')
NEWS_V2_ZH = ('毫不意外，本地作家玛丽恩·\\n玛丽戈尔德的新书即便在她\\n缺席的情况下，依然打破了\\n文学纪录、登上了各大头条。\\n'
    '新书《新线索》面世时，距\\n离这位作家神秘失踪、至今\\n原因不明的令人痛心的消息\\n传出，仅仅过去了十四个月。\\n'
    '     她目前的出版商发表声明，驳斥了围绕新书发布消息而起的种种阴谋论，称“本书早在[作者失踪]前数月便已完稿，'
    '并已进入编辑阶段”。此外，出版商还透露，《新线索》首版销售的全部收益将捐给非营利组织“永恒希望”，该组织致力于'
    '为失踪人口调查提供资源与情报。尽管如此，玛丽戈尔德第三部作品的出版时机和耐人寻味的书名，仍让许多怀疑者抨击'
    '此书连同她的失踪不过是一场廉价的炒作。不少人认为邦·玛格尔探长正是《新线索》的灵感来源，而他只留下一句评价：'
    '这本书“无意间准确得惊人”。\\n'
    '     无论观点如何，书迷、评论家和怀疑者今早都一同挤在书店的长队里，摩肩接踵，急切地想买到这位失踪作家很可能是'
    '最后出版的文字。\\n')
NEWS_V1_P1 = ('毫不意外，本地作家玛丽恩·\\n玛丽戈尔德的新作再次打破\\n现代文学纪录，又一次登上\\n各大头条。这部新作名为\\n'
    '《新线索》，面世之时，距\\n离这位年轻作家神秘失踪的\\n令人痛心的消息传出，仅仅\\n过去了四个月。\\n')


# --------------------------------------------------------------------------------------------
# 2. ICON: explicit templates, one string per English line ('\\n' separated); '{}' = icon gap.
#    A template line without '{}' replaces that line verbatim.
# --------------------------------------------------------------------------------------------
ICON = {
    # Watering Can (both outline variants): "use [drop] to gain 1 [gem]."  (A2)
    'The first time you enter each <color=#56A24F>Green Room</color>, \\n                    use       to gain <size=5>1     </size>.\\n':
        '第一次进入每个<color=#56A24F>绿色房间</color>时， \\n用{}以获得 <size=5>1</size>{}。\\n',
    'The first time you enter each <color=#56A24F>Green Room</color>, \\n     use      to gain <size=5>1    </size>.\\n':
        '第一次进入每个<color=#56A24F>绿色房间</color>时， \\n用{}以获得 <size=5>1</size>{}。\\n',
    # Vault deposit box: "DEPOSIT BOX [233] IS / LOCKED" -> "保险箱 [233] / 已上锁"  (B6)
    'DEPOSIT BOX             IS': '保险箱{}',
    # Shop purchase confirm: Chinese tail after the price must not be longer than the English "?"
    'Do you wish to purchase this item for          ?': '确定购买此物品吗？价格：{}',
    'Do you wish to purchase this item for       ?': '确定购买此物品吗？价格：{}',
    # Pre-existing overlaps found by T27: Chinese ran a few units into the icon gap
    'If you <color=#99C8F3>CALL IT A DAY</color>\\nin a bedroom on the estate,\\ntomorrow will still be         ':
        '如果你在庄园的卧室里\\n<color=#99C8F3>收工</color>，\\n明天依然会是{}',
    'If you <color=#FFF>CALL IT A DAY</color>\\nin a bedroom on the estate,\\ntomorrow will still be         ':
        '如果你在庄园的卧室里\\n<color=#FFF>收工</color>，\\n明天依然会是{}',
    '\\n\\n\\n        Each day you will start\\n with an extra    ':
        '\\n\\n\\n<pos=8.83>每天开始时<pos=33.37><color=#00000000>.</color>\\n额外获得{}',
    'BLESSING DURATION:    ': '祝福持续时间：{}',
    # Blueprint menu: keep the menu icon next to 蓝图菜单
    ' You may <b><color=#37B8FF>CALL IT A DAY</color></b> at any time\\n      from the Blueprint Menu           \\n\\n This can be accessed after picking up the\\n<b><color=#37B8FF>BLUEPRINT</color></b> in the <b>ENTRANCE HALL.':
        ' 你可以随时<b><color=#37B8FF>收工</color></b>，\\n通过蓝图菜单{}\\n\\n 拿起<b><color=#37B8FF>蓝图</color></b>后即可打开该菜单，\\n蓝图位于<b>门厅。',
}

# Dinner bonus lines "Plus an additional [10 steps] if you / have a [Trophy Room] in your house." (A6):
# the old "，如果你的" overflowed the text box and wrapped "的" onto its own line.
PLUS_2LINE = re.compile(r'^Plus an additional +if you\\nhave an? +in your house\.$')
PLUS_2LINE_ZH = '另外再获得{}，若你\\n家中有{}的话。'
PLUS_HAVE = re.compile(r'^Plus an additional +if you have\\na +in your house\.$')
PLUS_HAVE_ZH = '另外再获得{}，若你家中有\\n{}的话。'

# English lines that the text box wraps (key has no \n); Chinese gets the same break.
WRAP = {
    # Mantle of the Knight: box is 35 units wide, English wraps after "draft"  (A7)
    'Add                          to your draft pool.':
        (['Add                          to your draft', 'pool.'], ['将{}加入你的', '抽选池。']),
}

# Right-align a Chinese line so it ends exactly where the English line ends (icon follows the line).
RALIGN = {
    '            Limited Capacity: ': {0: '容量有限：'},                       # A2 drops after the colon
    'Making an offering of\\n<size=1.7>may result in the bestowal\\nof a <color=#FF9CEE>beneficial blessing </color>that will last for several days.':
        {0: '献上'},                                                           # A9 coin after "of"
}

# Lines laid out against icon positions measured in the scene (relative to the line centre, unitless).
# Laundromat: sentence centre x=14.604 (parent), scale 0.46568 -> 1 unit = 0.046568 parent.
#   price "5"+coin  [-10.7, 7.7] (1 digit) / [-13.8, 11] (2 digits); swap slot A (13.58) [-29.4, -13.2];
#   swap slot B (18.12) [68.6, 82.7], (18.03) [66.6, 80.7]; allowance star (16.42) [33.3, 44.7]
_L0_1 = [('R', -12.5, '此项服务花费'), ('L', 9.0, '，并会把你')]
_L0_2 = [('R', -15.0, '此项服务花费'), ('L', 12.0, '，并会把你')]
_L2_B = lambda slot_b_left: [('R', -30.5, '<size=10>全部</size>的'), ('C', -12.2, slot_b_left - 1.0, '换成你<size=10>全部</size>的')]
_A0_1 = [('R', -12.5, '此项服务花费'), ('L', 9.0, '，并将你')]
_A0_2 = [('R', -15.0, '此项服务花费'), ('L', 12.0, '，并将你')]
_A2 = [('R', 32.3, '<size=10>全部</size>剩余的'), ('L', 45.7, '兑换成')]
_SPIN_KEYS = {
    'THIS SERVICE COSTS               AND WILL EXCHANGE\\n\\n                                                     <size=10>ALL</size>  OF YOUR             WITH  <size=10>ALL</size>  OF YOUR  \\t\\t': (_L0_1, 66.6),
    'THIS SERVICE COSTS               AND WILL EXCHANGE\\n\\n                                                     <size=10>ALL</size>  OF YOUR             WITH  <size=10>ALL</size>  OF YOUR  ': (_L0_1, 66.6),
    'THIS SERVICE COSTS                   AND WILL EXCHANGE\\n\\n                                                     <size=10>ALL</size>  OF YOUR             WITH  <size=10>ALL</size>  OF YOUR  \\t\\t': (_L0_2, 66.6),
    'THIS SERVICE COSTS                   AND WILL EXCHANGE\\n\\n                                                     <size=10>ALL</size>  OF YOUR             WITH  <size=10>ALL</size>  OF YOUR  ': (_L0_2, 66.6),
    'THIS SERVICE COSTS               AND WILL EXCHANGE\\n                                                     <size=10>ALL</size>  OF YOUR             WITH  <size=10>ALL</size>  OF YOUR  \\t\\t': (_L0_1, 66.6),
    'THIS SERVICE COSTS               AND WILL EXCHANGE\\n                                                     <size=10>ALL</size>  OF YOUR             WITH  <size=10>ALL</size>  OF YOUR  ': (_L0_1, 66.6),
}
REL = {}
for _k, (_l0, _b) in _SPIN_KEYS.items():
    _lines = _k.split('\\n')
    REL[_k] = [_l0] + ['' if not l.strip() else _L2_B(_b) for l in _lines[1:]]
# Allowance exchange: 3 Chinese lines instead of 5 so 剩余的 sits on the star and 零用钱 clears "(永久)"
REL['THIS SERVICE COSTS                   AND WILL EXCHANGE\\n\\n<size=10>ALL</size>  OF YOUR  REMAINING           WITH\\n\\nYOUR  <size=9><color=#FFF3A7>ALLOWANCE</color>'] = \
    [_A0_2, _A2, '你的<size=9><color=#FFF3A7>零用钱</color>']
REL['THIS SERVICE COSTS               AND WILL EXCHANGE\\n\\n<size=10>ALL</size>  OF YOUR  REMAINING           WITH\\n\\nYOUR  <size=9><color=#FFF3A7>ALLOWANCE</color>'] = \
    [_A0_1, _A2, '你的<size=9><color=#FFF3A7>零用钱</color>']

# Stroll settings (A1). Text box centre x=-0.049, 1 unit = 0.1 local; Chinese lines are 41.5 px apart at
# 2560x1440 starting at y=636.5, so the y=-0.60 icons fall on Chinese line 3 and the y=-4.06 icon on line 12.
#   Stroll (Invert off): icons x -0.57, 2.52 (line 3), 0.03 (line 12); shift icon is 6.5 units wide.
#   Walk   (Invert on) : icons x -0.30, 2.79 (line 3), 0.22 (line 12).
def _stroll(c0, c1, c2, l0, l1, l6, l11, l12_tail):
    h = 3.3
    return [l0, l1, '',
            [('R', c0 - h - 0.5, '可以轻触一下漫步键'), ('R', c1 - h - 0.5, '；也可以一直按住'), ('L', c1 + h + 0.5, '。')],
            '', '', l6, '直到停下为止。', '', '', '停下后再次移动时，', l11,
            [('R', c2 - h - 0.5, '需要再次轻触或按住'), ('L', c2 + h + 0.5, l12_tail)]]
_STROLL_OFF = _stroll(-5.21, 25.69, 0.79,
                      '在蓝途王子中，你默认以<color=#26CD90>行走速度</color>移动。',
                      '想加速到<color=#338BD9>漫步速度</color>，有两种方式：',
                      '如果是轻触，你会一直保持<color=#338BD9>漫步速度</color>，',
                      '你又会以<color=#26CD90>行走速度</color>移动，',
                      '，才能恢复<color=#338BD9>漫步</color>。')
_STROLL_ON = _stroll(-2.51, 28.39, 2.69,
                     '现在你在蓝途王子中默认以<color=#338BD9>漫步速度</color>移动。',
                     '想减速到<color=#26CD90>行走速度</color>，有两种方式：',
                     '如果是轻触，你会一直保持<color=#26CD90>行走速度</color>，',
                     '你又会以<color=#338BD9>漫步速度</color>移动，',
                     '，才能开始<color=#26CD90>行走</color>。')
STROLL = {
    'By default in Blue Prince, you will move at <color=#26CD90>walk speed</color>. You can speed up to <color=#338BD9>stroll speed</color> by either tapping      or by holding      .\\n\\nIf you tap, then you will stay at <color=#338BD9>stroll speed</color> until you stop moving.\\n\\nWhen you resume movement after stopping, you will again be moving at <color=#26CD90>walk speed</color>, and will need to tap or hold       to resume <color=#338BD9>strolling</color>.': _STROLL_OFF,
    'You will now move in Blue Prince at\\n <color=#338BD9>stroll speed</color>. You can slow down to <color=#26CD90>walk speed</color> by either tapping      or by holding      .\\n\\nIf you tap, then you will stay at <color=#26CD90>walk speed</color> until you stop moving.\\n\\nWhen you resume movement after stopping, you will again be moving at <color=#338BD9>stroll speed</color>, and will need to tap or hold       to start <color=#26CD90>walking</color>.': _STROLL_ON,
}

# Rows the generic SNAP pass must not touch (columns, page footers, label rows).
SNAP_SKIP = re.compile(r'^(VOLUME |: Sets)')


def apply(g):
    c = Ctx(g)
    table = g['table']
    stats = g['stats']
    hand = set(g.get('HAND', {}).keys())

    def put(k, v, counter, new_ok=False):
        if not new_ok and k not in table and k not in c.by:
            raise SystemExit(f'v6: unknown key {k[:70]!r}')
        table[k] = v
        stats[counter] = stats.get(counter, 0) + 1

    def st_of(k):
        recs = c.by.get(k) or c.by.get(k + '\\t\\t')  # tab-less twins render in the same component
        if not recs:
            raise SystemExit(f'v6: no scene record for {k[:70]!r}')
        return recs[0]

    for k, v in sorted(TEXT.items()):
        put(k, v, 'v6_text', new_ok=True)

    for pre, old, new in VALUE_SUB:
        hits = [k for k in table if k.startswith(pre) and old in table[k]]
        if not hits:
            raise SystemExit(f'v6 VALUE_SUB: nothing to fix for {pre[:40]!r} / {old!r}')
        for k in hits:
            table[k] = table[k].replace(old, new)
            stats['v6_value_sub'] = stats.get('v6_value_sub', 0) + 1

    # Newspaper clipping (B10): both editions, narrow first column checked against the English column width
    news = {NEWS_V2_KEY: NEWS_V2_ZH}
    for k in list(table):
        if k.startswith('It should come as no surprise that\\r\\nthe latest book from local author\\r\\nMarion Marigold is breaking all'):
            v = table[k]
            rest = v[v.index('\\n     '):] if '\\n     ' in v else ''
            news[_crnorm(k)] = NEWS_V1_P1 + rest[2:].replace('马里戈尔德', '玛丽戈尔德').replace('玛丽昂', '玛丽恩')
    for k, v in sorted(news.items()):
        st = c.by.get(k, [None])[0] or next(r[0] for kk, r in c.by.items() if _crnorm(kk) == k)
        col = max(c.en_x(st, l) for l in k.split('\\n')[:9])
        for zl in v.split('\\n')[:8]:
            if c.zh_w(st, zl) > col:
                raise SystemExit(f'v6 NEWS: column line {zl!r} ({c.zh_w(st, zl):.1f}) wider than English column ({col:.1f})')
        put(k, v, 'v6_news', new_ok=True)

    # \r keys (lesson 16/18): fix_level2 strips \r from every Mount Holly TMP (except 'Inspect documents'),
    # so the game looks up the \r-free scene text (or that text with trailing whitespace trimmed), while the
    # table only had the \r form. Typewriter logs keep their \r on purpose (v51_typewriter_cr.json): skipped.
    tw = set()
    tw_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v51_typewriter_cr.json')
    if os.path.exists(tw_path):
        tw = set(json.load(open(tw_path, encoding='utf-8')))
    by_norm = {}
    for k in sorted(table):
        if '\\r' in k:
            by_norm.setdefault(_trim(_crnorm(k)), k)
    n_cr = 0
    tw_esc = {t.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n') for t in tw}
    for k in sorted(by_norm.values()):          # prefab copies: same text, \r stripped, TrimEnd'ed by the plugin
        if k in tw_esc:
            continue
        t0 = _trim(_crnorm(k))
        for cand in (_crnorm(k), t0, t0 + '\\n', t0 + '\\n\\n'):  # runtime copies differ only in trailing \\n
            if cand and cand not in table:
                table[cand] = _crnorm(table[k])
                n_cr += 1
    scene_cr = sorted({r['text'] for r in g['tmp_all'] if r['file'] == 'Mount Holly Estate.unity' and '\r' in r['text']})
    for raw in scene_cr:
        if raw.startswith('Inspect documents') or raw in tw:
            continue
        ns = raw.replace('\r\n', '\n').replace('\n\r', '\n').replace('\r', '')
        ns = ns.replace('\t', '\\t').replace('\n', '\\n')
        src = by_norm.get(_trim(ns))
        if src is None and len(ns) > 200:
            # the table key may come from a prefab copy of the same document with tiny edits
            # (Epsen/Epson, a space); reuse its translation when the texts are near-identical
            best, best_r = None, 0.0
            for nk, k0 in by_norm.items():
                if nk[:40] != _trim(ns)[:40] or abs(len(nk) - len(ns)) > 0.02 * len(ns):
                    continue
                r_ = difflib.SequenceMatcher(None, nk, _trim(ns), autojunk=False).ratio()
                if r_ > best_r:
                    best, best_r = k0, r_
            if best_r >= 0.985:
                src = best
        if src is None:
            continue
        for cand in (ns, _trim(ns), _trim(ns) + '\\n', _trim(ns) + '\\n\\n'):
            if cand and cand not in table:
                table[cand] = _crnorm(table[src])
                n_cr += 1
    stats['v6_cr_norm'] = n_cr

    icon = dict(ICON)
    for k in table:
        if PLUS_2LINE.match(k):
            icon[k] = PLUS_2LINE_ZH
        elif PLUS_HAVE.match(k):
            icon[k] = PLUS_HAVE_ZH
    for k, tpl in sorted(icon.items()):
        st = st_of(k)
        el_ = k.split('\\n')
        tl_ = tpl.split('\\n')
        if len(el_) != len(tl_):
            raise SystemExit(f'v6 ICON: line count differs for {k[:60]!r}')
        put(k, '\\n'.join(layout_line(c, st, el, tl, k) if '{}' in tl else tl for el, tl in zip(el_, tl_)), 'v6_icon')

    for k, (en_lines, zh_lines) in sorted(WRAP.items()):
        st = st_of(k)
        put(k, '\\n'.join(layout_line(c, st, el, tl, k) if '{}' in tl else tl for el, tl in zip(en_lines, zh_lines)), 'v6_wrap')

    for k, lines in sorted(RALIGN.items()):
        st = st_of(k)
        el_ = k.split('\\n')
        zl_ = table[k].split('\\n')
        for li, zt in lines.items():
            end = c.en_x(st, el_[li].rstrip(' '))
            zl_[li] = f'<pos={max(0.0, end - c.zh_w(st, zt)):.2f}>{zt}'
        put(k, '\\n'.join(zl_), 'v6_ralign')

    for src in (REL, STROLL):
        for k, lines in sorted(src.items()):
            st = st_of(k)
            put(k, '\\n'.join(rel_line(c, st, ln) if isinstance(ln, list) else ln for ln in lines), 'v6_rel')

    done = set(icon) | set(WRAP) | set(RALIGN) | set(REL) | set(STROLL)
    n_snap = 0
    for k in list(table.keys()):
        z = table[k]
        if '<pos=' not in z or k in done or k in hand or k not in c.by or SNAP_SKIP.match(k):
            continue
        st = c.by[k][0]
        el_ = k.split('\\n')
        zl_ = z.split('\\n')
        if len(el_) != len(zl_):
            continue
        changed = False
        for li, (el, zl) in enumerate(zip(el_, zl_)):
            if '<pos=' not in zl:
                continue
            gaps = [gp for gp in c.icon_gaps(st, el, trailing=True) if _is_icon_gap(gp)]
            if not gaps:
                continue
            nl = _snap_line(c, st, zl, gaps)
            if nl != zl:
                zl_[li] = nl
                changed = True
        if changed:
            table[k] = '\\n'.join(zl_)
            n_snap += 1
    stats['v6_snap_rows'] = n_snap


def _trim(s):
    """What the plugin's TrimEnd() leaves of an escaped key."""
    return re.sub(r'(\\n|\\t| )+$', '', s)


def _crnorm(s):
    return s.replace('\\r\\n', '\\n').replace('\\n\\r', '\\n').replace('\\r', '')


def _is_icon_gap(gp):
    gs, ge, before, after = gp
    if LIST_ITEM.match(after) or LIST_ITEM.match(before):
        return False
    if ' ' not in before.strip() and ' ' not in after.strip() and after[:1].islower():
        return False  # single-word columns (colour lists)
    return after == '' or after[:1].islower() or after[:1] in '.,?!:;)'


def _snap_line(c, st, zl, gaps):
    """Text before the first icon ends at that icon; text between two icons is centred between them."""
    parts = re.split(r'(<pos=[\d.]+>)', zl)
    pieces = []
    x = 0.0
    pos_idx = None
    for i, p in enumerate(parts):
        if p.startswith('<pos='):
            x = float(p[5:-1])
            pos_idx = i
            continue
        if p == '':
            continue
        pieces.append([x, p, i, pos_idx])
        pos_idx = None
    tol = 0.8 * st['size'] * 0.6
    for j, (x0, text, ti, pi) in enumerate(pieces):
        if text == c.INV or not _plain(text).strip():
            continue
        lead = len(text) - len(text.lstrip(' ')) if not text.startswith('<') else 0
        body = text[lead:]
        w = c.zh_w(st, body)
        start = x0 + (c.zh_w(st, text[:lead]) if lead else 0.0)
        end = start + w
        nxt = pieces[j + 1][0] if j + 1 < len(pieces) else None
        prev_ge = max([ge for gs, ge, _, _ in gaps if ge <= start + 0.5], default=None)
        for gs, ge, _, _ in gaps:
            if gs < end - 0.3:
                continue
            if nxt is not None and nxt < ge - 0.5 * st['size']:
                break  # more text before this icon: not the piece that touches it
            if gs - end > tol:
                new = gs - w if prev_ge is None else max(start, (prev_ge + gs) / 2 - w / 2)
                if abs(new - start) > 0.05:
                    if pi is None:
                        parts[ti] = f'<pos={new:.2f}>' + body
                    else:
                        parts[pi] = f'<pos={new:.2f}>'
                        parts[ti] = body
            break
    return ''.join(parts)
