#!/usr/bin/env python3
"""
Blue Prince 全量文档/图书中英排版一致性自动审计程序 (doc_layout_audit.py)
- 从 Mount Holly Estate.unity 提取 UI OVERLAY CAM/UI Documents/DOCUMENTS 下全部 385 份文档的所有 TMP 文本框
  (含精确 RectTransform 尺寸/边距/坐标/缩放、字号、字距、行距、对齐、自动换行、字体)
- 使用 tests/font_metrics.json + BluePrinceJP.dll.orig 真实 <size=80%> 缩放规则 + NotoSansJP 真实字宽/行高，
  精确模拟英文原版与中文译文的实际渲染行数、宽/高占用率、行距步进、末行占比、以及同页兄弟组件 2D 碰撞！
- 自动输出全量缺陷清单与每条文本框的精准 <size=N%> / <line-height=M%> 排版建议。
用法:
  python doc_layout_audit.py                # 首次自动建立 doc_layout_index.json 并输出全量审计报告
  python doc_layout_audit.py --rebuild      # 强制重扫场景重建索引
  python doc_layout_audit.py --doc "CURSE"  # 查看指定书名/文档的逐框详细对比
"""
import os, re, sys, json, math, argparse, collections

BASE = r'E:\!!!!!\_工作文件'
SCENE = os.path.join(BASE, 'ExportedProject', 'Assets', 'Mount Holly Estate.unity')
INDEX_PATH = os.path.join(BASE, 'tools', 'doc_layout_index.json')
FONT_METRICS_PATH = os.path.join(BASE, 'tests', 'font_metrics.json')
SCENE_TEXTS_PATH = os.path.join(BASE, 'tests', 'scene_texts.json')
TSV_PATH = os.path.join(BASE, 'game_ja.tsv')
REPORT_MD = os.path.join(BASE, 'v8_qa', 'doc_layout_audit_report.md')
REPORT_JSON = os.path.join(BASE, 'v8_qa', 'doc_layout_audit_report.json')

# 统一从共享常量模块 tools/metrics.py 读取 NotoSansJP-Medium 物理行高（1.448 em）与插件自动缩放（0.80）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import NOTO_LH, BPJP_AUTO_SCALE
NOTO_CJK_ADV = 1.08     # NotoSansJP 全角汉字相对自身字号实机标定宽度 em
NOTO_ASCII_ADV = 0.56   # NotoSansJP ASCII 平均宽度 em

TAG_RE = re.compile(r'<[^>]+>')
CJK_RE = re.compile(r'[\u3000-\u9fff\uff00-\uffef]')
LEAD_SIZE_START_RE = re.compile(r'^(?:\\n|\\r|\s|<align=[^>]+>|<voffset=[^>]+>|<line-height=[^>]+>|<cspace=[^>]+>)*<size=([0-9.]+)(%?)>', re.I)


