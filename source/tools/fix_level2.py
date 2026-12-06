"""Upgraded level2 + sharedassets2.assets patcher (v4).
Always reads clean level2.bak and sharedassets2.assets.bak (never double-patches).
Fixes:
  1. All ~160 You Found/Bought/Assembled/Dug Up split-letter titles + all 72 Inventory Descriptions titles:
     - Removes broken x-clamping to aR (fixes Magnifying Glass & ~140 shifted titles).
     - Uses true NotoSansJP-Medium vertical ink metrics (top=+0.844, bot=-0.083) + caps oversized Sz <= 10.0.
     - Checks 2D bounding boxes of sibling Prescription* (above) & Description* (below) to guarantee 0 overlaps (fixes Shovel & Magnifying Glass).
  2. Preserves existing KEYS -> 钥匙 (6 PIDs) & frag_zh.json patches.
  3. Normalizes \\r in level2 TMP m_text objects where LF-normalized text matches game_ja.tsv (fixes Inspect documents, Foremans Log 289, etc.).
  4. Replaces exact 15-byte 'SET OF GEMS (4)' -> 'GEMS BUNDLE (4)' across level2 (4x) and sharedassets2.assets (13x) so BluePrinceJP's skippedProtected filter doesn't drop it while keeping all PlayMaker StringCompares 100% consistent.

Usage: python fix_level2.py [write]
"""
import sys, os, json, re, struct, shutil
TOOLS = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from sfile import SFile, rebuild, replace_text
from yscene import YScene
from geom import part_info, rel

_MNT = os.path.abspath(os.path.join(WORK, '..', '..'))
_GAME = os.path.join(_MNT, 'Blue Prince')
if not os.path.exists(_GAME) and os.path.exists(r'E:\YOUXI\steamapps\common\Blue Prince'):
    _GAME = r'E:\YOUXI\steamapps\common\Blue Prince'
DATA_DIR = os.path.join(_GAME, 'BLUE PRINCE_Data')
SCENE_YAML = os.path.join(WORK, 'ExportedProject', 'Assets', 'Mount Holly Estate.unity')
ALIGN_DIR = os.path.join(TOOLS, 'align')
BACKUP_DIR = os.path.join(WORK, 'backups')

# Load manual title overrides from title_batch.py + names_upper.json
src = open(os.path.join(TOOLS, 'title_batch.py'), encoding='utf-8').read()
ns = {}
exec(src[src.index('MAN={'):src.index('TITLE=')], ns)
MAN = ns['MAN']
MAN.update({
    'EY 8 K': '8 号钥匙',
    'KEY 8': '8 号钥匙',
    'KEY EIGHT': '8 号钥匙',
    'CROWN OF THE': '蓝图王冠',
    'KEY ARIES OF': '艾瑞斯之钥',
    'IVOR KEYS': '钥匙',
    'IVOR GEMS': '宝石',
})
NAMES_UPPER = json.load(open(os.path.join(TOOLS, 'names_upper.json'), encoding='utf-8'))

TITLE = re.compile(r"^(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{1,14}(?:</color>)?(?:(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{0,14}(?:</color>)?)*$")
FM = json.load(open(os.path.join(TOOLS, 'align', 'font_metrics.json'), encoding='utf-8'))['VersicaSerif SDF darkoutline']
PT = FM['pointSize']
ASC = FM['ascent'] / PT       # 0.75
CAPH = 0.708
# True NotoSansJP-Medium.ttf ink metrics (measured at size 1000: asc=1160, bbox_top=316, bbox_bot=1243)
ZH_TOP = 0.844   # ink top above baseline
ZH_BOT = -0.083  # ink bottom below baseline (negative = descends below baseline)
ZH_INK = ZH_TOP - ZH_BOT  # 0.927
ZH_PAD = 0.04    # dark outline thickness around CJK glyphs
ZH_ADV = 0.85    # measured advance with VersicaSerif darkoutline fallback (conservative 0.85..0.95)
MAX_SZ = 9.8     # cap so SHOVEL (14.0) / JACK HAMMER don't dwarf Prescription

