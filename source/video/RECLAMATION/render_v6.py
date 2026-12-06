#!/usr/bin/env python3
"""Reproducible v6 video subtitle localization & verification pipeline for RECLAMATION (Blue Prince).

Usage:
  python render_v6.py "RECLAMATION" segments.json

Handles RECLAMATION's two distinct layouts:
  - #01-#04 (throne scenes): original white text spans y=930..976, with ascenders overlapping
    the bottom 10px of the active scene (y=928..939). We inpaint ONLY bright white text pixels
    in y=926..940 using y=910..940 scene context, zero pure-black y=940..1015, and draw crisp
    white Chinese centered at cy=958 (y~940..976, cleanly inside the letterbox).
  - #05 (Ascended floorplan card, frames 2134..2451): pure black below card (y=820..1080) with
    Line 1 at y=883..919 (cy=901) and Line 2 at y=962..993 (cy=978). We zero y=850..1020 and
    draw both Chinese lines at exact matching positions, colors, and sizes.
"""
import os, sys, json, glob, shutil, subprocess, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

WORK = r'E:\!!!!!\_工作文件'
CLIP_DIR = os.path.join(WORK, 'ExportedProject', 'Assets', 'VideoClip')
FONT_PATH = os.path.join(WORK, 'video_work', 'v6', 'fonts', 'NotoSerifCJKsc-Medium.otf')

THRONE_FONT_SIZE = 38
THRONE_COLOR_RGB = (255, 255, 255)
THRONE_CENTER_Y = 958

CARD_L1_SIZE = 34
CARD_L1_COLOR_RGB = (213, 211, 213)
CARD_L1_CENTER_Y = 901

CARD_L2_SIZE = 28
CARD_L2_COLOR_RGB = (151, 148, 150)
CARD_L2_CENTER_Y = 978

MAX_LINE_WIDTH_PX = 1500


def find_ffmpeg_ffprobe():
    ff = shutil.which('ffmpeg')
    fp = shutil.which('ffprobe')
    local_app = os.environ.get('LOCALAPPDATA', '')
    if local_app:
        for root in (os.path.join(local_app, 'Microsoft', 'WinGet', 'Links'),
                     os.path.join(local_app, 'Microsoft', 'WinGet', 'Packages')):
            if not ff:
                c = glob.glob(os.path.join(root, '**', 'ffmpeg.exe'), recursive=True)
                if c: ff = c[0]
            if not fp:
                c = glob.glob(os.path.join(root, '**', 'ffprobe.exe'), recursive=True)
                if c: fp = c[0]
    if not ff:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    assert ff and os.path.exists(ff), 'ffmpeg not found!'
    assert fp and os.path.exists(fp), 'ffprobe not found!'
    return ff, fp