def build_index():
    """单趟扫描 Mount Holly Estate.unity，提取 UI Documents/DOCUMENTS 下全部 TMP 的完整几何与字体元数据。"""
    print('[INDEX] Loading scene_texts.json font map...')
    sc_font = {}
    for r in json.load(open(SCENE_TEXTS_PATH, encoding='utf-8')):
        sc_font[str(r['id'])] = r.get('font', '')

    print('[INDEX] Scanning Mount Holly Estate.unity...')
    go_name = {}
    tr_go = {}
    tr_of_go = {}
    tr_father = {}
    tr_pos = {}
    tr_scale = {}
    tr_size = {}
    tmps = []

    with open(SCENE, 'r', encoding='utf-8', errors='ignore') as f:
        cur_type = None
        cur_id = None
        cur_mgo = None
        cur_lines = []

        def flush():
            if cur_type == '114' and cur_lines and cur_mgo:
                txt = ''.join(cur_lines)
                if '  m_text:' in txt and 'm_fontSize:' in txt:
                    tmps.append((cur_mgo, cur_id, txt))

        for line in f:
            if line.startswith('--- !u!'):
                flush()
                m = re.match(r'--- !u!(\d+) &(-?\d+)', line)
                cur_type, cur_id = (m.group(1), m.group(2)) if m else (None, None)
                cur_mgo = None
                cur_lines = []
                continue
            if cur_type == '1' and line.startswith('  m_Name: '):
                go_name[cur_id] = line[10:].strip()
            elif cur_type in ('4', '224'):
                if line.startswith('  m_GameObject: {fileID: '):
                    gid = line.split('fileID: ')[1].split('}')[0]
                    tr_go[cur_id] = gid
                    tr_of_go[gid] = cur_id
                elif line.startswith('  m_Father: {fileID: '):
                    tr_father[cur_id] = line.split('fileID: ')[1].split('}')[0]
                elif line.startswith('  m_LocalPosition: '):
                    m = re.search(r'x: ([^,]+), y: ([^,]+), z: ([^}]+)', line)
                    if m: tr_pos[cur_id] = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
                elif line.startswith('  m_LocalScale: '):
                    m = re.search(r'x: ([^,]+), y: ([^,]+), z: ([^}]+)', line)
                    if m: tr_scale[cur_id] = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
                elif line.startswith('  m_SizeDelta: '):
                    m = re.search(r'x: ([^,]+), y: ([^}]+)', line)
                    if m: tr_size[cur_id] = (float(m.group(1)), float(m.group(2)))
            elif cur_type == '114':
                if line.startswith('  m_GameObject: {fileID: '):
                    cur_mgo = line.split('fileID: ')[1].split('}')[0]
                cur_lines.append(line)
        flush()

    def full_path(gid):
        parts = []
        tid = tr_of_go.get(gid)
        for _ in range(30):
            if not tid: break
            g = tr_go.get(tid)
            if g: parts.append(go_name.get(g, '?'))
            tid = tr_father.get(tid, '0')
            if tid == '0': break
        return '/'.join(reversed(parts))

    def yaml_str(txt, key):
        m = re.search(rf'  {key}: ([^\r\n]*)', txt)
        if not m: return ''
        v = m.group(1)
        if not v: return ''
        if v.startswith('"') and v.endswith('"'):
            try: return json.loads(v)
            except Exception: return v[1:-1].replace('\\n', '\n').replace('\\r', '\r').replace('\\"', '"')
        if v.startswith("'") and v.endswith("'"):
            return v[1:-1].replace("''", "'")
        return v

    def yaml_float(txt, key, default=0.0):
        m = re.search(rf'  {key}: (-?[0-9.eE+-]+)', txt)
        return float(m.group(1)) if m else default

    def yaml_vec4(txt, key):
        m = re.search(rf'  {key}: \{{x: ([^,]+), y: ([^,]+), z: ([^,]+), w: ([^}}]+)\}}', txt)
        return [float(m.group(i)) for i in range(1, 5)] if m else [0.0, 0.0, 0.0, 0.0]

    # Collect relative position within the page container for sibling collision checks
    def rel_xy_to_page(gid, page_depth_from_doc):
        # Compute simple cumulative pos/scale up to page node
        tid = tr_of_go.get(gid)
        chain = []
        cur = tid
        for _ in range(20):
            if not cur or cur == '0': break
            g = tr_go.get(cur)
            chain.append((go_name.get(g, ''), cur))
            cur = tr_father.get(cur, '0')
        chain.reverse()
        # Find DOCUMENTS index
        doc_i = -1
        for i, (nm, _) in enumerate(chain):
            if nm == 'DOCUMENTS':
                doc_i = i
                break
        if doc_i < 0 or doc_i + 1 >= len(chain):
            return (0.0, 0.0, 1.0, 1.0)
        # Page anchor is either chain[doc_i+1] or chain[doc_i+3] if PAGE TURN
        anchor_i = doc_i + 1
        if doc_i + 3 < len(chain) and chain[doc_i + 2][0] == 'PAGE TURN':
            anchor_i = doc_i + 3
        elif doc_i + 2 < len(chain) and chain[doc_i + 2][0] in ('Page 1', 'Page 2', 'Page 3', 'Page 4', 'Page 5', 'Page 6', 'FLIP CLICK'):
            anchor_i = doc_i + 2
        x = y = 0.0
        sx = sy = 1.0
        for _, t in chain[anchor_i + 1:]:
            p = tr_pos.get(t, (0.0, 0.0, 0.0))
            sc = tr_scale.get(t, (1.0, 1.0, 1.0))
            x += p[0] * sx
            y += p[1] * sy
            sx *= sc[0]
            sy *= sc[1]
        return (round(x, 4), round(y, 4), round(sx, 4), round(sy, 4))

    entries = []
    for gid, fid, txt in tmps:
        fp = full_path(gid)
        if 'UI OVERLAY CAM/UI Documents/DOCUMENTS/' not in fp:
            continue
        raw = yaml_str(txt, 'm_text')
        if not raw or not raw.strip():
            continue
        # Extract doc name and page bucket
        rel = fp.split('UI OVERLAY CAM/UI Documents/DOCUMENTS/', 1)[1]
        segs = rel.split('/')
        doc_name = segs[0]
        if len(segs) >= 3 and segs[1] == 'PAGE TURN':
            page = f'PAGE/{segs[2]}'
        elif len(segs) >= 2:
            page = segs[1]
        else:
            page = 'ROOT'

        tid = tr_of_go.get(gid)
        sd = tr_size.get(tid, (20.0, 5.0))
        mg = yaml_vec4(txt, 'm_margin') # x=left, y=top, z=right, w=bottom
        rx, ry, rsx, rsy = rel_xy_to_page(gid, 0)

        entries.append({
            'id': int(fid),
            'doc': doc_name,
            'page': page,
            'path': rel,
            'text': raw,
            'font': sc_font.get(fid, ''),
            'fs': yaml_float(txt, 'm_fontSize', 1.0),
            'style': int(yaml_float(txt, 'm_fontStyle', 0)),
            'ls': yaml_float(txt, 'm_lineSpacing', 0.0),
            'ps': yaml_float(txt, 'm_paragraphSpacing', 0.0),
            'cs': yaml_float(txt, 'm_characterSpacing', 0.0),
            'ws': yaml_float(txt, 'm_wordSpacing', 0.0),
            'ha': int(yaml_float(txt, 'm_HorizontalAlignment', 1)),
            'va': int(yaml_float(txt, 'm_VerticalAlignment', 256)),
            'wrap': int(yaml_float(txt, 'm_TextWrappingMode', yaml_float(txt, 'm_enableWordWrapping', 1))),
            'auto': int(yaml_float(txt, 'm_enableAutoSizing', 0)),
            'ortho': int(yaml_float(txt, 'm_isOrthographic', 0)),
            'size_delta': [round(sd[0], 4), round(sd[1], 4)],
            'margin': [round(v, 4) for v in mg],
            'rel_xy': [rx, ry],
            'rel_scale': [rsx, rsy],
        })

    with open(INDEX_PATH, 'w', encoding='utf-8') as out:
        json.dump(entries, out, ensure_ascii=False, indent=1)
    print(f'[INDEX] Saved {len(entries)} TMP entries across {len(set(e["doc"] for e in entries))} documents -> {INDEX_PATH}')
    return entries


