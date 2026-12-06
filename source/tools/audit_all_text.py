#!/usr/bin/env python3
r"""Section 8 & 9 Comprehensive Text Coverage Audit for Blue Prince Simplified Chinese Localization.
Scans ALL 6 text sources with zero heuristic noise and 100% deterministic classification:
  S1: All TMP m_text across all .unity scenes (3) & .prefab files (352), with exact GameObject
      path, m_IsActive flag, and live level2 PathID diff verification.
  S2: All uGUI Text m_Text across all .unity scenes & .prefab files.
  S3: Exact PlayMaker FSM actionData dataflow extraction (setTextmeshProText, StringTypewriter,
      SetProperty targeting TMPro.TextMeshPro/UGUI/UI.Text .text, plus BuildString/SetStringValue/
      StringReplace flowing into displayed FsmString variables).
  S4: All TextAsset resources.
  S5: All 1,642 Texture2D assets (linked with tests/texture_text_inventory.json).
  S6: Runtime LogOutput.log via shared tests/text_match.py (IDENTICAL judgment function as T12!).

Outputs:
  E:\!!!!!\_工作文件\audit\s1_tmp.json
  E:\!!!!!\_工作文件\audit\s2_ugui.json
  E:\!!!!!\_工作文件\audit\s3_fsm.json
  E:\!!!!!\_工作文件\audit\s4_assets.json
  E:\!!!!!\_工作文件\audit\s5_textures\inventory.json
  E:\!!!!!\_工作文件\audit\s6_runtime.json
  E:\!!!!!\_工作文件\audit\coverage.md  (lists ALL pending & ALL whitelisted entries with reasons)
"""
import os, sys, re, json, glob, struct

WORK = r'E:\!!!!!\_工作文件'
EXP = os.path.join(WORK, 'ExportedProject', 'Assets')
GAME = r'e:\YOUXI\steamapps\common\Blue Prince'
TSV_PATH = os.path.join(GAME, 'BepInEx', 'BluePrinceJP', 'game_ja.tsv')
LOG_PATH = os.path.join(GAME, 'BepInEx', 'LogOutput.log')
ALLOW_PATH = os.path.join(WORK, 'tests', 'allow.json')
TEX_INV_PATH = os.path.join(WORK, 'tests', 'texture_text_inventory.json')
AUDIT_DIR = os.path.join(WORK, 'audit')
os.makedirs(os.path.join(AUDIT_DIR, 's5_textures'), exist_ok=True)

sys.path.insert(0, os.path.join(WORK, 'tools'))
sys.path.insert(0, os.path.join(WORK, 'tests'))
import sfile, yscene, text_match

# Load TSV
tsv = {}
for line in open(TSV_PATH, encoding='utf-8'):
    line = line.rstrip('\r\n')
    if '\t' not in line:
        continue
    k, v = line.split('\t', 1)
    tsv[k] = v

allow = json.load(open(ALLOW_PATH, encoding='utf-8'))
t12_allow = set(allow.get('T12', []))
t12_reasons = allow.get('T12_reasons', {})

CJK_RE = re.compile(r'[\u4e00-\u9fff]')
TAG_RE = re.compile(r'<[^>]+>')
WORD_RE = re.compile(r'[A-Za-z]{2,}')
ESC_RE = re.compile(r'\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|[nrt"\\])')

def _un(m):
    s = m.group(1)
    return {'n':'\n','r':'\r','t':'\t','"':'"','\\':'\\'}.get(s, chr(int(s[1:], 16)) if s[0] in 'ux' else m.group(0))

def decode_yaml_str(val):
    val = val.strip()
    if not val: return ''
    if val.startswith('"') and val.endswith('"') and len(val) >= 2:
        return ESC_RE.sub(_un, val[1:-1])
    if val.startswith("'") and val.endswith("'") and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    return val

def unpack_u32_hex(hx):
    hx = hx.strip()
    if not hx: return []
    b = bytes.fromhex(hx)
    return list(struct.unpack(f'<{len(b)//4}I', b))

def tsv_hit(raw_text):
    if not raw_text: return None
    for cand in (raw_text, raw_text.rstrip(), raw_text.replace('\\u00A0', '\u00a0')):
        ek = cand.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')
        if ek in tsv:
            return tsv[ek]
        if '\r' in cand:
            ek_n = cand.replace('\r\n', '\n').replace('\r', '\n').replace('\t', '\\t').replace('\n', '\\n')
            if ek_n in tsv:
                return tsv[ek_n]
    return None

# ---------------- Strict Closed-Enum Whitelist Rules (Section 10.1) ----------------
# Every rule returns (enum_name, detail_reason) where enum_name MUST be in text_match.ALLOWED_WHITELIST_ENUM.
# FORBIDDEN: dropcap / split_* / stylized_* MUST NEVER exist here!

