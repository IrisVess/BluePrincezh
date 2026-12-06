"""Post-process built game_ja.tsv:
 - terminal strings (full/terminal_set.json): strip indentation spaces (terminal font has
   negative char spacing so spaces pull text left), compress line height on menus so the
   selection arrow lines up, and add typewriter prefix rows so typing shows Chinese.
 - strings in fonts whose CJK fallback collapses line spacing get an explicit line-height.
Usage: python3 -I postprocess.py <workdir> <outdir>
"""
import json, re, sys, os, math
from collections import defaultdict

work, out = sys.argv[1], sys.argv[2]
tsv = os.path.join(out, 'game_ja.tsv')
lines = open(tsv, encoding='utf-8').read().split('\n')
head = [l for l in lines if l.startswith('#') or not l]
rows = [l.split('\t', 1) for l in lines if l and not l.startswith('#')]
table = {e: z for e, z in rows}
S = json.load(open(os.path.join(work, 'terminal_set.json'), encoding='utf-8'))
cfg = json.load(open(os.path.join(work, 'layout_rules.json'), encoding='utf-8'))
MENU_LH = cfg['menu_line_height']
EXCLUDE = set(cfg.get('terminal_exclude', []))

def unesc(s): return s.replace('\\n', '\n').replace('\\t', '\t')
def esc(s): return s.replace('\n', '\\n').replace('\t', '\\t')

def is_menu(e):
    segs = [s for s in e.split('\\n') if s.strip()]
    return '\\n\\n' in e and len(segs) >= 2 and all(len(re.sub(r'<[^>]+>', '', s)) <= 40 for s in segs)

stats = defaultdict(int)
# 1) per-string line-height fixes for problem fonts
for e, tag in cfg.get('line_height_fix', {}).items():
    if e in table and not table[e].startswith('<line-height'):
        table[e] = tag + table[e]; stats['font_lh'] += 1

# 1b) room-type icon slots: the icon sits in '<size=5> </size>'; CJK font spaces are narrower
ICON = cfg.get('icon_slot_space')
if ICON:
    for e in list(table):
        if '<size=5> </size>' in e and len(e) < 120 and ICON not in table[e] and '<size=5> </size>' in table[e]:
            z = table[e]
            i = z.index('<size=5> </size>') + len('<size=5> </size>')
            j = i
            while j < len(z) and z[j] == ' ': j += 1
            table[e] = z[:j] + ICON + z[j:]; stats['icon_slot'] += 1

# 2) terminal transforms
term = {}
for e, why in S.items():
    if e not in table or e in EXCLUDE:
        continue
    z = table[e]
    if why in ('lab',) or re.search(r'\\n {2,}', e) or e.startswith(' '):
        z2 = re.sub(r'(^|\\n) +', r'\1', z)
        if z2 != z: stats['strip_indent'] += 1
        z = z2
    if is_menu(e) and not z.startswith('<line-height'):
        z = f'<line-height={MENU_LH}>' + z; stats['menu_lh'] += 1
    table[e] = z
    term[e] = z

# 3) typewriter prefixes
tok_re = re.compile(r'<[^>]+>|.', re.S)
def zh_prefix(z, frac):
    toks = tok_re.findall(unesc(z))
    vis = [i for i, t in enumerate(toks) if not (len(t) > 1 and t.startswith('<'))]
    if not vis: return None
    n = max(1, min(len(vis), math.ceil(frac * len(vis) - 1e-9)))
    cut = vis[n - 1] + 1
    # include tags immediately before the cut char only (opening tags are kept by position)
    return ''.join(toks[:cut])

def tag_prefix(s, k, close=True):
    """first k visible chars of s keeping tags atomic; optionally auto-close open tags
    (the game's typewriter produces e.g. '<b>Ho</b>')."""
    toks = tok_re.findall(s)
    out, vis, stack = [], 0, []
    for t in toks:
        is_tag = len(t) > 1 and t.startswith('<')
        if not is_tag:
            if vis >= k: break
            vis += 1
        else:
            m = re.match(r'<(/?)([a-zA-Z-]+)', t)
            if m and not m.group(1): stack.append(m.group(2))
            elif m and m.group(1) and m.group(2) in stack:
                stack.remove(m.group(2))
        out.append(t)
    if close:
        out += [f'</{n}>' for n in reversed(stack)]
    return ''.join(out), vis

def zh_tag_prefix(z, frac, close):
    uz = unesc(z)
    nvis = len([t for t in tok_re.findall(uz) if not (len(t) > 1 and t.startswith('<'))])
    if not nvis: return None
    n = max(1, min(nvis, math.ceil(frac * nvis - 1e-9)))
    return tag_prefix(uz, n, close)[0]

cands = defaultdict(list)
for e, z in term.items():
    ue = unesc(e)
    L = len(ue)
    if L < 4: continue
    for k in range(4, L):
        p = ue[:k]
        if len(p.strip()) < 4: continue
        pz = zh_prefix(z, k / L)
        if pz is not None: cands[esc(p)].append(pz)
    if '<' in ue:
        nvis = len([t for t in tok_re.findall(ue) if not (len(t) > 1 and t.startswith('<'))])
        for k in range(4, nvis):
            for close in (True, False):
                p, _ = tag_prefix(ue, k, close)
                pz = zh_tag_prefix(z, k / nvis, close)
                if pz is not None and p.strip(): cands[esc(p)].append(pz)

def nkey(s):
    # BluePrinceJP looks keys up trimmed and case-insensitively
    return unesc(s)
real_norm = {nkey(e) for e in table}
added = 0
for pe, lst in cands.items():
    if pe in table or nkey(pe) in real_norm: continue
    if len(set(lst)) == 1:
        val = lst[0]
    else:
        # common prefix of the candidates, else a terminal cursor
        cp = os.path.commonprefix(lst)
        cp = re.sub(r'<[^>]*$', '', cp)
        if not re.sub(r'<[^>]+>', '', cp).strip():
            continue   # ambiguous prefix: leave it untranslated rather than show a placeholder
        val = cp
    table[pe] = esc(val); added += 1
stats['prefix_rows'] = added

# runtime-built strings and forced overrides (tools/gen_extra.py)
for _fn, _force in (('extra_rows.json', False), ('override_rows.json', True)):
    _p = os.path.join(work, _fn)
    if os.path.exists(_p):
        for e, z in json.load(open(_p, encoding='utf-8')).items():
            if _force or e not in table:
                table[e] = z; stats['extra_' + _fn[:5]] += 1
# collapse rows that the plugin would treat as the same key (trim + ignore case);
# keep the first real row, and apply explicit overrides
OVR = dict(cfg.get('normalized_overrides', {}))
DROP = set(cfg.get('drop_keys', []))
seen, final = {}, {}
for e, z in table.items():
    k = nkey(e)
    if not unesc(z).strip():
        stats['dropped_blank'] += 1; continue
    if e in DROP:
        stats['dropped_by_rule'] += 1; continue
    if k in seen:
        stats['dup_dropped'] += 1; continue
    seen[k] = e
    final[e] = OVR.get(k, z)
table = final

with open(tsv, 'w', encoding='utf-8', newline='\n') as fh:
    for l in head[:2]: fh.write(l + '\n')
    fh.write('\n')
    for e, z in table.items():
        assert '\t' not in e and '\n' not in z
        fh.write(f'{e}\t{z}\n')
print(dict(stats), 'total rows', len(table))
