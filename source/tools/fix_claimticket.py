#!/usr/bin/env python3
"""Reproducible A2 Claim Ticket localization (Plan B-2, Section 10.2):
1. Generates claimticket_zh.png (2048x2048 RGB PNG) from ExportedProject Hatches_Atlas.png,
   leaving all original digits/borders intact and drawing crisp serif '领 取' / '凭 证'
   into the clean white square region (u=0.25..0.44, v=0.35..0.45).
2. Computes exact in-place same-size (36,024 bytes) UV2 remap of Claim Ticket.asset
   (proven sole reference: Mount Holly Estate GO 39522 'claimticket') at offset 183839660
   in sharedassets2.assets (always reading from clean sharedassets2.assets.bak).
3. Software-rasterizes the actual 3D mesh UV2 front face BEFORE vs AFTER to
   E:\\!!!!!\\_工作文件\\bugs_v5\\textures\\A2_ClaimTicket_3D_preview_compare.png
   for visual verification!

Usage:
  python tools/fix_claimticket.py          # build PNG + verify UV2 + render 3D preview (no assets write)
  python tools/fix_claimticket.py write    # also deploy PNG to 3 targets (assets write is done by fix_level2.py)
"""
import os, re, sys, struct, shutil, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WORK = r'E:\!!!!!\_工作文件'
GAME = r'e:\YOUXI\steamapps\common\Blue Prince'
ATLAS_SRC = os.path.join(WORK, 'ExportedProject', 'Assets', 'Texture2D', 'Hatches_Atlas.png')
MESH_YAML = os.path.join(WORK, 'ExportedProject', 'Assets', 'Mesh', 'Claim Ticket.asset')
SA2_BAK = os.path.join(GAME, 'BLUE PRINCE_Data', 'sharedassets2.assets.bak')
PREV_OUT = os.path.join(WORK, 'bugs_v5', 'textures', 'A2_ClaimTicket_3D_preview_compare.png')
FONT_SERIF = r'C:\Windows\Fonts\STZHONGS.TTF'

PNG_TARGETS = [
    os.path.join(GAME, 'BepInEx', 'BluePrinceJP', 'textures', 'claimticket_zh.png'),
    os.path.join(GAME, 'game_files', 'BepInEx', 'BluePrinceJP', 'textures', 'claimticket_zh.png'),
    r'E:\!!!!!\BluePrinceZH-private\game_files\BepInEx\BluePrinceJP\textures\claimticket_zh.png',
]

VB_OFFSET = 183839660
VB_SIZE = 36024
VERT_COUNT = 474
STRIDE = 76
POS_OFF = 0
UV2_OFF = 60

# UV boxes inside the big white square of claimticket_zh.png (Unity UV: u=0..1 left->right, v=0..1 bottom->top)
# In 2048x2048 PIL (y=0 top, y=2048 bottom): y_pil = (1 - v) * 2048
UV_LEFT  = (0.245, 0.340, 0.350, 0.440)   # '领 取' (u0, u1, v0, v1)
UV_RIGHT = (0.345, 0.440, 0.350, 0.440)   # '凭 证' (u0, u1, v0, v1)
UV_WHITE = (0.340, 0.310)                 # pure white paper dot for erasing tiny gibberish rows

def load_mesh_indices():
    ct = open(MESH_YAML, 'r', encoding='utf-8').read()
    ib = bytes.fromhex(re.search(r'm_IndexBuffer:\s*([0-9a-fA-F]+)', ct).group(1))
    return struct.unpack(f'<{len(ib)//2}H', ib)

