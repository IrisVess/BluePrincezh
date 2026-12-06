"""Vectorized DXT1 (BC1) decoder, encoder, and Unity mipmap chain helper."""
import numpy as np
from PIL import Image

def _c565_to_rgb(c):
    r = ((c >> 11) & 31) * 255 // 31
    g = ((c >> 5) & 63) * 255 // 63
    b = (c & 31) * 255 // 31
    return np.stack([r, g, b], -1).astype(np.float32)

def _q565(c):
    c = np.clip(c, 0, 255)
    r = np.round(c[..., 0] * 31 / 255).astype(np.int64)
    g = np.round(c[..., 1] * 63 / 255).astype(np.int64)
    b = np.round(c[..., 2] * 31 / 255).astype(np.int64)
    return (r << 11) | (g << 5) | b

def decode(buf, w, h):
    """DXT1 (level 0) -> RGB uint8 (h, w, 3) in storage order (Unity: bottom-up)."""
    bw, bh = max(1, w // 4), max(1, h // 4)
    nbytes = bw * bh * 8
    a = np.frombuffer(buf[:nbytes], np.uint8).reshape(bh, bw, 8)
    c0 = a[..., 0].astype(np.int32) | (a[..., 1].astype(np.int32) << 8)
    c1 = a[..., 2].astype(np.int32) | (a[..., 3].astype(np.int32) << 8)
    C0, C1 = _c565_to_rgb(c0), _c565_to_rgb(c1)
    gt = (c0 > c1)[..., None]
    C2 = np.where(gt, (2 * C0 + C1) / 3, (C0 + C1) / 2)
    C3 = np.where(gt, (C0 + 2 * C1) / 3, 0)
    cp = np.stack([C0, C1, C2, C3], 2)
    bits = (a[..., 4].astype(np.uint32) | (a[..., 5].astype(np.uint32) << 8) |
            (a[..., 6].astype(np.uint32) << 16) | (a[..., 7].astype(np.uint32) << 24))
    ci = np.stack([((bits >> (2 * i)) & 3).astype(np.int32) for i in range(16)], -1)
    col = np.take_along_axis(cp, ci[..., None].repeat(3, -1), 2)
    out = col.reshape(bh, bw, 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 3)
    return np.clip(out[:h, :w] + 0.5, 0, 255).astype(np.uint8)

def encode_blocks(px):
    """px: (N, 16, 3) float RGB -> (N, 8) uint8 DXT1 (opaque 4-color mode), vectorized."""
    N = px.shape[0]
    out = np.zeros((N, 8), np.uint8)
    rgb = px.astype(np.float64)
    mean = rgb.mean(1)
    d = rgb - mean[:, None]
    cov = np.einsum('nki,nkj->nij', d, d)
    v = np.ones((N, 3)) / np.sqrt(3.0)
    for _ in range(8):
        v = np.einsum('nij,nj->ni', cov, v)
        n = np.linalg.norm(v, axis=1, keepdims=True)
        v = np.where(n > 1e-9, v / np.maximum(n, 1e-9), 1.0 / np.sqrt(3.0))
    t = np.einsum('nki,ni->nk', d, v)
    lo = mean + v * t.min(1)[:, None]
    hi = mean + v * t.max(1)[:, None]
    c0 = _q565(hi)
    c1 = _q565(lo)
    sw = c0 < c1
    c0, c1 = np.where(sw, c1, c0), np.where(sw, c0, c1)
    # Ensure opaque 4-color mode (c0 > c1) when colors differ; if c0 == c1, all indices = 0 (opaque)
    def dec(c):
        return np.stack([((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31], -1).astype(np.float64)
    C0, C1 = dec(c0), dec(c1)
    cp = np.stack([C0, C1, (2 * C0 + C1) / 3, (C0 + 2 * C1) / 3], 1)
    ci = ((rgb[:, :, None, :] - cp[:, None, :, :]) ** 2).sum(-1).argmin(2).astype(np.int64)
    ci[c0 == c1] = 0
    cbits = np.zeros(N, np.int64)
    for i in range(16):
        cbits |= ci[:, i] << (2 * i)
    out[:, 0] = (c0 & 255).astype(np.uint8)
    out[:, 1] = (c0 >> 8).astype(np.uint8)
    out[:, 2] = (c1 & 255).astype(np.uint8)
    out[:, 3] = (c1 >> 8).astype(np.uint8)
    for k in range(4):
        out[:, 4 + k] = ((cbits >> (8 * k)) & 255).astype(np.uint8)
    return out

def encode_level(img_rgb_topdown):
    """Top-down RGB uint8 (H, W, 3) -> Unity bottom-up DXT1 bytes."""
    H, W = img_rgb_topdown.shape[:2]
    S = img_rgb_topdown[::-1]
    # Pad tiny mip levels (<4) to 4x4 by edge replication
    pH = max(4, (H + 3) // 4 * 4)
    pW = max(4, (W + 3) // 4 * 4)
    if pH != H or pW != W:
        S = np.pad(S, ((0, pH - H), (0, pW - W), (0, 0)), mode='edge')
    blocks = S.reshape(pH // 4, 4, pW // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    return encode_blocks(blocks).tobytes()

def encode_mipchain(img_rgb_topdown, mips=1):
    """Encode top-down RGB uint8 into exact Unity DXT1 mipmap chain."""
    chunks = []
    pil = Image.fromarray(img_rgb_topdown, 'RGB')
    w, h = pil.size
    for m in range(mips):
        mw, mh = max(1, w >> m), max(1, h >> m)
        cur = pil if m == 0 else pil.resize((mw, mh), Image.Resampling.LANCZOS)
        chunks.append(encode_level(np.asarray(cur)))
    return b''.join(chunks)

def patch_unchanged_blocks(orig_buf, new_rgb_topdown, orig_rgb_topdown, mips=1):
    """For mips==1: only re-encode changed 4x4 blocks (zero generational loss on untouched pixels).
    For mips>1: level 0 keeps untouched blocks verbatim, mips 1..mips-1 are regenerated from new_rgb_topdown."""
    H, W = new_rgb_topdown.shape[:2]
    nb = new_rgb_topdown[::-1].reshape(H // 4, 4, W // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    ob = orig_rgb_topdown[::-1].reshape(H // 4, 4, W // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    diff = np.abs(nb.astype(np.int16) - ob.astype(np.int16)).max((1, 2))
    idx = np.where(diff > 3)[0]
    l0_bytes = (W // 4) * (H // 4) * 8
    b0 = bytearray(orig_buf[:l0_bytes])
    if len(idx) > 0:
        enc = encode_blocks(nb[idx])
        for j, i in enumerate(idx):
            b0[i * 8:i * 8 + 8] = enc[j].tobytes()
    if mips <= 1:
        return bytes(b0), len(idx)
    # Regenerate mips 1..mips-1 cleanly from new_rgb_topdown
    chunks = [bytes(b0)]
    pil = Image.fromarray(new_rgb_topdown, 'RGB')
    for m in range(1, mips):
        mw, mh = max(1, W >> m), max(1, H >> m)
        chunks.append(encode_level(np.asarray(pil.resize((mw, mh), Image.Resampling.LANCZOS))))
    out = b''.join(chunks)
    assert len(out) == len(orig_buf), f'Mipchain size mismatch: {len(out)} != {len(orig_buf)}'
    return out, len(idx)