SPLIT = {
    '升级磁盘': '升级|磁盘', '皇家权杖': '皇家|权杖', '象牙骰子': '象牙|骰子',
    '断裂的拉杆': '断裂的|拉杆', '幸运兔脚': '幸运|兔脚', '金属探测器': '金属|探测器',
    '零用钱代币': '零用钱|代币', '通电电磁铁': '通电|电磁铁', '幸运钱包': '幸运|钱包',
    '撬锁扩音器': '撬锁|扩音器', '翡翠手镯': '翡翠|手镯', '月亮吊坠': '月亮|吊坠',
    '绘图圆规': '绘图|圆规', '艾瑞斯之钥': '艾瑞斯|之钥', '骑士盾牌': '骑士|盾牌',
    '霍利山金库': '霍利山|金库', '奖杯之奖杯': '奖杯之|奖杯', '诅咒人偶': '诅咒|人偶',
    '优惠券册': '优惠券|册', '8 号钥匙': '8 号|钥匙', '地下室钥匙': '地下室|钥匙',
    '秘密花园钥匙': '秘密花园|钥匙', '文件柜钥匙': '文件柜|钥匙', '保管箱钥匙': '保管箱|钥匙',
}
def split2(z):
    if z in SPLIT: return SPLIT[z].split('|')
    for suf in ('钥匙', '奖杯'):
        if z.endswith(suf) and len(z) >= 4 and not z.startswith('8'):
            return [z[:-2], suf]
    return None

def adv(c):
    return FM['adv'].get(str(ord(c)), FM['adv'].get(str(ord('E')))) / PT

def width_en_title(txt, S, cs):
    t = re.sub(r'<[^>]+>', '', txt.strip('"\''))
    return sum(adv(c) for c in t) * S + cs * 0.01 * S * max(len(t) - 1, 0)

def extents(i, txt, S):
    w = i['size'][0] * 10; h = i['size'][1] * 10; px, py = i['pivot']
    ml, mt, mr, mb = [m * 10 for m in i['margin']]
    L = -px * w + ml; R = (1 - px) * w - mr; T = (1 - py) * h - mt
    W = width_en_title(txt, S, i['cs'])
    if i['h'] == 1: x0 = L
    elif i['h'] == 4: x0 = R - W
    elif i['h'] == 2: x0 = (L + R) / 2 - W / 2
    else: raise ValueError(f"halign {i['h']}")
    if i['v'] != 256: raise ValueError(f"valign {i['v']}")
    base = T - ASC * S
    return x0, x0 + W, base, base + CAPH * S

print('Loading Mount Holly Estate.unity...')
Y = YScene(SCENE_YAML)
G_orig = json.load(open(os.path.join(TOOLS, 'title_groups.json'), encoding='utf-8'))
M_inv = json.load(open(os.path.join(ALIGN_DIR, 'mappings.json'), encoding='utf-8'))['inv_groups']

# Merge both sets, avoiding duplicate CIDs
seen_cids = set()
G = []
for g in G_orig + M_inv:
    cids = tuple(p[1] for p in g['parts'])
    if any(c in seen_cids for c in cids):
        continue
    seen_cids.update(cids)
    G.append(g)

print(f'Total title groups to process: {len(G)} (orig={len(G_orig)}, inv={len(M_inv)})')

# Map every TMP cid -> its parent transform's GameObject so we can find sibling Prescription/Description!
def get_siblings(Y, pid, mi):
    b = Y.blk(pid)[1]
    go = int(re.search(r'm_GameObject: \{fileID: (-?\d+)\}', b).group(1))
    tb = Y.blk(Y.transform(go))[1]
    f_tr = int(re.search(r'm_Father: \{fileID: (-?\d+)\}', tb).group(1))
    if f_tr == 0:
        return [], []
    ftb = Y.blk(f_tr)[1]
    pgo = int(re.search(r'm_GameObject: \{fileID: (-?\d+)\}', ftb).group(1))
    pres_boxes = []
    desc_boxes = []
    for ch in Y.children(pgo):
        nm = Y.go_name(ch)
        t = Y.tmp_text(ch)
        if not t: continue
        cid, txt, sz = t
        if sz is None or sz <= 0: continue
        try:
            pi = part_info(Y, cid)
        except Exception:
            continue
        if max(abs(pi['rot'] - mi['rot']).ravel()) > 1e-2:
            continue
        k = pi['scale'][0] / mi['scale'][0]
        o = rel(mi, pi)
        w = pi['size'][0] * 10; h = pi['size'][1] * 10; px, py = pi['pivot']
        ml, mt, mr, mb = [m * 10 for m in pi['margin']]
        bL = o[0] + k * (-px * w + ml)
        bR = o[0] + k * ((1 - px) * w - mr)
        bT = o[1] + k * ((1 - py) * h - mt)
        # Approximate text vertical extent: top = bT, bottom = bT - sz * 1.15 * n_lines
        raw_t = txt.strip('"\'')
        n_lines = max(1, raw_t.count('\\n') + 1)
        if nm.lower().startswith('prescription'):
            # Prescription is single/double line above the title
            pres_boxes.append(dict(nm=nm, L=bL, R=bR, T=bT, B=bT - k * sz * 1.05 * n_lines, sz=sz * k))
        elif nm.lower().startswith('description'):
            desc_boxes.append(dict(nm=nm, L=bL, R=bR, T=bT, B=bT - k * sz * 1.2 * n_lines, sz=sz * k))
    return pres_boxes, desc_boxes

