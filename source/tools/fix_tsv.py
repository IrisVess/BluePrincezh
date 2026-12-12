r"""Comprehensive, deterministic game_ja.tsv builder & fixer (v4).
Always reads from clean backup snapshot E:\!!!!!\_工作文件\backups\game_ja_base_20261130.tsv
so running twice produces byte-for-byte identical output.

Usage: python fix_tsv.py <output_tsv_path>
"""
import os, re, sys, json, shutil
from collections import OrderedDict

TOOLS = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(TOOLS)
ALIGN_DIR = os.path.join(TOOLS, 'align')
BACKUP_DIR = os.path.join(WORK, 'backups')
BASE_TSV = os.path.join(BACKUP_DIR, 'game_ja_base_20261130.tsv')

assert os.path.exists(BASE_TSV), f'Missing base snapshot: {BASE_TSV}'

FM = json.load(open(os.path.join(ALIGN_DIR, 'font_metrics.json'), encoding='utf-8'))
font_info = json.load(open(os.path.join(ALIGN_DIR, 'font_info.json'), encoding='utf-8'))
tmp_all = json.load(open(os.path.join(ALIGN_DIR, 'tmp_all.json'), encoding='utf-8'))
mappings = json.load(open(os.path.join(ALIGN_DIR, 'mappings.json'), encoding='utf-8'))

# Index scene TMP records by escaped text
by_esc = {}
for r in tmp_all:
    esc = r['text'].replace('\r', '\\r').replace('\n', '\\n').replace('\t', '\\t')
    by_esc.setdefault(esc, []).append(r)

# Load base TSV preserving header and order
raw_lines = open(BASE_TSV, encoding='utf-8').read().split('\n')
header = [l for l in raw_lines[:3] if l.startswith('#') or l == '']
table = OrderedDict()
for l in raw_lines:
    if l and not l.startswith('#') and '\t' in l:
        e, z = l.split('\t', 1)
        table[e] = z

INV_DOT = '<color=#00000000>.</color>'
TAG_RE = re.compile(r'<[^>]+>')
CJK_RE = re.compile(r'[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f\u2018-\u201d\u2026\u00b7\u2192]')

# Exact TMP English/CJK width calculator (verified to <0.5% against 2560x1440 screenshots & 3D icons!)
def width_en_em(font, s, cs=0.0, ws=0.0, style=0, base_sz=1.0):
    f = FM.get(font)
    if not f:
        return len(TAG_RE.sub('', s)) * 0.5
    pt = f['pointSize']
    bold_sp = font_info.get(font, {}).get('bold_sp', 7.0)
    base_bold = bool(style & 1)
    upper = bool(style & 16)
    smallcaps = bool(style & 32)
    cur_bold = base_bold
    scale = 1.0
    w = 0.0
    for tok in re.findall(r'<[^>]+>|.', s, re.S):
        if tok.startswith('<') and len(tok) > 1:
            tl = tok.lower()
            if tl == '<b>': cur_bold = True
            elif tl == '</b>': cur_bold = base_bold
            elif tl.startswith('<size='):
                m = re.match(r'<size=([\d.]+)(%?)>', tl)
                if m: scale = float(m.group(1)) / 100.0 if m.group(2) else float(m.group(1)) / base_sz
            elif tl.startswith('</size'): scale = 1.0
            continue
        ch = tok
        ch_scale = scale
        if upper:
            ch = ch.upper()
        elif smallcaps and ch.islower():
            ch = ch.upper()
            ch_scale *= 0.8
        a = f['adv'].get(str(ord(ch)))
        if a is None:
            a = f['adv'].get(str(ord(ch.upper())))
        if a is None:
            a = f['adv'].get('32', pt * 0.25) * 2
        adv_em = (a / pt) * ch_scale
        adv_em += (cs / 100.0) * scale
        if ch == ' ':
            adv_em += (ws / 100.0) * scale
        if cur_bold:
            adv_em += (bold_sp / 100.0) * ch_scale
        w += adv_em
    return w

def width_zh_em(font, s, cs=0.0, ws=0.0, style=0, base_sz=1.0):
    f = FM.get(font)
    pt = f['pointSize'] if f else 50.0
    bold_sp = font_info.get(font, {}).get('bold_sp', 7.0)
    base_bold = bool(style & 1)
    cur_bold = base_bold
    scale = 1.0
    w = 0.0
    for tok in re.findall(r'<[^>]+>|.', s, re.S):
        if tok.startswith('<') and len(tok) > 1:
            tl = tok.lower()
            if tl == '<b>': cur_bold = True
            elif tl == '</b>': cur_bold = base_bold
            elif tl.startswith('<size='):
                m = re.match(r'<size=([\d.]+)(%?)>', tl)
                if m: scale = float(m.group(1)) / 100.0 if m.group(2) else float(m.group(1)) / base_sz
            elif tl.startswith('</size'): scale = 1.0
            continue
        if CJK_RE.match(tok):
            adv_em = (0.80 + (cs / 100.0) + (bold_sp / 100.0 if cur_bold else 0.0)) * scale
        else:
            # ASCII rendered in NotoSansJP-Medium at ~0.80x
            a = f['adv'].get(str(ord(tok))) if f else None
            adv_em = ((a / pt) if a is not None else 0.45) * scale + (cs / 100.0) * scale
            if tok == ' ': adv_em += (ws / 100.0) * scale
            if cur_bold: adv_em += (bold_sp / 100.0) * scale
        w += adv_em
    return w

def pos_u(st, en_prefix):
    return width_en_em(st['font'], en_prefix, st['cs'], st['ws'], st['style'], st['size']) * st['size']

stats = {}

# ==============================================================================
# PASS 1: Fix ALL <alpha=#00>...</alpha> (and unclosed <alpha=#00>) -> <color=#00000000>...</color>
# ==============================================================================
n_alpha = 0
for e, z in list(table.items()):
    z2 = re.sub(r'<alpha=#00>(.*?)</alpha>', r'<color=#00000000>\1</color>', z)
    # Catch unclosed <alpha=#00>。 at end of string
    z2 = re.sub(r'<alpha=#00>([^<]+)$', r'<color=#00000000>\1</color>', z2)
    # Clean stray </alpha> if any
    z2 = z2.replace('</alpha>', '</color>')
    if z2 != z:
        table[e] = z2
        n_alpha += 1
stats['alpha_fixed'] = n_alpha

# ==============================================================================
# PASS 2: Re-align ALL <pos=...> icon-gap entries with exact m_fontStyle (Bold/UpperCase/SmallCaps)
#         and remove duplicate <pos=X><pos=Y> tags & replace trailing <pos=X><color=#00000000>。</color>
#         with precise dot anchor <pos=w_vis - dot_w><color=#00000000>.</color>
# ==============================================================================
GAP_RE = re.compile(r' {3,}')