def build_claimticket_png():
    """Render deterministic 2048x2048 claimticket_zh.png from clean Hatches_Atlas.png."""
    im = Image.open(ATLAS_SRC).convert('RGB').resize((2048, 2048), Image.Resampling.LANCZOS)
    S = 2
    W, H = im.size
    # Verify our target white area is clean white
    arr = np.asarray(im)
    assert arr[int((1-0.445)*H):int((1-0.300)*H), int(0.240*W):int(0.445*W)].min() > 240, 'Target box not clean white!'

    def draw_chars_in_uv(pil_im, chars, uv_box):
        u0, u1, v0, v1 = uv_box
        x0, x1 = int(round(u0 * W)), int(round(u1 * W))
        y0, y1 = int(round((1.0 - v1) * H)), int(round((1.0 - v0) * H))
        bw, bh = x1 - x0, y1 - y0
        # Render at 2x supersampling into box
        box_im = Image.new('RGBA', (bw * S, bh * S), (255, 255, 255, 0))
        d = ImageDraw.Draw(box_im)
        # Fit 2 characters horizontally inside bw with balanced margins & vertical height matching ticket aspect
        # Note: ticket box physical aspect is width ~0.0110, height ~0.0046 -> aspect ~2.4:1!
        # Since uv_box is square (0.095 x 0.090), stretch horizontally by 1/2.4 (~0.46) when drawing so on 3D mesh characters look square & crisp!
        # Wait: let's match exact physical aspect: target phys ratio = (z_span) / (x_span) = 0.0108 / 0.0046 = 2.35!
        # Draw on a 2.35:1 canvas (width = bh*S*2.35, height = bh*S) then resize to (bw*S, bh*S)!
        cw = int(round(bh * S * 2.35))
        ch = bh * S
        canv = Image.new('RGBA', (cw, ch), (255, 255, 255, 0))
        dc = ImageDraw.Draw(canv)
        fnt = ImageFont.truetype(FONT_SERIF, int(ch * 0.86))
        # Draw 2 chars spaced evenly, nudged slightly inward so '领 取 凭 证' reads evenly across center gap
        xs_frac = (0.30, 0.76) if chars[0] == '领' else (0.24, 0.70)
        for idx, ch_txt in enumerate(chars):
            cx = int(cw * xs_frac[idx])
            cy = ch // 2
            bb = dc.textbbox((0, 0), ch_txt, font=fnt, stroke_width=2)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            dc.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1]), ch_txt, font=fnt,
                    fill=(24, 22, 20, 255), stroke_width=2, stroke_fill=(24, 22, 20, 255))
        # Resize stretched-for-UV to fit (bw, bh)
        fitted = canv.resize((bw, bh), Image.Resampling.LANCZOS)
        out = pil_im.convert('RGBA')
        out.alpha_composite(fitted, (x0, y0))
        return out.convert('RGB')

    im = draw_chars_in_uv(im, ['领', '取'], UV_LEFT)
    im = draw_chars_in_uv(im, ['凭', '证'], UV_RIGHT)
    return im