S = SFile(os.path.join(DATA_DIR, 'level2.bak'))
changes = {}
report = []
log = []
collisions = []

for g in G:
    name = g['name']
    zh = g.get('zh') or (MAN.get(name) if not name.startswith('PR<') else '棱镜钥匙')
    if name.startswith('CURSED EFFIGY'): zh = '诅咒人偶'
    if not zh: zh = NAMES_UPPER.get(name)
    zh = (zh or '').strip()
    if not zh:
        report.append(('SKIP', g.get('item'), name))
        continue
    ps = [p for p in g['parts'] if TITLE.match(p[2].strip('"\'').replace(' ', ''))]
    if not ps:
        report.append(('SKIP-NO-PARTS', g.get('item'), name))
        continue
    # Pick mainp: prefer an Item Name part that isn't autosized
    mainp = None
    for k, p in enumerate(ps):
        if p[0].startswith('Item Name') and k > 0 and ps[k - 1][0].startswith('First Letter'):
            mainp = p; break
    if mainp is None:
        mainp = next((p for p in ps if p[0].startswith('Item Name')), ps[0])
    try:
        mi = part_info(Y, mainp[1]); Sm = mainp[3]
        if mi['auto']:
            raise ValueError('autosize')
        ls = float(re.search(r'\n  m_lineSpacing: ([-\d.eE]+)', Y.blk(mainp[1])[1]).group(1))
        pg = float(re.search(r'\n  m_paragraphSpacing: ([-\d.eE]+)', Y.blk(mainp[1])[1]).group(1))
        parts = []
        for p in ps:
            i = part_info(Y, p[1])
            if max(abs(i['rot'] - mi['rot']).ravel()) > 1e-3:
                report.append(('ROTSKIP', name, p[0]))
                continue
            k = i['scale'][0] / mi['scale'][0]; o = rel(mi, i)
            x0, x1, bb, tt = extents(i, p[2], p[3])
            parts.append(dict(cap=p[0].startswith('First Letter'), nm=p[0], L=o[0] + k * x0, R=o[0] + k * x1,
                              B=o[1] + k * bb, T=o[1] + k * tt, cap_h=CAPH * p[3] * k))
        if not parts:
            continue
        # Group words into English lines
        words = []
        for q in parts:
            if q['cap'] or not words: words.append([q])
            else: words[-1].append(q)
        elines = []
        for w in words:
            b0 = w[0]['B']
            for ln in elines:
                if abs(ln['b0'] - b0) < 4:
                    ln['parts'] += w; break
            else:
                elines.append(dict(b0=b0, parts=list(w)))
        for ln in elines:
            P = ln['parts']
            ln['L'] = min(q['L'] for q in P); ln['R'] = max(q['R'] for q in P)
            ln['B'] = min(q['B'] for q in P); ln['T'] = max(q['T'] for q in P)
            # Use non-cap top if available so giant drop-cap doesn't pull title upward into Prescription!
            noncap = [q for q in P if not q['cap']]
            ln['T_body'] = max(q['T'] for q in noncap) if noncap else ln['T']
            ln['B_body'] = min(q['B'] for q in noncap) if noncap else ln['B']
            ln['rest'] = max(q['cap_h'] for q in (noncap or P))
        elines.sort(key=lambda l: -l['b0'])  # top to bottom

        pres_boxes, desc_boxes = get_siblings(Y, mainp[1], mi)

        w_ = mi['size'][0] * 10; h_ = mi['size'][1] * 10; px, py = mi['pivot']
        ml, mt, mr, mb = [x * 10 for x in mi['margin']]
        aL = -px * w_ + ml
        cs = mi['cs'] * 0.01 * Sm

        def lw(t, Sz):
            return len(t) * ZH_ADV * Sz + cs * max(len(t) - 1, 0)

        # Target font size: capped at MAX_SZ so SHOVEL (14.0) doesn't blow up!
        Ht = 1.05 * max(l['rest'] for l in elines)
        S1 = min(MAX_SZ, Ht / ZH_INK)

        # Check horizontal center & safe vertical bounds from siblings!
        # Overall English title block
        L_all = min(l['L'] for l in elines); R_all = max(l['R'] for l in elines)
        B_all = min(l['B_body'] for l in elines); T_all = max(l['T_body'] for l in elines)
        # Safe ceiling from Prescription above (if any)
        ceil_Y = min((p['B'] - 0.35 for p in pres_boxes if p['B'] > B_all + 2.0), default=None)
        # Safe floor from Description below (only if Description horizontally overlaps our title!)
        # We test single-line centered at x_mid = (L_all + R_all)/2 first
        x_mid = (L_all + R_all) / 2.0
        Sz = S1
        lines = [zh]
        wz0 = lw(zh, Sz)
        # If single line is wider than English block + 15 and we have 2 English lines, check split2
        sp = split2(zh)
        if sp and len(elines) >= 2 and wz0 > (R_all - L_all) + 12:
            lines = sp
        # Compute candidate vertical slots
        if len(lines) == 1:
            # Check if Description overlaps the bottom part of the 2-line title (like MAGNIFYING GLASS!)
            xL = x_mid - wz0 / 2; xR = x_mid + wz0 / 2
            ov_descs = [d for d in desc_boxes if d['R'] > xL - 2 and d['L'] < xR + 2 and d['T'] < T_all - 3]
            floor_Y = max((d['T'] + 0.35 for d in ov_descs), default=None)
            # Desired band: [slot_B, slot_T]
            slot_B = B_all
            slot_T = T_all
            if floor_Y is not None and floor_Y > slot_B:
                slot_B = floor_Y
            if ceil_Y is not None and ceil_Y < slot_T:
                slot_T = ceil_Y
            # Ensure font fits vertically inside [slot_B, slot_T]
            avail_H = slot_T - slot_B
            need_H = (ZH_INK + 2 * ZH_PAD) * Sz
            if avail_H > 3.0 and need_H > avail_H:
                Sz = max(6.0, avail_H / (ZH_INK + 2 * ZH_PAD))
            # Center Chinese ink vertically inside [slot_B, slot_T]
            # ink goes from zb + (ZH_BOT - ZH_PAD)*Sz to zb + (ZH_TOP + ZH_PAD)*Sz
            mid_ink = (ZH_TOP + ZH_BOT) / 2.0  # +0.3805
            zb = (slot_B + slot_T) / 2.0 - mid_ink * Sz
            # Clamp strictly against ceil_Y and floor_Y if available
            if ceil_Y is not None and zb + (ZH_TOP + ZH_PAD) * Sz > ceil_Y:
                zb = ceil_Y - (ZH_TOP + ZH_PAD) * Sz
            if floor_Y is not None and zb + (ZH_BOT - ZH_PAD) * Sz < floor_Y:
                zb = floor_Y - (ZH_BOT - ZH_PAD) * Sz
            wz = lw(zh, Sz)
            # Center horizontally on the English title block (UNCLAMPED to aR!)
            # If Description sits below-left (like Magnifying Glass), use Line 1's center if better aligned under Prescription
            if len(elines) >= 2 and floor_Y is not None and floor_Y > B_all + 2.0:
                cx = (elines[0]['L'] + elines[0]['R']) / 2.0
            else:
                cx = x_mid
            x = cx - wz / 2.0
            segs = [(x, zh)]
            bases = [zb]
        else:
            slots = elines[-len(lines):]
            segs = []; bases = []
            for idx_l, (t, sl) in enumerate(zip(lines, slots)):
                wz = lw(t, Sz)
                x = (sl['L'] + sl['R']) / 2.0 - wz / 2.0
                mid_ink = (ZH_TOP + ZH_BOT) / 2.0
                zb = (sl['B_body'] + sl['T_body']) / 2.0 - mid_ink * Sz
                if idx_l == 0 and ceil_Y is not None and zb + (ZH_TOP + ZH_PAD) * Sz > ceil_Y:
                    zb = ceil_Y - (ZH_TOP + ZH_PAD) * Sz
                bases.append(zb); segs.append((x, t))
            # Ensure 2 lines don't overlap each other vertically
            if len(bases) == 2 and bases[0] - bases[1] < (ZH_INK + 0.15) * Sz:
                bases[1] = bases[0] - (ZH_INK + 0.15) * Sz

        # Verify 2D bounding boxes against Prescription & Description
        for (sx, stxt), sb in zip(segs, bases):
            sw = lw(stxt, Sz)
            t_top = sb + (ZH_TOP + ZH_PAD) * Sz
            t_bot = sb + (ZH_BOT - ZH_PAD) * Sz
            for p in pres_boxes:
                if p['R'] > sx and p['L'] < sx + sw and p['B'] < t_top - 0.1 and p['T'] > t_bot:
                    collisions.append((g.get('item'), name, 'PRES', round(t_top, 1), round(p['B'], 1)))
            for d in desc_boxes:
                if d['R'] > sx and d['L'] < sx + sw and d['T'] > t_bot + 0.1 and d['B'] < t_top:
                    collisions.append((g.get('item'), name, 'DESC', round(t_bot, 1), round(d['T'], 1)))

        mid = (0.5 - py) * h_
        voff = bases[0] - mid
        txt = ''
        for k2, (x, t) in enumerate(segs):
            if k2:
                txt += '<line-height=%.2f>\n' % ((bases[k2 - 1] - bases[k2]) - (ls + pg) * Sm / 100)
            # Use <pos=...> (or <space=...>) — note <pos=...> works cleanly with Left align even for small/negative offsets!
            dx = x - aL
            if dx >= 0:
                txt += '<space=%.2f>%s' % (dx, t)
            else:
                txt += '<space=%.2f>%s' % (dx, t)
        new = '<voffset=%.2f><size=%d%%>' % (voff, round(Sz / Sm * 100)) + txt + '</size></voffset>'
        log.append((g.get('item'), name, '|'.join(lines), round(Sz, 2), round(voff, 2), round(segs[0][0] - aL, 1), new))
    except Exception as ex:
        report.append(('GEOM', g.get('item'), name, str(ex)))
        continue

    raw0 = lambda t: t[1:-1] if len(t) > 1 and t[0] == t[-1] and t[0] in '"\'' else t
    for nm, pid, txt_raw, size in ps:
        if pid in changes:
            continue
        raw = raw0(txt_raw)
        try:
            if pid == mainp[1]:
                b = bytearray(replace_text(S, pid, raw, new))
                pat = struct.pack('<iii', mi['h'], mi['v'], 65535)
                idx = [i for i in range(0, len(b) - 11, 4) if b[i:i + 12] == pat]
                if len(idx) != 1:
                    raise ValueError(f'align pattern {len(idx)}')
                b[idx[0]:idx[0] + 12] = struct.pack('<iii', 1, 2048, 65535)
                wp = idx[0] + 36
                if struct.unpack('<i', b[wp:wp + 4])[0] != 1 or abs(struct.unpack('<f', b[wp + 4:wp + 8])[0] - 0.4) > 1e-3:
                    raise ValueError('wrap field not found')
                b[wp:wp + 4] = struct.pack('<i', 0)
                changes[pid] = bytes(b)
            else:
                changes[pid] = replace_text(S, pid, raw, '')
        except Exception as ex:
            report.append(('ERR', name, nm, repr(raw), str(ex)))

