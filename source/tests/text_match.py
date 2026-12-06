#!/usr/bin/env python3
"""Shared text matching, closed-enum whitelist definitions, and runtime-log classification.
Imported by BOTH tests/bp_regression_tests.py (T12, T23) and tools/audit_all_text.py (S1-S6)
so that T12/S6 and T23/audit share one single source of truth.
"""
import os, re, collections

CJK_RE = re.compile(r'[\u4e00-\u9fff]')
TAGS_RE = re.compile(r'<[^>]+>')
ROMAN_CLOCK_RE = re.compile(r'^[\sIVX]+$')

# Section 10.1 Strict Closed Enum for ALL whitelisted entries across S1-S4 & S6.
# FORBIDDEN: dropcap / split_* / stylized_* MUST NEVER be added here!
ALLOWED_WHITELIST_ENUM = frozenset({
    'empty_or_tags_only',
    'already_cjk',
    'numbers_or_symbols',          # T23 enforces: < 3 ASCII letters after stripping tags
    'single_or_two_letter_code',   # T23 enforces: len(plain) <= 2
    'musical_notes',
    'roman_numeral',
    'time_ordinal_or_resolution',
    'periodic_table_symbols',
    'decorative_glyph_font',       # Ornaments* / Frames* SDF fonts
    'keycap_label',                # WASD / esc / tab / shift / caps
    'unity_default_placeholder',   # New Text / Button / Dialog Title / etc.
    'in_world_brand_or_acronym',   # E.P.C.W. / XBOX / uSv / a game by dogubomb / etc.
    'real_creator_credit',         # Real human names in credits or tribute
    'inactive_dev_or_protected',   # T23 enforces: m_IsActive == 0 ONLY
    'sdk_debug_calibration',       # T23 enforces: Fury Studios SDK scene ONLY
    'erajan_fictional_language',   # In-world fictional Erajan language
    'english_cipher_puzzle',       # English-letter mechanic puzzles (requires allow_approved.json if active UI Doc/Popup >=2 words)
    'fsm_internal_normalizer',     # PlayMaker StringReplace / BuildString internal tokens
    'typewriter_prefix',           # Runtime LogOutput.log typewriter partial prefix
    'engine_metadata',             # S4 Unity/shader .txt TextAssets
})

def plugin_lookup(raw_text, T):
    """Exact BluePrinceJP TryGetGameTranslation match (escaped \\t/\\r/\\n, exact or TrimEnd)."""
    if not raw_text:
        return None
    for cand in (raw_text, raw_text.rstrip()):
        ek = cand.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')
        if ek in T:
            return T[ek]
    return None

def classify_allow_t12_enum(txt, reason_str):
    """Map an explicit allow.json T12 entry to its strict closed enum."""
    low = (reason_str or '').lower()
    if 'erajan' in low or 'fictional' in low:
        return 'erajan_fictional_language'
    if 'cipher' in low or 'acrostic' in low or 'puzzle' in low or 'anagram' in low or 'letter' in low or 'wordplay' in low or 'signature' in low:
        return 'english_cipher_puzzle'
    if 'music' in low or 'note' in low:
        return 'musical_notes'
    if 'periodic' in low or 'element' in low:
        return 'periodic_table_symbols'
    if 'credit' in low or 'creator' in low or 'author' in low:
        return 'real_creator_credit'
    if 'keycap' in low or 'wasd' in low:
        return 'keycap_label'
    if 'placeholder' in low or 'default' in low:
        return 'unity_default_placeholder'
    if 'brand' in low or 'acronym' in low or 'platform' in low or 'logo' in low or 'unit' in low or 'login' in low or 'serial' in low or 'id' in low:
        return 'in_world_brand_or_acronym'
    plain = TAGS_RE.sub('', txt).strip()
    if len(re.findall(r'[A-Za-z]', plain)) < 3:
        return 'numbers_or_symbols'
    return 'english_cipher_puzzle'

