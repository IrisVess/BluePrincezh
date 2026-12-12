#!/usr/bin/env python3
"""Paste Gemini-translated texture crops back into the game (12-11).

Inputs : 贴图导出_给Gemini/crops.json + done/<file>.png (Gemini output, any size, same aspect)
Source : clean pixels from BLUE PRINCE_Data/*.resS.bak (documentatlas = BC7: from ExportedProject PNG)
Method : Gemini crop is resized to the crop box, ECC-aligned to the original, colour-matched,
         and only the regions where the text changed (diff mask, feathered) are pasted.
         Alpha of the original is kept (stamps, postmark edge). Unchanged DXT/BC7 blocks keep
         their bytes; DXT1 mip chains are regenerated from the new level 0.
Output : bugs_v5/textures/gemini/<id>_compare.jpg (orig | new | mask) ; `write` patches the
         live .resS files, read-back verifies, and records md5s in tests/texture_text_inventory.json.

Usage  : python3 tools/gemini_textures.py [write] [ids=01,02,...]
"""
import os, sys, json, hashlib, struct
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dxt1, dxt5

WORK = os.path.abspath(os.path.join(HERE, '..'))
GAME_DATA = os.environ.get('BP_DATA') or r'e:\YOUXI\steamapps\common\Blue Prince\BLUE PRINCE_Data'
GEM = os.path.join(WORK, '贴图导出_给Gemini')
PREV = os.path.join(WORK, 'bugs_v5', 'textures', 'gemini')
INV = os.path.join(WORK, 'tests', 'texture_text_inventory.json')
LOC = os.path.join(HERE, 'gemini_textures_loc.json')
os.makedirs(PREV, exist_ok=True)

# per-crop tuning: thr = luminance diff threshold, close = merge kernel (px at crop scale),
# pad = extra dilation, feather = blur radius of the paste mask, minarea = drop tiny blobs
PARAMS = {
    '01': dict(thr=28, close=15, pad=4, feather=3),
    '02': dict(thr=30, close=25, pad=6, feather=0, full=True),
    '03': dict(thr=40, close=21, pad=5, feather=0, full=True),
    '04': dict(thr=34, close=9, pad=3, feather=0, full=True),
    '05': dict(thr=40, close=25, pad=6, feather=4, minarea=150),
    '06': dict(thr=40, close=25, pad=6, feather=4, minarea=150),
    '07': dict(thr=30, close=15, pad=4, feather=2),
    '08': dict(thr=40, close=15, pad=4, feather=3),
    '09': dict(thr=40, close=15, pad=4, feather=3),
    '10': dict(thr=40, close=15, pad=4, feather=3),
    '11': dict(thr=40, close=15, pad=4, feather=3),
    '12': dict(thr=40, close=15, pad=4, feather=3),
    '13': dict(thr=40, close=15, pad=4, feather=3),
    '14': dict(thr=40, close=15, pad=4, feather=3),
    '15': dict(thr=36, close=21, pad=5, feather=3),
    '16': dict(thr=40, close=21, pad=5, feather=3),
    '17': dict(thr=40, close=21, pad=5, feather=3),
    '18': dict(thr=40, close=21, pad=5, feather=3),
    '19': dict(thr=36, close=15, pad=4, feather=3),
    '20': dict(thr=40, close=15, pad=4, feather=3),
    '21': dict(thr=36, close=15, pad=4, feather=3),
    '22': dict(thr=40, close=13, pad=3, feather=2),
    '23': dict(thr=40, close=15, pad=4, feather=3),
}
# manual keep-out / force-in boxes in crop coordinates (x0,y0,x1,y1)
FORCE = {'22': [(50, 270, 165, 302)]}
KEEP = {}

FMT = {10: 'DXT1', 12: 'DXT5', 7: 'RGB565', 4: 'RGBA32', 25: 'BC7'}

# ---------------------------------------------------------------- locate textures
def scan_locations(names):
    from sfile import SFile
    out = {}
    for af in ['sharedassets0.assets', 'sharedassets1.assets', 'sharedassets2.assets']:
        S = SFile(os.path.join(GAME_DATA, af))
        for o in S.objs:
            if S.cls(o) != 28: continue
            d = S.data(o); n = struct.unpack('<i', d[:4])[0]
            name = d[4:4 + n].decode('utf-8', 'replace')
            if name not in names or name in out: continue
            p = ((4 + n + 3) & ~3) + 4
            w, h, _cis, _mst, fmt, mips = struct.unpack('<iiiiii', d[p:p + 24])
            s = d.rfind(b'.resS')
            for L in range(5, 200):
                st = s + 5 - L
                if st >= 4 and struct.unpack('<i', d[st - 4:st])[0] == L: break
            ress = d[st:s + 5].decode(); off, size = struct.unpack('<QI', d[st - 16:st - 4])
            out[name] = dict(name=name, asset=af, ress=ress, offset=off, size=size, w=w, h=h,
                             fmt=FMT.get(fmt, str(fmt)), mips=mips)
    return out