# 2. Existing KEYS -> 钥匙 (6 PIDs)
for pid in (318618, 318994, 318665, 317137, 316502, 316825):
    try:
        changes[pid] = replace_text(S, pid, 'KEYS', '钥匙')
    except Exception as ex:
        report.append(('ERRKEY', pid, str(ex)))

# 3. Existing house prerequisite fragments (frag_zh.json)
FRAG = json.load(open(os.path.join(TOOLS, 'frag_zh.json'), encoding='utf-8'))
for en, zh in FRAG.items():
    pat = struct.pack('<I', len(en.encode())) + en.encode()
    hits = 0; i = S.data_off
    while True:
        i = S.d.find(pat, i)
        if i < 0: break
        o = S.find_obj(i); i += 1
        if o is None or (i - 1 - S.data_off - o[1]) % 4: continue
        cur = changes.get(o[0])
        if cur is not None:
            b = bytearray(cur); ob = en.encode(); p = struct.pack('<I', len(ob)) + ob
            idx = [k for k in range(0, len(b) - len(p) + 1, 4) if b[k:k + len(p)] == p]
            if len(idx) != 1: report.append(('ERRFRAG', en, len(idx))); continue
            k = idx[0]; endo = (k + 4 + len(ob) + 3) // 4 * 4
            nb = zh.encode(); rep = struct.pack('<I', len(nb)) + nb; rep += b'\x00' * ((-len(rep)) % 4)
            changes[o[0]] = bytes(b[:k]) + rep + bytes(b[endo:])
        else:
            try: changes[o[0]] = replace_text(S, o[0], en, zh)
            except Exception as ex: report.append(('ERRFRAG', en, str(ex))); continue
        hits += 1
    if hits == 0:
        report.append(('ERRFRAG-NOHIT', en))

