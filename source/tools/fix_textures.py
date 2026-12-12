#!/usr/bin/env python3
"""Reproducible v5 Texture Localization Pipeline for Blue Prince.
Reads ONLY from clean .resS.bak backups, renders Chinese onto all 35 localized_v5 textures
(A1 Mail Room delivered cards, 24 missed room cards, A8 Sightseer's Guide Map / LibraryAtlas,
Orinda Aries Train Metro, Mount Holly Family Tree), encodes via dxt1.py / dxt5.py preserving
untouched blocks and exact mipmap chains, saves before/after comparison PNGs to
E:\\!!!!!\\_工作文件\\bugs_v5\\textures\\, and writes to BLUE PRINCE_Data\\*.resS on `write`.

Usage:
  python tools/fix_textures.py            # dry-run + preview comparisons
  python tools/fix_textures.py write      # write patched slices + update inventory MD5s
"""
import os, sys, json, math, shutil, hashlib
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dxt1, dxt5

WORK = os.path.abspath(os.path.join(HERE, '..'))
GAME_DATA = r'e:\YOUXI\steamapps\common\Blue Prince\BLUE PRINCE_Data'
INV_PATH = os.path.join(WORK, 'tests', 'texture_text_inventory.json')
PREV_DIR = os.path.join(WORK, 'bugs_v5', 'textures')
os.makedirs(PREV_DIR, exist_ok=True)

FONT_SANS_BOLD = r'C:\Windows\Fonts\msyhbd.ttc'
FONT_SERIF_MED = r'C:\Windows\Fonts\STZHONGS.TTF'
FONT_KAI       = r'C:\Windows\Fonts\STKAITI.TTF'
FONT_XINGKAI   = r'C:\Windows\Fonts\STXINGKA.TTF'

# ---------------- Drawing Helpers ----------------

def inpaint_region(rgb, box, mode='bright', dilate=4, radius=5):
    """Cleanly erase text inside box (x0,y0,x1,y1) on RGB uint8 image via OpenCV Telea inpaint."""
    x0, y0, x1, y1 = box
    H, W = rgb.shape[:2]
    pad = 16
    px0, py0, px1, py1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    patch = rgb[py0:py1, px0:px1].copy()
    mask = np.zeros((py1 - py0, px1 - px0), np.uint8)
    rx0, ry0, rx1, ry1 = x0 - px0, y0 - py0, x1 - px0, y1 - py0
    sub = patch[ry0:ry1, rx0:rx1]
    if mode == 'all':
        m = np.ones(sub.shape[:2], np.uint8) * 255
    elif mode == 'bright_outline':
        # White/bright text + its dark outline & drop shadow on room cards
        lum = 0.299 * sub[..., 0] + 0.587 * sub[..., 1] + 0.114 * sub[..., 2]
        bright = (lum > 155).astype(np.uint8) * 255
        # Grow bright text mask to cover its 4-7px black outline & shadow
        k_ol = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilate * 2 + 1, dilate * 2 + 1))
        m = cv2.dilate(bright, k_ol)
    elif mode == 'dark_on_light':
        # Dark ink text on light parchment/paper
        lum = 0.299 * sub[..., 0] + 0.587 * sub[..., 1] + 0.114 * sub[..., 2]
        med = float(np.percentile(lum, 82))
        m = (lum < med - 28).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilate * 2 + 1, dilate * 2 + 1))
        m = cv2.dilate(m, k)
    elif mode == 'red_on_light':
        # Red stamp on tan folder
        r, g, b = sub[..., 0].astype(int), sub[..., 1].astype(int), sub[..., 2].astype(int)
        m = ((r - g > 35) & (r > 90)).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilate * 2 + 1, dilate * 2 + 1))
        m = cv2.dilate(m, k)
    elif mode == 'color_outline':
        # Bright OR saturated/colored outline text (green/orange/red/purple/gray room card text & icons)
        lum = 0.299 * sub[..., 0] + 0.587 * sub[..., 1] + 0.114 * sub[..., 2]
        mx = sub.max(2).astype(int)
        mn = sub.min(2).astype(int)
        sat = mx - mn
        txt = ((lum > 125) | ((sat > 42) & (mx > 95))).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dilate * 2 + 1, dilate * 2 + 1))
        m = cv2.dilate(txt, k)
    else:
        m = np.ones(sub.shape[:2], np.uint8) * 255
    mask[ry0:ry1, rx0:rx1] = m
    if mask.any():
        bgr = cv2.cvtColor(patch, cv2.COLOR_RGB2BGR)
        inp = cv2.inpaint(bgr, mask, radius, cv2.INPAINT_TELEA)
        rgb[py0:py1, px0:px1] = cv2.cvtColor(inp, cv2.COLOR_BGR2RGB)
    return rgb

def erase_to_paper(rgb, box, ink_thresh=210, pad_dilate=2, protect_blue=False):
    """For LibraryAtlas white/cream paper: replace dark ink pixels in box with local paper median."""
    x0, y0, x1, y1 = box
    sub = rgb[y0:y1, x0:x1].copy()
    lum = 0.299 * sub[..., 0] + 0.587 * sub[..., 1] + 0.114 * sub[..., 2]
    # sample paper color from bright neutral pixels in box
    sat = sub.max(2).astype(int) - sub.min(2).astype(int)
    bright_px = sub[(lum > 225) & (sat < 25)]
    paper = np.median(bright_px, axis=0) if len(bright_px) > 20 else np.array([252, 250, 245], np.float32)
    ink = (lum < ink_thresh)
    if protect_blue:
        # Protect blue river water (B significantly > R)
        is_blue = (sub[..., 2].astype(int) - sub[..., 0].astype(int)) > 24
        ink = ink & (~is_blue)
    ink = ink.astype(np.uint8)
    if pad_dilate > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (pad_dilate * 2 + 1, pad_dilate * 2 + 1))
        ink = cv2.dilate(ink, k)
        if protect_blue:
            is_blue = (sub[..., 2].astype(int) - sub[..., 0].astype(int)) > 24
            ink[is_blue] = 0
    sub[ink > 0] = paper.astype(np.uint8)
    rgb[y0:y1, x0:x1] = sub
    return rgb

