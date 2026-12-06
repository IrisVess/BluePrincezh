r"""T27 icon-gap layout check (v6, 2026-12-06: 洒水壶/容量有限/洗衣房/漫步设置/计时表/银汤匙/晚餐 ...).

English text leaves a run of spaces where a separate icon object is drawn. The Chinese must
  * not draw glyphs inside that gap (overlap), and
  * end right at the icon when it is the text that leads into the icon (no hole), and
  * for rows whose icons were measured in the scene (tools/v6_fixes.py REL/STROLL), be laid out with
    <pos> against those slots instead of copying the English spaces.
Metrics come from tools/fix_tsv.py (same width model the builder uses).
"""
import os, re, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(HERE)
TOOLS = os.path.join(WORK, 'tools')


def _load_builder_metrics():
    src = open(os.path.join(TOOLS, 'fix_tsv.py'), encoding='utf-8').read()
    head = src.split('stats = {}')[0]
    g = {'__file__': os.path.join(TOOLS, 'fix_tsv.py')}
    exec(compile(head, 'fix_tsv_head', 'exec'), g)
    hand_src = src[src.index('HAND = {}'):src.index("stats['hand_overrides']")]
    hg = dict(g)
    hg['table'] = {}
    try:
        exec(compile(hand_src, 'fix_tsv_hand', 'exec'), hg)
        hand = set(hg.get('HAND', {}).keys())
    except Exception:
        hand = set()
    return g, hand


def _segments(c, st, zl):
    """Visible Chinese runs on one line as (start, end) in unitless x, following <pos> jumps."""
    x = 0.0
    out = []
    cur = None
    for m in re.finditer(r'<pos=([\d.]+)>|<color=#00000000>.</color>|(<[^>]+>)|([^<])', zl):
        if m.group(1):
            x = float(m.group(1)); cur = None; continue
        if m.group(0).startswith('<color=#00000000>'):
            x += 0.25 * st['size']; cur = None; continue
        if m.group(2):
            continue
        ch = m.group(3)
        # width of this char in the current <size> context
        pre = zl[:m.start()]
        scale_tag = ''
        depth = []
        for t in re.finditer(r'<size=([\d.]+)>|</size>', pre):
            if t.group(1): depth.append(t.group(1))
            elif depth: depth.pop()
        if depth: scale_tag = f'<size={depth[-1]}>'
        w = c.zh_w(st, scale_tag + ch)
        if ch.strip():
            if cur is None:
                cur = [x, x + w]; out.append(cur)
            else:
                cur[1] = x + w
        elif ch == ' ' and zl[m.start():m.start() + 3] == '   ':
            cur = None
        x += w
    return out


def check(T):
    g, hand = _load_builder_metrics()
    sys.path.insert(0, TOOLS)
    import v6_fixes
    c = v6_fixes.Ctx(g)
    hits = []
    measured = {}
    measured.update(v6_fixes.REL)
    measured.update(v6_fixes.STROLL)
    # 1. measured rows: every icon line must use <pos> layout and keep glyphs out of the icon slots
    for k, lines in measured.items():
        z = T.get(k)
        if z is None:
            continue
        zl_ = z.split('\\n')
        for li, spec in enumerate(lines):
            if not isinstance(spec, list):
                continue
            if li >= len(zl_) or '<pos=' not in zl_[li]:
                hits.append((k, f'line {li}: icon line not laid out with <pos> (spaces copied from English)'))
                continue
            st = c.by.get(k, c.by.get(k + '\\t\\t', [None]))[0]
            segs = _segments(c, st, zl_[li])
            width = max(b for a, b in segs) if segs else 0
            m = re.search(r'<pos=([\d.]+)><color=#00000000>.</color>$', zl_[li])
            if m:
                width = float(m.group(1)) + 0.25 * st['size']
            half = width / 2
            for a, b in segs:
                for gs, ge in _slots(spec, c, st):
                    if b - half > gs + 0.3 and a - half < ge - 0.3:
                        hits.append((k, f'line {li}: Chinese [{a-half:.1f},{b-half:.1f}] overlaps icon slot [{gs:.1f},{ge:.1f}]'))
    # 2. every other <pos> row: no glyph inside an English icon gap, no hole before the icon it leads into
    for k, z in T.items():
        if '<pos=' not in z or k in measured or k in hand or k not in c.by or v6_fixes.SNAP_SKIP.match(k):
            continue
        st = c.by[k][0]
        el_ = k.split('\\n'); zl_ = z.split('\\n')
        if len(el_) != len(zl_):
            continue
        for li, (el, zl) in enumerate(zip(el_, zl_)):
            if '<pos=' not in zl:
                continue
            gaps = [gp for gp in c.icon_gaps(st, el, trailing=True) if v6_fixes._is_icon_gap(gp)]
            if not gaps:
                continue
            segs = _segments(c, st, zl)
            if not segs:
                continue
            for gs, ge, _, _ in gaps:
                for a, b in segs:
                    if b > gs + 0.35 * st['size'] and a < ge - 0.35 * st['size']:
                        hits.append((k, f'line {li}: Chinese [{a:.1f},{b:.1f}] drawn inside icon gap [{gs:.1f},{ge:.1f}]'))
            # hole: the first text run must end at the first icon when nothing else sits before it
            gs0 = gaps[0][0]
            before = [s for s in segs if s[1] <= gs0 + 0.3]
            if before and len(before) == len([s for s in segs if s[0] < gs0]):
                end = max(b for a, b in before)
                if gs0 - end > 0.8 * st['size'] * 0.6 and min(a for a, b in before) < gs0 - end:
                    hits.append((k, f'line {li}: hole of {gs0 - end:.1f} between Chinese text (ends {end:.1f}) and icon at {gs0:.1f}'))
    return hits


def _slots(spec, c, st):
    """Icon slot intervals implied by a REL line spec: the space between consecutive placed items."""
    placed = []
    for it in spec:
        w = c.zh_w(st, it[-1])
        if it[0] == 'R':
            a = it[1] - w
        elif it[0] == 'L':
            a = it[1]
        else:
            a = (it[1] + it[2]) / 2 - w / 2
        placed.append((a, a + w))
    return [(b0 + 0.5, a1 - 0.5) for (a0, b0), (a1, b1) in zip(placed, placed[1:]) if a1 - b0 > 2.0]