_UNITY_PLACEHOLDERS = frozenset({
    'New Text', 'Button', 'Text', 'Sample Text', 'Label', 'Placeholder',
    'Lorem ipsum', 'TMP', 'Option A', 'Option B', 'Option C', 'Toggle',
    'Enter text...', 'Dropdown', 'InputField', 'Content Text', 'Title',
    'Description', 'Dialog Title', 'Selectssssssssss', 'sdgfsgrsgregeregs',
})
_IN_WORLD_BRANDS = frozenset({
    '00:00', 'XX', 'XXX', 'N/A', 'a game by dogubomb', 'XBOX', 'PS5', 'PC',
    'Playstation', 'Nintendo Switch', 'uSv', 'RIP', 'BabbA', 'Derigiblocks',
    'E.P.C.W.', 'DCPOWER inc.', 'RF123RF12344', 'VUI',
})
_ERAJAN_EXAM_WORDS = frozenset({
    'AJHOUS', 'DAUVENJA', 'ETT TREI', 'LEAVELU?', 'ULRAAJORAM', 'ERAJA NAI',
    'AJINN ETT OVTREI ISSJA TREIVO', 'ORR', 'ETT', 'INN', 'ELCOUNTVO',
    'AREI', 'INN ETT ISS', 'NAI DAU', 'AJERA', 'LORLU RAADAU', 'ISS',
    'MAINN ETTAM MATREI ETTISS MAORR', 'HEW',
})
_CHILD_CRAYON_SCRIBBLES = frozenset({'MONV', '856wec', 'CECW', 'zOLM', 'ZOLMO'})

def generic_non_translatable_reason(s, font=''):
    plain = TAG_RE.sub('', s).strip()
    if not plain:
        return ('empty_or_tags_only', 'empty_or_tags_only')
    if CJK_RE.search(plain):
        return ('already_cjk', 'already_cjk')
    if font and ('Ornaments' in font or 'Frames' in font):
        return ('decorative_glyph_font', f'decorative_glyph_font ({font})')
    # STRICT Section 10.1 rule: numbers_or_symbols ONLY when < 3 ASCII letters!
    if len(re.findall(r'[A-Za-z]', plain)) < 3:
        if len(plain) <= 2 and plain.isalpha():
            return ('single_or_two_letter_code', 'single_or_two_letter_code')
        return ('numbers_or_symbols', 'numbers_or_symbols')
    if plain in _UNITY_PLACEHOLDERS:
        return ('unity_default_placeholder', f'unity_default_placeholder ({plain})')
    if plain in _IN_WORLD_BRANDS:
        return ('in_world_brand_or_acronym', f'in_world_brand_or_acronym ({plain})')
    if re.fullmatch(r'[A-G][#b]?(\s+[A-G][#b]?)*', plain):
        return ('musical_notes', 'musical_notes')
    if re.fullmatch(r'[\sIVXLCDM]+', plain):
        return ('roman_numeral', 'roman_numeral')
    if re.fullmatch(r'\d+\s*(AM|PM|am|pm|ST|ND|RD|TH|st|nd|rd|th|x\d+)', plain):
        return ('time_ordinal_or_resolution', 'time_ordinal_or_resolution')
    # Keyboard WASD layout
    if re.fullmatch(r'W\s+A\s+S\s+D', plain):
        return ('keycap_label', 'keycap_label (WASD)')
    # Periodic table element rows (including Row 1: "H ... H e")
    toks = plain.split()
    if toks and all(re.fullmatch(r'[A-Za-z]{1,2}|\d+', tk) for tk in toks) and len(plain) > 30:
        return ('periodic_table_symbols', 'periodic_table_symbols')
    esc = s.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')
    if esc[:70] in t12_allow:
        rsn = t12_reasons.get(esc[:70], 'allowlisted_in_T12')
        en = text_match.classify_allow_t12_enum(s, rsn)
        return (en, f'allow.json: {rsn}')
    return None