def draw_outlined_text(img_pil, text, center_xy, font_path, size,
                       fill=(255, 255, 255), stroke_col=(0, 0, 0), stroke_w=4,
                       outer_stroke_col=None, outer_stroke_w=0,
                       shadow_offset=(3, 4), shadow_alpha=150, align='center', line_spacing=6):
    """Draw crisp 2x-supersampled outlined + shadowed text onto PIL RGB/RGBA image."""
    S = 2
    W, H = img_pil.size
    layer = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(font_path, int(round(size * S)))
    lines = text.split('\n')
    bboxes = [d.textbbox((0, 0), ln, font=font, stroke_width=int((stroke_w + outer_stroke_w) * S)) for ln in lines]
    lh = [bb[3] - bb[1] for bb in bboxes]
    lw = [bb[2] - bb[0] for bb in bboxes]
    sp = int(line_spacing * S)
    total_h = sum(lh) + sp * (len(lines) - 1)
    cx, cy = int(round(center_xy[0] * S)), int(round(center_xy[1] * S))
    cur_y = cy - total_h // 2

    # Drop shadow layer
    if shadow_offset and shadow_alpha > 0:
        sh = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        sy = cur_y
        ox, oy = int(shadow_offset[0] * S), int(shadow_offset[1] * S)
        for ln, w_, h_, bb in zip(lines, lw, lh, bboxes):
            lx = cx - w_ // 2 if align == 'center' else cx
            ds.text((lx - bb[0] + ox, sy - bb[1] + oy), ln, font=font,
                    fill=(0, 0, 0, shadow_alpha), stroke_width=int((stroke_w + outer_stroke_w) * S),
                    stroke_fill=(0, 0, 0, shadow_alpha))
            sy += h_ + sp
        sh = sh.filter(ImageFilter.GaussianBlur(radius=1.5 * S))
        layer = Image.alpha_composite(layer, sh)
        d = ImageDraw.Draw(layer)

    # Outer stroke (e.g. black outside green/orange/red room title outline)
    if outer_stroke_col is not None and outer_stroke_w > 0:
        ty = cur_y
        for ln, w_, h_, bb in zip(lines, lw, lh, bboxes):
            lx = cx - w_ // 2 if align == 'center' else cx
            d.text((lx - bb[0], ty - bb[1]), ln, font=font, fill=outer_stroke_col + (255,),
                   stroke_width=int((stroke_w + outer_stroke_w) * S), stroke_fill=outer_stroke_col + (255,))
            ty += h_ + sp

    # Inner stroke + fill
    ty = cur_y
    for ln, w_, h_, bb in zip(lines, lw, lh, bboxes):
        lx = cx - w_ // 2 if align == 'center' else cx
        d.text((lx - bb[0], ty - bb[1]), ln, font=font, fill=fill + (255,),
               stroke_width=int(stroke_w * S), stroke_fill=stroke_col + (255,))
        ty += h_ + sp

    down = layer.resize((W, H), Image.Resampling.LANCZOS)
    if img_pil.mode == 'RGBA':
        return Image.alpha_composite(img_pil, down)
    return Image.alpha_composite(img_pil.convert('RGBA'), down).convert('RGB')