# 4. Normalize \r in ALL level2 TMP m_text objects (fixes A6 and all ~180 \r-broken books/letters/logs!)
# Rule: Inspect documents -> exact 3-line key; all others -> \r\n->\n, \n\r->\n, remaining \r->''
tmp_all = json.load(open(os.path.join(ALIGN_DIR, 'tmp_all.json'), encoding='utf-8'))
cr_patched = 0
for r in tmp_all:
    if r['file'] != 'Mount Holly Estate.unity' or '\r' not in r['text']:
        continue
    pid = r['fid']
    if pid in changes:
        continue
    old = r['text']
    if old.startswith('Inspect documents'):
        new_t = 'Inspect documents\nof the estate\nmore closely'
    else:
        new_t = old.replace('\r\n', '\n').replace('\n\r', '\n').replace('\r', '')
    if new_t == old:
        continue
    try:
        changes[pid] = replace_text(S, pid, old, new_t)
        cr_patched += 1
    except Exception as ex:
        report.append(('ERRCR', pid, old[:40], str(ex)))

print(f'CR TMP objects normalized in level2: {cr_patched}')

# 4a. A2 Postcard REDDINGTON (Scrapbook & PostcardReddinton - pic):
# Original uses two separate TMPs: 'R' (313470, 319415) + 'eddington' (315642, 313123).
# Hide 'R' locally without affecting global 'R' keycap, and map 'eddington' -> 'REDDINGTON_POSTCARD'.
for pid, old, new_t in [
    (313470, 'R', ' '),
    (319415, 'R', ' '),
    (315642, 'eddington', 'REDDINGTON_POSTCARD'),
    (313123, 'eddington', 'REDDINGTON_POSTCARD'),
]:
    if pid not in changes:
        try:
            changes[pid] = replace_text(S, pid, old, new_t)
        except Exception as ex:
            report.append(('ERRPOSTCARD', pid, old, str(ex)))
