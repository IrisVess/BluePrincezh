"""v8 (2026-12-07): translation fixes accepted from neon's v8 QA review (A terminology + C full-text review).

Called by fix_tsv.py right after v6_fixes, as the last text pass:
    import v8_fixes; v8_fixes.apply(globals())

Input: tools/v8_accept.json, a list of {"line", "en", "old", "new"} reviewed by Claude.
- "en" must already be a key of the table and its current value must equal "old";
  otherwise the build stops, so an upstream change can never be silently overwritten.
- Sibling keys that v6 derived from the same text (trailing "\\n" variants, \\r-free
  variants) and still carry the exact old value get the new value too.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _norm(k):
    k = k.replace('\r', '')
    while k.endswith('\\n'):
        k = k[:-2]
    while k.startswith('\\n'):
        k = k[2:]
    return k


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
    import re
    n = 0
    for en_pat, old_pat, new in ROOM_RULES:
        ek = re.compile(r"(?<![A-Z'])" + en_pat + r"(?![A-Z])", re.I)
        oz = re.compile(old_pat)
        for k in table:
            if ek.search(k) and oz.search(table[k]):
                table[k] = oz.sub(new, table[k])
                n += 1
    stats['v8_room_names'] = n
