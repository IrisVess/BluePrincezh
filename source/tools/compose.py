"""Merge a Gemini-translated sheet back onto the original textures.
Only the regions where text changed are taken from Gemini; everything else keeps the original pixels.
Usage: python3 compose.py <manifest.json> <orig_sheet.png> <gemini_img> <tex_dir> <out_dir> [preview.png]
"""
import sys, json, os
import cv2, numpy as np

man, orig_sheet, gem_path, tex_dir, out_dir = sys.argv[1:6]
preview = sys.argv[6] if len(sys.argv) > 6 else None
os.makedirs(out_dir, exist_ok=True)
sheet_name = os.path.basename(orig_sheet)
tiles = [m for m in json.load(open(man)) if m['sheet'] == sheet_name]
S = tiles[0]['sheet_size']
gem = cv2.imread(gem_path, cv2.IMREAD_COLOR)
gem = cv2.resize(gem, (S, S), interpolation=cv2.INTER_AREA)

def align(orig, cand):
    """ECC affine alignment of cand onto orig (both BGR, same size)."""
    g1 = cv2.GaussianBlur(cv2.cvtColor(orig, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    g2 = cv2.GaussianBlur(cv2.cvtColor(cand, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        _, warp = cv2.findTransformECC(g1, g2, warp, cv2.MOTION_AFFINE,
                                       (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), None, 5)
    except cv2.error:
        pass
    h, w = orig.shape[:2]
    return cv2.warpAffine(cand, warp, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE), warp

import subprocess, tempfile
def text_region(img, n):
    """Area around the English captions (tesseract word boxes), grown to leave room for the Chinese."""
    with tempfile.NamedTemporaryFile(suffix='.png') as f:
        up = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        cv2.imwrite(f.name, up)
        out = subprocess.run(['tesseract', f.name, '-', '--psm', '11', 'tsv'], capture_output=True, text=True).stdout
    reg = np.zeros((n, n), np.uint8); found = 0
    for line in out.splitlines()[1:]:
        c = line.split('\t')
        if len(c) < 12: continue
        w = c[11].strip()
        try: conf = float(c[10])
        except ValueError: continue
        if conf < 30 or len([ch for ch in w if ch.isalnum()]) < 2: continue
        x, y, bw, bh = [int(v) // 2 for v in c[6:10]]
        if bh > n * 0.3 or bw > n * 0.95: continue
        reg[max(0, y - bh // 3):y + bh + bh // 3, max(0, x - bh // 3):x + bw + bh // 3] = 1; found += 1
    if not found:
        return None
    reg = cv2.dilate(reg, cv2.getStructuringElement(cv2.MORPH_RECT, (int(n * 0.14) | 1, int(n * 0.07) | 1)))
    return reg

import re
ALL = json.load(open(man))
def group_of(f):
    m = re.match(r'^(.*)-(n|e|s|w|ne|nw|se|sw|ew|ns|4)(_0)?\.png$', f)
    return m.group(1) if m else f
def caption_mask(t, n):
    """Captions are an overlay that is identical on every orientation of the same room,
    while the artwork rotates: pixels that agree across siblings are the caption."""
    sib = [m['file'] for m in ALL if group_of(m['file']) == group_of(t['file']) and m['size'] == n]
    imgs = [cv2.imread(os.path.join(tex_dir, f))[:, :, :3].astype(np.int16) for f in sib
            if os.path.exists(os.path.join(tex_dir, f))]
    if len(imgs) < 2:
        return None
    st = np.stack(imgs)
    spread = (st.max(0) - st.min(0)).max(2)
    m = (spread < 18).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    # ignore the frame/border which is also identical
    b = int(n * 0.12); m[:b, :] = 0; m[-b:, :] = 0; m[:, :b] = 0; m[:, -b:] = 0
    num, lab, stt, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros_like(m)
    for i in range(1, num):
        if stt[i, cv2.CC_STAT_AREA] > n * n * 0.0004:
            keep[lab == i] = 1
    return keep if keep.any() else None

def gutters(img, n_tiles):
    """Find the magenta separator lines in Gemini's output -> list of (start,end) tile spans per axis."""
    b, g, r = [img[:, :, i].astype(int) for i in range(3)]
    mag = (r > 170) & (b > 170) & (g < 110)
    spans = []
    for axis in (0, 1):  # 0: columns (x), 1: rows (y)
        frac = mag.mean(axis=axis if axis == 0 else 1)
        on = frac > 0.45
        runs, i = [], 0
        while i < len(on):
            if on[i]:
                j = i
                while j < len(on) and on[j]: j += 1
                runs.append((i, j)); i = j
            else: i += 1
        if len(runs) < n_tiles + 1: return None
        # keep the n+1 runs that best split the axis evenly
        if len(runs) > n_tiles + 1:
            L = len(on); want = [k * L / n_tiles for k in range(n_tiles + 1)]
            runs = [min(runs, key=lambda rr: abs((rr[0] + rr[1]) / 2 - w)) for w in want]
        spans.append([(runs[k][1], runs[k + 1][0]) for k in range(n_tiles)])
    return spans  # [xspans, yspans]

def edge_ncc(a, b):
    ea = cv2.Canny(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), 60, 160).astype(np.float32)
    eb = cv2.Canny(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), 60, 160).astype(np.float32)
    ea = cv2.GaussianBlur(ea, (0, 0), 2); eb = cv2.GaussianBlur(eb, (0, 0), 2)
    ea -= ea.mean(); eb -= eb.mean()
    return float((ea * eb).sum() / (np.sqrt((ea ** 2).sum() * (eb ** 2).sum()) + 1e-6))

GEM_RAW = cv2.imread(gem_path, cv2.IMREAD_COLOR)
NT = int(round((len(tiles)) ** 0.5)) if len(tiles) in (1, 4, 9) else (2 if tiles[0]['size'] == 512 else 3)
NT = 2 if tiles[0]['size'] == 512 else 3
SPANS = gutters(GEM_RAW, NT)

previews = []
for t in tiles:
    src = cv2.imread(os.path.join(tex_dir, t['file']), cv2.IMREAD_UNCHANGED)
    orig = src[:, :, :3]
    n = t['size']; pad = 12
    x0, y0 = t['x'] - pad, t['y'] - pad
    crop = gem[max(0, y0):y0 + n + 2 * pad, max(0, x0):x0 + n + 2 * pad]
    # align a slightly larger crop so small shifts are recoverable
    big = cv2.copyMakeBorder(orig, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    crop = cv2.resize(crop, (big.shape[1], big.shape[0]))
    aligned, warp = align(big, crop)
    aligned = aligned[pad:pad + n, pad:pad + n]
    if os.environ.get('FULL') == '1':
        # use Gemini's whole tile, only aligned and resized to the original card
        cands = [('ecc', aligned)]
        if SPANS:
            k = tiles.index(t); r_, c_ = divmod(k, NT)
            (xa, xb), (ya, yb) = SPANS[0][c_], SPANS[1][r_]
            g = cv2.resize(GEM_RAW[ya:yb, xa:xb], (n, n), interpolation=cv2.INTER_AREA)
            cands.append(('grid', g))
            gb = cv2.copyMakeBorder(g, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
            ga, _ = align(big, gb); cands.append(('grid+ecc', ga[pad:pad + n, pad:pad + n]))
        scored = [(edge_ncc(orig, c), name, c) for name, c in cands]
        score, how, out = max(scored, key=lambda z: z[0])
        warp = np.array([[score, 0, 0], [0, 0, 0]], np.float32)
        print(t['file'], 'FULL how=%s ncc=%.3f' % (how, score), ' '.join('%s=%.3f' % (nm, sc) for sc, nm, _ in scored))
        res = np.dstack([out, src[:, :, 3]]) if src.shape[2] == 4 else out
        cv2.imwrite(os.path.join(out_dir, t['file']), res)
        if preview: previews.append(np.hstack([orig, out]))
        continue
        out = aligned
        res = np.dstack([out, src[:, :, 3]]) if src.shape[2] == 4 else out
        cv2.imwrite(os.path.join(out_dir, t['file']), res)
        if preview: previews.append(np.hstack([orig, out]))
        print(t['file'], 'FULL shift=(%.1f,%.1f) scale=%.3f' % (warp[0, 2], warp[1, 2], warp[0, 0]))
        continue
    # where did the picture change? (text replaced)
    diff = cv2.absdiff(cv2.GaussianBlur(orig, (5, 5), 0), cv2.GaussianBlur(aligned, (5, 5), 0)).max(2)
    m = (diff > 55).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    k = max(3, n // 64)
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4 * k + 1, 4 * k + 1)))
    cap = caption_mask(t, n)
    if cap is not None:
        reg = cv2.dilate(cap, cv2.getStructuringElement(cv2.MORPH_RECT, (int(n * 0.12) | 1, int(n * 0.08) | 1)))
    else:
        reg = text_region(orig, n)
    if reg is not None:
        m = m & reg
    # drop tiny islands (redraw noise), keep text blobs
    num, lab, st, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros_like(m)
    for i in range(1, num):
        if st[i, cv2.CC_STAT_AREA] > (n * n) * 0.002:
            keep[lab == i] = 1
    alpha = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), max(1.0, n / 256))
    alpha = np.clip(alpha * 1.3, 0, 1)[..., None]
    out = (aligned.astype(np.float32) * alpha + orig.astype(np.float32) * (1 - alpha)).astype(np.uint8)
    res = np.dstack([out, src[:, :, 3]]) if src.shape[2] == 4 else out
    cv2.imwrite(os.path.join(out_dir, t['file']), res)
    if preview:
        vis = orig.copy(); vis[keep > 0] = (vis[keep > 0] * 0.4 + np.array([255, 0, 255]) * 0.6).astype(np.uint8)
        previews.append(np.hstack([orig, out, vis]))
    print(t['file'], 'shift=(%.1f,%.1f) scale=%.3f masked=%.1f%%' % (warp[0, 2], warp[1, 2], warp[0, 0], keep.mean() * 100))
if preview:
    cv2.imwrite(preview, cv2.resize(np.vstack(previews), None, fx=0.5, fy=0.5), [cv2.IMWRITE_JPEG_QUALITY, 80])
