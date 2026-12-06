"""Icon-gap aligner.

Many game texts leave a run of spaces where a separate icon/number object is drawn on top
(e.g. "Each time you collect         , earn ...").  The icon object's position is fixed to the
ENGLISH layout, so the Chinese must put its gaps at exactly the same horizontal positions.

Method (no guessing from screenshots):
  * English widths come from the game's own TMP font assets (glyph advances / pointSize) plus the
    text component's characterSpacing / wordSpacing read from the scene file.
  * Chinese text after each gap is pinned with TMP <pos=Xem> to the exact em position where the
    English text resumes, so it can never slide under the icon.
  * Text before a gap is checked against the gap start using the measured CJK advance (K_CJK em).
    Segments that do not fit are reported for rewording.

Usage: python3 align_icons.py WORKDIR   (writes WORKDIR/zh/zy_icon_align.json, prints a report)
"""
import json, os, re, sys

work = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
F = json.load(open(os.path.join(HERE, '..', 'align', 'font_metrics.json'), encoding='utf-8'))
T = json.load(open(os.path.join(HERE, '..', 'align', 'tmp_texts.json'), encoding='utf-8'))
master = json.load(open(os.path.join(work, 'master.json'), encoding='utf-8'))
fixes_path = os.path.join(work, 'zh', 'zz_trace_fixes.json')
fixes = json.load(open(fixes_path, encoding='utf-8'))
# Use the translation as it is BEFORE icon alignment (master.json is rewritten by build_full with the
# aligned text, which made every second run skip these rows).
import glob as _glob
_base = {}
for _p in sorted(_glob.glob(os.path.join(work, 'zh', '*.json'))):
    if os.path.basename(_p) in ('zzz_icon_align.json', 'zzzz_icon_manual.json'):
        continue
    for _k, _v in json.load(open(_p, encoding='utf-8')).items():
        if _v is not None: _base[_k] = _v
for _e in master:
    if str(_e['id']) in _base: _e['zh'] = _base[str(_e['id'])]

K_CJK = 0.71      # measured CJK advance in em (fallback font) - calibrated on 2 screens
MARGIN = 0.15     # em of air kept before an icon
TAG = re.compile(r'<[^>]+>')
CJK = re.compile(r'[⺀-鿿豈-﫿＀-￯　-〿‘-”…·]')

def yaml_unquote(s):
    s = s.strip()
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
        s = re.sub(r'\\\n\s*', '', s)          # escaped line continuation
        s = re.sub(r'\n\s*\n\s*', '\\\\n', s)  # blank line in folded scalar = newline
        s = re.sub(r'\n\s*', ' ', s)           # folded line break = space
        s = s.replace('\\"', '"')
    elif s.startswith("'") and s.endswith("'"):
        s = s[1:-1].replace("''", "'")
        s = re.sub(r'\n\s*', ' ', s)
    return s

# English text -> list of layout settings seen in the scene
settings = {}
for t in T:
    if not t['font'] or t['font'] not in F:
        continue
    settings.setdefault(yaml_unquote(t['text']), []).append(t)

def adv_en(font, ch, cs, ws):
    f = F[font]
    a = f['adv'].get(str(ord(ch)))
    if a is None:
        a = f['adv'].get('32', f['pointSize'] * 0.25) * 2   # unknown glyph: rough
    return a / f['pointSize'] + cs / 100 + (ws / 100 if ch == ' ' else 0)

def width_en(font, s, cs, ws):
    return sum(adv_en(font, c, cs, ws) for c in TAG.sub('', s))

def width_zh(font, s, cs, ws):
    w = 0.0
    for c in TAG.sub('', s):
        w += (K_CJK + cs / 100) if CJK.match(c) else adv_en(font, c, cs, ws)
    return w

GAP = re.compile(r' {3,}')
# fonts used by UIs that overlay icon/number objects on text gaps
ICON_FONT = re.compile(r'^(Versica SDF|VersicaSerif SDF|Rank Font|1820modern SDF)')
MANUAL = {'1395', '900'} | set(['2045', '2960'])   # laid out by hand from screenshots

def slots(line):
    """split an English line into (segments, gaps[(start,end) char idx]) on runs of >=3 spaces"""
    return [(m.start(), m.end()) for m in GAP.finditer(line)]

def zh_segments(line):
    # existing zh gap markers: runs of >=2 spaces, <space=..>, <pos=..>
    parts = re.split(r'(?: {2,}|<space=[^>]+>|<pos=[^>]+>)+', line)
    return parts