def realign_row(e, z, st):
    """Recompute unitless <pos=X> values on lines of z using exact m_fontStyle metrics."""
    en_lines = e.split('\\n')
    zh_lines = z.split('\\n')
    if len(en_lines) != len(zh_lines):
        return z, False
    sz = float(st['size'])
    if sz <= 0 or st['font'] not in FM:
        return z, False
    h = st['h']
    dot_u = 0.25 * sz  # width of invisible ASCII '.' in NotoSansJP-Medium at 0.80x
    changed = False
    out_lines = []
    for el, zl in zip(en_lines, zh_lines):
        if '<pos=' not in zl:
            out_lines.append(zl)
            continue
        # Strip any existing trailing invisible anchor (including legacy em-based <pos=X.XXem>)
        zl_clean = re.sub(r'(?:<pos=[\d.]+(?:em)?>)+<color=#00000000>[。.]</color>$', '', zl)
        # Collapse any duplicate consecutive <pos=A><pos=B> -> single <pos=B>
        zl_clean = re.sub(r'<pos=[\d.]+(?:em)?>(?=<pos=[\d.]+(?:em)?>)', '', zl_clean)
        # Find English gaps (>=3 spaces, ignoring <=4 leading indent spaces)
        gaps = [m.span() for m in GAP_RE.finditer(el) if not (m.start() == 0 and m.end() <= 4)]
        if not gaps:
            out_lines.append(zl)
            continue
        # Find <pos=...> tokens in zl_clean (both unitless and legacy em)
        parts = re.split(r'(<pos=[\d.]+(?:em)?>)', zl_clean)
        pos_indices = [idx for idx, p in enumerate(parts) if p.startswith('<pos=')]
        # Handle trailing-icon lines where stripping trailing <pos=...><color=#00000000>。</color> removed all <pos> tokens
        if not pos_indices:
            if h in (2, 4):
                w_vis = width_en_em(st['font'], el.rstrip(' '), st['cs'], st['ws'], st['style'], sz) * sz
                cur = width_zh_em(st['font'], zl_clean, st['cs'], st['ws'], st['style'], sz) * sz
                if cur < w_vis - 0.3:
                    new_line = zl_clean + f'<pos={max(cur, w_vis - dot_u):.2f}>{INV_DOT}'
                else:
                    new_line = zl_clean
            else:
                new_line = zl_clean
            if new_line != zl:
                changed = True
            out_lines.append(new_line)
            continue
        # Match each <pos=old> to the corresponding English gap end (or start if it was right-anchored)
        # Old align_icons/manual_icons computed old_pos = width_en(style=0) * sz (or width_en(style=0) if em).
        old_ends = [width_en_em(st['font'], el[:ge], st['cs'], st['ws'], 0, sz) * sz for gs, ge in gaps]
        new_ends = [width_en_em(st['font'], el[:ge], st['cs'], st['ws'], st['style'], sz) * sz for gs, ge in gaps]

        # Re-map each <pos=old> to exact style position (unitless)
        used_g = set()
        for pidx in pos_indices:
            m_pos = re.match(r'<pos=([\d.]+)(em)?>', parts[pidx])
            old_val = float(m_pos.group(1)) * (sz if m_pos.group(2) else 1.0)
            # Find closest old_end not yet used
            best_g = None; best_diff = 999.0
            for gi, oe in enumerate(old_ends):
                if gi in used_g: continue
                if abs(oe - old_val) < best_diff:
                    best_diff = abs(oe - old_val); best_g = gi
            if best_g is not None and best_diff < max(3.0, 0.25 * old_val + 1.5):
                used_g.add(best_g)
                new_val = new_ends[best_g]
                parts[pidx] = f'<pos={new_val:.2f}>'
            else:
                # Could be a right-anchored {R:...} or scale-shifted pos: scale proportionally by style ratio
                old_full = width_en_em(st['font'], el.rstrip(' '), st['cs'], st['ws'], 0, sz) * sz
                new_full = width_en_em(st['font'], el.rstrip(' '), st['cs'], st['ws'], st['style'], sz) * sz
                if old_full > 0.1 and new_full > 0.1:
                    ratio = new_full / old_full
                    parts[pidx] = f'<pos={old_val * ratio:.2f}>'
        new_line = ''.join(parts)

        # For centered (h=2) or right-aligned (h=4) lines, anchor visible end to w_vis!
        if h in (2, 4):
            w_vis = width_en_em(st['font'], el.rstrip(' '), st['cs'], st['ws'], st['style'], sz) * sz
            # Measure where new_line currently ends
            cur = 0.0
            for m in re.finditer(r'<pos=([\d.]+)>|(<[^>]+>|[^<]+)', new_line):
                if m.group(1):
                    cur = float(m.group(1))
                elif m.group(2) and not m.group(2).startswith('<'):
                    cur += width_zh_em(st['font'], m.group(2), st['cs'], st['ws'], st['style'], sz) * sz
            if cur < w_vis - 0.3:
                anchor_x = max(cur, w_vis - dot_u)
                new_line += f'<pos={anchor_x:.2f}>{INV_DOT}'
            elif cur > w_vis + 0.5:
                # If trailing full-width punctuation pushed past w_vis, trim trailing '。' to keep centered alignment crisp
                if new_line.endswith('。') and cur - 0.80 * sz <= w_vis + 0.3:
                    new_line = new_line[:-1]
                    cur -= 0.80 * sz
                    if cur < w_vis - 0.3:
                        new_line += f'<pos={max(cur, w_vis - dot_u):.2f}>{INV_DOT}'
        if new_line != zl:
            changed = True
        out_lines.append(new_line)
    return '\\n'.join(out_lines), changed

n_realigned = 0
for e, z in list(table.items()):
    if '<pos=' not in z:
        continue
    recs = by_esc.get(e, [])
    if not recs:
        # Still clean any duplicate <pos=A><pos=B> on lines without scene record (keep the larger/second cleanly)
        z2 = re.sub(r'<pos=[\d.]+>(?=<pos=[\d.]+>)', '', z)
        if z2 != z:
            table[e] = z2
            n_realigned += 1
        continue
    st = recs[0]
    # Re-align whenever style has Bold(1)/UpperCase(16)/SmallCaps(32) OR duplicate <pos> OR had <alpha=#00> anchor
    has_style = bool(st['style'] & (1 | 16 | 32))
    has_dup = bool(re.search(r'<pos=[^>]+><pos=', z))
    has_anchor = '<color=#00000000>' in z
    if has_style or has_dup or has_anchor:
        z2, ch = realign_row(e, z, st)
        # Final cleanup of any remaining duplicate consecutive <pos>
        z2 = re.sub(r'<pos=[\d.]+>(?=<pos=[\d.]+>)', '', z2)
        if z2 != z:
            table[e] = z2
            n_realigned += 1
stats['pos_realigned'] = n_realigned

# ==============================================================================
# PASS 3: Exact handcrafted overrides for EVERY screenshot-verified special layout
# ==============================================================================
HAND = {}

# s01.jpg — Coin Purse (both pickup & inventory inspect variants, Versica SDF dark outline / Versica SDF, sz=3.6, style=1 Bold)
HAND['Each time you collect         ,\\nearn an additional          in interest.'] = (
    '每当你收集<pos=37.64>，\\n额外获得<pos=34.21>作为利息。'
)
HAND['Each time you collect         , earn \\nan additional          in interest.'] = (
    '每当你收集<pos=37.64>，额外\\n获得<pos=27.20>作为利息。'
)

# s02.jpg — Library Tip (1820modern SDF, sz=3.6, style=16 UpperCase, h=1 Left)
# Verified against image3.png pixels: YOUR HOUSE, PRESS ends at 45.64, [R] at 46..56.5, TO starts at 57.07!
HAND['If you wish to read more\\nabout a specific room in\\nyour house, press      to\\npull up the directory.'] = (
    '如果你想进一步了解\\n某个房间的详情，\\n只需在宅邸中随时按下<pos=57.20>来\\n打开名录。'
)

# s07.jpg — Pantry Note (dArchitect SDF, sz=4.0; plus bridge + TTE, -> 布里奇特，)
HAND['        Please pick up some\\nmore fruit BEFORE FRIDAY AS WE HAVE JUST BEEN INFORMED THAT WE MAY HAVE  AN EXTRA GUEST EXPLORING THE HOUSE NEXT WEEK.  FIFTY    STEPS\\nSHOULD BE MORE THAN ENOUGH SO I THINK AN EVEN SPREAD \\nWOULD BE IDEAL<size=3><b>:</b></size>\\n\\n\\n\\n\\n\\n\\n\\n\\nTHE ENCLOSED AMOUNT SHOULD\\nCOVER EXPENSES BUT PLEASE\\nBRING BACK ANY CHANGE FROM\\nTHE ORDER AND LEAVE IT IN THE\\nPANTRY.'] = (
    '        <space=1.4em>请在周五之前\\n再买些水果，因为我们刚刚得知，\\n下周可能会有一位额外的客人\\n来探索这座宅邸。\\n我想每天走上五十       步就足够，\\n所以平均分配最为理想<size=3><b>：</b></size>\\n\\n\\n\\n\\n\\n\\n\\n\\n随信附上的钱应该足够支付费用，\\n但请把订单找回的零钱带回来，\\n放在食品储藏室里。'
)
HAND['bridge'] = '布里奇特，'
HAND['TTE,'] = INV_DOT

# s11.jpg — Campsite (1820modern SDF, sz=1.8, cs=7, h=2 Centered)
# Verified against image10.png & image11.png: total width=43.32, [tab] at 26.8..32.7
HAND['You may <b><color=#37B8FF>CALL IT A DAY</color></b> at any time\\nfrom the Blueprint Menu        to return               \\nto the campsite for the night.'] = (
    f'你可以随时<b><color=#37B8FF>收工</color></b>，\\n{INV_DOT}<pos=16.80>从蓝图菜单<pos=33.80>返回<pos=42.80>{INV_DOT}\\n营地过夜。'
)
HAND["Due to the rules set forth in your Great Uncle's will, you are not allowed to stay in the estate overnight.\\n\\nLuckily, however, your scouting skills have been put to good use to fabricate a very respectable offsite sleeping quarters.\\n\\n\\n"] = (
    '根据你舅公遗嘱中规定的条款，你不得在庄园内过夜。\\n\\n不过幸运的是，你的童子军技能派上了用场，\\n搭建了一处相当体面的园外营地。\\n\\n\\n'
)

# s12.jpg — Coin (Versica SDF dark outline, sz=3.6, style=1 Bold, h=1 Left)
# 7 bold spaces = 5.54 units; give 6.30 so coin never touches 可, and align line 2 cleanly
HAND['       can be spent in\\n     <color=#D7C071>Shop Rooms</color>'] = (
    '<pos=6.30>可以在\\n<pos=3.00><color=#D7C071>商店房间</color>中消费'
)