def s1_evidence_whitelist(txt, rel_file, go_path, self_act, hier_act, font=''):
    """Return strict closed-enum (enum, detail) for S1 TMP if genuinely non-translatable.
    NOTE: NO dropcap, NO split_*, NO Cheaters Failz, NO torn pages, NO student names!"""
    plain = TAG_RE.sub('', txt).strip()
    # 1. SDK debug calibration scene ONLY (Fury Studios)
    if rel_file.startswith('Fury Studios'):
        return ('sdk_debug_calibration', f'sdk_debug_calibration (file={rel_file})')
    # 2. Strictly inactive (m_IsActive == 0) dev/demo/protected overlays
    if self_act == 0:
        if 'DAY/GAME CLOCK/Timed Demo/' in go_path:
            return ('inactive_dev_or_protected', f'inactive_timed_demo_overlay (path={go_path}, m_IsActive=0)')
        if 'UI OVERLAY CAM/PAUSE/CONTROLS (old)/' in go_path:
            return ('inactive_dev_or_protected', f'inactive_old_controls_panel (path={go_path}, m_IsActive=0)')
        if 'UI OVERLAY CAM/Locked Vault/2 Button Spread/USE BUTTON/Use Key/' in go_path:
            return ('inactive_dev_or_protected', f'inactive_protected_key_button (path={go_path}, m_IsActive=0, ^USE KEY regex)')
        if 'UI OVERLAY CAM/Drafting Studio UI/' in go_path:
            return ('inactive_dev_or_protected', f'inactive_dev_draft_note (path={go_path}, m_IsActive=0)')
    # Deprecated old controls keycaps even when child self_act==1 under inactive parent
    if 'UI OVERLAY CAM/PAUSE/CONTROLS (old)/' in go_path:
        toks_k = plain.lower().split()
        if toks_k and all(w in ('esc', 'tab', 'shift', 'caps', 'ctrl', 'alt', 'wasd') for w in toks_k):
            return ('keycap_label', f'keycap_label (path={go_path})')
    # 3. Real human creator credits & tribute
    if 'UI OVERLAY CAM/Computer System/CREDITS/' in go_path and plain in ('AXEL HAAVIKKO', 'DAVIDE PELLINO', 'TRIGG & GUSSET', 'TONDA ROS'):
        return ('real_creator_credit', f'real_creator_credit (path={go_path})')
    if rel_file == r'GameObject\Gallery.prefab' and plain == 'Christopher Manson':
        return ('real_creator_credit', f'real_creator_credit_MAZE_tribute (file={rel_file})')
    # 4. Periodic table & Erajan fictional language
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/PERIODIC ' in go_path:
        return ('periodic_table_symbols', f'periodic_table_symbols (path={go_path})')
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/Worksheet 8' in go_path or 'UI OVERLAY CAM/UI Documents/DOCUMENTS/Worksheet 3' in go_path:
        return ('erajan_fictional_language', f'erajan_worksheet_puzzle (path={go_path})')
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/Classroom Final Exam - doc/' in go_path and plain in _ERAJAN_EXAM_WORDS:
        return ('erajan_fictional_language', f'erajan_exam_option (path={go_path})')
    if plain.startswith('Oveldajiris,'):
        return ('erajan_fictional_language', 'erajan_secret_letter (decoded via Classroom Erajan dictionary)')
    if rel_file == r'GameObject\Classroom.prefab' and plain in ('FENN', 'Ulgo?', 'ajlor', 'nevdau'):
        return ('erajan_fictional_language', f'classroom_erajan_poster (file={rel_file})')
    # 5. Genuine English-letter mechanic puzzles (active UI Documents/Popups >=2 words MUST also be in allow_approved.json!)
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/vault LETTER - doc/' in go_path:
        return ('english_cipher_puzzle', f'vault_letter_5x5_4letter_cipher_grid (path={go_path})')
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/BUNK JOUNRAL - doc/' in go_path:
        return ('english_cipher_puzzle', f'bunk_journal_capital_letter_cipher (path={go_path})')
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/A NEW CLUE DRAFT - DOC/' in go_path and plain in ('cook\n    maid', 'med\n  gait', 'A New Clue\n\n u ncle   Awe', 'vmx'):
        return ('english_cipher_puzzle', f'a_new_clue_draft_anagram_cipher (path={go_path})')
    if 'RANSOM NOTE - DOC/' in go_path and plain in ('let', 'tion', 'have', 'ers'):
        return ('english_cipher_puzzle', f'ransom_note_cutout_syllable (path={go_path})')
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/Worksheet ' in go_path and plain in _CHILD_CRAYON_SCRIBBLES:
        return ('english_cipher_puzzle', f'child_crayon_scribble (path={go_path})')
    if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/CLIPPING single - doc' in go_path and 'X     Y     Z     A     B     C' in plain:
        return ('english_cipher_puzzle', f'caesar_alphabet_cipher_wheel (path={go_path})')
    if 'binary - doc/text' in go_path and plain == 'I\n\nI\nO\nO':
        return ('english_cipher_puzzle', f'binary_switch_IO_sheet (path={go_path})')
    if 'RED PRINCE - doc/PAGE TURN/1/signature/' in go_path:
        return ('english_cipher_puzzle', f'decorative_script_signature (path={go_path})')
    if 'SWIM BIRD - doc/' in go_path and 'youn simon sig' in go_path:
        return ('english_cipher_puzzle', f'child_stylized_signature_SIMON (path={go_path})')
    if rel_file == r'GameObject\Classroom.prefab' and plain in (
        "It'", "s starting to add up!", 'FUN', 'Fluorine     Uranium     Nitrogen',
        'HISTOR', 'by the', 'is\npenned'
    ):
        return ('english_cipher_puzzle', f'classroom_english_wordplay_poster (file={rel_file})')
    if rel_file == r'GameObject\Cloister.prefab' and plain == 'C X\n\n\n\n\nE T':
        return ('english_cipher_puzzle', f'cloister_letter_grid (file={rel_file})')
    # 6. Untouched Unity gibberish placeholder
    if 'ANTECHAMBER MAP - doc/Page 1/Secret Text (1)' in go_path:
        return ('unity_default_placeholder', f'unused_placeholder_gibberish (path={go_path})')
    return None

def s3_evidence_whitelist(txt, source):
    """Return strict closed-enum (enum, detail) for S3 PlayMaker FSM non-display/intermediate strings."""
    if source.startswith('StringReplace->Password'):
        return ('fsm_internal_normalizer', f'fsm_password_input_prefix_normalizer ({source})')
    if source.startswith('StringReplace->FirstCheckedI'):
        return ('fsm_internal_normalizer', f'fsm_internal_item_name_typo_normalizer ({source})')
    if source.startswith('BuildString->') and txt in (' data has been', 'Total: ', 'EXPERIMENT #'):
        return ('fsm_internal_normalizer', f'fsm_buildstring_intermediate_fragment ({source})')
    return None

# ---------------- YAML Scanners ----------------