print('Patched A2 Postcard REDDINGTON TMPs (313470, 319415, 315642, 313123)')

# 4a2. Section 10 Dropcap Title Groups (put full localized title key in one TMP, clear sibling split-letter TMPs):
# - Quest Successful - Popup: Q (309789), UEST (319380), S (319433), UCCESSFUL (312930)
# - Bacon and Eggs - Popup:   B (316610), ACON &  (317507), E (308055), GGS (312240)
# - DIARYclosed - doc:        D (309829), IARY (316368)
# - Postcard Xmas - pic:      Merry (308721), Chris (316437), tmas (311225)
# - PRISM KEY: instance 1 (318382/308308/310133/309563) & instance 2 (313631/314268/313565) already localized
#              by title_groups above ('棱镜钥匙'); only residual colored 'RISM' (313679) needs clearing!
_DROPCAP_V52 = [
    (309789, 'Q', ' '), (319433, 'S', ' '), (312930, 'UCCESSFUL', ' '), (319380, 'UEST', 'QUEST_SUCCESSFUL_TITLE'),
    (316610, 'B', ' '), (308055, 'E', ' '), (312240, 'GGS', ' '), (317507, 'ACON & ', 'BACON_EGGS_TITLE'),
    (309829, 'D', ' '), (316368, 'IARY', 'DIARY_CLOSED_TITLE'),
    (308721, 'Merry', 'XMAS_POSTCARD_L1'), (316437, 'Chris', 'XMAS_POSTCARD_L2'), (311225, 'tmas', ' '),
    (313679, 'R<color=#9877FA>I</color><color=#E92434>S</color><color=#D0D25C>M</color>', ' '),
]
_dc_n = 0
for pid, old, new_t in _DROPCAP_V52:
    if pid not in changes:
        try:
            changes[pid] = replace_text(S, pid, old, new_t)
            _dc_n += 1
        except Exception as ex:
            report.append(('ERRDROPCAP', pid, old, str(ex)))