# s13.jpg — Office Greenhouse Lever Note (dArchitect SDF, sz=7.0, west at Line 7, x=11.7..22.0)
NOTE_EN = ' THE   <size=8>ANTECHAMBER</size>  LEVER\\n       IN  THE   GREENHOUSE  IS\\n               BROKEN   <b>AGAIN.</b>\\n\\nI  DON T  THINK  THERE  IS  ENOUGH\\nTIME  TO  PUT IN  ANOTHER  \\nWORK  ORDER  BEFORE SIMON   ARRIVES,  SO JUST MAKE  SURE  THE               AND   <size=8><b>EAST</b></size>\\nLEVERS  ARE  OPERATIONAL.'
HAND[NOTE_EN] = (
    '温室里的 <size=8>前厅</size> 拉杆\\n    居然\\n        <b>又坏了。</b>\\n\\n我觉得在西蒙到达之前\\n来不及再提交一份工单了，所以只要\\n确保<pos=23.50>和 <size=8><b>东</b></size>\\n拉杆能正常运转就行。'
)

# s15.jpg — Magnifying Glass Description (normalized in level2 from \n\r\r to \n)
HAND['Inspect documents\\nof the estate\\nmore closely'] = '更仔细地\\n查看庄园里的\\n各种文件'

# s16.jpg — Lab Letter by Kimberly Thompson (Hand_Soft SDF - Kimberly, ls=-88.6 -> <line-height=225%> -> eff=136%!)
# Also fix stray </size> in both variants!
for e, z in list(table.items()):
    if e.startswith('I typically work over at SYNKA labs'):
        z_clean = re.sub(r'^<line-height=[^>]+>', '', z).replace('</size>', '')
        HAND[e] = '<line-height=225%>' + z_clean

# s17.jpg — Detector Shovel (both You assembled & Inventory Inspect variants, Versica SDF dark outline, sz=3.7, style=1 Bold, h=2 Centered)
# Verified to 2-5 pixels against 3D scene Gold Icon (1)/(2) & Key Icon (1)/(2)!
HAND['Greater chance of finding        and     .\\n\\nMuch greater chance of finding       and       \\nwhile digging.'] = (
    f'更有可能找到<pos=45.07>和<pos=54.44>{INV_DOT}\\n\\n挖掘时，大幅提升找到<pos=53.20>和<pos=57.50>{INV_DOT}\\n的机会。'
)
HAND['Greater chance of finding       and    .\\n\\nMuch greater chance of finding       and       \\nwhile digging.'] = (
    f'更有可能找到<pos=44.27>和<pos=52.84>{INV_DOT}\\n\\n挖掘时，大幅提升找到<pos=53.20>和<pos=57.50>{INV_DOT}\\n的机会。'
)

# s26.jpg — End-of-day stats labels (already converted <alpha=#00> -> <color=#00000000> in Pass 1, enforce cleanly!)
PITCH = 95.4375 / 67.0 + 0.30  # 1.72444 em * size 2 = 3.44888 units
for k, (en_s, zh_s) in enumerate([
    ('\\nRank Reached:\\n', '抵达排数：'),
    ('\\n\\nSteps Taken:\\n', '已走步数：'),
    ('\\n\\n\\nItems Found:\\n', '找到的物品：'),
    ('\\n\\n\\n\\nNew Rooms:', '新房间：'),
], 1):
    HAND[en_s] = f'{INV_DOT}<voffset={-k * PITCH * 2:.3f}>{zh_s}</voffset>'

# s04.jpg / s24.jpg / s25.jpg — Scrapbook underline headers (1820modern SDF, ls=-119.5!)
# Putting <line-height=155%> on line 1 gives eff = 155% - 119.5% = +35.5% -> underline sits cleanly right below Chinese!
for en_u in [
    'First Item Checked\\n_____________\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n_____________',
    'HIGHSCORE\\n_____________\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n\\n_____________',
    'MOST DRAFTED\\n_____________\\n',
    'MOST PAID FOR\\n_____________',
    'MOST <b><color=#571316>AVOIDED</b></color> FLOORPLANS\\n_________________________\\n',
]:
    if en_u in table:
        z_old = re.sub(r'^<line-height=[^>]+>', '', table[en_u]).replace('</line-height>', '')
        # Split on first \\n so only line 1->2 (the underline) gets 155%, keeping trailing lines untouched
        parts_u = z_old.split('\\n', 1)
        if len(parts_u) == 2:
            HAND[en_u] = f'<line-height=155%>{parts_u[0]}\\n</line-height>{parts_u[1]}'

# s05.jpg — Scrapbook "Contraptions\n  I've made" (Formosa - herbert, ls=-96.8 -> <line-height=205%>)
HAND["Contraptions\\n  I've made"] = '<line-height=205%>我造的\\n  小玩意儿'
# s24.jpg — Scrapbook "Can't seem to\n ever pass it up!" (Handdraft SDF - Simon P, ls=-58.4 -> <line-height=165%>)
HAND["Can't seem to\\n ever pass it up!"] = '<line-height=165%>似乎总是\\n 忍不住出手！'

# Regression T07: 3 remaining negative m_lineSpacing entries (multi-copy or underline header)
HAND['<size=2.7>MOST TIME SPENT IN</size>\\n_____________\\n'] = '<line-height=142%><size=2.7>停留时间最长的房间</size>\\n</line-height>_____________\\n'
HAND['LEERSON\\nGALLERY'] = '<line-height=172%>利尔森\\n画廊'
HAND['\\nDisrespectful.\\nSee me after class.'] = '<line-height=180%>\\n不尊重人。\\n下课后来找我。'

# Regression T10: typewriter prefixes of "The first time you reach\na new rank each day,\ngain     ," -> half-width dot anchor
for _sp in ('   ', '    ', '     '):
    HAND[f'The first time you reach\\na new rank each day,\\ngain{_sp}'] = f'每天第一次到达\\n新的一排时，\\n获得<pos=14.69>{INV_DOT}'

# Regression T12 bonus: Lab experiment Setup "[ s e l e c t  A ] ... [ s e l e c t  B ]" (rasteroids SDF, sz=1.6, cs=-16.4, ws=-17.55)
_lab_sel_en = '[ s e l e c t  A ]                                [ s e l e c t  B ]'
_lab_sel_pos = width_en_em('rasteroids SDF', '[ s e l e c t  A ]                                ', -16.4, -17.55, 0, 1.6) * 1.6
HAND[_lab_sel_en] = f'[ 选择 A ]<pos={_lab_sel_pos:.2f}>[ 选择 B ]'

# Regression T05: remove skippedProtected SPREAD GOLD keys (display/FSM renamed to GOLD PAYOUT in level2)
for _drop_k in ('SPREAD GOLD', 'SPREAD GOLD data has been', 'SPREAD GOLD data has been\\n'):
    table.pop(_drop_k, None)
HAND['GOLD PAYOUT'] = '散布金币'
for _k_pre, _v_pre in [
    ('GOLD P', '散布'), ('GOLD PA', '散布'),
    ('GOLD PAY', '散布金'), ('GOLD PAYO', '散布金'), ('GOLD PAYOU', '散布金币'),
]:
    HAND[_k_pre] = _v_pre

for k, v in HAND.items():
    table[k] = v
stats['hand_overrides'] = len(HAND)

# ==============================================================================
# PASS 4: Systematic negative m_lineSpacing fix across ALL remaining scene texts (ls <= -40)
# ==============================================================================
n_lh = 0
for e, z in list(table.items()):
    if e in HAND:
        continue
    if '<line-height' in z:
        continue
    recs = by_esc.get(e, [])
    if not recs:
        continue
    # Only fix multi-line or long wrapping strings where ALL occurrences have ls <= -40
    if '\\n' not in e and '<br>' not in e and len(e) < 35:
        continue
    lss = [r['ls'] for r in recs]
    if not all(x <= -40.0 for x in lss):
        continue
    # Skip strings whose English only uses \n for blank/box lines (like ___) unless handled above
    if re.search(r'_{5,}', e):
        continue
    ls = min(lss)
    fnt = recs[0]['font']
    en_lh = font_info.get(fnt, {}).get('lh_em', 1.2)
    en_eff = en_lh + ls / 100.0
    # In NotoSansJP-Medium, default base lineHeight is ~1.05 em; if 1.05 + ls/100 < 0.85, lines overlap!
    zh_default_eff = 1.05 + ls / 100.0
    if zh_default_eff >= 0.85:
        continue
    # Target effective advance: match English if comfortable, otherwise floor at 1.05 em (0.95 for compact titles)
    is_short_title = len(re.sub(r'<[^>]+>', '', e).replace('\\n', '')) <= 25
    target = max(1.02 if is_short_title else 1.15, min(1.40, en_eff))
    tag_pct = round((target - ls / 100.0) * 100)
    table[e] = f'<line-height={tag_pct}%>' + z
    n_lh += 1
stats['neg_ls_fixed'] = n_lh

# ==============================================================================
# PASS 5: Add ALL missing static & runtime-built translations
# ==============================================================================
ADD = {}