def draw_ink_text(img_pil, text, center_xy, font_path, size, color=(20, 18, 16),
                  angle=0.0, bold_stroke=0, line_spacing=4, align='center'):
    """Draw antique ink text (optionally rotated) onto PIL RGB image."""
    S = 2
    font = ImageFont.truetype(font_path, int(round(size * S)))
    tmp = Image.new('RGBA', (10, 10), (0, 0, 0, 0))
    dt = ImageDraw.Draw(tmp)
    lines = text.split('\n')
    bbs = [dt.textbbox((0, 0), ln, font=font, stroke_width=bold_stroke * S) for ln in lines]
    max_w = max(b[2] - b[0] for b in bbs) + 20 * S
    lh = [b[3] - b[1] for b in bbs]
    sp = int(line_spacing * S)
    total_h = sum(lh) + sp * (len(lines) - 1) + 20 * S
    box_im = Image.new('RGBA', (max_w, total_h), (0, 0, 0, 0))
    db = ImageDraw.Draw(box_im)
    y = 10 * S
    for ln, b, h_ in zip(lines, bbs, lh):
        w_ = b[2] - b[0]
        x = (max_w - w_) // 2 if align == 'center' else 10 * S
        db.text((x - b[0], y - b[1]), ln, font=font, fill=color + (255,),
                stroke_width=bold_stroke * S, stroke_fill=color + (255,))
        y += h_ + sp
    if abs(angle) > 0.1:
        box_im = box_im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    rw, rh = max(1, box_im.width // S), max(1, box_im.height // S)
    box_im = box_im.resize((rw, rh), Image.Resampling.LANCZOS)
    cx, cy = int(round(center_xy[0])), int(round(center_xy[1]))
    out = img_pil.convert('RGBA')
    out.alpha_composite(box_im, (cx - rw // 2, cy - rh // 2))
    return out.convert('RGB')

# ---------------- Per-Texture Renderers ----------------

def render_mailroom_deliv(name, rgb, size, refs):
    # Sibling mailroom-{n,s,e,w} is 100% pixel-identical in .bak on top half (512) and full image (256)!
    base_name = name[:-6]  # strip '-deliv'
    ref_v4 = refs.get((base_name, size))
    if size == 512:
        if ref_v4 is not None:
            rgb[:270] = ref_v4[:270]
        else:
            rgb = inpaint_region(rgb, (55, 130, 460, 215), mode='bright_outline', dilate=9, radius=6)
        rgb = inpaint_region(rgb, (190, 310, 428, 390), mode='bright_outline', dilate=8, radius=5)
        pil = Image.fromarray(rgb)
        if ref_v4 is None:
            pil = draw_outlined_text(pil, '收发室', (256, 174), FONT_SANS_BOLD, 66,
                                     fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=4,
                                     shadow_offset=(4, 5), shadow_alpha=155)
        pil = draw_outlined_text(pil, '你的包裹已送达！', (308, 350), FONT_SANS_BOLD, 27,
                                 fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=3,
                                 shadow_offset=(2, 3), shadow_alpha=165)
        return np.asarray(pil)
    else:
        if ref_v4 is not None:
            return ref_v4.copy()
        rgb = inpaint_region(rgb, (26, 64, 230, 112), mode='bright_outline', dilate=6, radius=4)
        pil = Image.fromarray(rgb)
        pil = draw_outlined_text(pil, '收发室', (128, 88), FONT_SANS_BOLD, 33,
                                 fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=2.5,
                                 shadow_offset=(2, 2), shadow_alpha=150)
        return np.asarray(pil)

CLOISTER_INFO = {
    'cloister-of-dauja':  ('道嘉回廊',   (255, 255, 255), (16, 132, 48),  (8, 20, 10),
                           '从本回廊每抽选一间\n含动物的房间，\n获得 2 颗星。'),
    'cloister-of-draxus': ('德拉克斯回廊', (15, 15, 18),   (205, 28, 28),  (20, 5, 5),
                           '从本回廊每抽选一间\n死路房间，获得\n4 枚骰子。'),
    'cloister-of-joya':   ('乔亚回廊',   (255, 255, 255), (16, 132, 48),  (8, 20, 10),
                           '从本回廊每抽选厨房、\n储藏室或锅炉房，\n永久为主菜加 5 步。'),
    'cloister-of-lydia':  ('莉迪亚回廊', (255, 255, 255), (16, 132, 48),  (8, 20, 10),
                           '从本回廊每抽选一间\n商店，零用钱\n永久增加 2 金币。'),
    'cloister-of-mila':   ('米拉回廊',   (255, 255, 255), (16, 132, 48),  (8, 20, 10),
                           '从本回廊抽选的每间\n卧室中，都会额外\n发现一件物品。'),
    'cloister-of-orinda': ('奥林达回廊', (15, 15, 18),    (245, 245, 248),(10, 10, 12),
                           '从本回廊每抽选一间\n黑色平面图，随机\n开启一扇前厅门。'),
    'cloister-of-rynna':  ('林娜回廊',   (255, 255, 255), (16, 132, 48),  (8, 20, 10),
                           '从本回廊每抽选一间\n绿色房间，即可\n提升你的幸运值。'),
    'cloister-of-veia':   ('维娅回廊',   (255, 255, 255), (16, 132, 48),  (8, 20, 10),
                           '从本回廊抽选的每间\n带壁炉的房间中，\n发现 8 处土堆。'),
}

def render_cloister(name, rgb, size):
    title, fill, st1, st2, desc = CLOISTER_INFO[name]
    if size == 512:
        rgb = inpaint_region(rgb, (70, 62, 445, 208), mode='color_outline', dilate=9, radius=6)
        # Keep stained-glass angel window on left (x < 184) & right wall frame (x > 472) untouched;
        # use color_outline to erase purple BEDROOM / green GREEN ROOM / red WILL / yellow SHOP cleanly!
        rgb = inpaint_region(rgb, (184, 276, 472, 448), mode='color_outline', dilate=8, radius=5)
        pil = Image.fromarray(rgb)
        tsz = 54 if len(title) <= 4 else 46
        pil = draw_outlined_text(pil, title, (256, 128), FONT_SANS_BOLD, tsz,
                                 fill=fill, stroke_col=st1, stroke_w=4,
                                 outer_stroke_col=st2, outer_stroke_w=2,
                                 shadow_offset=(3, 4), shadow_alpha=155)
        pil = draw_outlined_text(pil, desc, (332, 365), FONT_SANS_BOLD, 25,
                                 fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=3,
                                 shadow_offset=(2, 3), shadow_alpha=165, line_spacing=7)
        return np.asarray(pil)
    else:
        rgb = inpaint_region(rgb, (16, 56, 240, 168), mode='color_outline', dilate=6, radius=4)
        pil = Image.fromarray(rgb)
        tsz = 34 if len(title) <= 4 else 28
        pil = draw_outlined_text(pil, title, (128, 114), FONT_SANS_BOLD, tsz,
                                 fill=fill, stroke_col=st1, stroke_w=2.5,
                                 outer_stroke_col=st2, outer_stroke_w=1.5,
                                 shadow_offset=(2, 2), shadow_alpha=150)
        return np.asarray(pil)

def render_greathall(name, rgb, size, refs):
    # greathall-{ew,ns}-unlocked is 100.00% bit-for-bit identical in .bak to greathall-{ew,ns}!
    base_name = name[:-9]  # strip '-unlocked'
    ref_v4 = refs.get((base_name, size))
    if ref_v4 is not None:
        return ref_v4.copy()
    if size == 512:
        rgb = inpaint_region(rgb, (55, 165, 458, 252), mode='color_outline', dilate=9, radius=6)
        rgb = inpaint_region(rgb, (135, 278, 378, 330), mode='bright_outline', dilate=7, radius=5)
        pil = Image.fromarray(rgb)
        pil = draw_outlined_text(pil, '大厅', (256, 206), FONT_SANS_BOLD, 66,
                                 fill=(255, 255, 255), stroke_col=(205, 118, 24), stroke_w=4,
                                 outer_stroke_col=(20, 12, 5), outer_stroke_w=2,
                                 shadow_offset=(3, 4), shadow_alpha=155)
        pil = draw_outlined_text(pil, '7 扇上锁的门', (256, 304), FONT_SANS_BOLD, 27,
                                 fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=3,
                                 shadow_offset=(2, 3), shadow_alpha=160)
        return np.asarray(pil)
    else:
        rgb = inpaint_region(rgb, (26, 82, 230, 128), mode='color_outline', dilate=6, radius=4)
        pil = Image.fromarray(rgb)
        pil = draw_outlined_text(pil, '大厅', (128, 104), FONT_SANS_BOLD, 34,
                                 fill=(255, 255, 255), stroke_col=(205, 118, 24), stroke_w=2.5,
                                 outer_stroke_col=(20, 12, 5), outer_stroke_w=1.5,
                                 shadow_offset=(2, 2), shadow_alpha=150)
        return np.asarray(pil)

def render_thepool_permapump(rgb, size, refs):
    # Copy clean v4 'thepool-n' top half (y=0..265) with crisp '泳池' & zero shadow residue!
    ref_v4 = refs.get(('thepool-n', 512))
    if ref_v4 is not None:
        rgb[:265] = ref_v4[:265]
    else:
        rgb = inpaint_region(rgb, (140, 96, 375, 224), mode='bright_outline', dilate=9, radius=6)
    rgb = inpaint_region(rgb, (142, 280, 466, 422), mode='bright_outline', dilate=8, radius=5)
    pil = Image.fromarray(rgb)
    if ref_v4 is None:
        pil = draw_outlined_text(pil, '泳池', (256, 162), FONT_SANS_BOLD, 68,
                                 fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=4,
                                 shadow_offset=(4, 5), shadow_alpha=155)
    pil = draw_outlined_text(pil, '将更衣室与桑拿房\n加入今日抽选池。\n永久将泵房加入抽选池。', (306, 350), FONT_SANS_BOLD, 24,
                             fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=3,
                             shadow_offset=(2, 3), shadow_alpha=165, line_spacing=7)
    return np.asarray(pil)

def render_rotunda_old(rgb, size, refs):
    # Top half is 100% pixel-identical to v4 'rotunda-n' (512);
    # bottom half of 'rotunda-n' (256) in .bak is 100% clean text-free radial floor!
    ref_v4 = refs.get(('rotunda-n', 512))
    if ref_v4 is not None:
        rgb[:260] = ref_v4[:260]
    else:
        rgb = inpaint_region(rgb, (75, 128, 440, 212), mode='bright_outline', dilate=9, radius=6)
    ref_bak256 = refs.get(('rotunda-n-bak', 256))
    if ref_bak256 is not None:
        up = np.asarray(Image.fromarray(ref_bak256).resize((512, 512), Image.Resampling.LANCZOS))
        rgb[294:390, 124:468] = up[294:390, 124:468]
    else:
        rgb = inpaint_region(rgb, (124, 298, 465, 385), mode='bright_outline', dilate=8, radius=5)
    pil = Image.fromarray(rgb)
    if ref_v4 is None:
        pil = draw_outlined_text(pil, '圆厅', (256, 170), FONT_SANS_BOLD, 66,
                                 fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=4,
                                 shadow_offset=(4, 5), shadow_alpha=155)
    pil = draw_outlined_text(pil, '在此房间抽选时，\n平面图可以旋转。', (298, 342), FONT_SANS_BOLD, 27,
                             fill=(255, 255, 255), stroke_col=(10, 10, 14), stroke_w=3,
                             shadow_offset=(2, 3), shadow_alpha=165, line_spacing=8)
    return np.asarray(pil)

def render_archivetile(rgba, size):
    """DXT5 RGBA archive folder overlay."""
    rgb = rgba[..., :3].copy()
    alpha = rgba[..., 3].copy()
    s = size / 512.0
    # Top tab "CONFIDENTIAL": cleanly fill interior of tilted white sticker (preserving dark outer frame!)
    pil = Image.fromarray(rgb)
    d = ImageDraw.Draw(pil)
    # Tilted white paper tag polygon strictly inside its thin black border
    poly = [(int(187*s), int(42*s)), (int(324*s), int(36*s)), (int(325*s), int(58*s)), (int(188*s), int(64*s))]
    d.polygon(poly, fill=(246, 244, 238))
    rgb = np.asarray(pil).copy()
    # Center red stamp "ARCHIVED / FLOOR PLAN" + bars (widen right bound to 455*s so top-right bar tip is gone!)
    rgb = inpaint_region(rgb, (int(62*s), int(172*s), int(456*s), int(358*s)), mode='red_on_light', dilate=max(2, int(4*s)), radius=max(3, int(6*s)))
    pil = Image.fromarray(rgb)
    # Draw clean red stamp horizontal bars matching original +4.5 deg slant
    S = 2
    bar_layer = Image.new('RGBA', (size * S, size * S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar_layer)
    # Draw horizontal bars centered around (252, 268) then rotate around center
    cx, cy = int(252 * s * S), int(268 * s * S)
    bw, bh = int(290 * s * S), int(8 * s * S)
    gap = int(76 * s * S)
    bd.rectangle((cx - bw//2, cy - gap - bh//2, cx + bw//2, cy - gap + bh//2), fill=(158, 28, 28, 225))
    bd.rectangle((cx - bw//2, cy + gap - bh//2, cx + bw//2, cy + gap + bh//2), fill=(158, 28, 28, 225))
    bar_layer = bar_layer.rotate(4.5, resample=Image.Resampling.BICUBIC, center=(cx, cy))
    bar_down = bar_layer.resize((size, size), Image.Resampling.LANCZOS)
    pil = Image.alpha_composite(pil.convert('RGBA'), bar_down).convert('RGB')

    pil = draw_ink_text(pil, '机  密', (256*s, 50*s), FONT_SERIF_MED, 18*s, color=(20, 18, 16), angle=2.5, bold_stroke=0)
    pil = draw_ink_text(pil, '已归档\n平面图', (252*s, 268*s), FONT_SANS_BOLD, 54*s, color=(158, 28, 28), angle=4.5, line_spacing=8*s)
    out = np.dstack([np.asarray(pil), alpha])
    return out

def render_library_atlas(rgb):
    """A8: Sightseer's Guide Map (12 place names) + Hundred Bells teapot + Drafting Strategy logo."""
    # 1. Erase all 12 map place names cleanly on white/cream paper
    map_labels = [
        # (erase_box, zh_text, center_xy, font_path, font_size, angle, bold_stroke, protect_blue)
        ((924, 1106, 1006, 1132), '天使塔',       (962, 1118), FONT_KAI,     20, 0.0, 0, False),
        ((768, 1180, 982, 1236),  '特林斯代尔湖',  (878, 1206), FONT_KAI,     32, 0.0, 0, False),
        ((1182, 1178, 1222, 1272),'艾\n瑞\n斯\n河', (1208, 1226),FONT_KAI,     20, -6.0, 0, True),
        ((684, 1292, 774, 1326),  '珀玛山',       (728, 1308), FONT_KAI,     22, 0.0, 0, False),
        ((956, 1344, 1076, 1378), '百钟茶室',     (1016, 1362),FONT_KAI,     24, 0.0, 0, False),
        ((1200, 1362, 1280, 1386),'洞尾镇',       (1240, 1372),FONT_KAI,     20, 0.0, 0, False),
        ((598, 1404, 682, 1456),  '落羽堡',       (636, 1430), FONT_KAI,     22, 0.0, 0, False),
        ((594, 1474, 862, 1574),  '雷丁顿',       (724, 1524), FONT_XINGKAI, 72, 3.0, 0, False),
        ((878, 1532, 984, 1570),  '主干道车站\n集市',(932, 1550),FONT_KAI,    19, 0.0, 0, False),
        ((1002, 1624, 1104, 1668),'植物园',       (1054, 1646),FONT_KAI,     26, 0.0, 0, False),
        ((584, 1664, 694, 1704),  '霍利山',       (638, 1684), FONT_KAI,     28, 0.0, 0, False),
        ((1015, 1786, 1054, 1816),'坦纳岔口',     (1032, 1796),FONT_KAI,     18, 0.0, 0, False),
    ]
    for box, *_, pblue in map_labels:
        rgb = erase_to_paper(rgb, box, ink_thresh=215, pad_dilate=1, protect_blue=pblue)
    # Also erase the 'End' tail to the right of the Burrow's End village without touching village roofs!
    rgb = erase_to_paper(rgb, (1254, 1383, 1284, 1402), ink_thresh=215, pad_dilate=1)

    # 2. Hundred Bells teapot emblem (x=1852..2044, y=1052..1116)
    rgb = erase_to_paper(rgb, (1852, 1052, 2044, 1116), ink_thresh=215, pad_dilate=1)

    # 3. Drafting Strategy logo bottom-left (x=0..640, y=1838..2048)
    # Cleanly wipe entire logo block to pure white paper, then redraw crisp top & bottom arrows + Chinese text!
    rgb = erase_to_paper(rgb, (0, 1838, 640, 2048), ink_thresh=220, pad_dilate=2)

    pil = Image.fromarray(rgb)
    # Redraw crisp top & bottom horizontal arrows matching original Drafting Strategy logo
    d = ImageDraw.Draw(pil)
    # Top arrow (pointing right, y=1921, x=80..626)
    d.line([(82, 1921), (620, 1921)], fill=(12, 12, 12), width=3)
    d.polygon([(628, 1921), (616, 1915), (616, 1927)], fill=(12, 12, 12))
    # Bottom arrow (pointing left, y=2029, x=80..346)
    d.line([(88, 2029), (348, 2029)], fill=(12, 12, 12), width=3)
    d.polygon([(80, 2029), (92, 2023), (92, 2035)], fill=(12, 12, 12))

    # Draw map labels
    for _, txt, xy, fp, sz, ang, bs, _ in map_labels:
        pil = draw_ink_text(pil, txt, xy, fp, sz, color=(14, 12, 10), angle=ang, bold_stroke=bs, line_spacing=2)
    # Draw Hundred Bells above teapot
    pil = draw_ink_text(pil, '百 钟 茶 室', (1948, 1082), FONT_SERIF_MED, 26, color=(18, 16, 14))
    # Draw Drafting Strategy logo
    pil = draw_ink_text(pil, '抽 选', (310, 1876), FONT_XINGKAI, 62, color=(12, 12, 12))
    pil = draw_ink_text(pil, '策  略', (310, 1972), FONT_SANS_BOLD, 82, color=(12, 12, 12))
    pil = draw_ink_text(pil, '建筑文摘 · 卷', (486, 2029), FONT_SERIF_MED, 24, color=(12, 12, 12))
    return np.asarray(pil)

def render_metro(rgb):
    """Orinda Aries Train Metro map & legend (2048x2048 DXT1 mips=12)."""
    ink = (56, 52, 46)
    # Title: •ORINDA ARIES• / TRAIN METRO
    rgb = inpaint_region(rgb, (88, 100, 668, 250), mode='dark_on_light', dilate=5, radius=7)
    rgb = inpaint_region(rgb, (80, 238, 1165, 412), mode='dark_on_light', dilate=6, radius=9)
    # Headers: MAJOR STOPS / MINOR STOPS
    rgb = inpaint_region(rgb, (360, 510, 645, 578), mode='dark_on_light', dilate=4, radius=6)
    rgb = inpaint_region(rgb, (720, 510, 995, 578), mode='dark_on_light', dilate=4, radius=6)
    # Station text columns (keep numbered circles at x=362..405 and x=724..768 untouched!)
    rgb = inpaint_region(rgb, (408, 600, 650, 1028), mode='dark_on_light', dilate=4, radius=5)
    rgb = inpaint_region(rgb, (770, 600, 998, 1028), mode='dark_on_light', dilate=4, radius=5)
    # YOU ARE HERE (keep red X & arrow at x<1195 untouched!)
    rgb = inpaint_region(rgb, (1195, 1148, 1480, 1230), mode='dark_on_light', dilate=4, radius=6)

    pil = Image.fromarray(rgb)
    pil = draw_ink_text(pil, '· 奥林达·艾瑞斯 ·', (385, 180), FONT_SERIF_MED, 58, color=ink)
    pil = draw_ink_text(pil, '地铁线路图', (580, 326), FONT_SANS_BOLD, 132, color=ink)
    pil = draw_ink_text(pil, '主要站点', (502, 542), FONT_SANS_BOLD, 44, color=ink)
    pil = draw_ink_text(pil, '次要站点', (858, 542), FONT_SANS_BOLD, 44, color=ink)

    major = ['皇家车站', '主干道车站', '奥里斯火车大厅', '芬恩中央站', '坦纳岔口', '奥林达车站', '拉芬顿', '终点站（死路）']
    minor = ['东车库', '艾瑞斯十字口', '天使塔', '伐木场', '西车库', '特林斯代尔', '峡谷山口', '边境线']
    ys = [625, 678, 731, 784, 837, 890, 943, 996]
    for y, nm in zip(ys, major):
        pil = draw_ink_text(pil, nm, (414 + len(nm)*14, y), FONT_SANS_BOLD, 28, color=ink, align='left')
    for y, nm in zip(ys, minor):
        pil = draw_ink_text(pil, nm, (776 + len(nm)*14, y), FONT_SANS_BOLD, 28, color=ink, align='left')
    pil = draw_ink_text(pil, '您在此处', (1315, 1188), FONT_SANS_BOLD, 46, color=ink)
    return np.asarray(pil)

def render_familytree(rgb):
    """Mount Holly Family Tree portrait nameplates & banners (2048x2048 DXT1 mips=12)."""
    ink = (48, 34, 22)
    # 9 flat rectangular nameplates (keep outer black borders!)
    plates = [
        ((380, 398, 642, 424), '托马斯·辛克莱男爵', (508, 411), 22),
        ((654, 475, 848, 500), '奥拉薇男爵夫人',   (751, 487), 21),
        ((1062, 469, 1282, 495),'威廉·埃普森勋爵',  (1172, 482),22),
        ((1334, 419, 1502, 444),'阿什琳夫人',       (1414, 431),22),
        ((324, 825, 550, 851), '赫伯特·S·辛克莱',   (435, 838), 22),
        ((736, 942, 942, 968), '西蒙·H·辛克莱',     (839, 955), 22),
        ((1040, 902, 1218, 928),'克拉拉·埃普森',    (1129, 915),22),
        ((1526, 756, 1682, 782),'莱昂内尔·埃普森',  (1604, 769),20),
        ((918, 1272, 1084, 1300),'玛丽·埃普森',     (1001, 1286),24),
    ]
    for box, *_ in plates:
        rgb = inpaint_region(rgb, box, mode='dark_on_light', dilate=2, radius=4)

    # Shield banners: SINCLAIR (left, angled -15°) & EPSEN (right, angled +15°)
    rgb = inpaint_region(rgb, (265, 1110, 488, 1205), mode='dark_on_light', dilate=3, radius=5)
    rgb = inpaint_region(rgb, (1570, 1095, 1785, 1185), mode='dark_on_light', dilate=3, radius=5)

    # Bottom banner: MOUNT HOLLY / FAMILY TREE (stay strictly inside black ribbon outline!)
    rgb = inpaint_region(rgb, (834, 1338, 1170, 1408), mode='dark_on_light', dilate=2, radius=5)

    pil = Image.fromarray(rgb)
    for _, txt, xy, sz in plates:
        pil = draw_ink_text(pil, txt, xy, FONT_SERIF_MED, sz, color=ink)
    pil = draw_ink_text(pil, '辛 克 莱', (376, 1156), FONT_SERIF_MED, 44, color=ink, angle=-14.0)
    pil = draw_ink_text(pil, '埃 普 森', (1682, 1140), FONT_SERIF_MED, 44, color=ink, angle=14.0)
    pil = draw_ink_text(pil, '霍利山庄\n家  谱', (1000, 1373), FONT_SERIF_MED, 34, color=ink, line_spacing=3)
    return np.asarray(pil)

def decode_rgb565(buf, w, h):
    """Decode Unity bottom-up RGB565 (fmt=7) buffer into top-down uint8 RGB."""
    arr = np.frombuffer(buf, dtype='<u2').reshape((h, w))
    r = (((arr >> 11) & 0x1F) * 255 + 15) // 31
    g = (((arr >> 5) & 0x3F) * 255 + 31) // 63
    b = ((arr & 0x1F) * 255 + 15) // 31
    return np.stack([r, g, b], axis=-1).astype(np.uint8)[::-1].copy()

def encode_rgb565(rgb_topdown):
    """Encode top-down uint8 RGB into Unity bottom-up RGB565 (fmt=7) bytes."""
    arr = rgb_topdown[::-1].astype(np.uint16)
    r = (arr[..., 0] >> 3) & 0x1F
    g = (arr[..., 1] >> 2) & 0x3F
    b = (arr[..., 2] >> 3) & 0x1F
    return ((r << 11) | (g << 5) | b).astype('<u2').tobytes()

def draw_pill_label(img_pil, text, center_xy, font_path, size,
                    text_col=(28, 24, 20), bg_col=(246, 242, 232, 215),
                    border_col=(80, 72, 62, 200), pad_xy=(10, 5), angle=0.0):
    """Draw a subtle parchment/chalk pill annotation that preserves ALL underlying English puzzle letters."""
    S = 2
    font = ImageFont.truetype(font_path, int(round(size * S)))
    tmp = Image.new('RGBA', (10, 10), (0, 0, 0, 0))
    dt = ImageDraw.Draw(tmp)
    lines = text.split('\n')
    bbs = [dt.textbbox((0, 0), ln, font=font) for ln in lines]
    max_w = max(b[2] - b[0] for b in bbs)
    lh = [b[3] - b[1] for b in bbs]
    sp = int(4 * S)
    th = sum(lh) + sp * (len(lines) - 1)
    px, py = int(pad_xy[0] * S), int(pad_xy[1] * S)
    bw, bh = max_w + px * 2, th + py * 2
    box = Image.new('RGBA', (bw + 4, bh + 4), (0, 0, 0, 0))
    db = ImageDraw.Draw(box)
    db.rounded_rectangle((2, 2, bw + 1, bh + 1), radius=int(6 * S), fill=bg_col, outline=border_col, width=max(1, S))
    y = 2 + py
    for ln, b, h_ in zip(lines, bbs, lh):
        w_ = b[2] - b[0]
        x = 2 + (bw - w_) // 2
        db.text((x - b[0], y - b[1]), ln, font=font, fill=text_col + (255,))
        y += h_ + sp
    if abs(angle) > 0.1:
        box = box.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    rw, rh = max(1, box.width // S), max(1, box.height // S)
    box = box.resize((rw, rh), Image.Resampling.LANCZOS)
    cx, cy = int(round(center_xy[0])), int(round(center_xy[1]))
    out = img_pil.convert('RGBA')
    out.alpha_composite(box, (cx - rw // 2, cy - rh // 2))
    return out.convert('RGB')

def render_anewclue(rgb):
    """v18 Bilingual puzzle annotations for A NEW CLUE (published book, 4096x4096 DXT1 mips=13).
    Strictly preserves EVERY English word/letter required for homophone, anagram, and book-cipher puzzles!"""
    pil = Image.fromarray(rgb)

    # 1. Book-Cipher open spread (bottom-left: 0..1120, 3072..4096)
    # Blue handwritten note: "Assume page count starts on title pages"
    pil = draw_ink_text(pil, '注：页码从扉页算起', (248, 3574), FONT_KAI, 16, color=(55, 92, 138), angle=12.0)
    # Book-Cipher table bilingual right-hand legend (RED/GREEN/VIOLET/BLUE PAGE A/C/B/Z WORD X/A/Y/X)
    pil = draw_ink_text(pil, '红: A页X词', (638, 3542), FONT_SERIF_MED, 14, color=(138, 36, 36), angle=-12.0)
    pil = draw_ink_text(pil, '绿: C页A词', (634, 3568), FONT_SERIF_MED, 14, color=(38, 102, 54), angle=-12.0)
    pil = draw_ink_text(pil, '紫: B页Y词', (630, 3594), FONT_SERIF_MED, 14, color=(102, 48, 128), angle=-12.0)
    pil = draw_ink_text(pil, '蓝: Z页X词', (626, 3620), FONT_SERIF_MED, 14, color=(38, 72, 136), angle=-12.0)
    # Top-right slip: "end / JOR KEY / XYZABC"
    pil = draw_ink_text(pil, '末尾 / 名之钥匙', (960, 3348), FONT_KAI, 15, color=(42, 38, 34), angle=8.0)

    # 2. Chalkboard (1024..2048, 1024..2048) — pale chalk Chinese hints strictly beside/below EN
    chalk = (232, 236, 214)
    pil = draw_ink_text(pil, '同音：愉悦 / 玛丽', (1248, 1188), FONT_KAI, 19, color=chalk, angle=-4.0)
    pil = draw_ink_text(pil, '门 / 步态', (1298, 1254), FONT_KAI, 19, color=chalk, angle=-3.0)
    pil = draw_ink_text(pil, '右 / 写', (1245, 1378), FONT_KAI, 19, color=chalk, angle=-2.0)
    pil = draw_ink_text(pil, '词 / 名', (1440, 1412), FONT_KAI, 18, color=chalk, angle=-1.0)
    pil = draw_ink_text(pil, '死路', (1835, 1348), FONT_KAI, 21, color=chalk, angle=-4.0)
    pil = draw_ink_text(pil, '抽选六室 → 移位余项 → 恒星', (1302, 1682), FONT_KAI, 19, color=chalk, angle=-1.0)

    # 3. Corkboard close-up (1024..2048, 2048..3072) — crisp pill annotations without covering any EN letters
    pil = draw_pill_label(pil, '蓝(真)：未成年/次要', (1430, 2600), FONT_SANS_BOLD, 15, text_col=(24, 52, 92), pad_xy=(6, 3))
    pil = draw_pill_label(pil, '红(假)：是矿工', (1582, 2588), FONT_SANS_BOLD, 15, text_col=(135, 28, 28), pad_xy=(6, 3))
    pil = draw_pill_label(pil, '红(假)：成年/主要', (1475, 2766), FONT_SANS_BOLD, 15, text_col=(135, 28, 28), pad_xy=(6, 3))
    pil = draw_pill_label(pil, '嫌疑人是 A. 钥匙', (1492, 2896), FONT_SANS_BOLD, 15, text_col=(30, 28, 24), pad_xy=(6, 3))

    # 4. SUSPECT LIST (3072..4096, 2048..3072) — preserve ALL English names & ages for anagrams!
    pil = draw_ink_text(pil, '嫌疑人名单（姓名 / 年龄）', (3828, 2328), FONT_SERIF_MED, 24, color=(26, 24, 22), angle=-14.0)

    # 5. Key signs (bilingual subtitle strictly adjacent, English untouched!)
    pil = draw_pill_label(pil, '8号路线', (104, 582), FONT_SANS_BOLD, 18, pad_xy=(6, 3))
    pil = draw_pill_label(pil, '往坦纳岔口', (3330, 224), FONT_SANS_BOLD, 20, pad_xy=(8, 4))
    pil = draw_pill_label(pil, '记录', (2460, 1388), FONT_SANS_BOLD, 17, pad_xy=(5, 2))
    pil = draw_pill_label(pil, '每个', (3612, 1170), FONT_SANS_BOLD, 20, pad_xy=(8, 4))
    pil = draw_pill_label(pil, '停', (275, 2246), FONT_SANS_BOLD, 20, text_col=(155, 24, 24), pad_xy=(7, 3))

    return np.asarray(pil)

def render_anewclue0(rgb):
    """v18 Localization for anewclue0 (4096x4096 RGB565 mips=1):
    1. Translate BARON BAFFLERS Directions box & subtitle cleanly into Chinese;
    2. Add crisp bilingual Chinese puzzle hints to A NEW CLUE DRAFT panels preserving all EN letters."""
    # 1. BARON BAFFLERS Directions dark-gray box (x=3524..4066, y=2942..3486)
    # Sample exact background gray inside the lower blank portion of the box
    bg_gray = np.median(rgb[3380:3470, 3580:4000].reshape(-1, 3), axis=0).astype(np.uint8)
    rgb[2946:3482, 3530:4062] = bg_gray
    # Also wipe "by Herbert S. Sinclair" (strictly below BAFFLERS baseline y>=2992, x=3118..3504)
    rgb[2992:3032, 3118:3504] = np.array([255, 255, 255], dtype=np.uint8)

    pil = Image.fromarray(rgb)
    # Draw BARON BAFFLERS Chinese subtitle & Directions box
    pil = draw_ink_text(pil, '男爵难题 · 赫伯特·S·辛克莱 著', (3302, 3013), FONT_SERIF_MED, 21, color=(20, 20, 20))
    pil = draw_ink_text(pil, '规 则 说 明', (3796, 2998), FONT_SANS_BOLD, 38, color=(248, 248, 246))
    rules_txt = (
        '每条线索同时提示两个\n'
        '不同的英文单词：下方\n'
        '空格中的词（长词），\n'
        '以及藏在长词里面的另\n'
        '一个更短的词（短词）。\n'
        '\n'
        '短词中的每一个字母，\n'
        '都会出现在下一条线索\n'
        '的长词之中。'
    )
    pil = draw_ink_text(pil, rules_txt, (3796, 3238), FONT_SANS_BOLD, 25, color=(242, 242, 240), line_spacing=11, align='left')

    # 2. A NEW CLUE DRAFT Chalkboard (1024..2048, 1024..2048) — dark ink on white paper
    ink = (36, 40, 46)
    pil = draw_ink_text(pil, '同音：愉悦 / 玛丽', (1296, 1266), FONT_KAI, 19, color=ink)
    pil = draw_ink_text(pil, '门 / 步态', (1245, 1415), FONT_KAI, 18, color=ink)
    pil = draw_ink_text(pil, '右 / 写', (1245, 1543), FONT_KAI, 18, color=ink)
    pil = draw_ink_text(pil, '词 / 名', (1416, 1574), FONT_KAI, 18, color=ink)
    pil = draw_ink_text(pil, '死路', (1745, 1432), FONT_KAI, 20, color=ink)
    pil = draw_ink_text(pil, '见于诗中', (1852, 1732), FONT_KAI, 17, color=ink)
    pil = draw_ink_text(pil, '抽选六室→\n移位余项→恒星', (1222, 1784), FONT_KAI, 17, color=ink, line_spacing=2)

    # 3. A NEW CLUE DRAFT Corkboard close-up (1024..2048, 2048..3072)
    pil = draw_ink_text(pil, '8号站台', (1202, 2956), FONT_KAI, 15, color=ink)
    pil = draw_ink_text(pil, '（未成年/次要）', (1396, 2890), FONT_KAI, 18, color=ink, angle=-3.0)
    pil = draw_ink_text(pil, '（是矿工）', (1642, 2888), FONT_KAI, 17, color=ink, angle=-8.0)
    pil = draw_ink_text(pil, '（成年/主要）', (1502, 2972), FONT_KAI, 18, color=ink, angle=-5.0)
    pil = draw_ink_text(pil, '（A---- 钥匙）', (1456, 3006), FONT_KAI, 14, color=ink, angle=14.0)

    # 4. A NEW CLUE DRAFT key signs (bilingual adjacent labels, English untouched!)
    pil = draw_pill_label(pil, '8号站台', (270, 588), FONT_SANS_BOLD, 18, pad_xy=(6, 3))
    pil = draw_pill_label(pil, '靠左行驶', (2925, 922), FONT_SANS_BOLD, 18, pad_xy=(6, 3))
    pil = draw_pill_label(pil, '往坦纳岔口', (3336, 212), FONT_SANS_BOLD, 20, pad_xy=(8, 4))
    pil = draw_pill_label(pil, '记录', (2446, 1390), FONT_SANS_BOLD, 18, pad_xy=(6, 3))
    pil = draw_pill_label(pil, '每个', (3584, 1236), FONT_SANS_BOLD, 20, pad_xy=(8, 4))
    pil = draw_pill_label(pil, '停', (320, 2328), FONT_SANS_BOLD, 20, pad_xy=(7, 3))

    return np.asarray(pil)

# ---------------- Main Pipeline ----------------

def load_v4_refs(inv_doc):
    """Load untouched v4 sibling room cards from sharedassets0.assets.resS (never modified by v5)
    and clean 256px text-free rotunda-n from .bak for crisp, zero-blur compositing."""
    refs = {}
    need_v4 = {
        ('mailroom-n', 512), ('mailroom-s', 512), ('mailroom-e', 512), ('mailroom-w', 512),
        ('mailroom-n', 256), ('mailroom-s', 256), ('mailroom-e', 256), ('mailroom-w', 256),
        ('greathall-ew', 512), ('greathall-ns', 512), ('greathall-ew', 256), ('greathall-ns', 256),
        ('thepool-n', 512), ('rotunda-n', 512),
    }
    p_cur = os.path.join(GAME_DATA, 'sharedassets0.assets.resS')
    p_bak = p_cur + '.bak'
    with open(p_cur, 'rb') as fc, open(p_bak, 'rb') as fb:
        for x in inv_doc['textures']:
            if x.get('ress') != 'sharedassets0.assets.resS' or x.get('fmt') != 'DXT1':
                continue
            key = (x['name'], x['w'])
            if key in need_v4 and x['status'] == 'localized_v4':
                fc.seek(x['offset'])
                refs[key] = dxt1.decode(fc.read(x['size']), x['w'], x['h'])[::-1].copy()
            if key == ('rotunda-n', 256):
                fb.seek(x['offset'])
                refs[('rotunda-n-bak', 256)] = dxt1.decode(fb.read(x['size']), 256, 256)[::-1].copy()
    return refs

def main():
    do_write = (len(sys.argv) > 1 and sys.argv[1] == 'write')
    inv_doc = json.load(open(INV_PATH, encoding='utf-8'))
    v5_items = [x for x in inv_doc['textures'] if x['status'] == 'localized_v5']
    print(f'Processing {len(v5_items)} localized_v5 textures (write={do_write})...')

    # Ensure .resS.bak backups exist BEFORE any write!
    for ress in sorted({x['ress'] for x in v5_items}):
        p_cur = os.path.join(GAME_DATA, ress)
        p_bak = p_cur + '.bak'
        if not os.path.exists(p_bak):
            print(f'Creating clean backup: {p_bak} (one-time copy)...')
            shutil.copy2(p_cur, p_bak)

    refs = load_v4_refs(inv_doc)
    print(f'Loaded {len(refs)} crisp v4 sibling reference tiles.')

    patches = []  # (item, new_bytes, new_md5)
    prev_seen = set()

    for item in v5_items:
        name = item['name']
        w, h, fmt, mips = item['w'], item['h'], item['fmt'], item['mips']
        off, sz = item['offset'], item['size']
        bak_path = os.path.join(GAME_DATA, item['ress'] + '.bak')
        with open(bak_path, 'rb') as f:
            f.seek(off)
            orig_buf = f.read(sz)
        assert len(orig_buf) == sz

        if fmt == 'DXT1':
            orig_img = dxt1.decode(orig_buf, w, h)[::-1].copy()  # top-down RGB
            if name.startswith('mailroom-') and name.endswith('-deliv'):
                new_img = render_mailroom_deliv(name, orig_img.copy(), w, refs)
            elif name in CLOISTER_INFO:
                new_img = render_cloister(name, orig_img.copy(), w)
            elif name.startswith('greathall-') and name.endswith('-unlocked'):
                new_img = render_greathall(name, orig_img.copy(), w, refs)
            elif name == 'thepool-permapump-n':
                new_img = render_thepool_permapump(orig_img.copy(), w, refs)
            elif name == 'rotunda-old':
                new_img = render_rotunda_old(orig_img.copy(), w, refs)
            elif name == 'LibraryAtlas':
                new_img = render_library_atlas(orig_img.copy())
            elif name == 'metro':
                new_img = render_metro(orig_img.copy())
            elif name == 'familytree':
                new_img = render_familytree(orig_img.copy())
            else:
                raise ValueError(f'Unhandled DXT1 texture: {name}')
            new_buf, nblk = dxt1.patch_unchanged_blocks(orig_buf, new_img, orig_img, mips=mips)
            chk_img = dxt1.decode(new_buf, w, h)[::-1]
            err = float(np.abs(chk_img.astype(np.float32) - new_img.astype(np.float32)).mean())
        elif fmt == 'DXT5':
            orig_img = dxt5.decode(orig_buf, w, h)[::-1].copy()  # top-down RGBA
            if name == 'archivetile':
                new_img = render_archivetile(orig_img.copy(), w)
            else:
                raise ValueError(f'Unhandled DXT5 texture: {name}')
            nb = dxt5.to_blocks(new_img[::-1].astype(np.float64))
            ob = dxt5.to_blocks(orig_img[::-1].astype(np.float64))
            diff = np.abs(nb - ob).max((1, 2))
            idx = np.where(diff > 4)[0]
            b = bytearray(orig_buf)
            if len(idx) > 0:
                enc = dxt5.encode_blocks(nb[idx])
                for j, i in enumerate(idx):
                    b[i * 16:i * 16 + 16] = enc[j].tobytes()
            new_buf, nblk = bytes(b), len(idx)
            chk_img = dxt5.decode(new_buf, w, h)[::-1]
            err = float(np.abs(chk_img[..., :3].astype(np.float32) - new_img[..., :3].astype(np.float32)).mean())
        else:
            raise ValueError(f'Unsupported fmt {fmt} for {name}')

        new_md5 = hashlib.md5(new_buf).hexdigest()
        assert new_md5 != item['bak_md5'], f'{name} unchanged!'
        patches.append((item, new_buf, new_md5))
        print(f'  OK {name:24s} {w:4d}x{h:<4d} {fmt:4s} mips={mips:2d} chg_blk={nblk:6d} mean_err={err:.2f} md5={new_md5[:10]}')

        # Save before/after comparison PNGs to bugs_v5/textures/ (full size for 512, key crops for 2048!)
        if w >= 512 and name not in prev_seen:
            prev_seen.add(name)
            if name == 'LibraryAtlas':
                # Save full map crop comparison + logo/teapot comparison
                b_map = orig_img[1050:1870, 560:1320]
                a_map = chk_img[1050:1870, 560:1320]
                Image.fromarray(np.hstack([b_map, a_map])).save(os.path.join(PREV_DIR, 'A8_LibraryAtlas_map_compare.png'))
                b_logo = orig_img[1830:2048, 0:640]
                a_logo = chk_img[1830:2048, 0:640]
                Image.fromarray(np.hstack([b_logo, a_logo])).save(os.path.join(PREV_DIR, 'LibraryAtlas_logo_compare.png'))
            elif name in ('metro', 'familytree'):
                b_s = np.asarray(Image.fromarray(orig_img).resize((1024, 1024), Image.Resampling.LANCZOS))
                a_s = np.asarray(Image.fromarray(chk_img).resize((1024, 1024), Image.Resampling.LANCZOS))
                Image.fromarray(np.hstack([b_s, a_s])).save(os.path.join(PREV_DIR, f'{name}_compare.png'))
            elif name == 'anewclue':
                for tag, (y0, y1, x0, x1) in [
                    ('bookcipher', (3150, 3720, 120, 1060)),
                    ('chalkboard', (1080, 1700, 1100, 1920)),
                    ('corkboard',  (2520, 2940, 1300, 1720)),
                    ('suspects',   (2260, 2820, 3150, 4040)),
                ]:
                    Image.fromarray(np.hstack([orig_img[y0:y1, x0:x1], chk_img[y0:y1, x0:x1]])).save(
                        os.path.join(PREV_DIR, f'anewclue_{tag}_compare.png'))
            elif name == 'anewclue0':
                for tag, (y0, y1, x0, x1) in [
                    ('baron_bafflers', (2900, 3550, 2800, 4096)),
                    ('chalkboard',     (1180, 1840, 1100, 1940)),
                    ('corkboard',      (2720, 3072, 1100, 1800)),
                ]:
                    Image.fromarray(np.hstack([orig_img[y0:y1, x0:x1], chk_img[y0:y1, x0:x1]])).save(
                        os.path.join(PREV_DIR, f'anewclue0_{tag}_compare.png'))
            elif name == 'archivetile':
                # Composite RGBA on dark slate for preview visibility
                bg = np.full((h, w, 3), 45, np.float32)
                ba = orig_img[..., 3:4] / 255.0; b_v = (orig_img[..., :3]*ba + bg*(1-ba)).astype(np.uint8)
                aa = chk_img[..., 3:4] / 255.0; a_v = (chk_img[..., :3]*aa + bg*(1-aa)).astype(np.uint8)
                Image.fromarray(np.hstack([b_v, a_v])).save(os.path.join(PREV_DIR, f'{name}_compare.png'))
            else:
                Image.fromarray(np.hstack([orig_img, chk_img])).save(os.path.join(PREV_DIR, f'{name}_compare.png'))

    if do_write:
        by_ress = {}
        for item, nb, md5 in patches:
            by_ress.setdefault(item['ress'], []).append((item, nb, md5))
        for ress, plist in by_ress.items():
            p_cur = os.path.join(GAME_DATA, ress)
            with open(p_cur, 'r+b') as f:
                for item, nb, _ in plist:
                    f.seek(item['offset'])
                    f.write(nb)
            # Read-back verify!
            with open(p_cur, 'rb') as f:
                for item, nb, md5 in plist:
                    f.seek(item['offset'])
                    got = f.read(item['size'])
                    assert hashlib.md5(got).hexdigest() == md5, f'Readback verify failed for {item["name"]}'
            print(f'WRITTEN & VERIFIED {len(plist)} textures into {ress}!')

        # Update expected_md5 in tests/texture_text_inventory.json
        md5_map = {(item['ress'], item['offset']): md5 for item, _, md5 in patches}
        for x in inv_doc['textures']:
            k = (x.get('ress'), x.get('offset'))
            if k in md5_map:
                x['expected_md5'] = md5_map[k]
        json.dump(inv_doc, open(INV_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'Updated {INV_PATH} with verified v5 MD5s!')

if __name__ == '__main__':
    main()