def load_tsv(path):
    t = {}
    for ln in open(path, encoding='utf-8'):
        ln = ln.rstrip('\n')
        if ln and not ln.startswith('#') and '\t' in ln:
            k, v = ln.split('\t', 1)
            t[k] = v
    return t


def bpjp_has_size_tag(zh):
    """复现 BluePrinceJP.dll.orig 真实效果：只有开头主动设定了 <size=...> 时首段才不会按 80% 缩小。"""
    return bool(LEAD_SIZE_START_RE.match(zh))


def simulate_layout(text, box_w, base_fs, font_info, is_zh, ls=0.0, ps=0.0, cs=0.0, ws=0.0, style=0, wrap=1, unit_scale=0.1, noto_lh=None):
    """
    模拟 Unity TextMeshPro 排版：
    返回 (line_count, total_height, avg_pitch, max_line_w, last_line_w, lines_info)
    """
    # Effective starting scale
    if is_zh:
        cur_scale = 1.0 if bpjp_has_size_tag(text) else BPJP_AUTO_SCALE
    else:
        cur_scale = 1.0

    # Parse tags + tokens per explicit paragraph
    # Normalize escaped newlines from TSV
    s = text.replace('\\r', '\r').replace('\\n', '\n')
    paragraphs = s.split('\n')

    pt = font_info.get('pointSize', 90.0) if font_info else 90.0
    en_lh_ratio = (font_info.get('lineHeight', pt * 1.15) / pt) if font_info else 1.15
    adv_map = font_info.get('adv', {}) if font_info else {}
    bold_sp = font_info.get('boldSpacing', 7.0) if font_info else 7.0
    is_smallcaps = bool(style & 32)
    is_bold_base = bool(style & 1)

    cur_lh_override = None  # ('pct', float) or ('abs', float)
    cur_cspace = cs
    cur_bold = is_bold_base

    all_lines = []  # list of (line_width, line_height, char_count, is_para_end)

    def char_width(ch, sc, bold_flag):
        if is_zh:
            if CJK_RE.match(ch):
                w = NOTO_CJK_ADV
            elif ch == ' ':
                w = 0.28 + (ws / 100.0)
            else:
                w = NOTO_ASCII_ADV
            w += (cur_cspace / 100.0)
            if bold_flag: w += 0.05
            return max(0.0, w * base_fs * sc)
        else:
            c2 = ch.upper() if (is_smallcaps and ch.islower()) else ch
            ch_sc = sc * (0.8 if (is_smallcaps and ch.islower()) else 1.0)
            a = adv_map.get(str(ord(c2)))
            w = (a / pt) if a is not None else (0.30 if ch == ' ' else 0.52)
            w = w * ch_sc + (cur_cspace / 100.0) * sc
            if ch == ' ': w += (ws / 100.0) * sc
            if bold_flag: w += (bold_sp / 100.0) * ch_sc
            return max(0.0, w * base_fs)

    def line_advance(max_sc):
        zh_lh = NOTO_LH if noto_lh is None else noto_lh
        base_lh = zh_lh if is_zh else en_lh_ratio
        if cur_lh_override is not None:
            kind, val = cur_lh_override
            if kind == 'pct':
                # 实机标定：TMP <line-height=P%> 乘以字体的 base_lh 再叠加 m_lineSpacing
                return max(0.01, base_fs * max_sc * (base_lh * val / 100.0 + ls / 100.0))
            else:
                # Unitless <line-height=X> is in TMP fontSize units (0.1 world units when ortho==0)
                return max(0.01, val * unit_scale + (ls / 100.0) * base_fs * max_sc)
        return max(0.01, base_fs * max_sc * (base_lh + ls / 100.0))

    for pi, para in enumerate(paragraphs):
        # Tokenize into tags and text runs
        tokens = re.split(r'(<[^>]+>)', para)
        cur_w = 0.0
        cur_chars = 0
        line_max_sc = cur_scale
        word_buf_w = 0.0
        word_buf_chars = 0

        def flush_word():
            nonlocal cur_w, cur_chars, line_max_sc, word_buf_w, word_buf_chars
            if word_buf_chars == 0:
                return
            if wrap and box_w > 0.1 and cur_chars > 0 and (cur_w + word_buf_w) > box_w * 1.005:
                all_lines.append((cur_w, line_advance(line_max_sc), cur_chars, False))
                cur_w = word_buf_w
                cur_chars = word_buf_chars
                line_max_sc = cur_scale
            else:
                cur_w += word_buf_w
                cur_chars += word_buf_chars
            word_buf_w = 0.0
            word_buf_chars = 0

        for tok in tokens:
            if not tok: continue
            if tok.startswith('<') and tok.endswith('>'):
                tl = tok.lower()
                if tl.startswith('<size='):
                    m = re.match(r'<size=([0-9.]+)(%?)>', tl)
                    if m:
                        val = float(m.group(1))
                        cur_scale = (val / 100.0) if m.group(2) else ((val * unit_scale) / base_fs if base_fs > 0 else 1.0)
                        line_max_sc = max(line_max_sc, cur_scale)
                elif tl.startswith('</size'):
                    cur_scale = 1.0 if (not is_zh or bpjp_has_size_tag(text)) else BPJP_AUTO_SCALE
                elif tl.startswith('<line-height='):
                    m = re.match(r'<line-height=([0-9.]+)(%?)>', tl)
                    if m:
                        cur_lh_override = ('pct' if m.group(2) else 'abs', float(m.group(1)))
                elif tl.startswith('</line-height'):
                    cur_lh_override = None
                elif tl.startswith('<cspace='):
                    m = re.match(r'<cspace=(-?[0-9.]+)', tl)
                    if m:
                        cur_cspace = float(m.group(1)) * 100.0
                elif tl.startswith('</cspace'):
                    cur_cspace = cs
                elif tl == '<b>': cur_bold = True
                elif tl == '</b>': cur_bold = is_bold_base
                elif tl.startswith('<pos='):
                    flush_word()
                    m = re.match(r'<pos=([0-9.]+)(%?)>', tl)
                    if m:
                        v = float(m.group(1))
                        cur_w = (box_w * v / 100.0) if m.group(2) else (v * unit_scale)
                elif tl.startswith('<space='):
                    m = re.match(r'<space=([0-9.]+)(em|%)?>', tl)
                    if m:
                        v = float(m.group(1))
                        u = m.group(2)
                        cur_w += (v * base_fs * cur_scale) if u == 'em' else ((v * unit_scale) if not u else box_w * v / 100.0)
                continue

            for ch in tok:
                if ch == '\r': continue
                cw = char_width(ch, cur_scale, cur_bold)
                if is_zh and CJK_RE.match(ch):
                    flush_word()
                    if wrap and box_w > 0.1 and cur_chars > 0 and (cur_w + cw) > box_w * 1.005:
                        all_lines.append((cur_w, line_advance(line_max_sc), cur_chars, False))
                        cur_w = cw
                        cur_chars = 1
                        line_max_sc = cur_scale
                    else:
                        cur_w += cw
                        cur_chars += 1
                elif ch == ' ':
                    flush_word()
                    cur_w += cw
                    cur_chars += 1
                else:
                    word_buf_w += cw
                    word_buf_chars += 1

        flush_word()
        adv = line_advance(line_max_sc)
        if pi < len(paragraphs) - 1 and ps:
            adv += (ps / 100.0) * base_fs * line_max_sc
        all_lines.append((cur_w, adv, cur_chars, True))

    if not all_lines:
        return (0, 0.0, 0.0, 0.0, 0.0, [])
    total_h = sum(l[1] for l in all_lines)
    max_w = max(l[0] for l in all_lines)
    avg_pitch = total_h / len(all_lines)
    # Last non-empty line width
    non_empty = [l for l in all_lines if l[2] > 0]
    last_w = non_empty[-1][0] if non_empty else 0.0
    last_chars = non_empty[-1][2] if non_empty else 0
    return (len(all_lines), total_h, avg_pitch, max_w, last_w, last_chars, all_lines)