# Commissary SET OF GEMS (4) -> GEMS BUNDLE (4) (patched in level2 & sharedassets2.assets)
ADD['GEMS BUNDLE (4)'] = '一组宝石 (4)'

# All 7 missing [E] interaction prompts (E TEXT)
ADD.update({
    'Insert Microchip': '插入微芯片',
    'Insert Coin': '投入硬币',
    'Make a wish': '许个愿',
    'Next Slide': '下一张幻灯片',
    'Pick Sound Amplifier': '撬锁扩音器',
    'Place Figure': '放置棋子',
    'Refill Can': '装满水壶',
})

# All missing outer/ground/underground area names (Room Text)
ADD.update({
    'Private Drive': '私人车道',
    'Orindian Ruins': '奥林迪亚遗迹',
    'The Precipice': '悬崖峭壁',
    'Underground': '地下区域',
    'Safehouse': '安全屋',
    'Sealed Entrance': '封印入口',
    'Fountain': '喷泉',
    'Rough Draft': '草图区',
})

# Library Request Form & Library.prefab books/headers
ADD.update({
    'in library use only': '仅限馆内阅览',
    'EPCW Pump System User Manual': '《EPCW 泵系统用户手册》',
    'EPCW Pump System User Manual ': '《EPCW 泵系统用户手册》',
    'Drafting Strategy: Architectural Digest (Vol 3)': '抽选策略：《建筑文摘》（第 3 卷）',
    'Drafting Strategy: Architectural Digest (Vol 4)': '抽选策略：《建筑文摘》（第 4 卷）',
    'Drafting Strategy: Architectural Digest (Vol 5)': '抽选策略：《建筑文摘》（第 5 卷）',
    'History of Orindia First Edition - Caleb Manning': '《奥林迪亚史》初版 - 凯莱布·曼宁',
    'A New Clue - Marion Marigold': '《新线索》 - 玛丽恩·玛丽戈尔德',
    'DATE    BORROWER': '日期    借阅人',
    'DATE   BORROWER': '日期   借阅人',
    'Planning your House': '规划你的宅邸',
    'Tips and Tricks': '技巧与窍门',
    'Tool Tips': '工具提示',
    'Tools of the Trade': '行业工具',
    'Top Drafting combos': '最佳抽选组合',
    'Top Five Dead Ends': '五大尽头房间',
    'Dead End Contest': '尽头房间大赛',
    'Enshrined Ideals': '供奉的理想',
    'Gems, Gems, Gems': '宝石，宝石，还是宝石',
    'Glue, Grease and Guts': '胶水、油脂与胆识',
    'Grave Mistakes': '致命失误',
    'Grounds for Termination': '解雇理由',
    'Making a Connection': '建立连接',
    'FEAUTRES': '专题栏目',
    'by caleb manning': '凯莱布·曼宁 著',
    'by\\nredford ewling': '雷德福·尤林\\n著',
    'Anne Babbage': '安妮·巴贝奇',
    'Clara Epsen': '克拉拉·埃普森',
    'H. S. Sinclair': 'H·S·辛克莱',
    'Jean Ribbon': '让·里本',
    'Kimberly Thompson': '金伯莉·汤普森',
    'M. Lowry': 'M·洛瑞',
    'Mrs. Peterson': '彼得森太太',
    'Paul Withers': '保罗·威瑟斯',
})

# Extra untranslated items caught in LogOutput.log
ADD.update({
    'Glazed Salmon': '蜜汁三文鱼',
    'HAS BEEN CHECKED': '已寄存',
    'COMBINE': '合并',
    'press [esc] to exit': '按 [esc] 退出',
    'ASSEMBLE': '组装',
    'Steamline to Boiler': '通往锅炉的蒸汽管线',
    'ASSAY 502': '化验编号 502',
    '0 TRUNK\u00A0': '0 个箱子',
    '0 FRUIT': '0 个水果',
    '1 COUPON BOOK\\n': '1 本优惠券册\\n',
    '<size=13><color=#CF0006>RED </color><color=#8C60AB>VIOLET</color></size>': '<size=13><color=#CF0006>红 </color><color=#8C60AB>紫</color></size>',
})
for n in range(0, 16):
    ADD.setdefault(f'{n} TRUNK\u00A0', f'{n} 个箱子')
    ADD.setdefault(f'{n} TRUNKS\u00A0', f'{n} 个箱子')
    ADD.setdefault(f'{n} FRUIT', f'{n} 个水果')
    ADD.setdefault(f'{n} FRUITS', f'{n} 个水果')

# All 25 missing upgraded room names from RoomNameMapper (335461)
UPGRADED_ROOMS = {
    "Servant's Spare Quarters": '备用仆人房',
    'Spare Master Bedroom': '备用主卧',
    'Spare Veranda': '备用走廊露台',
    'Spare Terrace': '备用露台',
    'Spare Patio': '备用天井',
    'Spare Foyer': '备用门廊',
    'Spare Secret Passage': '备用密道',
    'Spare Great Hall': '备用大厅',
    'Geist Bedroom': '幽灵卧室',
    'Quest Bedroom': '探索卧室',
    'Guess Bedroom': '猜谜卧室',
    "Nurse's Station": '护士站',
    'Indoor Nursery': '室内育婴室',
    'Cloister of Rynna': '林娜回廊',
    'Cloister of Joya': '乔亚回廊',
    'Cloister of Dauja': '道嘉回廊',
    'Cloister of Veia': '维娅回廊',
    'Cloister of Mila': '米拉回廊',
    'Cloister of Lydia': '莉迪亚回廊',
    'Cloister of Orinda': '奥林达回廊',
    'Cloister of Draxus': '德拉克斯回廊',
    'Goldfish Aquarium': '金鱼水族馆',
    'Starfish Aquarium': '海星水族馆',
    'Electric Eel Aquarium': '电鳗水族馆',
    'Speak Easy': '地下酒吧',
}
ADD.update(UPGRADED_ROOMS)

# Scrapbook dynamic rankings (1./2./3. <Room> and 1./2./3. <Room> <size=-.6>(N gems)</size>)
all_rooms = {k: re.sub(r'<[^>]+>', '', v).strip() for k, v in mappings['rooms'].items() if v}
all_rooms.update(UPGRADED_ROOMS)
all_rooms['Security'] = '安保室'
n_scrap = 0
for rm_en, rm_zh in sorted(all_rooms.items()):
    if not rm_zh or rm_en == 'yhtyt':
        continue
    for rank in (1, 2, 3):
        ADD[f'{rank}. {rm_en}'] = f'{rank}. {rm_zh}'
        n_scrap += 1
        # Most Paid For: 1..30 gems (plus 1 gem singular just in case)
        ADD[f'{rank}. {rm_en} <size=-.6>(1 gem)</size>'] = f'{rank}. {rm_zh} <size=-.6>(1 宝石)</size>'
        for g in range(1, 31):
            ADD[f'{rank}. {rm_en} <size=-.6>({g} gems)</size>'] = f'{rank}. {rm_zh} <size=-.6>({g} 宝石)</size>'
            n_scrap += 1

# Scrapbook Page 6 Largest Purchase (...N GOLD)
for g in range(1, 201):
    ADD[f'...{g} GOLD'] = f'……{g} 金币'
    n_scrap += 1

# ==============================================================================
# PASS 6: Bilingual Parlor word/letter-puzzle box statements (all 29!)
#         Shows clear Chinese translation + compact original English below so players
#         both understand the rule in Chinese AND see the exact English letters/words!
# ==============================================================================
def bi(zh, en_plain, sz_zh=9.0, sz_en=6.2):
    return f'<size={sz_zh}>{zh}</size><br><size={sz_en}><color=#233B54>{en_plain}</color></size>'