# ---------------------------------------------------------------- BC7 mode 6
W4 = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.int32)

def bc7m6_palette(e0, e1):  # e*: (N,4) int 0..255
    return ((64 - W4)[None, :, None] * e0[:, None, :] + W4[None, :, None] * e1[:, None, :] + 32) >> 6

def bc7m6_encode(px):
    """px: (N,16,4) uint8 RGBA -> (N,16) uint8 BC7 mode-6 blocks."""
    px = px.astype(np.float64); N = len(px)
    mean = px.mean(1, keepdims=True); c = px - mean
    cov = np.einsum('nki,nkj->nij', c, c)
    axis = np.zeros((N, 4)); axis[:, 3] = 1
    for _ in range(8):  # power iteration
        axis = np.einsum('nij,nj->ni', cov, axis)
        nrm = np.linalg.norm(axis, axis=1, keepdims=True); bad = nrm[:, 0] < 1e-9
        axis = axis / np.where(nrm < 1e-9, 1, nrm); axis[bad] = [0, 0, 0, 1]
    t = np.einsum('nki,ni->nk', c, axis)
    lo = mean[:, 0] + t.min(1)[:, None] * axis; hi = mean[:, 0] + t.max(1)[:, None] * axis
    best = None
    for p0 in (0, 1):
        for p1 in (0, 1):
            q0 = np.clip(np.round((lo - p0) / 2), 0, 127).astype(np.int32)
            q1 = np.clip(np.round((hi - p1) / 2), 0, 127).astype(np.int32)
            e0 = q0 * 2 + p0; e1 = q1 * 2 + p1
            pal = bc7m6_palette(e0, e1)                     # (N,16,4)
            dist = ((px[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)  # (N,16px,16pal)
            idx = dist.argmin(-1); err = dist.min(-1).sum(-1)
            cand = (err, q0, q1, p0, p1, idx)
            if best is None:
                best = [cand[0], q0, q1, np.full(N, p0), np.full(N, p1), idx]
            else:
                m = err < best[0]
                best[0] = np.where(m, err, best[0])
                best[1][m] = q0[m]; best[2][m] = q1[m]; best[3][m] = p0; best[4][m] = p1; best[5][m] = idx[m]
    _, q0, q1, p0, p1, idx = best
    sw = idx[:, 0] >= 8  # anchor index MSB must be 0
    q0s = np.where(sw[:, None], q1, q0); q1s = np.where(sw[:, None], q0, q1)
    p0s = np.where(sw, p1, p0); p1s = np.where(sw, p0, p1)
    idx = np.where(sw[:, None], 15 - idx, idx)
    out = np.zeros((N, 16), np.uint8)
    for n in range(N):
        v = 1 << 6; bit = 7
        for ch in range(4):
            v |= int(q0s[n, ch]) << bit; bit += 7
            v |= int(q1s[n, ch]) << bit; bit += 7
        v |= int(p0s[n]) << bit; bit += 1
        v |= int(p1s[n]) << bit; bit += 1
        v |= int(idx[n, 0]) << bit; bit += 3
        for k in range(1, 16):
            v |= int(idx[n, k]) << bit; bit += 4
        assert bit == 128
        out[n] = np.frombuffer(v.to_bytes(16, 'little'), np.uint8)
    return out

def bc7m6_decode(blocks):
    N = len(blocks); res = np.zeros((N, 16, 4), np.int32)
    for n in range(N):
        v = int.from_bytes(bytes(blocks[n]), 'little'); assert v & 0x7F == 0x40
        bit = 7; q = []
        for _ in range(8): q.append((v >> bit) & 127); bit += 7
        p0 = (v >> bit) & 1; p1 = (v >> (bit + 1)) & 1; bit += 2
        e0 = np.array([q[0], q[2], q[4], q[6]]) * 2 + p0; e1 = np.array([q[1], q[3], q[5], q[7]]) * 2 + p1
        idx = [(v >> bit) & 7]; bit += 3
        for _ in range(15): idx.append((v >> bit) & 15); bit += 4
        pal = bc7m6_palette(e0[None], e1[None])[0]
        res[n] = pal[idx]
    return res

# ---------------------------------------------------------------- texture io
def read_orig(t):
    if t['fmt'] == 'BC7':
        p = os.path.join(WORK, 'ExportedProject', 'Assets', 'Texture2D', t['name'] + '.png')
        return np.array(Image.open(p).convert('RGBA'))
    with open(os.path.join(GAME_DATA, t['ress'] + '.bak'), 'rb') as f:
        f.seek(t['offset']); b = f.read(t['size'])
    w, h = t['w'], t['h']
    if t['fmt'] == 'DXT1': return dxt1.decode(b, w, h)[::-1].copy()
    if t['fmt'] == 'DXT5': return dxt5.decode(b, w, h)[::-1].copy()
    if t['fmt'] == 'RGBA32': return np.frombuffer(b, np.uint8).reshape(h, w, 4)[::-1].copy()
    if t['fmt'] == 'RGB565':
        arr = np.frombuffer(b, '<u2').reshape(h, w)
        r = (((arr >> 11) & 31) * 255 + 15) // 31; g = (((arr >> 5) & 63) * 255 + 31) // 63; bb = ((arr & 31) * 255 + 15) // 31
        return np.stack([r, g, bb], -1).astype(np.uint8)[::-1].copy()
    raise ValueError(t['fmt'])

def bak_bytes(t):
    with open(os.path.join(GAME_DATA, t['ress'] + '.bak'), 'rb') as f:
        f.seek(t['offset']); return f.read(t['size'])

def encode(t, orig, new):
    ob = bak_bytes(t); w, h = t['w'], t['h']
    if t['fmt'] == 'DXT1':
        return dxt1.patch_unchanged_blocks(ob, new[..., :3].copy(), orig[..., :3].copy(), mips=t['mips'])[0]
    if t['fmt'] == 'DXT5':
        assert t['mips'] == 1
        nb = dxt5.to_blocks(new[::-1].astype(np.float64)); obk = dxt5.to_blocks(orig[::-1].astype(np.float64))
        idx = np.where(np.abs(nb - obk).max((1, 2)) > 0)[0]; b = bytearray(ob)
        if len(idx):
            enc = dxt5.encode_blocks(nb[idx])
            for j, i in enumerate(idx): b[i * 16:i * 16 + 16] = enc[j].tobytes()
        return bytes(b)
    if t['fmt'] == 'RGBA32':
        return np.ascontiguousarray(new[::-1]).tobytes()
    if t['fmt'] == 'RGB565':
        a = new[::-1, :, :3].astype(np.uint16)
        return (((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)).astype('<u2').tobytes()
    if t['fmt'] == 'BC7':
        assert t['mips'] == 1
        st_n = new[::-1].reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
        st_o = orig[::-1].reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
        idx = np.where(np.abs(st_n.astype(int) - st_o.astype(int)).max((1, 2)) > 0)[0]
        b = bytearray(ob)
        if len(idx):
            enc = bc7m6_encode(st_n[idx]); dec = bc7m6_decode(enc)
            err = np.abs(dec - st_n[idx].astype(int)).mean()
            print(f'    BC7 mode6 blocks={len(idx)} mean_err={err:.2f}')
            for j, i in enumerate(idx): b[i * 16:i * 16 + 16] = enc[j].tobytes()
        return bytes(b)
    raise ValueError(t['fmt'])

# ---------------------------------------------------------------- compositing
def lum(a): return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]

def align(orig_rgb, gem_rgb):
    g0 = lum(orig_rgb).astype(np.float32); g1 = lum(gem_rgb).astype(np.float32)
    s = min(1.0, 1024.0 / max(g0.shape))
    a = cv2.resize(g0, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    b = cv2.resize(g1, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    M = np.eye(2, 3, dtype=np.float32)
    try:
        _, M = cv2.findTransformECC(a, b, M, cv2.MOTION_AFFINE,
                                    (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), None, 5)
    except cv2.error:
        return gem_rgb, None
    M[:, 2] /= s
    if np.abs(M[:, :2] - np.eye(2)).max() > 0.05 or np.abs(M[:, 2]).max() > 0.06 * max(g0.shape):
        return gem_rgb, None  # implausible: keep unaligned
    out = cv2.warpAffine(gem_rgb, M, (g0.shape[1], g0.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                         borderMode=cv2.BORDER_REPLICATE)
    return out, M

def colour_match(src, ref, keep):
    out = src.astype(np.float64).copy()
    for c in range(3):
        x = src[..., c][keep].astype(np.float64); y = ref[..., c][keep].astype(np.float64)
        if len(x) < 200 or x.std() < 12:  # flat background: only shift the mean
            if len(x) >= 200: out[..., c] += y.mean() - x.mean()
            continue
        A = np.vstack([x, np.ones_like(x)]).T
        k, b = np.linalg.lstsq(A, y, rcond=None)[0]
        if not 0.75 < k < 1.33:
            out[..., c] += y.mean() - x.mean(); continue
        out[..., c] = out[..., c] * k + b
    return np.clip(out, 0, 255)

def change_mask(o, g, P, valid):
    sig = 1.2
    d = np.abs(cv2.GaussianBlur(lum(o).astype(np.float32), (0, 0), sig) - cv2.GaussianBlur(lum(g).astype(np.float32), (0, 0), sig))
    dc = np.abs(cv2.GaussianBlur(o.astype(np.float32), (0, 0), sig) - cv2.GaussianBlur(g.astype(np.float32), (0, 0), sig)).max(-1)
    m = ((d > P['thr']) | (dc > P['thr'] * 1.6)).astype(np.uint8)
    m[~valid] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros(n, bool); keep[1:] = st[1:, cv2.CC_STAT_AREA] >= P.get('minarea', 12)
    m = keep[lab].astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (P['close'], P['close']))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
    # fill holes
    ff = m.copy() * 255; hh, ww = ff.shape; fm = np.zeros((hh + 2, ww + 2), np.uint8)
    cv2.floodFill(ff, fm, (0, 0), 128)
    m = ((ff != 128) | (m > 0)).astype(np.uint8) if ff[0, 0] == 128 else m
    if P.get('hull', True):  # each text block becomes one solid convex region (no half-erased strokes)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        hm = np.zeros_like(m)
        for i in range(1, n):
            ys, xs = np.nonzero(lab == i)
            pts = np.stack([xs, ys], 1).astype(np.int32)
            cv2.fillConvexPoly(hm, cv2.convexHull(pts), 1)
        m = hm
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * P['pad'] + 1, 2 * P['pad'] + 1)))
    m[~valid] = 0
    return m

def compose(c, t, orig):
    P = PARAMS[c['id']]
    H, W = orig.shape[:2]
    x0, y0, x1, y1 = c['box'] if c['box'] else (0, 0, W, H)
    oc = orig[y0:y1, x0:x1].copy()
    has_a = oc.shape[2] == 4
    gem = np.array(Image.open(os.path.join(GEM, 'done', c['file'])).convert('RGB').resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32)
    if c['id'] == '07':
        # transparent postmark: compare on white, rebuild alpha from Gemini's black-on-white
        a = oc[..., 3:4].astype(np.float32) / 255
        ref = (oc[..., :3] * a + 255 * (1 - a)).astype(np.float32)
    else:
        ref = oc[..., :3].astype(np.float32)
    valid = np.ones(ref.shape[:2], bool)
    if has_a and c['id'] != '07':
        op = (oc[..., 3] >= 250).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(1 - op, 4)   # fill alpha holes inside the stamp
        hh, ww = op.shape
        for i in range(1, n):
            x, y, w_, h_ = st[i, :4]
            if x > 0 and y > 0 and x + w_ < ww and y + h_ < hh: op[lab == i] = 1
        valid = cv2.erode(op, np.ones((9, 9), np.uint8)) > 0
    g, M = align(ref, gem)
    if P.get('full'):
        m0 = np.zeros(ref.shape[:2], np.uint8)
        g = colour_match(g, ref, valid)
        m = valid.astype(np.uint8)
    else:
        m0 = None
    if m0 is None:
      m0 = change_mask(ref, g, P, valid)
      g = colour_match(g, ref, (m0 == 0) & valid)
      m = change_mask(ref, g, P, valid)
    for b in FORCE.get(c['id'], []): m[b[1]:b[3], b[0]:b[2]] = 1
    for b in KEEP.get(c['id'], []): m[b[1]:b[3], b[0]:b[2]] = 0
    f = P['feather']
    if f:
        m2 = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4 * f + 1, 4 * f + 1)))
        alpha = np.maximum(cv2.GaussianBlur(m2.astype(np.float32), (0, 0), f), m.astype(np.float32))
    else:
        alpha = m.astype(np.float32)
    alpha = np.clip(alpha, 0, 1)
    alpha[~valid] = 0
    al = alpha[..., None]
    out = oc.copy().astype(np.float32)
    if c['id'] == '07':
        ga = np.clip((235 - lum(g)) * (255 / 205.0), 0, 255)       # ink -> alpha
        col = np.median(oc[..., :3][oc[..., 3] > 200], axis=0) if (oc[..., 3] > 200).any() else np.array([12, 12, 12])
        new_rgba = np.concatenate([np.broadcast_to(col, ga.shape + (3,)), ga[..., None]], -1)
        out = oc * (1 - al) + new_rgba * al
    else:
        out[..., :3] = oc[..., :3] * (1 - al) + g * al
        if has_a: out[..., 3] = np.maximum(oc[..., 3], al[..., 0] * 255)
    out = np.clip(np.round(out), 0, 255).astype(np.uint8)
    out[al[..., 0] <= 0] = oc[al[..., 0] <= 0]
    new = orig.copy(); new[y0:y1, x0:x1] = out
    # preview: orig | new | mask
    def vis(x):
        if x.shape[2] == 4:
            a = x[..., 3:4] / 255.0; return (x[..., :3] * a + 200 * (1 - a)).astype(np.uint8)
        return x
    ov = vis(oc).copy(); mv = (ov * 0.4).astype(np.uint8); mv[m > 0] = (mv[m > 0] * 0.5 + np.array([255, 0, 0]) * 0.5).astype(np.uint8)
    sheet = np.hstack([ov, vis(out), mv])
    s = min(1.0, 2400 / sheet.shape[1], 1600 / sheet.shape[0])
    if s < 1: sheet = cv2.resize(sheet, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    Image.fromarray(sheet).save(os.path.join(PREV, f"{c['id']}_compare.jpg"), quality=90)
    print(f"  {c['id']} {t['name']:22s} align={'ok' if M is not None else 'none'} mask={m.mean()*100:.1f}%")
    return new

def main():
    do_write = 'write' in sys.argv
    only = None
    for a in sys.argv[1:]:
        if a.startswith('ids='): only = set(a[4:].split(','))
    crops = json.load(open(os.path.join(GEM, 'crops.json'), encoding='utf-8'))
    crops = [c for c in crops if os.path.exists(os.path.join(GEM, 'done', c['file'])) and (only is None or c['id'] in only)]
    names = sorted({c['texture'] for c in crops})
    if os.path.exists(LOC):
        loc = json.load(open(LOC, encoding='utf-8'))
    else:
        loc = {}
    if any(n not in loc for n in names):
        loc.update(scan_locations(set(names) - set(loc)))
        json.dump(loc, open(LOC + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True); os.replace(LOC + '.tmp', LOC)
    patches = []
    for n in names:
        t = loc[n]
        orig = read_orig(t); new = orig.copy()
        for c in [c for c in crops if c['texture'] == n]:
            new = compose(c, t, new)
        buf = encode(t, orig, new)
        assert len(buf) == t['size']
        patches.append((t, buf, hashlib.md5(buf).hexdigest(), hashlib.md5(bak_bytes(t)).hexdigest()))
        print(f'OK {n} {t["fmt"]} {t["w"]}x{t["h"]} md5={patches[-1][2][:10]}')
    if not do_write:
        return
    for t, buf, md5, _ in patches:
        p = os.path.join(GAME_DATA, t['ress'])
        with open(p, 'r+b') as f:
            f.seek(t['offset']); f.write(buf)
        with open(p, 'rb') as f:
            f.seek(t['offset']); assert hashlib.md5(f.read(t['size'])).hexdigest() == md5
        print('WRITTEN', t['name'])
    inv = json.load(open(INV, encoding='utf-8'))
    by = {(x['ress'], x['offset']): x for x in inv['textures']}
    for t, buf, md5, bmd5 in patches:
        x = by.get((t['ress'], t['offset']))
        if x is None:
            x = dict(name=t['name'], asset=t['asset'], ress=t['ress'], offset=t['offset'], size=t['size'],
                     w=t['w'], h=t['h'], fmt=t['fmt'], mips=t['mips']); inv['textures'].append(x)
        x.update(status='localized_v5', bak_md5=bmd5, expected_md5=md5,
                 note='Gemini 汉化贴回（tools/gemini_textures.py，12-11）')
    json.dump(inv, open(INV + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(INV + '.tmp', INV)
    print('inventory updated')

if __name__ == '__main__':
    main()