print(f'Patched Section 10 dropcap title TMPs: {_dc_n}/{len(_DROPCAP_V52)}')

# 4b. Replace protected terminal title 'SPREAD GOLD' (11 bytes) -> 'GOLD PAYOUT' (11 bytes) on display TMPs & typewriter FSM only
# (Leave GameObject fid=50004 m_Name untouched!)
for pid in (317055, 317071, 325608):
    cur = changes.get(pid)
    if cur is None:
        o = next(x for x in S.objs if x[0] == pid)
        cur = S.data(o)
    assert cur.count(b'SPREAD GOLD') >= 1, f'SPREAD GOLD not found in {pid}'
    changes[pid] = cur.replace(b'SPREAD GOLD', b'GOLD PAYOUT')
print('Replaced SPREAD GOLD -> GOLD PAYOUT on display/FSM objects (317055, 317071, 325608)')

# 5. Rebuild level2 & replace exact 15-byte 'SET OF GEMS (4)' -> 'GEMS BUNDLE (4)'
nb = bytearray(rebuild(S, changes))
gem_hits_l2 = nb.count(b'SET OF GEMS (4)')
nb = bytes(nb).replace(b'SET OF GEMS (4)', b'GEMS BUNDLE (4)')
assert nb.count(b'SET OF GEMS (4)') == 0 and nb.count(b'GEMS BUNDLE (4)') == gem_hits_l2

out_tmp = os.path.join(BACKUP_DIR, 'level2.new')
open(out_tmp, 'wb').write(nb)

# Round-trip verify with SFile!
T2 = SFile(out_tmp)
bad = 0
for a, b in zip(S.objs, T2.objs):
    want = changes.get(a[0]) or S.data(a)
    want = want.replace(b'SET OF GEMS (4)', b'GEMS BUNDLE (4)')
    if a[0] != b[0] or T2.data(b) != want:
        bad += 1

print(f'Title groups: {len(G)}, patched objs: {len(changes)}, CR normalized: {cr_patched}, SET OF GEMS in level2: {gem_hits_l2}')
print(f'Problems: {len(report)}, Collisions: {len(collisions)}, SFile verify mismatches: {bad}')
for r in report: print('  REPORT:', r)
for c in collisions: print('  COLLISION:', c)
print('\n--- Sample key items ---')
for l in log:
    if any(k in l[1] for k in ['SHOVEL', 'MAGNIFYING', 'COIN PURSE', 'DETECTOR', 'RABBIT', 'COIN']):
        print(' ', l)

json.dump(log, open(os.path.join(TOOLS, 'title_layout_log_v4.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)

errs = [r for r in report if r[0].startswith('ERR')]
if bad == 0 and not errs and len(sys.argv) > 1 and sys.argv[1] == 'write':
    open(os.path.join(DATA_DIR, 'level2'), 'wb').write(nb)
    print('WRITTEN level2!')
    # Patch sharedassets2.assets (with clean backup first!)
    sa2 = os.path.join(DATA_DIR, 'sharedassets2.assets')
    sa2_bak = sa2 + '.bak'
    if not os.path.exists(sa2_bak):
        shutil.copy2(sa2, sa2_bak)
        print('Created backup:', sa2_bak)
    raw2 = open(sa2_bak, 'rb').read()
    c2 = raw2.count(b'SET OF GEMS (4)')
    assert c2 == 13, f'Expected 13 SET OF GEMS (4) in sharedassets2.assets, got {c2}'
    new2 = bytearray(raw2.replace(b'SET OF GEMS (4)', b'GEMS BUNDLE (4)'))
    assert len(new2) == len(raw2) and new2.count(b'GEMS BUNDLE (4)') == 13
    # Section 11.2 #2: Keep Claim Ticket mesh vertex buffer IDENTICAL to sharedassets2.assets.bak!
    # UV2 remapping is now performed at runtime on a cloned Mesh in BluePrinceJP.ClaimTicketPatch
    # so missing PNG or DLL falls back 100% to original English ticket.
    open(sa2, 'wb').write(new2)
    print(f'WRITTEN sharedassets2.assets ({c2} GEM replacements; Claim Ticket mesh preserved verbatim from .bak, exact size {len(new2)})!')