PARLOR_BI = {
    '<size=13>THE GEMS ARE IN A BOX WITH A STATEMENT CONTAINING THE LETTER “B”.':
        bi('宝石在陈述中含有字母“B”的盒子里。', 'THE GEMS ARE IN A BOX WITH A STATEMENT CONTAINING THE LETTER “B”.', 9.5, 6.5),
    '<size=13>THE GEMS ARE IN A BOX WITH A STATEMENT CONTAINING THE LETTER “U”.':
        bi('宝石在陈述中含有字母“U”的盒子里。', 'THE GEMS ARE IN A BOX WITH A STATEMENT CONTAINING THE LETTER “U”.', 9.5, 6.5),
    '<size=13>THE GEMS ARE IN A BOX WITH THE WORD “BLUE” ON IT. ':
        bi('宝石在写有单词“BLUE”的盒子里。', 'THE GEMS ARE IN A BOX WITH THE WORD “BLUE” ON IT.', 9.5, 6.5),
    '<size=14>STATEMENTS WITH THE<br>WORD "WHITE" ARE<br>ALWAYS TRUE. ':
        bi('含有单词“WHITE”的陈述总是真的。', 'STATEMENTS WITH THE WORD "WHITE" ARE ALWAYS TRUE.', 9.5, 6.5),
    "<size=13>EVERY STATEMENT WITH THE WORD <color=#152C3F>'BLUE'</color> IS FALSE.":
        bi('每条含有单词“BLUE”的陈述都是假的。', "EVERY STATEMENT WITH THE WORD 'BLUE' IS FALSE.", 9.5, 6.5),
    '<size=15>THE WORDS <color=#152C3F>‘ANOTHER BOX’</color> ARE ON ANOTHER BOX.':
        bi('“ANOTHER BOX”这几个词写在另一个盒子上。', "THE WORDS 'ANOTHER BOX' ARE ON ANOTHER BOX.", 9.5, 6.5),
    "<size=13>A BOX THAT DISPLAYS THE<br> WORD <color=#152C3F>‘TRUE'</color> IS FALSE.</size>":
        bi('写有单词“TRUE”的盒子是假的。', "A BOX THAT DISPLAYS THE WORD 'TRUE' IS FALSE.", 9.5, 6.5),
    "<size=13>A BOX THAT DISPLAYS THE<br>WORD <color=#152C3F>‘GEMS'</color> IS  EMPTY.</size>":
        bi('写有单词“GEMS”的盒子是空的。', "A BOX THAT DISPLAYS THE WORD 'GEMS' IS EMPTY.", 9.5, 6.5),
    '<size=12>ALL STATEMENTS THAT<br>CONTAIN THE WORD<br> <color=#152C3F>‘GEMS’</color> ARE FALSE.':
        bi('所有含有单词“GEMS”的陈述都是假的。', "ALL STATEMENTS THAT CONTAIN THE WORD 'GEMS' ARE FALSE.", 9.0, 6.2),
    '<size=12>ALL STATEMENTS THAT CONTAIN MORE THAN ONE <color=#152C3F>‘B’</color> ARE TRUE.':
        bi('所有含有一个以上字母“B”的陈述都是真的。', "ALL STATEMENTS THAT CONTAIN MORE THAN ONE 'B' ARE TRUE.", 9.0, 6.2),
    '<size=11>THE LETTER <color=#152C3F>‘B’</color> APPEARS TWICE ON THE<br>BOX THAT CONTAINS THE GEMS.':
        bi('装有宝石的盒子上，字母“B”出现了两次。', "THE LETTER 'B' APPEARS TWICE ON THE BOX THAT CONTAINS THE GEMS.", 9.0, 6.0),
    '<size=11>THE BOX WITH THE MOST WORDS DOES NOT HAVE GEMS.':
        bi('英文单词数最多的盒子没有宝石。', 'THE BOX WITH THE MOST WORDS DOES NOT HAVE GEMS.', 9.0, 6.2),
    '<size=11>STATEMENTS CONTAINING THE WORD ‘STATEMENTS’ ARE ALWAYS TRUE.':
        bi('含有单词“STATEMENTS”的陈述总是真的。', "STATEMENTS CONTAINING THE WORD 'STATEMENTS' ARE ALWAYS TRUE.", 9.0, 6.0),
    '<size=9>THIS BOX IS EMPTY.<br><br>EVERY STATEMENT WITH THE WORD EMPTY<br>IS FALSE.':
        bi('这个盒子是空的。<br>每条含有单词“EMPTY”的陈述都是假的。', 'THIS BOX IS EMPTY. / EVERY STATEMENT WITH THE WORD EMPTY IS FALSE.', 8.0, 5.8),
    '<size=8>FALSE STATEMENTS HAVE LESS THAN SIX WORDS.<br><br>THAT’S NOT TRUE.':
        bi('假陈述的英文单词数少于六个。<br>那不是真的。', "FALSE STATEMENTS HAVE LESS THAN SIX WORDS. / THAT'S NOT TRUE.", 8.0, 5.8),
    '<size=10>IF YOU REPLACE THE WORD <color=#152C3F>‘ONE’</color> IN THE OTHER TWO STATEMENTS WITH <color=#152C3F>‘BOTH’</color> THEY WILL BOTH BE FALSE.':
        bi('若将另两条陈述中的单词“ONE”替换为“BOTH”，它们将全为假。', "IF YOU REPLACE 'ONE' IN THE OTHER TWO STATEMENTS WITH 'BOTH' THEY WILL BOTH BE FALSE.", 7.8, 5.5),
    '<size=10>THE STATEMENT ON ONE OF THE OTHER<br>TWO BOXES WOULD BE TRUE IF YOU<br> REPLACED THE WORD <color=#152C3F>‘EVERY’</color><br> WITH THE WORD <color=#152C3F>‘THIS’ ':
        bi('若将另两个盒子中某一条的单词“EVERY”替换为“THIS”，它就会为真。', "THE STATEMENT ON ONE OF THE OTHER TWO BOXES WOULD BE TRUE IF YOU REPLACED 'EVERY' WITH 'THIS'.", 7.5, 5.3),
    '<size=8>ALL BOXES DISPLAYING THE<br>WORD “EMPTY” ARE EMPTY.<br><size=7> </size><br>ALL STATEMENTS DISPLAYING THE<br>WORD “TRUE” ARE TRUE.':
        bi('所有写有“EMPTY”的盒子都是空的。<br>所有写有“TRUE”的陈述都是真的。', 'ALL BOXES DISPLAYING "EMPTY" ARE EMPTY. / ALL STATEMENTS DISPLAYING "TRUE" ARE TRUE.', 7.5, 5.2),
    '<size=8>ALL BOXES DISPLAYING THE<br>WORD “GEMS” CONTAIN GEMS.<br><size=7> </size><br>ALL STATEMENTS DISPLAYING THE<br>WORD “WORD” CONTAIN WORDS.':
        bi('所有写有“GEMS”的盒子都装着宝石。<br>所有写有“WORD”的陈述都含有单词。', 'ALL BOXES DISPLAYING "GEMS" CONTAIN GEMS. / ALL STATEMENTS DISPLAYING "WORD" CONTAIN WORDS.', 7.5, 5.2),
    '<size=8>ALL STATEMENTS DISPLAYING THE<br>WORD “BOXES” ARE FALSE.<br><size=7> </size><br>ALL STATEMENTS DISPLAYING THE<br>WORD “STATEMENTS” ARE TRUE.':
        bi('所有写有“BOXES”的陈述都是假的。<br>所有写有“STATEMENTS”的陈述都是真的。', 'ALL STATEMENTS DISPLAYING "BOXES" ARE FALSE. / ALL STATEMENTS DISPLAYING "STATEMENTS" ARE TRUE.', 7.2, 5.0),
    '<size=8>A STATEMENT WITH AN ODD NUMBER OF WORDS<br>IS ALWAYS TRUE.<br><br>THE GEMS ARE IN THE BOX WITH THE MOST WORDS.':
        bi('英文单词数为奇数的陈述总是真的。<br>宝石在英文单词数最多的盒子里。', 'A STATEMENT WITH AN ODD NUMBER OF WORDS IS ALWAYS TRUE. / THE GEMS ARE IN THE BOX WITH THE MOST WORDS.', 7.2, 5.0),
    '<size=8>EXACTLY TWO STATEMENTS WITH THE WORD <color=#152C3F>‘TRUE’</color> <br>ARE FALSE.<br><br>THE GEMS ARE NOT IN THIS BOX.':
        bi('恰好有两条含有单词“TRUE”的陈述为假。<br>宝石不在这个盒子里。', "EXACTLY TWO STATEMENTS WITH THE WORD 'TRUE' ARE FALSE. / THE GEMS ARE NOT IN THIS BOX.", 7.5, 5.2),
    '<size=7.5>THE GEMS ARE IN A BOX WITH THE LONGEST WORD. <br><br>“LONGEST” IS THE LONGEST WORD ON A BOX. </size> ':
        bi('宝石在含有最长英文单词的盒子里。<br>“LONGEST”是盒子上最长的单词。', 'THE GEMS ARE IN A BOX WITH THE LONGEST WORD. / “LONGEST” IS THE LONGEST WORD ON A BOX.', 7.5, 5.2),
    '<size=7.5>THE GEMS ARE IN A BOX WITH THE SHORTEST WORD. <br><br>“A” IS THE SHORTEST WORD ON A BOX. </size>':
        bi('宝石在含有最短英文单词的盒子里。<br>“A”是盒子上最短的单词。', 'THE GEMS ARE IN A BOX WITH THE SHORTEST WORD. / “A” IS THE SHORTEST WORD ON A BOX.', 7.5, 5.2),
    '<size=7.5>THIS BOX HAS NO FALSE STATEMENTS.<br><size=5> </size><br>THE GEMS ARE IN A BOX WITH A SIX WORD STATEMENT.<br><size=5> </size><br>THIS STATEMENT CONTAINS SIX WORDS.':
        bi('本盒无假陈述。<br>宝石在有一条六词陈述的盒子里。<br>本陈述含六个英文单词。', 'THIS BOX HAS NO FALSE STATEMENTS. / THE GEMS ARE IN A BOX WITH A SIX WORD STATEMENT. / THIS STATEMENT CONTAINS SIX WORDS.', 6.8, 4.8),
    '<size=7.5>THE BLUE BOX CONTAINS EXACTLY ONE  FALSE STATEMENT.<br><size=5> </size><br>THE GEMS ARE IN A BOX WITH A FIVE WORD STATEMENT.<br><size=5> </size><br>THIS BOX HAS NO TRUE STATEMENTS.':
        bi('蓝盒恰好有一条假陈述。<br>宝石在有一条五词陈述的盒子里。<br>本盒无真陈述。', 'THE BLUE BOX CONTAINS EXACTLY ONE FALSE STATEMENT. / THE GEMS ARE IN A BOX WITH A FIVE WORD STATEMENT. / THIS BOX HAS NO TRUE STATEMENTS.', 6.5, 4.6),
    '<size=7.4>A BOX WITH A TRUE STATEMENT CONTAINS THE GEMS.<br><size=6> </size><br>A BOX WITH A FALSE STATEMENT CONTAINS THE GEMS. <br><size=6> </size><br>A BOX MENTIONING THE WORD “TRUE” CONTAINS THE GEMS.':
        bi('有真陈述的盒子装着宝石。<br>有假陈述的盒子装着宝石。<br>提到单词“TRUE”的盒子装着宝石。', 'A BOX WITH A TRUE STATEMENT CONTAINS THE GEMS. / A BOX WITH A FALSE STATEMENT CONTAINS THE GEMS. / A BOX MENTIONING THE WORD “TRUE” CONTAINS THE GEMS.', 6.5, 4.5),
    '<size=7.2>THERE IS NO BOX THAT IS BETWEEN  <b>2</b> EMPTY BOXES.<br><size=3> </size><br>THERE IS NO BOX THAT CONTAINS A STATEMENT<br>WITH LESS THAN  <b>8</b> WORDS.<br><size=3> </size><br>THERE IS NO BOX THAT DISPLAYS<br>EXACTLY  <b>1</b> TRUE STATEMENT.':
        bi('没有盒子夹在 2 个空盒之间。<br>没有盒子的陈述少于 8 个英文词。<br>没有盒子恰好显示 1 条真陈述。', 'NO BOX BETWEEN 2 EMPTY BOXES. / NO BOX WITH < 8 WORDS. / NO BOX WITH EXACTLY 1 TRUE STATEMENT.', 6.5, 4.6),
    '<size=7.2>THE GEMS ARE IN A BOX WITH A STATEMENT<br>CONTAINING THE WORD “SIX”.<br><size=3> </size><br>THERE IS A BOX THAT CONTAINS A MIX OF TRUE<br>AND FALSE STATEMENTS.<br><size=3> </size><br>THIS STATEMENT CONTAINS FIVE WORDS.':
        bi('宝石在陈述含有单词“SIX”的盒子里。<br>有一个盒子同时含真陈述与假陈述。<br>本陈述含五个英文单词。', 'THE GEMS ARE IN A BOX WITH A STATEMENT CONTAINING “SIX”. / MIX OF TRUE & FALSE. / THIS STATEMENT CONTAINS FIVE WORDS.', 6.5, 4.6),
}
ADD.update(PARLOR_BI)