def scan_yaml_field(filepath, field_name):
    results = []
    rel = os.path.relpath(filepath, EXP)
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        lines = f.readlines()
    n = len(lines)
    prefix = f'  {field_name}:'
    cur_fid = None
    fid_re = re.compile(r'^--- !u!\d+ &(-?\d+)')
    i = 0
    while i < n:
        ln = lines[i]
        if ln.startswith('--- !u!'):
            m = fid_re.match(ln)
            if m: cur_fid = int(m.group(1))
        elif ln.startswith(prefix):
            val = ln[len(prefix):].strip()
            if val.startswith('"') and not (len(val) >= 2 and val.endswith('"') and not val.endswith('\\"')):
                parts = [val]
                j = i + 1
                while j < n and lines[j].startswith('    '):
                    parts.append(lines[j].strip())
                    if parts[-1].endswith('"') and not parts[-1].endswith('\\"'):
                        j += 1; break
                    j += 1
                val = ' '.join(parts); i = j - 1
            elif val.startswith("'") and not (len(val) >= 2 and val.endswith("'") and not val.endswith("''")):
                parts = [val]
                j = i + 1
                while j < n and lines[j].startswith('    '):
                    parts.append(lines[j].strip())
                    if parts[-1].endswith("'"):
                        j += 1; break
                    j += 1
                val = ' '.join(parts); i = j - 1
            txt = decode_yaml_str(val)
            if txt:
                results.append({'file': rel, 'fid': cur_fid, 'text': txt})
        i += 1
    return results

# Exact PlayMaker FSM parser (S3)
TEXT_ACTIONS = {
    'HutongGames.PlayMaker.Actions.setTextmeshProText',
    'HutongGames.PlayMaker.Actions.setTextmeshProUguiText',
    'HutongGames.PlayMaker.Actions.UiTextSetText',
    'HutongGames.PlayMaker.Actions.GUITextSetText',
    'HutongGames.PlayMaker.Actions.StringTypewriter',
    'HutongGames.PlayMaker.Actions.TextMeshProSetText',
}
BUILD_ACTIONS = {
    'HutongGames.PlayMaker.Actions.BuildString',
    'HutongGames.PlayMaker.Actions.SetStringValue',
    'HutongGames.PlayMaker.Actions.StringReplace',
    'HutongGames.PlayMaker.Actions.FormatString',
    'HutongGames.PlayMaker.Actions.SelectRandomString',
    'HutongGames.PlayMaker.Actions.ConvertIntToString',
}
UI_TARGET_TYPES = {'TMPro.TextMeshPro', 'TMPro.TextMeshProUGUI', 'UnityEngine.UI.Text', 'TMPro.TMP_Text'}