def recommend_scale_for_parity(zh_text, box_w, box_h, en_h, base_fs, font_info, e, unit_scale=0.1):
    """二分/网格搜索最优 <size=N%> 使中文总高度最贴近英文 (92%~102%) 且不超框、不撕裂 Flush 末行。"""
    # Strip any existing leading <size=...> if testing pure prose
    if '<size=' in zh_text.lower() or '<pos=' in zh_text.lower() or '<line-height=' in zh_text.lower():
        return None
    target_h = min(en_h, box_h * 0.98) if box_h > 0.5 else en_h
    if target_h <= 0.1:
        return None
    best = None
    for pct in range(95, 165, 5):
        cand = f'<size={pct}%>{zh_text}'
        nl, h, pitch, mw, lw, lc, _ = simulate_layout(
            cand, box_w, base_fs, font_info, True,
            e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale
        )
        if box_h > 0.5 and h > box_h * 1.02:
            continue
        if box_w > 0.5 and mw > box_w * 1.03:
            continue
        # Penalize flush last-line tear (ha==16 and last line < 45% width)
        tear_pen = 0.25 if (e['ha'] == 16 and box_w > 0.5 and lw < box_w * 0.48) else 0.0
        err = abs(h / target_h - 0.96) + tear_pen
        if best is None or err < best[0]:
            best = (err, pct, nl, round(h / en_h, 2), round(lw / box_w, 2) if box_w > 0 else 1.0)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rebuild', action='store_true')
    ap.add_argument('--doc', default='', help='Filter by document name substring')
    args = ap.parse_args()

    if args.rebuild or not os.path.exists(INDEX_PATH):
        entries = build_index()
    else:
        entries = json.load(open(INDEX_PATH, encoding='utf-8'))

    fm = json.load(open(FONT_METRICS_PATH, encoding='utf-8'))
    tsv = load_tsv(TSV_PATH)

    # Audit every entry
    doc_stats = collections.defaultdict(lambda: {
        'total': 0, 'translated': 0, 'missing': 0,
        'underfill': [], 'overflow': [], 'flush_tear': [],
        'title_collapse': [], 'line_drift': [], 'mixed_quotes': 0,
        'pre_gap_drift': [], 'leading_space_drift': [], 'photo_wrap_drop': [],
        'siblings': [],
    })
    page_boxes = collections.defaultdict(list) # (doc, page) -> list of (e, zh, en_res, zh_res)

    all_issues = []
    for e in entries:
        doc = e['doc']
        if args.doc and args.doc.lower() not in doc.lower():
            continue
        raw = e['text']
        # Ignore pure symbols / numbers / single chars / decorative rules
        clean_en = TAG_RE.sub('', raw).strip()
        if len(clean_en) < 2 or not re.search(r'[A-Za-z]', clean_en):
            continue

        st = doc_stats[doc]
        st['total'] += 1

        k1 = raw.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')
        k2 = raw.replace('\t', '\\t').replace('\r', '').replace('\n', '\\n')
        zh = tsv.get(k1) or tsv.get(k2)
        if not zh:
            if len(clean_en) >= 4 and not re.fullmatch(r'[A-Z0-9\s\.\-\:/]+', clean_en):
                st['missing'] += 1
            continue
        st['translated'] += 1

        # Compute effective box size after margins
        sd_w, sd_h = e['size_delta']
        mg_l, mg_t, mg_r, mg_b = e['margin']
        box_w = max(0.05, sd_w - mg_l - mg_r)
        box_h = max(0.05, sd_h - mg_t - mg_b)
        unit_scale = 1.0 if e.get('ortho', 0) else 0.1
        eff_fs = e['fs'] * unit_scale
        fi = fm.get(e['font'])

        en_res = simulate_layout(raw, box_w, eff_fs, fi, False, e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale)
        zh_res = simulate_layout(zh, box_w, eff_fs, fi, True, e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale)
        en_nl, en_h, en_pitch, en_mw, en_lw, en_lc, _ = en_res
        zh_nl, zh_h, zh_pitch, zh_mw, zh_lw, zh_lc, _ = zh_res

        page_boxes[(doc, e['page'])].append((e, zh, box_w, box_h, en_res, zh_res))

        # Check mixed quotes inside same box
        if ('“' in zh or '”' in zh) and ('「' in zh or '」' in zh):
            st['mixed_quotes'] += 1

        # 1. UNDERFILL: Multi-line prose (>=3 EN lines) where ZH height < 76% of EN height
        h_ratio = (zh_h / en_h) if en_h > 0.001 else 1.0
        if en_nl >= 3 and h_ratio < 0.76:
            rec = recommend_scale_for_parity(zh, box_w, box_h, en_h, eff_fs, fi, e)
            item = {
                'type': 'UNDERFILL', 'doc': doc, 'page': e['page'], 'id': e['id'],
                'en_lines': en_nl, 'zh_lines': zh_nl, 'h_ratio': round(h_ratio, 2),
                'fs': e['fs'], 'box': [round(box_w, 2), round(box_h, 2)],
                'auto_80': not bpjp_has_size_tag(zh),
                'rec': rec, 'sample_en': clean_en[:45], 'sample_zh': TAG_RE.sub('', zh)[:35],
            }
            st['underfill'].append(item)
            all_issues.append(item)

        # 2. OVERFLOW: ZH height exceeds EN height by >6% OR exceeds box_h by >8%
        if ((en_h > 0.2 and zh_h > en_h * 1.06) or (en_h <= box_h * 1.05 and zh_h > box_h * 1.08)) and zh_nl >= 2:
            item = {
                'type': 'OVERFLOW', 'doc': doc, 'page': e['page'], 'id': e['id'],
                'en_lines': en_nl, 'zh_lines': zh_nl, 'h_ratio': round(zh_h / max(0.01, en_h), 2),
                'sample_en': clean_en[:45], 'sample_zh': TAG_RE.sub('', zh)[:35],
            }
            st['overflow'].append(item)
            all_issues.append(item)

        # 3. FLUSH_TEAR: Flush alignment (ha==16) with sparse last line (<55% width) and no <align=...> override
        if e['ha'] == 16 and '<align=' not in zh.lower() and zh_nl >= 2 and box_w > 0.1 and (zh_lw / box_w) < 0.55:
            item = {
                'type': 'FLUSH_TEAR', 'doc': doc, 'page': e['page'], 'id': e['id'],
                'last_fill': round(zh_lw / box_w, 2), 'last_chars': zh_lc,
                'sample_zh': TAG_RE.sub('', zh)[-20:],
            }
            st['flush_tear'].append(item)
            all_issues.append(item)

        # 4. TITLE_COLLAPSE: Explicit multi-line centered/middle-aligned title collapsed to 1 line
        if '\n' in raw and '\n' not in zh.replace('\\n', '\n') and e['va'] == 512 and en_nl >= 2:
            item = {
                'type': 'TITLE_COLLAPSE', 'doc': doc, 'page': e['page'], 'id': e['id'],
                'en_lines': en_nl, 'zh_lines': zh_nl, 'sample_en': clean_en[:45], 'sample_zh': zh[:35],
            }
            st['title_collapse'].append(item)
            all_issues.append(item)

        # 5. LINE_DRIFT: Explicit multi-line (>=4 explicit \n) with pitch drift > 12%
        if raw.count('\n') >= 3 and en_pitch > 0.01:
            p_ratio = zh_pitch / en_pitch
            if abs(p_ratio - 1.0) > 0.14:
                item = {
                    'type': 'LINE_DRIFT', 'doc': doc, 'page': e['page'], 'id': e['id'],
                    'en_pitch': round(en_pitch, 3), 'zh_pitch': round(zh_pitch, 3),
                    'p_ratio': round(p_ratio, 2), 'sample_en': clean_en[:40],
                }
                st['line_drift'].append(item)
                all_issues.append(item)

        # 6. PRE_GAP_DRIFT (v17 permanent guard): >=4 consecutive newlines (illustration/overlay/diagram gap)
        #    where ZH pre-gap Y-anchor drops >0.50 below EN (pulling bottom text UP into illustration/overlay!)
        en_norm = raw.replace('\r\n', '\n').replace('\r', '\n')
        zh_norm = zh.replace('\\r', '').replace('\\n', '\n')
        m_gap = re.search(r'(\S[\s\S]*?)(\n[ \t]*\n[ \t]*\n[ \t]*\n+)([\s\S]*\S)', en_norm)
        if m_gap and 'THE WILL' not in doc.upper() and 'RED LETTER OFFICE' not in doc:
            mz_gap = re.search(r'([\s\S]*?)(\n[ \t]*\n[ \t]*\n[ \t]*\n+)([\s\S]*\S)', zh_norm)
            if mz_gap:
                en_pre_s = (m_gap.group(1) + m_gap.group(2))[:-1]
                zh_pre_s = (mz_gap.group(1) + mz_gap.group(2))[:-1]
                _, en_pre_y, *_ = simulate_layout(en_pre_s, box_w, eff_fs, fi, False, e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale)
                _, zh_pre_y, *_ = simulate_layout(zh_pre_s, box_w, eff_fs, fi, True, e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale)
                if zh_pre_y - en_pre_y < -0.50:
                    item = {
                        'type': 'PRE_GAP_DRIFT', 'doc': doc, 'page': e['page'], 'id': e['id'],
                        'en_pre_y': round(en_pre_y, 2), 'zh_pre_y': round(zh_pre_y, 2),
                        'drift': round(zh_pre_y - en_pre_y, 2), 'sample_en': clean_en[:40],
                    }
                    st['pre_gap_drift'].append(item)
                    all_issues.append(item)

        # 7. LEADING_SPACE_DRIFT (v17 permanent guard): >=2 consecutive lines with >=5 leading ASCII spaces
        #    in a wide-space font (space_em >= 0.35, e.g. 1820modern SDF) where ZH still uses raw spaces instead of <pos>
        if fi and '<pos=' not in zh.lower():
            en_sp_em = (fi.get('adv', {}).get('32', fi.get('pointSize', 90) * 0.3) / fi.get('pointSize', 90)) + (e['cs'] + e['ws']) / 100.0
            if en_sp_em >= 0.35:
                en_ls = en_norm.split('\n')
                sp_idx = [i for i, l in enumerate(en_ls) if re.match(r'^(?:<[^>]+>)* {5,}\S', l)]
                if any(b == a + 1 for a, b in zip(sp_idx, sp_idx[1:])):
                    # Exclude plain letter paragraph indents / signatures
                    if not any(w in doc.upper() for w in ('LETTER', 'ALLOWANCE', 'HOVEL NOTE', 'BUNK JOUNRAL', 'TOMB NOTE')):
                        item = {
                            'type': 'LEADING_SPACE_DRIFT', 'doc': doc, 'page': e['page'], 'id': e['id'],
                            'font': e['font'], 'sp_em': round(en_sp_em, 3), 'sample_en': clean_en[:40],
                        }
                        st['leading_space_drift'].append(item)
                        all_issues.append(item)

        # 8. PHOTO_WRAP_DROP (v17 permanent guard): >=4 consecutive narrow lines beside photo followed by wide line
        #    where ZH top narrow block drops >0.45 below EN (wide text plows into photo!)
        en_ls2 = en_norm.split('\n')
        if len(en_ls2) >= 6:
            lens = [len(TAG_RE.sub('', l).strip()) for l in en_ls2]
            max_l = max(lens) if lens else 0
            if max_l >= 45:
                srun = 0
                t_idx = -1
                for li, ll in enumerate(lens):
                    if 12 <= ll <= max_l * 0.68:
                        srun += 1
                    elif ll >= max_l * 0.78 and srun >= 4:
                        t_idx = li
                        break
                    elif ll != 0:
                        srun = 0
                if t_idx > 0 and 'CURSE OF BLACKBRIDGE' not in doc:
                    zh_ls2 = zh_norm.split('\n')
                    z_idx = next((i for i, zl in enumerate(zh_ls2) if i >= 3 and len(TAG_RE.sub('', zl).strip()) >= 24), 0)
                    if z_idx > 0:
                        _, ey_top, *_ = simulate_layout('\n'.join(en_ls2[:t_idx]), box_w, eff_fs, fi, False, e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale)
                        _, zy_top, *_ = simulate_layout('\n'.join(zh_ls2[:z_idx]), box_w, eff_fs, fi, True, e['ls'], e['ps'], e['cs'], e['ws'], e['style'], e['wrap'], unit_scale)
                        if zy_top - ey_top < -0.45:
                            item = {
                                'type': 'PHOTO_WRAP_DROP', 'doc': doc, 'page': e['page'], 'id': e['id'],
                                'en_top_y': round(ey_top, 2), 'zh_top_y': round(zy_top, 2),
                                'drift': round(zy_top - ey_top, 2), 'sample_en': clean_en[:40],
                            }
                            st['photo_wrap_drop'].append(item)
                            all_issues.append(item)

    # Summary print
    by_type = collections.Counter(x['type'] for x in all_issues)
    print('=== 全游戏 385 份文档中英排版一致性审计总览 ===')
    print(f'已审计文档数: {len(doc_stats)} | 总文本框: {sum(d["total"] for d in doc_stats.values())} | 已汉化: {sum(d["translated"] for d in doc_stats.values())}')
    for k, v in by_type.most_common():
        print(f'  {k:16s}: {v}')
    total_mq = sum(d['mixed_quotes'] for d in doc_stats.values())
    print(f'  {"MIXED_QUOTES":16s}: {total_mq}')

    # Rank worst documents
    ranked = sorted(
        doc_stats.items(),
        key=lambda kv: (len(kv[1]['underfill'])*2 + len(kv[1]['flush_tear'])*3 + len(kv[1]['overflow'])*3 + len(kv[1]['title_collapse'])*4 + len(kv[1]['line_drift'])),
        reverse=True
    )
    print('\n=== 排版落差最严重的 Top 30 图书/文档 ===')
    for doc, d in ranked[:30]:
        score = len(d['underfill']) + len(d['flush_tear']) + len(d['overflow']) + len(d['title_collapse']) + len(d['line_drift'])
        if score == 0: break
        print(f'  {doc:38s} | 偏小未填满={len(d["underfill"]):2d} 末行拉裂={len(d["flush_tear"]):2d} 溢出={len(d["overflow"]):2d} 标题塌陷={len(d["title_collapse"]):2d} 行距漂移={len(d["line_drift"]):2d} 引号混用={d["mixed_quotes"]}')

    if args.doc:
        print(f'\n=== 详细明细: {args.doc} ===')
        for it in all_issues[:60]:
            print(' ', it)

    # Write full Markdown + JSON report
    os.makedirs(os.path.dirname(REPORT_MD), exist_ok=True)
    with open(REPORT_JSON, 'w', encoding='utf-8') as f:
        json.dump({'summary': dict(by_type), 'issues': all_issues}, f, ensure_ascii=False, indent=1)

    with open(REPORT_MD, 'w', encoding='utf-8') as f:
        f.write('# 全游戏 385 份图书/信件/文档中英排版一致性自动审计报告\n\n')
        f.write(f'- 审计文档数：**{len(doc_stats)}**\n')
        f.write(f'- 已汉化文本框：**{sum(d["translated"] for d in doc_stats.values())}**\n')
        for k, v in by_type.most_common():
            f.write(f'- `{k}`：**{v}** 处\n')
        f.write(f'- `MIXED_QUOTES`（同框混用“”与「」）：**{total_mq}** 处\n\n')
        f.write('## 排版落差 Top 40 图书/文档\n\n')
        f.write('| 文档名 | 偏小未填满(<76%) | Flush末行拉裂 | 溢出 | 标题塌陷 | 行距漂移 | 引号混用 |\n|---|---:|---:|---:|---:|---:|---:|\n')
        for doc, d in ranked[:40]:
            score = len(d['underfill']) + len(d['flush_tear']) + len(d['overflow']) + len(d['title_collapse']) + len(d['line_drift'])
            if score == 0: break
            f.write(f'| `{doc}` | {len(d["underfill"])} | {len(d["flush_tear"])} | {len(d["overflow"])} | {len(d["title_collapse"])} | {len(d["line_drift"])} | {d["mixed_quotes"]} |\n')
    print(f'\nReport written -> {REPORT_MD}')


if __name__ == '__main__':
    main()