# ==================== v5 FIXES (A2-A7, B1-B5, D1, T12, T14, T15, T16, T18) ====================
# 1. Unified compact format for all Library Checkout Card dates (B2 / T15): YY.M.D <= EN width
_MON_MAP = {'Jan':'1','Feb':'2','Mar':'3','Apr':'4','May':'5','Jun':'6',
            'Jul':'7','Aug':'8','Sep':'9','Oct':'10','Nov':'11','Dec':'12'}
_DATE_RX = re.compile(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2})\s+'(\d{2})$")
n_dates = 0
for k in list(table.keys()):
    md = _DATE_RX.match(k)
    if md:
        table[k] = f"{md.group(3)}.{_MON_MAP[md.group(1)]}.{md.group(2)}"
        n_dates += 1
stats['v5_checkout_dates'] = n_dates

# 2. Auto-reassemble all \r-split & normalization-mismatched scene TMPs (A6 + T14 class!)
def _v5_super_norm(s):
    s = s.replace('\\r', '').replace('\r', '').replace('\\n', '\n')
    s = s.replace('\u2018', "'").replace('\u2019', "'").replace('\u201c', '"').replace('\u201d', '"')
    s = s.replace('\u00a0', ' ').replace('\u2013', '-').replace('\u2014', '-')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' *\n *', '\n', s)
    return s.strip().lower()

_CJK_V5 = re.compile(r'[\u3000-\u9fff\uff00-\uffef]')
_tab_ci = {k.strip().lower(): (k, v) for k, v in table.items()}
_tab_super = {}
for _k, _v in table.items():
    _sn = _v5_super_norm(_k)
    if _sn not in _tab_super or _CJK_V5.search(_v):
        _tab_super[_sn] = (_k, _v)

n_reasm = 0
for r in tmp_all:
    raw = r['text']
    if len(re.findall(r'[A-Za-z]', raw)) < 3:
        continue
    clean_raw = raw.replace('\r\n', '\n').replace('\n\r', '\n').replace('\r', '')
    clean_key = clean_raw.replace('\n', '\\n').replace('\t', '\\t')
    # Skip protected 'SPREAD GOLD' (renamed to 'GOLD PAYOUT' in level2)
    if clean_key.strip().upper() == 'SPREAD GOLD':
        continue
    # Skip if exact or TrimEnd already matches table
    if clean_key in table or clean_key.rstrip() in table:
        continue
    # Case A: super_norm matches an existing translated key in table (fixes spaces/quotes/\r/edge-ws)
    sn = _v5_super_norm(clean_raw)
    if sn in _tab_super and _CJK_V5.search(_tab_super[sn][1]):
        # Preserve leading newlines if original starts with leading newlines
        lead_nl = '\\n' * len(re.match(r'\n*', clean_raw).group(0))
        val_a = _tab_super[sn][1]
        if lead_nl and not val_a.startswith(lead_nl):
            val_a = lead_nl + re.sub(r'^(\\n)+', '', val_a)
        ADD[clean_key] = val_a
        if clean_key.rstrip() != clean_key:
            ADD[clean_key.rstrip()] = val_a
        n_reasm += 1
        continue
    # Case B: raw had \r and every non-empty \r-split piece exists in table (A6 + ~109 books/letters!)
    if '\r' in raw:
        parts = [p for p in re.split(r'\r+', raw) if p.strip()]
        if len(parts) >= 2 and all(p.replace('\n', '\\n').strip().lower() in _tab_ci for p in parts):
            zh_pieces = []
            for p in parts:
                pk, pv = _tab_ci[p.replace('\n', '\\n').strip().lower()]
                lead_nl = '\\n' * len(re.match(r'\n*', p).group(0))
                pv_clean = re.sub(r'^(\\n)+', '', pv)
                zh_pieces.append(lead_nl + pv_clean)
            combined = ''.join(zh_pieces)
            ADD[clean_key] = combined
            if clean_key.rstrip() != clean_key:
                ADD[clean_key.rstrip()] = combined
            n_reasm += 1
stats['v5_cr_reassembled'] = n_reasm