def classify_runtime_log(log_path, T, lv_bytes=b'', allow_t12=None, allow_reasons=None):
    """Single source of truth for S6 & T12.
    Returns (records, pending_hits):
      records: list of {'text', 'font', 'status': 'translated'|'whitelisted'|'pending', 'enum', 'reason'}
      pending_hits: list of (text[:70], font) for T12 FAIL reporting.
    """
    allow_t12 = set(allow_t12 or [])
    allow_reasons = dict(allow_reasons or {})
    if not os.path.exists(log_path):
        return [], []

    seen = collections.OrderedDict()  # text -> (font, source_kind)
    ft_re = re.compile(r"\[FONTTRACE:TMP\] font='([^']*)'.*? text=(.*)$")
    or_re = re.compile(r"\[ORIGINAL:([^\]]+)\]\s+(.*)$")
    for ln in open(log_path, encoding='utf-8', errors='replace'):
        ln = ln.rstrip('\r\n')
        m = ft_re.search(ln)
        if m:
            txt = m.group(2).rstrip('\r')
            if txt not in seen:
                seen[txt] = (m.group(1), 'FONTTRACE')
            continue
        m2 = or_re.search(ln)
        if m2:
            kind, txt = m2.group(1), m2.group(2).strip()
            if txt.startswith("'") and txt.endswith("'") and len(txt) >= 2:
                txt = txt[1:-1]
            if txt and txt not in seen:
                seen[txt] = (f'ORIGINAL:{kind}', 'ORIGINAL')

    TN = {k.strip().lower() for k in T}
    T_RAW_SET = set(T.keys())
    T_STRIP_KEYS = [TAGS_RE.sub('', k) for k in T if len(k) <= 120]
    stripped_seen = [TAGS_RE.sub('', x) for x in seen]

    records = []
    pending_hits = []
    for t, (f, kind) in seen.items():
        # 1. [ORIGINAL:UI] / [ORIGINAL:TMP] is emitted ONLY when BluePrinceJP matched & translated a string
        if kind == 'ORIGINAL':
            records.append({'text': t, 'font': f, 'status': 'translated', 'reason': f'plugin_translated_log ({f})'})
            continue
        # 2. Already rendered in NotoSansJP or contains CJK
        if 'NotoSans' in f or CJK_RE.search(t):
            records.append({'text': t, 'font': f, 'status': 'translated', 'reason': f'rendered_cjk ({f})'})
            continue
        # 3. Decorative ornament / frame fonts
        if 'Ornaments' in f or 'Frames' in f:
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'decorative_glyph_font', 'reason': f'decorative_glyph_font ({f})'})
            continue
        # 4. Exact / trimmed / NBSP / \r-normalized hit in current TSV
        t_clean = t.replace('\\u00A0', '\u00a0')
        if (t in T_RAW_SET or t.strip().lower() in TN or t_clean.strip().lower() in TN
                or t.replace('\\r', '').strip().lower() in TN):
            records.append({'text': t, 'font': f, 'status': 'translated', 'reason': 'tsv_hit'})
            continue
        # 5. Patched directly in level2 (e.g. A2 Postcard eddington -> REDDINGTON_POSTCARD)
        if t == 'eddington' and b'REDDINGTON_POSTCARD' in lv_bytes and 'REDDINGTON_POSTCARD' in T:
            records.append({'text': t, 'font': f, 'status': 'translated', 'reason': 'patched_in_level2 (REDDINGTON_POSTCARD)'})
            continue
        # 6. Plain-text structural checks (symbols, numbers, Roman clock faces, periodic table rows)
        letters = TAGS_RE.sub('', t).replace('\\n', ' ').replace('\\r', ' ')
        plain_stripped = letters.strip()
        toks = letters.replace('\\t', ' ').split()
        if not plain_stripped:
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'empty_or_tags_only', 'reason': 'empty_or_tags_only'})
            continue
        if toks and all(re.fullmatch(r'[A-Za-z]{1,2}|\d+', tk) for tk in toks) and len(letters) > 40:
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'periodic_table_symbols', 'reason': 'periodic_table_symbols'})
            continue
        if ROMAN_CLOCK_RE.match(letters) and plain_stripped:
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'roman_numeral', 'reason': 'roman_numeral'})
            continue
        if len(re.findall(r'[A-Za-z]', plain_stripped)) < 3:
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'numbers_or_symbols', 'reason': 'numbers_or_symbols'})
            continue
        if re.fullmatch(r'[\d\s:.hm]+', plain_stripped):
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'time_ordinal_or_resolution', 'reason': 'time_ordinal_or_resolution'})
            continue
        # 7. Typewriter intermediate prefix of another logged string or translated TSV key
        st = TAGS_RE.sub('', t)
        if any(o != st and o.startswith(st) for o in stripped_seen):
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'typewriter_prefix', 'reason': 'typewriter_intermediate_prefix'})
            continue
        if len(st) >= 3 and any(k.startswith(st) and k != st for k in T_STRIP_KEYS):
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': 'typewriter_prefix', 'reason': 'typewriter_prefix_of_tsv_key'})
            continue
        # 8. Explicit T12 allowlist (with mandatory reason in allow.json T12_reasons)
        k70 = t[:70]
        if k70 in allow_t12:
            rsn = allow_reasons.get(k70, 'allowlisted_in_T12')
            en = classify_allow_t12_enum(t, rsn)
            records.append({'text': t, 'font': f, 'status': 'whitelisted', 'enum': en, 'reason': f'allow.json: {rsn}'})
            continue
        # 9. Otherwise: genuinely untranslated!
        records.append({'text': t, 'font': f, 'status': 'pending', 'reason': 'untranslated_runtime_text'})
        pending_hits.append((k70, f))

    return records, pending_hits