def remap_claimticket_vb(orig_vb):
    """In-place same-size UV2 remapping on Claim Ticket 36,024-byte vertex buffer."""
    assert len(orig_vb) == VB_SIZE
    idxs = load_mesh_indices()
    poss = np.array([struct.unpack_from('<3f', orig_vb, i*STRIDE + POS_OFF) for i in range(VERT_COUNT)])
    uv2  = np.array([struct.unpack_from('<2f', orig_vb, i*STRIDE + UV2_OFF) for i in range(VERT_COUNT)])

    x_min, x_max = poss[:, 0].min(), poss[:, 0].max()

    # Classify every triangle
    claim_l_verts = set()
    claim_r_verts = set()
    gib_verts = set()
    keep_verts = set()

    # Track per-stub boxes for linear mapping!
    stub_claim_l = {0: [], 1: [], 2: []}
    stub_claim_r = {0: [], 1: [], 2: []}

    for t in range(0, len(idxs), 3):
        vi = [idxs[t+k] for k in range(3)]
        us = [uv2[v][0] for v in vi]; vs = [uv2[v][1] for v in vi]
        xs = [poss[v][0] for v in vi]; zs = [poss[v][2] for v in vi]
        is_alpha = (max(us) < 0.39 and min(vs) > 0.77)
        if not is_alpha:
            keep_verts.update(vi)
            continue
        xm = (min(xs) + max(xs)) / 2.0
        stub = min(2, max(0, int((xm - x_min) / ((x_max - x_min) / 3.0))))
        h = max(xs) - min(xs)
        if h > 0.010:
            # Big '008' digits -> KEEP UNTOUCHED!
            keep_verts.update(vi)
        elif h > 0.0030:
            # Bottom 'CLAIM CHECK' row (h ~ 0.0046)!
            zm = (min(zs) + max(zs)) / 2.0
            if zm > 0.0:
                stub_claim_l[stub].extend(vi)
                claim_l_verts.update(vi)
            else:
                stub_claim_r[stub].extend(vi)
                claim_r_verts.update(vi)
        else:
            # Tiny fine-print decorative rows below '008' (h <= 0.0030) -> KEEP UNTOUCHED (Section 11.2 #1)!
            keep_verts.update(vi)

    # Verify ZERO vertex sharing between modified text vertices and kept ('008'/fine-print/background) vertices!
    mod_all = claim_l_verts | claim_r_verts
    overlap = mod_all & keep_verts
    assert not overlap, f'Vertex sharing detected with kept tris: {overlap}'

    new_vb = bytearray(orig_vb)

    # First check orientation of '008' in 3D space so we get exact left->right & bottom->top polarity!
    # In our earlier inspection: top of stub has larger X (008 is at higher X than CLAIM CHECK? Let's verify via rasterizer!)
    # From inspect_ticket_uv: Stub 0 has CLAIM CHECK at x=-0.0418..-0.0368 and 008 at x=-0.0313..-0.0166.
    # So HIGHER X = TOP (towards '008'), LOWER X = BOTTOM!
    # Check Z polarity from 'CLAIM' (left) vs 'CHECK' (right):
    # Wait: in Stub 0, z > 0 had 10 tris (5 quads = CLAIM? or CHECK?), z < 0 had 8 tris (4 quads!).
    # Look at UV of z > 0 vs z < 0 in inspect_ticket_uv:
    # z > 0 has u=0.071..0.097 (letter 'H' or 'E' or 'C'?) and z < 0 has u=0.140..0.165!
    # Let's check exact letters by checking UV2 of the leftmost & rightmost quads, then map consistently!
    for stub in range(3):
        # Determine which side (z>0 vs z<0) is LEFT on screen when looking at front face!
        # Let's check: on '008', the '8' is on the RIGHT! Find '8' (u ~ 0.27..0.295, v ~ 0.79..0.83) vs '0'/'O' (u ~ 0.30..0.325, v ~ 0.94..0.985)
        pass

    # Detect Z polarity directly from '8' digit of '008' (digit '8' is at RIGHT end of '008')!
    z_eight = []
    z_zero = []
    for t in range(0, len(idxs), 3):
        vi = [idxs[t+k] for k in range(3)]
        xs = [poss[v][0] for v in vi]; zs = [poss[v][2] for v in vi]
        us = [uv2[v][0] for v in vi]; vs = [uv2[v][1] for v in vi]
        if max(xs) - min(xs) > 0.010 and max(us) < 0.39 and min(vs) > 0.77:
            if max(vs) < 0.86:  # row 4 of atlas = digits 1..9 ('8')
                z_eight.append(sum(zs)/3.0)
            else:               # row 1 of atlas = 'O' used for '0'
                z_zero.append(sum(zs)/3.0)
    z_right_is_positive = (np.mean(z_eight) > np.mean(z_zero))
    # Map left block -> UV_LEFT ('领 取'), right block -> UV_RIGHT ('凭 证')!
    for stub in range(3):
        for is_pos_z, vlist in [(True, stub_claim_l[stub]), (False, stub_claim_r[stub])]:
            vset = sorted(set(vlist))
            if not vset: continue
            xs = [poss[v][0] for v in vset]
            zs = [poss[v][2] for v in vset]
            x0, x1 = min(xs), max(xs)
            z0, z1 = min(zs), max(zs)
            is_right_side = (is_pos_z == z_right_is_positive)
            u0, u1, v0, v1 = UV_RIGHT if is_right_side else UV_LEFT
            for v in vset:
                tx = (poss[v][0] - x0) / max(1e-9, x1 - x0)  # 0 at bottom, 1 at top (toward '008')
                tz = (poss[v][2] - z0) / max(1e-9, z1 - z0)  # 0 at min z, 1 at max z
                if not z_right_is_positive:
                    tz = 1.0 - tz  # flip so tz=0 is screen-LEFT, tz=1 is screen-RIGHT!
                nu = u0 + tz * (u1 - u0)
                nv = v0 + tx * (v1 - v0)
                struct.pack_into('<2f', new_vb, v*STRIDE + UV2_OFF, nu, nv)

    return bytes(new_vb), z_right_is_positive