# 3. Scrapbook Top 3 Checked Items (A2): cover ALL 66 ItemMapper items for "1. / 2. / 3. <ITEM>"
_ITEM_ZH_EXTRA = {
    'KEY 46': '46号钥匙',
    'KEY 8': '8号钥匙',
    'POWERED ELECTROMAGNET': '电动电磁铁',
    'GEAR WRENCH': '齿轮扳手',
    'MICROCHIP 1': '微芯片 1',
    'MICROCHIP 2': '微芯片 2',
    'MICROCHIP 3': '微芯片 3',
    'LUNCH BOX': '午餐盒',
    'CABINET KEY 1': '柜子钥匙 1',
    'CABINET KEY 2': '柜子钥匙 2',
    'COIN PURSE': '零钱包',
    'SILVER KEY': '银钥匙',
    'SLEDGE HAMMER': '大锤',
    'DETECTOR SHOVEL': '探测铲',
    'METAL DETECTOR': '金属探测器',
}
_ALL_66_ITEMS = [
    'BASEMENT KEY', 'BATTERY PACK', 'BROKEN LEVER', 'BURNING GLASS', 'CAR KEYS',
    'CHRONOGRAPH', 'COIN PURSE', 'COMPASS', 'COUPON BOOK', 'DETECTOR SHOVEL',
    'DOWSING ROD', 'EMERALD BRACELET', 'IVORY DICE', 'JACK HAMMER', 'KEY 46',
    'KEYCARD', 'LOCK PICK KIT', 'LUCKY PURSE', "LUCKY RABBIT'S FOOT", 'MAGNIFYING GLASS',
    'MASTER KEY', 'METAL DETECTOR', 'MOON PENDANT', 'ORNATE COMPASS', 'PICK SOUND AMPLIFIER',
    'POWER HAMMER', 'POWERED ELECTROMAGNET', 'KEY 8', 'RUNNING SHOES', 'SALT SHAKER',
    'SECRET GARDEN KEY', 'SHOVEL', 'SILVER KEY', 'SILVER SPOON', 'SLEDGE HAMMER',
    'SLEEPING MASK', 'TREASURE MAP', 'VAULT KEY 149', 'VAULT KEY 233', 'VAULT KEY 304',
    'VAULT KEY 370', 'WIND-UP KEY', 'UPGRADE DISK', 'STOPWATCH', 'HALL PASS',
    'REPELLENT', 'GEAR WRENCH', 'TELESCOPE', 'WATERING CAN', 'MORNING STAR',
    'TORCH', 'KNIGHTS SHIELD', 'THE AXE', 'MICROCHIP 1', 'MICROCHIP 2',
    'MICROCHIP 3', 'DIARY KEY', 'LUNCH BOX', 'CURSED EFFIGY', 'CABINET KEY 1',
    'CABINET KEY 2', 'PAPER CROWN', 'CROWN', 'ROYAL SCEPTER', 'PRISM KEY',
    'KEY of Aries',
]
n_checked = 0
for _it in _ALL_66_ITEMS:
    _zh = _ITEM_ZH_EXTRA.get(_it)
    if not _zh:
        _hit = _tab_ci.get(_it.lower())
        _zh = _hit[1].strip() if _hit else _it
    for _rank in (1, 2, 3):
        for _case in (_it, _it.upper()):
            ADD[f'{_rank}. {_case}'] = f'{_rank}. {_zh}'
            n_checked += 1
stats['v5_checked_items'] = n_checked

# 4. Explicit v5 fixes: A2-A7, B1-B5, D1, T12, T16 multi-size line-heights
V5_EXPLICIT = {
    # A2 Scrapbook
    'Top 3 Checked Items': '最常寄存物品前三名',
    'Greetings from': '寄自',
    'REDDINGTON_POSTCARD': '<size=15>雷丁顿</size>',

    # A3, A4, A5, A7 Sightseer's Guide
    'INTRODUCTION': '引言',
    'Ilex x meserveae\\n<size=2>A specimen of Holly unique\\nto Reddington’s mountains':
        '蓝冬青 <size=1.8><i>(Ilex × meserveae)</i></size>\\n<size=2>雷丁顿山区\\n独有的一种冬青标本',
    'Featherfall Keep': '落羽堡',
    'Mainway Station Bazaar': '主干道车站集市',
    '\\nIt is still believed by many that Featherfall was built by the first king of Orinda Aries when Reddington was still the capital. However, surfaced documents containing conflicting dates have recently cast some doubt on this long-held legend.':
        '\\n许多人仍然相信，落羽堡是雷丁顿还是首都时由奥林达·艾瑞斯的第一位国王建造的。然而，近来浮出水面的一些文件记载的日期互相矛盾，让这个流传已久的传说受到了一些质疑。',

    # B1 Observatory North Star (+1 金币 centered overlap fix)
    ' North Star\\n<size=4>     gold': ' 北极星\\n<size=4><color=#00000000>.</color><space=10.5>金币',

    # B2 Borrower signature (HandCURSE SDF fsz=50.0 -> smaller + raised to clear row below)
    'M. Lowry': '<size=36><voffset=14>M·洛瑞</voffset></size>',

    # B3 Sightseer's Guide Title Page (no EN remnants, no ornament overlap, fluent byline)
    '<size=6>SIGHTSEER S</size>\\nGUIDE': '<size=6.5><voffset=3.5>雷丁顿</voffset></size>\\n<size=11><voffset=4.0>观光指南</voffset></size>',
    '<size=4>A</size>\\n\\n\\n\\n\\n\\n\\n\\n\\nTO  REDDINGTON': '<color=#00000000>.</color>',
    'a modest account of our town by\\n<size=3>Sir ANDREW DARLE</size>': '本镇简述\\n<size=3>安德鲁·达尔爵士 著</size>',

    # B4 Library Notice Heading + ALL 9 other T16 multi-size <line-height> fixes!
    '                ADDITIONAL\\n <size=19>READING': '<line-height=360%><pos=28.7>延伸\\n<pos=18.3><size=19>阅读',
    ' Each day you will\\nstart with an extra <size=3><b>2  ': '<line-height=250%> 每天开始时你将\\n额外获得 <size=3><b>2  ',
    'ranks and files should be odd?\\n<size=20>7x5\\n7x7\\n3x9\\n9x5': '<line-height=230%>排数和列数应为奇数？\\n<size=20>7x5\\n7x7\\n3x9\\n9x5',
    '\\n<size=13>Keeper</size>  \\n              of <size=8>Tithes': '<line-height=225%>\\n<size=13>什一税</size>  \\n<pos=15.40><size=8>管理人',
    '          the  \\n<size=10>Blessing</size> \\n         <size=3.4> of the': '<line-height=260%>          ……的  \\n<size=10>祝福</size> \\n         <size=3.4>来自',
    '       Mount Holly  \\n<size=13>Roulette</size>  ': '<line-height=310%>       霍利山  \\n<size=13>轮盘</size>  ',
    'DRAFTING\\n<size=3.8>COST': '<line-height=215%>抽选\\n<size=3.8>费用',
    'DRAFTING\\n<size=4.5>COST': '<line-height=275%>抽选\\n<size=4.5>费用',
    '    THE\\n<size=9>AXE': '<line-height=240%>    那把\\n<size=9>斧头',
    'replace fork\\nwith something\\nconnected to\\n<size=14>  10': '<line-height=280%>把岔路\\n换成某个\\n连到\\n<size=14>  10',

    # B5 Library Notice [R] line (exact 142% line-height to align Y with [R] + 15-char line 3 right up to [R])
    'If you wish to read more\\nabout a specific room in\\nyour house, press      to\\npull up the directory.':
        '<line-height=142%>如果你希望进一步了解宅邸中某间\\n特定房间的详细说明，只需在探索\\n宅邸的任何时候，直接按下快捷键<pos=57.2>来\\n打开宅邸名录。',

    # D1 Player-typed input words (keep original English SWANSONG!)
    'SWANSONG': 'SWANSONG（绝唱）',
    'swansong': 'swansong（绝唱）',
    'Swansong': 'Swansong（绝唱）',
    '\\n                        <size=3><b>SWANSONG</b>': '\\n                        <size=3><b>SWANSONG</b>',
    'SWANSONG data has been': 'SWANSONG 的数据已',
    'SWANSONG data has been\\n': 'SWANSONG 的数据已\\n',

    # T12 real untranslated in-game texts from FONTTRACE log
    'press any button above to activate blue': '按上方任意按钮以激活蓝灯',
    'NO TRADE': '无交易',
    'for': '换取',
    'antechamber sealed': '前厅已封闭',
    'PACKING SLIP': '装箱单',
    'K. Thompson': 'K·汤普森',
    '<size=70>44</size> LETTERS\\n    in the message': '<size=70>44</size> 个字母\\n    构成这条信息',
    'Unused Pairings': '未使用的配对',
    'SPIN CYCLE': '甩干模式',
    'SERVICES': '服务项目',
    'WASH & DRY': '洗烘服务',
    'FLUFF & FOLD': '蓬松叠衣',
    'MON': '周一',
    'TUE': '周二',
    'WED': '周三',
    'THU': '周四',
    'FRI': '周五',
    'SAT': '周六',
    'SUN': '周日',
    'THEORIZED': '推测',
    'LEANING TOWARD THIS': '倾向于此',
    'CONNECTION?': '有关联？',
    'Name :  ______________': '姓名：______________',
    'Beyond Luxury': '极尽奢华',
    'Ornate': '华丽雕饰',
    '1 BROKEN LEVER': '1 断裂的拉杆',
    '1 BROKEN LEVER\\n': '1 断裂的拉杆\\n',
    'ELECTRONIC TIMECARD': '电子考勤卡',
    'press [enter] to return to network menu': '按 [Enter] 返回网络菜单',
    '* East Wing': '* 东翼',
    '* Entry': '* 入口',
    '* Estate': '* 庄园',
    '* Exhaust': '* 耗尽',
    '* Experiment': '* 实验',
    '* Floorplan': '* 平面图',
    '* Gems': '* 宝石',
    '* Glossary of Terms': '* 术语词汇表',
    '* Gold (Coins)': '* 金币（硬币）',
    '* Green Room': '* 绿色房间',
    '* Grounds': '* 庭院',
    '* Hallway': '* 走廊',
    '* House': '* 宅邸',
    '* History': '* 历史',
    '* Inventory': '* 物品栏',
    '* Items': '* 物品',
    '* Keys': '* 钥匙',
    '* Keycard Door': '* 门禁卡门',
    '* Locked': '* 上锁',
    '* Luck': '* 幸运',
    '* Tomorrow': '* 明日',
    '* Trunk': '* 行李箱',
    '* Upgrade': '* 升级',
    '* West Path': '* 西侧小径',
    '* West Wing': '* 西翼',
    '<color=#680D0D>FLIGHT OF THE QUEEN</color>\\nMARCH OF THE COUNT\\n<color=#680D0D>FALL OF THE LORD\\nPASSING OF THE BARONS\\nHERRINGS OF THE MAJOR</color>':
        '<color=#680D0D>王后之逃亡</color>\\n伯爵之行军\\n<color=#680D0D>领主之陨落\\n男爵之辞世\\n少校之鲱鱼</color>',
    'RESERVE TANK': '备用储水箱',
    'PUMP 4': '4 号水泵',
    'DEPOSIT BOX             IS': '保险箱             是',
    'Samantha  Hayes': '萨曼莎·海耶斯',
    'FA  815544 - FENN ARIES': 'FA  815544 - 芬恩艾瑞斯',
    'THE KEY DOES': '这把钥匙',
    'NOT FIT': '并不匹配',
    'hold to grab': '按住抓取',
    'gasline valve': '燃气管道阀门',
    # Gemstone Cavern mine note (was \r NONE in TSV)
    'Here is the last of the equipment for the new mine. I don’t think we’re gonna need more than this especially if we’re gonna limit excavation to 2 stones per day. I was told by the engineer that getting greedier than that might risk the structural integrity of the cave walls, so I suppose we’ll have to adhere to his expert opinion, at least for now.\\n\\nWe managed to remove all but one minecart from the old tunnels, two of which were too rusted and worn down to be of any use to us up here, so Dave went ahead and made the call to scrap them. I’m not sure that the foreman is going to be too happy about that but hopefully you can smooth it over.\\n\\nNow, there is still one more cart down there, but it’s locked on a short track and it’s way too difficult to move from the reservoir side. It’s a little bit awkward because it’s blocking the passage, so I suggest someone move it from the other side if they can get over there.\\n\\nThe boss informed us that there are two other ways into the site from that side but I think we’re gonna leave that for someone else to finish up if the old man really wants it done.\\n':
        '这是新矿井最后一批设备。我觉得不会再需要更多了，尤其是如果我们要把每天的开采量限制在 2 块石头的话。工程师告诉我，要是太贪心可能会危及洞壁的结构安全，所以我猜至少眼下还是得听他这位专家的意见。\\n\\n我们已经把旧坑道里除了最后一辆以外的所有矿车都运了出来，其中两辆锈蚀磨损得太严重，在上面根本派不上用场，所以戴夫自作主张决定把它们报废处理。我不确定工头会不会高兴，但希望你能帮忙打个圆场。\\n\\n现在下面还有最后一辆矿车，不过它被锁在一段短轨道上，从蓄水池这边实在太难推动了。它挡住了通道，挺碍事的，所以我建议如果有人能绕到另一边去，最好从那边把它推开。\\n\\n老板告诉我们从那一侧还有另外两条路能进到矿场，不过我觉得如果老爷子真想把这事办完，还是留给别人去收尾吧。\\n',
    # Gardener's Logbook page 2 (was \r NONE/split in TSV)
    'When I first came on the estate in the capacity\\nof the new groundskeeper, I was a little dismayed to\\nfind that my predecessor had kept no notes, no logbook,  and no record of any kind regarding the various gardens and green rooms of the house under his care.\\n\\nAs a result of this improvidence, in the first few months of my post I suffered a number of embarrassing professional blunders that I believe could have been avoided with even a few scraps of imparting wisdom from the previous groundsman.\\n\\nTo that end,  I will make an effort to make some\\nrecord of my dealings on the estate, in as much as it pertains to horticulture and general tomfoolery.\\n\\n                     - Robert Nogula,  Groundskeeper\\n':
        '当我最初以新任园丁的身份来到庄园时，有些沮丧地发现，我的前任对于他照料的庄园内各处花园和绿色房间，竟然没有留下任何笔记、日志或记录。\\n\\n由于这种缺乏远见的疏忽，在我上任后的头几个月里，我犯下了不少令人难堪的职业失误；我相信，哪怕前任园丁只留下片言只语的经验之谈，这些失误本都是可以避免的。\\n\\n为此，我将尽力记录自己在庄园里经手的各项事务——凡是涉及园艺以及种种荒唐趣事的，都会记上一笔。\\n\\n                     ——罗伯特·诺古拉，园丁\\n',
    # Space normalization catches from T14
    'YES         NO': '是         否',
    'Mary': '玛丽',
}
ADD.update(V5_EXPLICIT)
stats['v5_explicit'] = len(V5_EXPLICIT)