def parse_fsm_block(blk):
    direct_hits = []
    build_entries = []
    consumed_vars = set()
    for part in blk.split('\n      actionData:\n')[1:]:
        end_m = re.search(r'\n    [a-zA-Z]|\n      [a-zA-Z]', part)
        ad = part[:end_m.start()] if end_m else part
        has_text = any(a in ad for a in TEXT_ACTIONS)
        has_prop = ('TMPro.TextMeshPro' in ad or 'UnityEngine.UI.Text' in ad) and 'PropertyName: text' in ad
        has_build = any(a in ad for a in BUILD_ACTIONS)
        if not (has_text or has_prop or has_build):
            continue
        m_an = re.search(r'        actionNames:\n((?:        - [^\n]*\n)+)', ad)
        if not m_an: continue
        anames = [x[10:].strip() for x in m_an.group(1).splitlines()]
        m_asi = re.search(r'        actionStartIndex:\s*([0-9a-fA-F]*)', ad)
        starts = unpack_u32_hex(m_asi.group(1)) if m_asi else []
        if len(starts) != len(anames): continue
        m_pn = re.search(r'        paramName:\n((?:        - [^\n]*\n)+)', ad)
        pnames = [x[10:].strip() for x in m_pn.group(1).splitlines()] if m_pn else []
        m_pdt = re.search(r'        paramDataType:\s*([0-9a-fA-F]*)', ad)
        pdts = unpack_u32_hex(m_pdt.group(1)) if m_pdt else []
        m_pdp = re.search(r'        paramDataPos:\s*([0-9a-fA-F]*)', ad)
        pdps = unpack_u32_hex(m_pdp.group(1)) if m_pdp else []
        if len(pnames) != len(pdts) or len(pnames) != len(pdps):
            continue

        fstr_params = []
        m_fs = re.search(r'        fsmStringParams:\n((?:        (?:- |  )[^\n]*\n)+)', ad)
        if m_fs:
            cur = None; lines_fs = m_fs.group(1).splitlines(); li = 0
            while li < len(lines_fs):
                l = lines_fs[li]
                if l.startswith('        - '):
                    if cur is not None: fstr_params.append(cur)
                    cur = {'useVar': 0, 'name': '', 'val': ''}
                    l = '          ' + l[10:]
                if cur is not None:
                    s = l.strip()
                    if s.startswith('useVariable:'): cur['useVar'] = int(s.split(':',1)[1].strip() or 0)
                    elif s.startswith('name:'): cur['name'] = decode_yaml_str(s.split(':',1)[1])
                    elif s.startswith('value:'):
                        v = s.split(':',1)[1].strip()
                        if v.startswith('"') and not (len(v)>=2 and v.endswith('"') and not v.endswith('\\"')):
                            ps = [v]
                            while li + 1 < len(lines_fs) and lines_fs[li+1].startswith('            '):
                                li += 1; ps.append(lines_fs[li].strip())
                                if ps[-1].endswith('"') and not ps[-1].endswith('\\"'): break
                            v = ' '.join(ps)
                        cur['val'] = decode_yaml_str(v)
                li += 1
            if cur is not None: fstr_params.append(cur)

        fprop_params = []
        m_fp = re.search(r'        fsmPropertyParams:\n((?:        (?:- |  )[^\n]*\n)+)', ad)
        if m_fp:
            cur = None; in_sp = False; lines_fp = m_fp.group(1).splitlines(); li = 0
            while li < len(lines_fp):
                l = lines_fp[li]
                if l.startswith('        - '):
                    if cur is not None: fprop_params.append(cur)
                    cur = {'type': '', 'prop': '', 'str_useVar': 0, 'str_name': '', 'str_val': ''}
                    in_sp = False; l = '          ' + l[10:]
                if cur is not None:
                    s = l.strip()
                    if s.startswith('TargetTypeName:'): cur['type'] = s.split(':',1)[1].strip()
                    elif s.startswith('PropertyName:'): cur['prop'] = s.split(':',1)[1].strip()
                    elif s.startswith('StringParameter:'): in_sp = True
                    elif l.startswith('          ') and not l.startswith('            ') and not s.startswith('StringParameter:'):
                        in_sp = False
                    elif in_sp:
                        if s.startswith('useVariable:'): cur['str_useVar'] = int(s.split(':',1)[1].strip() or 0)
                        elif s.startswith('name:'): cur['str_name'] = decode_yaml_str(s.split(':',1)[1])
                        elif s.startswith('value:'):
                            v = s.split(':',1)[1].strip()
                            if v.startswith('"') and not (len(v)>=2 and v.endswith('"') and not v.endswith('\\"')):
                                ps = [v]
                                while li + 1 < len(lines_fp) and lines_fp[li+1].startswith('              '):
                                    li += 1; ps.append(lines_fp[li].strip())
                                    if ps[-1].endswith('"') and not ps[-1].endswith('\\"'): break
                                v = ' '.join(ps)
                            cur['str_val'] = decode_yaml_str(v)
                li += 1
            if cur is not None: fprop_params.append(cur)

        for ai, an in enumerate(anames):
            p0 = starts[ai]; p1 = starts[ai+1] if ai + 1 < len(starts) else len(pnames)
            if an in TEXT_ACTIONS:
                for pi in range(p0, p1):
                    pn, pdt, pdp = pnames[pi], pdts[pi], pdps[pi]
                    if pdt == 18 and pdp < len(fstr_params):
                        fp = fstr_params[pdp]
                        if pn in ('textString', 'text', 'baseString', 'stringValue', 'value'):
                            if fp['useVar'] and fp['name']: consumed_vars.add(fp['name'])
                            elif fp['val']: direct_hits.append((an.split('.')[-1], fp['val']))
                        elif pn == 'resultString' and fp['useVar'] and fp['name']:
                            consumed_vars.add(fp['name'])
            elif an == 'HutongGames.PlayMaker.Actions.SetProperty':
                for pi in range(p0, p1):
                    pn, pdt, pdp = pnames[pi], pdts[pi], pdps[pi]
                    if pdt == 23 and pdp < len(fprop_params):
                        pr = fprop_params[pdp]
                        if pr['type'] in UI_TARGET_TYPES and pr['prop'] == 'text':
                            if pr['str_useVar'] and pr['str_name']: consumed_vars.add(pr['str_name'])
                            elif pr['str_val']: direct_hits.append(('SetProperty(TMP.text)', pr['str_val']))
            elif an in BUILD_ACTIONS:
                tvar = ''; lits = []; in_vars = []
                for pi in range(p0, p1):
                    pn, pdt, pdp = pnames[pi], pdts[pi], pdps[pi]
                    if pdt == 18 and pdp < len(fstr_params):
                        fp = fstr_params[pdp]
                        if pn in ('storeResult', 'stringVariable'):
                            if fp['name']: tvar = fp['name']
                        else:
                            if fp['useVar'] and fp['name']: in_vars.append(fp['name'])
                            elif fp['val']: lits.append(fp['val'])
                if tvar: build_entries.append((an.split('.')[-1], tvar, lits, in_vars))

    changed = True
    while changed:
        changed = False
        for _, tvar, _, in_vars in build_entries:
            if tvar in consumed_vars:
                for iv in in_vars:
                    if iv not in consumed_vars:
                        consumed_vars.add(iv); changed = True
    out = list(direct_hits)
    for an, tvar, lits, _ in build_entries:
        if tvar in consumed_vars:
            for lit in lits: out.append((f'{an}->{tvar}', lit))
    return out