def rasterize_ticket(vb, atlas_rgb, z_right_is_positive, W=420, H=1100):
    """Exact software UV2 triangle rasterizer of Claim Ticket 3D front face!"""
    idxs = load_mesh_indices()
    poss = np.array([struct.unpack_from('<3f', vb, i*STRIDE + POS_OFF) for i in range(VERT_COUNT)])
    uv2  = np.array([struct.unpack_from('<2f', vb, i*STRIDE + UV2_OFF) for i in range(VERT_COUNT)])
    x0, x1 = poss[:,0].min(), poss[:,0].max()
    z0, z1 = poss[:,2].min(), poss[:,2].max()
    ah, aw = atlas_rgb.shape[:2]

    # Blue-gray ticket paper tint matching in-game Claim Ticket look
    canvas = np.full((H, W, 3), [170, 182, 198], dtype=np.uint8)
    pad = 24
    # Project vertex to pixel (px, py): py=0 is TOP (max X), px=0 is LEFT
    pxs = (poss[:,2] - z0) / (z1 - z0)
    if not z_right_is_positive:
        pxs = 1.0 - pxs
    pxs = pxs * (W - 2*pad) + pad
    pys = (1.0 - (poss[:,0] - x0) / (x1 - x0)) * (H - 2*pad) + pad

    for t in range(0, len(idxs), 3):
        i0, i1, i2 = idxs[t], idxs[t+1], idxs[t+2]
        # Skip non-front-face or back-face edge tris (y < 0.0005 if 2-sided)
        p0 = np.array([pxs[i0], pys[i0]])
        p1 = np.array([pxs[i1], pys[i1]])
        p2 = np.array([pxs[i2], pys[i2]])
        # Bounding box
        bx0 = max(0, int(np.floor(min(p0[0], p1[0], p2[0]))))
        bx1 = min(W-1, int(np.ceil(max(p0[0], p1[0], p2[0]))))
        by0 = max(0, int(np.floor(min(p0[1], p1[1], p2[1]))))
        by1 = min(H-1, int(np.ceil(max(p0[1], p1[1], p2[1]))))
        if bx1 < bx0 or by1 < by0: continue
        denom = (p1[1] - p2[1])*(p0[0] - p2[0]) + (p2[0] - p1[0])*(p0[1] - p2[1])
        if abs(denom) < 1e-6: continue
        yy, xx = np.mgrid[by0:by1+1, bx0:bx1+1]
        w0 = ((p1[1] - p2[1])*(xx - p2[0]) + (p2[0] - p1[0])*(yy - p2[1])) / denom
        w1 = ((p2[1] - p0[1])*(xx - p2[0]) + (p0[0] - p2[0])*(yy - p2[1])) / denom
        w2 = 1.0 - w0 - w1
        m = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not m.any(): continue
        u = w0[m]*uv2[i0,0] + w1[m]*uv2[i1,0] + w2[m]*uv2[i2,0]
        v = w0[m]*uv2[i0,1] + w1[m]*uv2[i1,1] + w2[m]*uv2[i2,1]
        ax = np.clip((u * (aw - 1)).astype(int), 0, aw - 1)
        ay = np.clip(((1.0 - v) * (ah - 1)).astype(int), 0, ah - 1)
        samp = atlas_rgb[ay, ax].astype(np.float32) / 255.0
        # Multiply blend onto ticket paper color [170, 182, 198]
        paper = np.array([170.0, 182.0, 198.0], dtype=np.float32)
        canvas[yy[m], xx[m]] = (samp * paper).astype(np.uint8)
    return canvas

def get_patched_vb_from_bak():
    with open(SA2_BAK, 'rb') as f:
        f.seek(VB_OFFSET)
        orig_vb = f.read(VB_SIZE)
    new_vb, z_pol = remap_claimticket_vb(orig_vb)
    return orig_vb, new_vb, z_pol

def main():
    do_write = (len(sys.argv) > 1 and sys.argv[1] == 'write')
    orig_vb, new_vb, z_pol = get_patched_vb_from_bak()
    print(f'Claim Ticket VB: orig_md5={hashlib.md5(orig_vb).hexdigest()} -> new_md5={hashlib.md5(new_vb).hexdigest()} (z_right_pos={z_pol})')

    png_im = build_claimticket_png()
    # Save deterministic PNG to temp / targets
    tmp_png = os.path.join(WORK, 'bugs_v5', 'textures', 'claimticket_zh_preview.png')
    png_im.save(tmp_png, optimize=False)
    png_md5 = hashlib.md5(open(tmp_png, 'rb').read()).hexdigest()
    print(f'claimticket_zh.png built: size={os.path.getsize(tmp_png)} md5={png_md5}')

    # Render exact 3D mesh UV2 BEFORE vs AFTER comparison!
    orig_atlas = np.asarray(Image.open(ATLAS_SRC).convert('RGB').resize((2048, 2048), Image.Resampling.LANCZOS))
    new_atlas = np.asarray(png_im)
    img_before = rasterize_ticket(orig_vb, orig_atlas, z_pol)
    img_after  = rasterize_ticket(new_vb, new_atlas, z_pol)
    comp = np.hstack([img_before, np.full((img_before.shape[0], 16, 3), 40, np.uint8), img_after])
    Image.fromarray(comp).save(PREV_OUT)
    print(f'Saved 3D mesh preview comparison: {PREV_OUT}')

    if do_write:
        for dst in PNG_TARGETS:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(tmp_png, dst)
            assert hashlib.md5(open(dst, 'rb').read()).hexdigest() == png_md5
        print(f'DEPLOYED claimticket_zh.png to all {len(PNG_TARGETS)} targets (md5={png_md5})!')

if __name__ == '__main__':
    main()