# --- v5.1: Full S1 (Main Menu + Prefabs + Mount Holly) & S3 (PlayMaker FSM) additions ---
_HERE_V51 = os.path.dirname(os.path.abspath(__file__))
_v51_path = os.path.join(_HERE_V51, 'v51_translations.json')
n_v51 = 0
if os.path.exists(_v51_path):
    _v51_doc = json.load(open(_v51_path, encoding='utf-8'))
    for _sec, _mp in _v51_doc.items():
        if _sec.startswith('_') or not isinstance(_mp, dict):
            continue
        for _k, _v in _mp.items():
            # Normalize literal \u00A0 in JSON key/value if present
            _k2 = _k.replace('\\u00A0', '\u00a0')
            _v2 = _v.replace('\\u00A0', '\u00a0')
            if _k2 not in table or _k2 in ADD or table.get(_k2) == _k2 or _sec in ('v52_sec10', 'v53_music_sheets'):
                ADD[_k2] = _v2
                n_v51 += 1
stats['v51_explicit'] = n_v51

# --- v5.1: Auto-reassemble all 26 Blackbridge StringTypewriter logs & emails containing \r ---
_tw_path = os.path.join(_HERE_V51, 'v51_typewriter_cr.json')
n_tw = 0
if os.path.exists(_tw_path):
    _tw_list = json.load(open(_tw_path, encoding='utf-8'))
    for _raw in _tw_list:
        _full_esc = _raw.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')
        if _full_esc in table or _full_esc in ADD:
            continue
        _parts = _raw.split('\r')
        _zh_parts = []
        _hit_any = False
        for _p in _parts:
            _ep = _p.replace('\t', '\\t').replace('\n', '\\n')
            if not _p.strip():
                _zh_parts.append(_ep)
                continue
            _zv = table.get(_ep) or table.get(_ep.rstrip())
            if _zv is None and _ep.startswith('\\n'):
                _zv2 = table.get(_ep[2:]) or table.get(_ep[2:].rstrip())
                if _zv2 is not None:
                    _zv = '\\n' + _zv2
            if _zv is not None:
                _zh_parts.append(_zv)
                _hit_any = True
            else:
                # Keep raw date/admin-ID headers (e.g. '01-29-93 - MoorR', '- R') verbatim so login keys remain readable!
                _zh_parts.append(_ep)
        if _hit_any:
            _joined = ''.join(_zh_parts).replace('\\r', '')
            if _CJK_V5.search(_joined):
                ADD[_full_esc] = _joined
                n_tw += 1
stats['v51_typewriter_cr'] = n_tw

n_added = 0
for k, v in sorted(ADD.items()):
    if k not in table:
        n_added += 1
    table[k] = v
stats['added_new'] = n_added
stats['scrapbook_rows'] = n_scrap
stats['parlor_bilingual'] = len(PARLOR_BI)

# --- v6 (2026-12-06): icon-gap layout + corrected translations (tools/v6_fixes.py) ---
sys.path.insert(0, TOOLS)
import v6_fixes
v6_fixes.apply(globals())

# --- v8 (2026-12-07): accepted QA fixes (tools/v8_fixes.py + tools/v8_accept.json) ---
import v8_fixes
v8_fixes.apply(globals())

# --- v14 (2026-12-09): unified book & letter full-page typography + flush anti-tear + ruled drafts ---
import v14_book_layout
v14_book_layout.apply_v14_book_layout(table, stats)

# --- v20 (2026-12-10, Claude): fixes from the user's v6.2 screenshot review (tools/v20_fixes.py) ---
import v20_fixes
v20_fixes.apply_v20(table, stats)

# Write output TSV deterministically
out_path = sys.argv[1]
os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
with open(out_path, 'w', encoding='utf-8', newline='\n') as fh:
    for l in header[:2]:
        fh.write(l + '\n')
    fh.write('\n')
    for e, z in table.items():
        assert '\t' not in e and '\n' not in e and '\r' not in e, f'Bad key: {e!r}'
        assert '\n' not in z and '\r' not in z, f'Bad val for {e!r}: {z!r}'
        fh.write(f'{e}\t{z}\n')

print('BUILD STATS:', stats, 'TOTAL ROWS:', len(table))