def layout(en, zh, st):
    font, cs, ws, align = st['font'], st['cs'] or 0, st['ws'] or 0, st['align'] or 1
    en_lines, zh_lines = en.split('\\n'), zh.split('\\n')
    if len(en_lines) != len(zh_lines):
        return None, 'line count differs (%d vs %d)' % (len(en_lines), len(zh_lines))
    out, notes = [], []
    for el, zl in zip(en_lines, zh_lines):
        g = slots(el)
        # ignore pure indentation (<=4 leading spaces) and lines without icon gaps
        g = [x for x in g if not (x[0] == 0 and x[1] - x[0] <= 4)]
        if not g:
            out.append(zl); continue
        lead = g[0][0] == 0
        trail = g[-1][1] == len(el)
        zp = zh_segments(zl.strip(' ') if not lead else zl.lstrip(' '))
        if lead and zp and zp[0] == '':
            zp = zp[1:]
        n_expected = len(g) + 1 - (1 if lead else 0) - (1 if trail else 0)
        zp = [p for p in zp if p != ''] if trail else zp
        if len(zp) != n_expected:
            return None, 'gap count differs in line %r' % el
        pos_after = [width_en(font, el[:e], cs, ws) for s, e in g]
        start_of = [width_en(font, el[:s], cs, ws) for s, e in g]
        pieces = []
        for j, seg in enumerate(zp):
            if lead:
                start, ng = pos_after[j], j + 1
            else:
                start, ng = (0.0 if j == 0 else pos_after[j - 1]), j
            if start > 0:
                pieces.append('<pos=%.2fem>' % start)
            w = width_zh(font, seg, cs, ws)
            if ng < len(g) and start + w > start_of[ng] - MARGIN + 1e-6:
                notes.append('TOO LONG %r: ends %.2fem, icon at %.2fem' % (seg, start + w, start_of[ng]))
            pieces.append(seg)
        if align & 2:
            # centred: TMP centres on the last visible glyph. Make the Chinese line's last visible
            # glyph end exactly where the English one does, so the whole line sits at the same x.
            w_vis = width_en(font, el.rstrip(' '), cs, ws)
            line = ''.join(pieces)
            cur = 0.0
            for m in re.finditer(r'<pos=([\d.]+)em>|([^<]+|<[^>]+>)', line):
                if m.group(1): cur = float(m.group(1))
                elif m.group(2) and not m.group(2).startswith('<'): cur += width_zh(font, m.group(2), cs, ws)
            if trail and zp:
                # icon after the text: right-anchor the last segment to the English text end
                want = w_vis - width_zh(font, zp[-1], cs, ws)
                prev = pos_after[-2] if (lead and len(g) >= 2) else (pos_after[len(zp) - 2] if len(zp) >= 2 else 0.0)
                if want >= prev - 1e-6:
                    idx = len(pieces) - 1
                    pieces.insert(idx, '<pos=%.2fem>' % want)
                else:
                    notes.append('TOO LONG centred tail')
            elif cur <= w_vis + 1e-6:
                pieces.append('<pos=%.2fem><alpha=#00>。</alpha>' % (w_vis - K_CJK))
            else:
                notes.append('TOO LONG centred line %.2f > %.2f' % (cur, w_vis))
        out.append(''.join(pieces))
    return '\\n'.join(out), notes

by_en = {e['en']: e for e in master}
new_fix, report = {}, {'ok': [], 'flag': [], 'skip': 0}
for e in master:
    en, zh = e['en'], e.get('zh')
    if not zh or not GAP.search(en.replace('\\n', '|')):
        continue
    sts = [x for x in settings.get(en, []) if ICON_FONT.match(x['font'])]
    if sts and (len(en) > 400 or max(len(x) for x in en.split('\\n')) > 90):
        sts = []
    if not sts or re.search(r'\. \. \.|_{5,}|\\t', en):
        report['skip'] += 1; continue
    # variants must agree on font metrics, else flag
    keyset = {(s['font'], s['cs'], s['ws']) for s in sts}
    st = sts[0]
    res, notes = layout(en, zh, st)
    if res is None:
        report['flag'].append((e['id'], en[:70], notes)); continue
    if len(keyset) > 1:
        notes = list(notes) + ['%d layout variants' % len(keyset)]
    if str(e['id']) in MANUAL:
        continue
    if any(n.startswith('TOO LONG') for n in notes):
        report['flag'].append((e['id'], en[:70], notes))
    else:
        report['ok'].append((e['id'], en[:50], notes))
        # <pos=em> is measured against the CURRENT font size, which the plugin lowers for CJK
        # (Versica: ~0.68x). Positions come from the English layout, so write them in absolute
        # units (1 unit = em x fontSize) that do not depend on that scaling.
        sz = float(st['size'])
        res = re.sub(r'<pos=([\d.]+)em>', lambda m: '<pos=%.2f>' % (float(m.group(1)) * sz), res)
        new_fix[str(e['id'])] = res

json.dump(new_fix, open(os.path.join(work, 'zh', 'zzz_icon_align.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('aligned', len(report['ok']), 'flagged', len(report['flag']), 'no-scene-data', report['skip'])
for f in report['flag']:
    print('FLAG', f[0], repr(f[1]), f[2])