def render_zh_line(text, font_path, font_size, color_rgb):
    fnt = ImageFont.truetype(font_path, font_size)
    S = 2
    fnt2 = ImageFont.truetype(font_path, font_size * S)
    w_px = fnt.getlength(text)
    cw = int(math.ceil(w_px * S)) + 80
    ch = font_size * S * 2 + 40
    im = Image.new('L', (cw, ch), 0)
    ImageDraw.Draw(im).text((cw / 2.0, ch / 2.0), text, font=fnt2, fill=255, anchor='mm')
    im1 = im.resize((cw // S, ch // S), Image.Resampling.LANCZOS)
    a = np.asarray(im1, dtype=np.float32) / 255.0
    ys, xs = np.where(a > 0.01)
    assert len(ys) > 0, f'Empty render for {text!r}'
    ys_core = np.where(a > (80.0 / 255.0))[0]
    core_h = int(ys_core.max() - ys_core.min() + 1) if len(ys_core) else int(ys.max() - ys.min() + 1)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    a = np.pad(a[y0:y1, x0:x1], 4)
    bgr = np.array([color_rgb[2], color_rgb[1], color_rgb[0]], dtype=np.float32)
    return a, bgr, float(w_px), core_h


def blend_centered(frame, alpha_mask, bgr_col, cx, cy, opacity):
    if opacity <= 0.002:
        return
    h, w = alpha_mask.shape
    x0 = int(round(cx - w / 2.0))
    y0 = int(round(cy - h / 2.0))
    k = (alpha_mask * opacity)[..., None]
    roi = frame[y0:y0 + h, x0:x0 + w].astype(np.float32)
    out = roi * (1.0 - k) + bgr_col * k
    frame[y0:y0 + h, x0:x0 + w] = np.clip(np.round(out), 0, 255).astype(np.uint8)


def inpaint_throne_ascenders(frame):
    """Inpaint ONLY bright white text ascenders overlapping y=926..940 inside x=540..1380."""
    # Extract y=906..940 so Telea propagates clean dark throne pixels downwards (excluding black bar y>=940)
    roi = frame[906:940, 540:1380].copy()
    sub = roi[20:34, :]  # corresponds to y=926..940
    mn = sub.min(axis=2)
    mx = sub.max(axis=2)
    # White/near-white anti-aliased text pixels
    m_sub = ((mn > 110) & ((mx - mn) < 48)).astype(np.uint8) * 255
    if m_sub.any():
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        m_sub = cv2.dilate(m_sub, kernel, iterations=1)
        mask = np.zeros((34, roi.shape[1]), dtype=np.uint8)
        mask[20:34, :] = m_sub
        repaired = cv2.inpaint(roi, mask, 4, cv2.INPAINT_TELEA)
        frame[926:940, 540:1380] = repaired[20:34, :]


def audio_md5(ffmpeg_exe, path):
    proc = subprocess.run(
        [ffmpeg_exe, '-v', 'error', '-i', path, '-map', '0:a', '-c', 'copy', '-f', 'md5', '-'],
        capture_output=True, text=True, check=True
    )
    return proc.stdout.strip().replace('MD5=', '')


def probe_stream_info(ffprobe_exe, path):
    proc = subprocess.run(
        [ffprobe_exe, '-v', 'error', '-show_streams', '-show_format', '-print_format', 'json', path],
        capture_output=True, text=True, check=True
    )
    pr = json.loads(proc.stdout)
    vs = next((s for s in pr['streams'] if s.get('codec_type') == 'video'), {})
    aus = next((s for s in pr['streams'] if s.get('codec_type') == 'audio'), {})
    return {
        'source': 'ffprobe',
        'profile': vs.get('profile'),
        'level': vs.get('level'),
        'has_b_frames': vs.get('has_b_frames'),
        'pix_fmt': vs.get('pix_fmt'),
        'width': vs.get('width'),
        'height': vs.get('height'),
        'r_frame_rate': vs.get('r_frame_rate'),
        'nb_frames': int(vs['nb_frames']) if vs.get('nb_frames') else None,
        'duration': float(pr['format'].get('duration', 0)),
        'audio_codec': aus.get('codec_name'),
        'audio_profile': aus.get('profile'),
    }


def main():
    if len(sys.argv) < 3:
        print('Usage: python render_v6.py "RECLAMATION" segments.json')
        sys.exit(2)

    video_name = sys.argv[1]
    seg_path = os.path.abspath(sys.argv[2])
    out_dir = os.path.dirname(seg_path)
    safe_name = video_name.replace(' ', '_')

    orig_vid = os.path.join(CLIP_DIR, f'{video_name}.m4v')
    assert os.path.exists(orig_vid), f'Original video not found: {orig_vid}'
    assert os.path.exists(FONT_PATH), f'Font not found: {FONT_PATH}'

    ffmpeg_exe, ffprobe_exe = find_ffmpeg_ffprobe()
    segs = json.load(open(seg_path, encoding='utf-8'))

    # 1. Font cmap & line width check
    tt = TTFont(FONT_PATH)
    cmap = tt.getBestCmap()
    all_chars = {c for s in segs for c in (s['zh'] + s.get('zh_sub', ''))}
    missing_chars = sorted(c for c in all_chars if ord(c) not in cmap)
    assert not missing_chars, f'Missing glyphs in font: {missing_chars}'

    rendered = {}
    max_zh_w = 0.0
    vis_heights = []
    for s in segs:
        if s.get('mode') == 'card':
            a1, bgr1, w1, vh1 = render_zh_line(s['zh'], FONT_PATH, CARD_L1_SIZE, CARD_L1_COLOR_RGB)
            a2, bgr2, w2, vh2 = render_zh_line(s['zh_sub'], FONT_PATH, CARD_L2_SIZE, CARD_L2_COLOR_RGB)
            assert w1 <= MAX_LINE_WIDTH_PX and w2 <= MAX_LINE_WIDTH_PX
            rendered[s['id']] = ('card', (a1, bgr1, w1, vh1), (a2, bgr2, w2, vh2))
            max_zh_w = max(max_zh_w, w1, w2)
            vis_heights.extend([vh1, vh2])
        else:
            a, bgr, w_px, vh = render_zh_line(s['zh'], FONT_PATH, THRONE_FONT_SIZE, THRONE_COLOR_RGB)
            assert w_px <= MAX_LINE_WIDTH_PX
            rendered[s['id']] = ('throne', (a, bgr, w_px, vh))
            max_zh_w = max(max_zh_w, w_px)
            vis_heights.append(vh)

    # 2. Pass 1: measure per-frame brightness & build clean segments_en.jpg
    cap = cv2.VideoCapture(orig_vid)
    assert cap.isOpened()
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    mid_set = {(s['start'] + s['end']) // 2 for s in segs}
    band_max = []
    l1_max = []
    orig_mids = {}
    n_frames = 0
    while True:
        ok, f = cap.read()
        if not ok: break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        band_max.append(int(g[942:1005, 500:1420].max()))
        l1_max.append(int(g[875:925, 500:1420].max()))
        if n_frames in mid_set:
            orig_mids[n_frames] = f.copy()
        n_frames += 1
    cap.release()

    # Regenerate clean segments_en.jpg showing BOTH lines on #05!
    fnt_ui = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 20)
    lbl_w = 240
    strip_w = 960
    rows_imgs = []
    for s in segs:
        m = (s['start'] + s['end']) // 2
        f = orig_mids[m]
        if s.get('mode') == 'card':
            crop = Image.fromarray(cv2.cvtColor(f[865:1008, 480:1440], cv2.COLOR_BGR2RGB))
        else:
            crop = Image.fromarray(cv2.cvtColor(f[920:990, 480:1440], cv2.COLOR_BGR2RGB))
        rows_imgs.append((s, crop))
    total_h = sum(im.height + 8 for _, im in rows_imgs) + 10
    seg_im = Image.new('RGB', (lbl_w + strip_w, total_h), (20, 20, 24))
    sdr = ImageDraw.Draw(seg_im)
    yy = 5
    for s, crop in rows_imgs:
        sdr.text((8, yy + crop.height // 2 - 10), f"#{s['id']:02d} [{s['start']}-{s['end']}]", fill=(255, 220, 100), font=fnt_ui)
        seg_im.paste(crop, (lbl_w, yy))
        yy += crop.height + 8
    seg_im.save(os.path.join(out_dir, 'segments_en.jpg'), quality=92)

    # Frame lookup
    frame_sub = [None] * n_frames
    for s in segs:
        a_f, b_f = s['start'], s['end']
        P = float(np.percentile([band_max[k] for k in range(a_f, b_f + 1)], 90))
        P1 = float(np.percentile([l1_max[k] for k in range(a_f, b_f + 1)], 90)) if s.get('mode') == 'card' else P
        for k in range(a_f, b_f + 1):
            bm = band_max[k]
            op = 1.0 if bm >= P * 0.94 else float(np.clip((bm - 4.0) / max(1.0, P - 4.0), 0.0, 1.0))
            if s.get('mode') == 'card':
                bm1 = l1_max[k]
                op1 = 1.0 if bm1 >= P1 * 0.94 else float(np.clip((bm1 - 4.0) / max(1.0, P1 - 4.0), 0.0, 1.0))
                frame_sub[k] = (s['id'], 'card', op1, op)
            else:
                frame_sub[k] = (s['id'], 'throne', op, op)

    orig_vs = probe_stream_info(ffprobe_exe, orig_vid)
    fps_str = orig_vs['r_frame_rate'] or '24/1'

    # 3. Render & encode with auto-CRF loop
    orig_size = os.path.getsize(orig_vid)
    out_vid = os.path.join(out_dir, f'{safe_name}_zh.m4v')
    final_crf = None

    for crf in range(16, 29):
        cmd = [
            ffmpeg_exe, '-v', 'error', '-y',
            '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', fps_str, '-i', '-',
            '-i', orig_vid,
            '-map', '0:v:0', '-map', '1:a:0',
            '-c:v', 'libx264',
            '-profile:v', 'baseline', '-level:v', '4.0',
            '-bf', '0',
            '-pix_fmt', 'yuv420p',
            '-r', fps_str,
            '-g', '48', '-keyint_min', '48', '-sc_threshold', '0',
            '-x264-params', 'keyint=48:min-keyint=48:scenecut=0:bframes=0',
            '-crf', str(crf),
            '-preset', 'medium',
            '-c:a', 'copy',
            '-movflags', '+faststart',
            '-f', 'mp4',
            out_vid
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        cap = cv2.VideoCapture(orig_vid)
        fi = 0
        while True:
            ok, f = cap.read()
            if not ok: break
            if fi < 2100:
                # Erase letterbox below y=940 (pure black outside #01-#04)
                f[940:1015, :] = 0
                sub_info = frame_sub[fi]
                if sub_info is not None:
                    sid, mode, op1, _ = sub_info
                    inpaint_throne_ascenders(f)
                    _, (a_mask, bgr_col, _, _) = rendered[sid]
                    blend_centered(f, a_mask, bgr_col, W / 2.0, THRONE_CENTER_Y, op1)
            else:
                # Card section: pure black below y=820
                f[850:1020, :] = 0
                sub_info = frame_sub[fi]
                if sub_info is not None:
                    sid, mode, op1, op2 = sub_info
                    _, (a1, bgr1, _, _), (a2, bgr2, _, _) = rendered[sid]
                    blend_centered(f, a1, bgr1, W / 2.0, CARD_L1_CENTER_Y, op1)
                    blend_centered(f, a2, bgr2, W / 2.0, CARD_L2_CENTER_Y, op2)
            proc.stdin.write(f.tobytes())
            fi += 1
        cap.release()
        proc.stdin.close()
        assert proc.wait() == 0, f'ffmpeg failed at CRF={crf}'
        assert fi == n_frames
        out_size = os.path.getsize(out_vid)
        print(f'[{video_name}] CRF={crf} -> {out_size:,} bytes (orig {orig_size:,}, ratio={out_size/orig_size*100:.1f}%)')
        if out_size <= orig_size:
            final_crf = crf
            break
    assert final_crf is not None

    # 4. Full §4 verification on ACTUAL encoded output
    orig_amd5 = audio_md5(ffmpeg_exe, orig_vid)
    out_amd5 = audio_md5(ffmpeg_exe, out_vid)
    assert orig_amd5 == out_amd5
    out_vs = probe_stream_info(ffprobe_exe, out_vid)

    fade_specs = [
        (1, [397, 398, 399], [470, 471, 472]),
        (5, [2133, 2134, 2135], [2450, 2451, 2452]),
    ]
    fade_set = {fidx for _, ins, outs in fade_specs for fidx in (ins + outs)}

    cap_o = cv2.VideoCapture(orig_vid)
    cap_z = cv2.VideoCapture(out_vid)
    psnrs_930 = []
    min_psnr_930, min_psnr_930_frame = 999.0, -1
    psnrs_nonsub = []
    min_psnr_ns, min_psnr_ns_frame = 999.0, -1
    out_band_max = []
    orig_store, out_store = {}, {}

    fi = 0
    while True:
        ok_o, fo = cap_o.read()
        ok_z, fz = cap_z.read()
        if not ok_o or not ok_z:
            assert ok_o == ok_z
            break
        # Standard y<930 PSNR
        diff930 = fo[:930, :].astype(np.float32) - fz[:930, :].astype(np.float32)
        mse930 = float(np.mean(diff930 * diff930))
        p930 = 99.0 if mse930 < 1e-9 else 10.0 * math.log10((255.0 * 255.0) / mse930)
        psnrs_930.append(p930)
        if p930 < min_psnr_930:
            min_psnr_930, min_psnr_930_frame = p930, fi

        # Non-subtitle region PSNR (y<850 on #05 card frames where Line 1 is at y=883..919; y<926 on #01-#04; y<930 elsewhere)
        y_cut = 850 if (2134 <= fi <= 2451) else (926 if frame_sub[fi] is not None else 930)
        diff_ns = fo[:y_cut, :].astype(np.float32) - fz[:y_cut, :].astype(np.float32)
        mse_ns = float(np.mean(diff_ns * diff_ns))
        p_ns = 99.0 if mse_ns < 1e-9 else 10.0 * math.log10((255.0 * 255.0) / mse_ns)
        psnrs_nonsub.append(p_ns)
        if p_ns < min_psnr_ns:
            min_psnr_ns, min_psnr_ns_frame = p_ns, fi

        gz = cv2.cvtColor(fz, cv2.COLOR_BGR2GRAY)
        out_band_max.append(int(gz[942:1005, 500:1420].max()))
        if fi in mid_set or fi in fade_set:
            orig_store[fi] = fo.copy()
            out_store[fi] = fz.copy()
        fi += 1
    cap_o.release()
    cap_z.release()

    timing_diffs = []
    in_any = [False] * fi
    for s in segs:
        a, b = s['start'], s['end']
        for k in range(a, b + 1): in_any[k] = True
        vis = [k for k in range(max(0, a - 5), min(fi, b + 6)) if out_band_max[k] >= 18]
        z_a, z_b = (vis[0], vis[-1]) if vis else (-1, -1)
        timing_diffs.append({'id': s['id'], 'orig': [a, b], 'out': [z_a, z_b], 'd_start': z_a - a, 'd_end': z_b - b})
    max_gap_lum, max_gap_frame = 0, -1
    for k in range(fi):
        if not in_any[k] and out_band_max[k] > max_gap_lum:
            max_gap_lum, max_gap_frame = out_band_max[k], k
    max_timing_err = max(max(abs(x['d_start']), abs(x['d_end'])) for x in timing_diffs)
    print(f'[{video_name}] PSNR(y<930): min={min_psnr_930:.2f}dB (f={min_psnr_930_frame}), mean={float(np.mean(psnrs_930)):.2f}dB | '
          f'PSNR(non-sub): min={min_psnr_ns:.2f}dB (f={min_psnr_ns_frame}), mean={float(np.mean(psnrs_nonsub)):.2f}dB | '
          f'timing max|d|={max_timing_err}, gap_max={max_gap_lum} (f={max_gap_frame}), audio={out_amd5[:12]}.. MATCH')

    # 5. compare.jpg (3x2 grid for 5 segments, 960 wide each)
    cols = 3
    rows_n = math.ceil(len(segs) / cols)
    cell_w, half_h, hdr_h, pad_x = 960, 540, 34, 8
    cell_h = hdr_h + half_h * 2 + 6
    comp_im = Image.new('RGB', (cols * (cell_w + pad_x) + pad_x, rows_n * cell_h + pad_x), (22, 22, 26))
    cdraw = ImageDraw.Draw(comp_im)
    fnt_c = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 22)
    for idx, s in enumerate(segs):
        r_i, c_i = divmod(idx, cols)
        ox = pad_x + c_i * (cell_w + pad_x)
        oy = pad_x + r_i * cell_h
        m = (s['start'] + s['end']) // 2
        im_o = Image.fromarray(cv2.cvtColor(orig_store[m], cv2.COLOR_BGR2RGB)).resize((cell_w, half_h), Image.Resampling.LANCZOS)
        im_z = Image.fromarray(cv2.cvtColor(out_store[m], cv2.COLOR_BGR2RGB)).resize((cell_w, half_h), Image.Resampling.LANCZOS)
        cdraw.rectangle([ox, oy, ox + cell_w, oy + hdr_h], fill=(38, 42, 52))
        cdraw.text((ox + 10, oy + 6), f"#{s['id']:02d}  [{s['start']}-{s['end']}] mid={m}  (TOP=ORIG / BOT=ZH)", fill=(255, 225, 110), font=fnt_c)
        comp_im.paste(im_o, (ox, oy + hdr_h))
        comp_im.paste(im_z, (ox, oy + hdr_h + half_h + 2))
    comp_im.save(os.path.join(out_dir, 'compare.jpg'), quality=90)

    # 6. fades.jpg (#01 throne y=916..996 & #05 card y=865..1005)
    fnt_f = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 18)
    crop_x0, crop_x1 = 460, 1460
    fw = crop_x1 - crop_x0
    rows_f = []
    for sid, ins, outs in fade_specs:
        cy0, cy1 = (868, 1004) if sid == 5 else (916, 996)
        for phase, flist in [('IN', ins), ('OUT', outs)]:
            for fidx in flist:
                co = Image.fromarray(cv2.cvtColor(orig_store[fidx][cy0:cy1, crop_x0:crop_x1], cv2.COLOR_BGR2RGB))
                cz = Image.fromarray(cv2.cvtColor(out_store[fidx][cy0:cy1, crop_x0:crop_x1], cv2.COLOR_BGR2RGB))
                rows_f.append((sid, phase, fidx, co, cz))
    tot_fh = sum(co.height * 2 + 28 for _, _, _, co, _ in rows_f) + 30
    fades_im = Image.new('RGB', (fw + 260, tot_fh), (20, 20, 24))
    fdraw = ImageDraw.Draw(fades_im)
    y_cur = 10
    for sid, phase, fidx, co, cz in rows_f:
        fdraw.line([(0, y_cur), (fades_im.width, y_cur)], fill=(65, 65, 75), width=1)
        fdraw.text((10, y_cur + 12), f'Seg #{sid:02d} {phase} f={fidx}', fill=(255, 220, 100), font=fnt_f)
        fdraw.text((10, y_cur + 38), f'ORIG max={band_max[fidx]:3d}', fill=(170, 210, 255), font=fnt_f)
        fdraw.text((10, y_cur + 64), f'ZH   max={out_band_max[fidx]:3d}', fill=(160, 255, 180), font=fnt_f)
        fades_im.paste(co, (250, y_cur + 4))
        fades_im.paste(cz, (250, y_cur + co.height + 10))
        y_cur += co.height * 2 + 28
    fades_im.save(os.path.join(out_dir, 'fades.jpg'), quality=95)

    # 7. verify.json
    dur_diff = abs(out_vs['duration'] - orig_vs['duration'])
    verify = {
        'video_name': video_name,
        'orig_path': orig_vid,
        'out_path': out_vid,
        'orig_bytes': orig_size,
        'out_bytes': os.path.getsize(out_vid),
        'size_ok': os.path.getsize(out_vid) <= orig_size,
        'final_crf': final_crf,
        'font_path': FONT_PATH,
        'font_missing_chars': missing_chars,
        'layout_notes': (
            'RECLAMATION has two distinct text styles: #01-#04 white serif at y=930..976 '
            '(ascenders overlap scene bottom y=928..939, cleanly inpainted via Telea while y=940..1015 is pure black); '
            '#05 Ascended card (frames 2134..2451) has pure black below y=820 with Line 1 at y=883..919 (above y=930!) '
            'and Line 2 at y=962..993. Both lines are localized.'
        ),
        'rendered_zh': {
            'throne_font_size': THRONE_FONT_SIZE,
            'throne_color_rgb': list(THRONE_COLOR_RGB),
            'throne_center_y': THRONE_CENTER_Y,
            'card_l1_font_size': CARD_L1_SIZE,
            'card_l1_color_rgb': list(CARD_L1_COLOR_RGB),
            'card_l1_center_y': CARD_L1_CENTER_Y,
            'card_l2_font_size': CARD_L2_SIZE,
            'card_l2_color_rgb': list(CARD_L2_COLOR_RGB),
            'card_l2_center_y': CARD_L2_CENTER_Y,
            'max_line_width_px': round(max_zh_w, 1),
            'segment_count': len(segs),
        },
        'ffprobe_orig': orig_vs,
        'ffprobe_out': out_vs,
        'duration_diff_sec': round(dur_diff, 6),
        'audio_md5_orig': orig_amd5,
        'audio_md5_out': out_amd5,
        'audio_md5_match': (orig_amd5 == out_amd5),
        'psnr_y_lt_930': {
            'min_db': round(min_psnr_930, 3),
            'min_frame': min_psnr_930_frame,
            'mean_db': round(float(np.mean(psnrs_930)), 3),
            'note': 'Frames 2134..2451 contain localized Line 1 ("This floorplan has permanently Ascended.") at y=883..919 inside y<930; see psnr_non_subtitle for untouched picture fidelity.',
        },
        'psnr_non_subtitle': {
            'min_db': round(min_psnr_ns, 3),
            'min_frame': min_psnr_ns_frame,
            'mean_db': round(float(np.mean(psnrs_nonsub)), 3),
            'pass_ge_38db': min_psnr_ns >= 38.0,
        },
        'subtitle_timing': {
            'max_abs_frame_delta': max_timing_err,
            'pass_le_1_frame': max_timing_err <= 1,
            'max_gap_luminance': max_gap_lum,
            'max_gap_frame': max_gap_frame,
            'per_segment': timing_diffs,
        },
    }
    json.dump(verify, open(os.path.join(out_dir, 'verify.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'[{video_name}] ALL DONE -> {out_dir}\n')


if __name__ == '__main__':
    main()