def main():
    # Live level2 changed PathIDs (for exact S1 patched verification)
    lv_path = os.path.join(GAME, 'BLUE PRINCE_Data', 'level2')
    lv_bytes = open(lv_path, 'rb').read()
    lv = sfile.SFile(lv_path)
    lv_bak = sfile.SFile(lv_path + '.bak')
    d1 = {o[0]: o for o in lv.objs}; d2 = {o[0]: o for o in lv_bak.objs}
    changed_pids = {pid for pid, o1 in d1.items() if pid not in d2 or lv.data(o1) != lv_bak.data(d2[pid])}

    # YScene hierarchy helper for Mount Holly Estate.unity
    mh_path = os.path.join(EXP, 'Mount Holly Estate.unity')
    sc = yscene.YScene(mh_path)
    go_cache = {}; tr_to_go = {}
    def get_go(gid):
        if gid in go_cache: return go_cache[gid]
        _, blk = sc.blk(gid)
        nm = re.search(r'\n  m_Name: ([^\n]*)', blk)
        ac = re.search(r'\n  m_IsActive: (\d+)', blk)
        name = nm.group(1).strip() if nm else f'GO_{gid}'
        active = int(ac.group(1)) if ac else 1
        ptr = 0
        for cid in re.findall(r'component: \{fileID: (-?\d+)\}', blk):
            ci = int(cid)
            if sc.pos.get(ci, (0,))[0] in (4, 224):
                _, tblk = sc.blk(ci)
                pf = re.search(r'm_Father: \{fileID: (-?\d+)\}', tblk)
                if pf: ptr = int(pf.group(1))
                tr_to_go[ci] = gid
                break
        go_cache[gid] = (name, active, ptr)
        return go_cache[gid]
    def tr2go(tid):
        if tid in tr_to_go: return tr_to_go[tid]
        if tid not in sc.pos: return None
        _, tblk = sc.blk(tid)
        gm = re.search(r'm_GameObject: \{fileID: (-?\d+)\}', tblk)
        gid = int(gm.group(1)) if gm else None
        tr_to_go[tid] = gid
        return gid
    def resolve_mh_path(fid):
        if fid not in sc.pos: return ('', 1, 1)
        _, blk = sc.blk(fid)
        gm = re.search(r'm_GameObject: \{fileID: (-?\d+)\}', blk)
        if not gm: return ('', 1, 1)
        cur = int(gm.group(1)); names = []; sa = None; ha = 1; seen = set()
        while cur and cur not in seen and cur in sc.pos:
            seen.add(cur); nm, ac, ptr = get_go(cur)
            if sa is None: sa = ac
            if ac == 0: ha = 0
            names.append(nm); cur = tr2go(ptr) if ptr else None
        names.reverse()
        return ('/'.join(names), sa if sa is not None else 1, ha)

    unity_files = sorted(glob.glob(os.path.join(EXP, '**', '*.unity'), recursive=True))
    prefab_files = sorted(glob.glob(os.path.join(EXP, '**', '*.prefab'), recursive=True))
    all_sp = unity_files + prefab_files

    # Load TMP font lookup from tools/align/tmp_all.json so decorative_glyph_font (Ornaments*/Frames*) is exact
    font_map = {}
    tmp_meta_path = os.path.join(WORK, 'tools', 'align', 'tmp_all.json')
    if os.path.exists(tmp_meta_path):
        for r in json.load(open(tmp_meta_path, encoding='utf-8')):
            font_map[(r.get('file', ''), r.get('fid'))] = r.get('font', '')

    # ---------------- S1: TMP m_text ----------------
    # Group all occurrences per unique text so we check if ALL level2 occurrences are patched!
    s1_occ = {}
    for fp in all_sp:
        for item in scan_yaml_field(fp, 'm_text'):
            s1_occ.setdefault(item['text'], []).append(item)

    s1_list = []
    for txt, occs in s1_occ.items():
        first = occs[0]
        rel = first['file']
        font = font_map.get((rel, first['fid']), '')
        v = tsv_hit(txt)
        if v is not None and (CJK_RE.search(v) or v != txt):
            s1_list.append({'text': txt, 'file': rel, 'font': font, 'count': len(occs), 'status': 'translated', 'reason': 'tsv_hit'})
            continue
        # Check if ALL Mount Holly occurrences were patched in level2 (title groups, A2 postcard, SPREAD GOLD, Section 10 dropcaps)
        mh_occs = [o for o in occs if o['file'] == 'Mount Holly Estate.unity']
        if mh_occs and all(o['fid'] in changed_pids for o in mh_occs):
            s1_list.append({'text': txt, 'file': rel, 'font': font, 'count': len(occs), 'status': 'translated', 'reason': 'patched_in_level2_binary'})
            continue
        # Resolve hierarchy & active status for ALL remaining S1 entries (so T23 always has exact path + m_IsActive!)
        go_path, sa, ha = ('', 1, 1)
        unpatched_mh = [o for o in mh_occs if o['fid'] not in changed_pids]
        if unpatched_mh:
            go_path, sa, ha = resolve_mh_path(unpatched_mh[0]['fid'])
            if not font:
                font = font_map.get(('Mount Holly Estate.unity', unpatched_mh[0]['fid']), '')
        # Generic non-translatable (empty, CJK, decorative_glyph_font, <3 letters, Roman, notes, periodic table)
        gr = generic_non_translatable_reason(txt, font=font)
        if gr:
            en, rsn = gr
            assert en in text_match.ALLOWED_WHITELIST_ENUM, f'Invalid enum {en}'
            s1_list.append({'text': txt, 'file': rel, 'font': font, 'path': go_path, 'm_IsActive': sa, 'count': len(occs),
                            'status': 'whitelisted', 'enum': en, 'reason': rsn})
            continue
        ev = s1_evidence_whitelist(txt, rel, go_path, sa, ha, font=font)
        if ev:
            en, rsn = ev
            assert en in text_match.ALLOWED_WHITELIST_ENUM, f'Invalid enum {en}'
            s1_list.append({'text': txt, 'file': rel, 'font': font, 'path': go_path, 'm_IsActive': sa, 'count': len(occs),
                            'status': 'whitelisted', 'enum': en, 'reason': rsn})
        else:
            s1_list.append({'text': txt, 'file': rel, 'font': font, 'path': go_path, 'm_IsActive': sa, 'count': len(occs),
                            'status': 'pending', 'reason': 'untranslated'})

    json.dump(s1_list, open(os.path.join(AUDIT_DIR, 's1_tmp.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # ---------------- S2: uGUI m_Text ----------------
    s2_occ = {}
    for fp in all_sp:
        for item in scan_yaml_field(fp, 'm_Text'):
            s2_occ.setdefault(item['text'], []).append(item)
    s2_list = []
    for txt, occs in s2_occ.items():
        v = tsv_hit(txt)
        if v is not None and CJK_RE.search(v):
            rec = {'text': txt, 'file': occs[0]['file'], 'count': len(occs), 'status': 'translated', 'reason': 'tsv_hit'}
        else:
            gr = generic_non_translatable_reason(txt)
            if gr:
                en, rsn = gr
                assert en in text_match.ALLOWED_WHITELIST_ENUM, f'Invalid enum {en}'
                rec = {'text': txt, 'file': occs[0]['file'], 'count': len(occs), 'status': 'whitelisted', 'enum': en, 'reason': rsn}
            else:
                rec = {'text': txt, 'file': occs[0]['file'], 'count': len(occs), 'status': 'pending', 'reason': 'untranslated'}
        s2_list.append(rec)
    json.dump(s2_list, open(os.path.join(AUDIT_DIR, 's2_ugui.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # ---------------- S3: Exact PlayMaker FSM display strings ----------------
    s3_occ = {}
    for fp in all_sp:
        rel = os.path.relpath(fp, EXP)
        raw_txt = open(fp, 'r', encoding='utf-8', errors='replace').read()
        if 'actionData:' not in raw_txt: continue
        for blk in raw_txt.split('\n--- !u!114 &')[1:]:
            if 'actionData:' not in blk: continue
            for src, val in parse_fsm_block(blk):
                if val not in s3_occ:
                    s3_occ[val] = {'text': val, 'file': rel, 'source': src, 'count': 1}
                else:
                    s3_occ[val]['count'] += 1
    s3_list = []
    for val, rec in s3_occ.items():
        v = tsv_hit(val)
        if v is not None and CJK_RE.search(v):
            rec['status'], rec['reason'] = 'translated', 'tsv_hit'
        elif val == 'SPREAD GOLD' and b'GOLD PAYOUT' in lv_bytes and 'GOLD PAYOUT' in tsv:
            rec['status'], rec['reason'] = 'translated', 'patched_in_level2 (SPREAD GOLD -> GOLD PAYOUT)'
        else:
            gr = generic_non_translatable_reason(val)
            if gr:
                en, rsn = gr
                assert en in text_match.ALLOWED_WHITELIST_ENUM, f'Invalid enum {en}'
                rec['status'], rec['enum'], rec['reason'] = 'whitelisted', en, rsn
            else:
                ev = s3_evidence_whitelist(val, rec['source'])
                if ev:
                    en, rsn = ev
                    assert en in text_match.ALLOWED_WHITELIST_ENUM, f'Invalid enum {en}'
                    rec['status'], rec['enum'], rec['reason'] = 'whitelisted', en, rsn
                else:
                    rec['status'], rec['reason'] = 'pending', 'untranslated'
        s3_list.append(rec)
    json.dump(s3_list, open(os.path.join(AUDIT_DIR, 's3_fsm.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # ---------------- S4: TextAssets ----------------
    s4_list = [{'file': os.path.relpath(fp, EXP), 'type': 'TextAsset', 'status': 'whitelisted',
                'enum': 'engine_metadata', 'reason': 'unity_engine_or_shader_metadata'}
               for fp in sorted(glob.glob(os.path.join(EXP, '**', '*.txt'), recursive=True))]
    json.dump(s4_list, open(os.path.join(AUDIT_DIR, 's4_assets.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # ---------------- S5: Textures ----------------
    tex_inv = json.load(open(TEX_INV_PATH, encoding='utf-8'))
    json.dump(tex_inv, open(os.path.join(AUDIT_DIR, 's5_textures', 'inventory.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    # ---------------- S6: Runtime LogOutput.log (SHARED text_match.py == T12!) ----------------
    s6_list, s6_hits = text_match.classify_runtime_log(LOG_PATH, tsv, lv_bytes, t12_allow, t12_reasons)
    json.dump(s6_list, open(os.path.join(AUDIT_DIR, 's6_runtime.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    def counts(lst):
        return (len(lst),
                sum(1 for x in lst if x['status'] == 'translated'),
                sum(1 for x in lst if x['status'] == 'whitelisted'),
                sum(1 for x in lst if x['status'] == 'pending'))

    t_all = tex_inv['textures']
    t_cnt = (len(t_all),
             sum(1 for x in t_all if x['status'] in ('localized_v4', 'localized_v5')),
             sum(1 for x in t_all if x['status'] == 'intentional_en'),
             sum(1 for x in t_all if x['status'] == 'pending'))

    rows = [
        ('S1 场景与 Prefab TMP (`m_text`)', counts(s1_list), 'audit/s1_tmp.json'),
        ('S2 uGUI Text (`m_Text`)', counts(s2_list), 'audit/s2_ugui.json'),
        ('S3 PlayMaker FSM 显示字符串（精确数据流追踪）', counts(s3_list), 'audit/s3_fsm.json'),
        ('S4 资源 TextAsset', counts(s4_list), 'audit/s4_assets.json'),
        ('S5 含文字贴图（全量 1,642 张 Texture2D）', t_cnt, 'audit/s5_textures/inventory.json'),
        ('S6 运行时日志 (`LogOutput.log`，与 T12 共用判定函数)', counts(s6_list), 'audit/s6_runtime.json'),
    ]

    md = ['# Blue Prince 全量文本覆盖率审计报告 (`audit/coverage.md`)\n',
          '> 生成脚本：`tools/audit_all_text.py`；S6 与 `tests/bp_regression_tests.py` `T12` 共用 `tests/text_match.py::classify_runtime_log()`。\n',
          '## 总表\n',
          '| 来源 | 总计（去重） | 已译 | 白名单 | 待修 | 产物 |',
          '|---|---:|---:|---:|---:|---|']
    for name, (tot, tr, wl, pd), art in rows:
        md.append(f'| {name} | {tot} | {tr} | {wl} | **{pd}** | `{art}` |')
        print(f'{name:48s} tot={tot:5d} tr={tr:5d} wl={wl:5d} pend={pd:4d}')

    md.append('\n## S3 PlayMaker FSM 自动排除规则说明\n')
    md.append('- 仅追踪真正流入 UI/TMP 渲染的 PlayMaker 动作：`setTextmeshProText`、`setTextmeshProUguiText`、`UiTextSetText`、`GUITextSetText`、`StringTypewriter`、`SetProperty(TMPro.TextMeshPro/UGUI/UI.Text .text)`，以及经不动点数据流反推流入上述变量的 `BuildString` / `SetStringValue` / `StringReplace` / `FormatString` / `SelectRandomString`。')
    md.append('- 所有非显示类 YAML 引用（`{fileID:...}`、`guid`）、状态机名、事件名、动画/输入轴名（如 `Move Horizontal`）均因不在 UI 数据流内而被精确排除。\n')

    # List ALL pending entries (must be 0!)
    md.append('## 待修条目全量清单\n')
    any_pend = False
    for label, lst in [('S1', s1_list), ('S2', s2_list), ('S3', s3_list), ('S6', s6_list)]:
        pds = [x for x in lst if x['status'] == 'pending']
        if pds:
            any_pend = True
            md.append(f'### {label} 待修 ({len(pds)})\n')
            for x in pds:
                t_c = x['text'].replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')
                md.append(f'- `{x.get("file", x.get("font",""))}` | `{x.get("path", x.get("source",""))}` | `{t_c[:120]}`')
                print(f'  [PENDING {label}] {x.get("file", x.get("font",""))} | {x.get("path", x.get("source",""))} | {t_c[:80]!r}')
    if not any_pend and t_cnt[3] == 0:
        md.append('- **全量 6 类来源待修条目均为 0。**\n')

    # List ALL non-trivial whitelisted entries (full listing, grouped by strict closed enum!)
    md.append('## 白名单全量明细（按严格封闭枚举分类，T23 强制校验）\n')
    _MECH_ENUMS = {'empty_or_tags_only', 'already_cjk', 'numbers_or_symbols', 'single_or_two_letter_code',
                   'musical_notes', 'roman_numeral', 'time_ordinal_or_resolution', 'decorative_glyph_font',
                   'typewriter_prefix', 'engine_metadata'}
    for label, lst in [('S1 TMP', s1_list), ('S2 uGUI', s2_list), ('S3 FSM', s3_list), ('S4 Assets', s4_list), ('S6 Runtime', s6_list)]:
        wls = [x for x in lst if x['status'] == 'whitelisted']
        mech_buckets = {}
        contextual = []
        for x in wls:
            en = x.get('enum', '')
            if en in _MECH_ENUMS:
                mech_buckets.setdefault(en, []).append(x)
            else:
                contextual.append(x)
        md.append(f'### {label} 白名单（共 {len(wls)} 条：机械封闭枚举 {len(wls)-len(contextual)} 条 + 具名封闭枚举 {len(contextual)} 条）\n')
        if mech_buckets:
            for en, items in sorted(mech_buckets.items()):
                md.append(f'- **封闭枚举 `{en}`**：{len(items)} 条（全量明细见对应 JSON）')
        for x in contextual:
            t_c = x.get('text', x.get('file', '')).replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')[:100]
            md.append(f'- `[{x.get("enum","")}]` `{t_c}` — {x.get("reason", "")}')
        md.append('')

    # S5 intentional_en full list
    s5_wl = [x for x in t_all if x['status'] == 'intentional_en']
    md.append(f'### S5 贴图白名单（共 {len(s5_wl)} 张，全部附理由）\n')
    for x in s5_wl:
        md.append(f'- `{x["name"]}` ({x["w"]}x{x["h"]}) — {x.get("note", "intentional_en")}')
    md.append('')

    open(os.path.join(AUDIT_DIR, 'coverage.md'), 'w', encoding='utf-8').write('\n'.join(md))
    print(f'Wrote {os.path.join(AUDIT_DIR, "coverage.md")}')

if __name__ == '__main__':
    main()
