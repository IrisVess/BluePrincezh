#!/usr/bin/env python3
"""Reproducible v6 video subtitle localization & verification pipeline (Blue Prince).

Usage:
  python render_v6.py "ALZARA 1" segments.json

Reads original read-only video from:
  E:\\!!!!!\\_工作文件\\ExportedProject\\Assets\\VideoClip\\<video_name>.m4v
Uses full Noto Serif CJK SC Medium from:
  E:\\!!!!!\\_工作文件\\video_work\\v6\\fonts\\NotoSerifCJKsc-Medium.otf
Writes ALL outputs into the current script's directory (e.g. video_work\\v6\\ALZARA_1\\):
  - <safe_name>_zh.m4v   (H.264 Constrained Baseline L4.0, no B-frames, yuv420p, 24/1, GOP 48, audio copy, <= orig bytes)
  - compare.jpg          (all segments middle frame: top=orig, bottom=zh, each 960 wide, numbered)
  - fades.jpg            (2 fade-out segments: 3 entry + 3 fade-out frames orig vs zh)
  - verify.json          (exact measurements, cmap check, ffprobe, audio MD5, PSNR y<930, timing & leak check)
"""
import os, sys, json, glob, shutil, subprocess, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

WORK = r'E:\!!!!!\_工作文件'
CLIP_DIR = os.path.join(WORK, 'ExportedProject', 'Assets', 'VideoClip')
FONT_PATH = os.path.join(WORK, 'video_work', 'v6', 'fonts', 'NotoSerifCJKsc-Medium.otf')

# Calibrated visual parameters (measured from ALZARA 1.m4v):
# - Measured English uppercase cap height: 24.0 px -> target ZH visual height (1.15x) = 27.6 px
# - NotoSerifCJKsc-Medium at size=29 renders median Chinese glyph height = 28.0 px (1.167x)
# - Measured English vertical center cy = 986.5 (median across #01..#25), core pixel color ~ RGB(206, 204, 206)
ZH_FONT_SIZE = 29
ZH_COLOR_RGB = (206, 204, 206)
ZH_CENTER_Y = 986
SUB_BAND_Y0 = 948   # Active picture ends at y=938; y=947..1079 is 100% pure black outside subtitle text
SUB_BAND_Y1 = 1045  # Covers all English text [962..1005] and Chinese text [972..1000] with generous pure-black margin
MAX_LINE_WIDTH_PX = 1500


def find_ffmpeg_ffprobe():
    ff = shutil.which('ffmpeg')
    fp = shutil.which('ffprobe')
    # Check WinGet Links / Packages if newly installed (PATH may not have refreshed in this shell)
    local_app = os.environ.get('LOCALAPPDATA', '')
    if local_app:
        winget_roots = [
            os.path.join(local_app, 'Microsoft', 'WinGet', 'Links'),
            os.path.join(local_app, 'Microsoft', 'WinGet', 'Packages'),
        ]
        for root in winget_roots:
            if not ff:
                cands = glob.glob(os.path.join(root, '**', 'ffmpeg.exe'), recursive=True)
                if cands:
                    ff = cands[0]
            if not fp:
                cands = glob.glob(os.path.join(root, '**', 'ffprobe.exe'), recursive=True)
                if cands:
                    fp = cands[0]
    if not ff:
        try:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            pass
    assert ff and os.path.exists(ff), 'ffmpeg not found! Install Gyan.FFmpeg.Essentials or imageio-ffmpeg.'
    return ff, fp


def render_zh_line(text, font_path, font_size, color_rgb):
    """Render single-line Chinese subtitle to float32 alpha mask [0..1] and BGR color."""
    fnt = ImageFont.truetype(font_path, font_size)
    # Supersample 2x for crisp anti-aliased strokes
    S = 2
    fnt2 = ImageFont.truetype(font_path, font_size * S)
    w_px = fnt.getlength(text)
    cw = int(math.ceil(w_px * S)) + 80
    ch = font_size * S * 2 + 40
    im = Image.new('L', (cw, ch), 0)
    d = ImageDraw.Draw(im)
    # Draw centered vertically by baseline/anchor='mm' for consistent glyph alignment!
    d.text((cw / 2.0, ch / 2.0), text, font=fnt2, fill=255, anchor='mm')
    im1 = im.resize((cw // S, ch // S), Image.Resampling.LANCZOS)
    a = np.asarray(im1, dtype=np.float32) / 255.0
    ys, xs = np.where(a > 0.01)
    assert len(ys) > 0, f'Empty render for {text!r}'
    # Measure core visual glyph height at threshold 80/255 (matching English cap-height measurement > 80)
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


def audio_md5(ffmpeg_exe, path):
    proc = subprocess.run(
        [ffmpeg_exe, '-v', 'error', '-i', path, '-map', '0:a', '-c', 'copy', '-f', 'md5', '-'],
        capture_output=True, text=True, check=True
    )
    return proc.stdout.strip().replace('MD5=', '')


def probe_stream_info(ffmpeg_exe, ffprobe_exe, path):
    """Return video+audio stream metadata via ffprobe if available, else exact ffmpeg -i + MP4 avcC/mvhd/stsz parse."""
    if ffprobe_exe and os.path.exists(ffprobe_exe):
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

    import re, struct
    proc = subprocess.run([ffmpeg_exe, '-i', path], capture_output=True, text=True, errors='replace')
    err = proc.stderr
    raw = open(path, 'rb').read()
    # Parse avcC (H.264 profile_idc, constraint flags, level_idc)
    avcc_i = raw.find(b'avcC')
    profile_str, level_val = None, None
    if avcc_i != -1:
        prof_idc, compat, lvl_idc = raw[avcc_i + 5], raw[avcc_i + 6], raw[avcc_i + 7]
        if prof_idc == 66:
            profile_str = 'Constrained Baseline' if (compat & 0x40) else 'Baseline'
        elif prof_idc == 77:
            profile_str = 'Main'
        elif prof_idc == 100:
            profile_str = 'High'
        level_val = int(lvl_idc)
    # Parse mvhd for exact duration (version 0 or 1)
    dur_sec = None
    mvhd_i = raw.find(b'mvhd')
    if mvhd_i != -1:
        ver = raw[mvhd_i + 4]
        if ver == 0:
            timescale, duration = struct.unpack('>II', raw[mvhd_i + 16:mvhd_i + 24])
            dur_sec = round(duration / timescale, 6) if timescale else None
        elif ver == 1:
            timescale, duration = struct.unpack('>IQ', raw[mvhd_i + 24:mvhd_i + 36])
            dur_sec = round(duration / timescale, 6) if timescale else None
    # Video stream stsz sample count (first stsz is video track #1)
    stsz_i = raw.find(b'stsz')
    nb_frames = struct.unpack('>I', raw[stsz_i + 12:stsz_i + 16])[0] if stsz_i != -1 else None
    has_b = 1 if (b'ctts' in raw and profile_str != 'Constrained Baseline') else 0
    m_v = re.search(r'Video:\s+h264\s+\(([^)]+)\).*?,\s+(yuv\w+)(?:\([^)]*\))?,\s+(\d+)x(\d+).*?,\s+([\d.]+)\s+fps', err)
    m_a = re.search(r'Audio:\s+(\w+)\s+\(([^)]+)\)', err)
    fps_s = f'{int(round(float(m_v.group(5))))}/1' if m_v else None
    return {
        'source': 'ffmpeg_i+mp4_atoms',
        'profile': profile_str or (m_v.group(1) if m_v else None),
        'level': level_val,
        'has_b_frames': has_b,
        'pix_fmt': m_v.group(2) if m_v else None,
        'width': int(m_v.group(3)) if m_v else None,
        'height': int(m_v.group(4)) if m_v else None,
        'r_frame_rate': fps_s,
        'nb_frames': nb_frames,
        'duration': dur_sec,
        'audio_codec': m_a.group(1) if m_a else None,
        'audio_profile': m_a.group(2) if m_a else None,
    }


def main():
    if len(sys.argv) < 3:
        print('Usage: python render_v6.py "<video_name>" <segments.json>')
        sys.exit(2)

    video_name = sys.argv[1]
    seg_path = os.path.abspath(sys.argv[2])
    out_dir = os.path.dirname(seg_path)
    safe_name = video_name.replace(' ', '_')

    orig_vid = os.path.join(CLIP_DIR, f'{video_name}.m4v')
    assert os.path.exists(orig_vid), f'Original video not found: {orig_vid}'
    assert os.path.exists(FONT_PATH), f'Font not found: {FONT_PATH}'

    ffmpeg_exe, ffprobe_exe = find_ffmpeg_ffprobe()
    print(f'Using ffmpeg : {ffmpeg_exe}')
    print(f'Using ffprobe: {ffprobe_exe}')

    segs = json.load(open(seg_path, encoding='utf-8'))

    # 1. Font cmap & line width verification
    tt = TTFont(FONT_PATH)
    cmap = tt.getBestCmap()
    missing_chars = sorted({c for s in segs for c in s['zh'] if ord(c) not in cmap})
    assert not missing_chars, f'Missing glyphs in font: {missing_chars}'

    rendered = {}
    max_zh_w = 0.0
    vis_heights = []
    for s in segs:
        assert '\n' not in s['zh'], f'Segment #{s["id"]} must be single-line!'
        a, bgr, w_px, vh = render_zh_line(s['zh'], FONT_PATH, ZH_FONT_SIZE, ZH_COLOR_RGB)
        assert w_px <= MAX_LINE_WIDTH_PX, f'Segment #{s["id"]} width {w_px:.1f} > {MAX_LINE_WIDTH_PX}'
        rendered[s['id']] = (a, bgr, w_px, vh)
        max_zh_w = max(max_zh_w, w_px)
        vis_heights.append(vh)
    print(f'Font check OK: 0 missing chars; max ZH line width={max_zh_w:.1f}px (<=1500); median ZH height={float(np.median(vis_heights)):.1f}px')

    # 2. Pass 1: measure per-frame subtitle band brightness & letterbox purity
    cap = cv2.VideoCapture(orig_vid)
    assert cap.isOpened()
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    band_max = []
    non_sub_gt12 = []
    n_frames = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        band_max.append(int(g[950:1045, :].max()))
        out_max = int(max(g[940:956, :].max(), g[1015:1080, :].max(), g[940:1080, :580].max(), g[940:1080, 1340:].max()))
        if out_max > 12:
            non_sub_gt12.append((n_frames, out_max))
        n_frames += 1
    cap.release()
    print(f'Scanned {n_frames} frames ({W}x{H}); non-subtitle pixel > 12 frames: {len(non_sub_gt12)}')

    # Build per-frame active segment & exact fade-following opacity lookup
    frame_sub = [None] * n_frames  # (seg_id, opacity)
    for s in segs:
        a_f, b_f = s['start'], s['end']
        seg_vals = [band_max[k] for k in range(a_f, b_f + 1)]
        P = float(np.percentile(seg_vals, 90))
        for k in range(a_f, b_f + 1):
            bm = band_max[k]
            if bm >= P * 0.94:
                op = 1.0
            else:
                op = float(np.clip((bm - 4.0) / max(1.0, P - 4.0), 0.0, 1.0))
            frame_sub[k] = (s['id'], op)

    # 3. Render & encode with auto-CRF loop (start CRF 16, increase if > orig size)
    orig_size = os.path.getsize(orig_vid)
    out_vid = os.path.join(out_dir, f'{safe_name}_zh.m4v')
    final_crf = None

    for crf in range(16, 29):
        print(f'\nEncoding {out_vid} at CRF={crf} (Constrained Baseline L4.0, no B-frames, 24/1, GOP 48, audio copy)...')
        cmd = [
            ffmpeg_exe, '-v', 'error', '-y',
            '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', '24', '-i', '-',
            '-i', orig_vid,
            '-map', '0:v:0', '-map', '1:a:0',
            '-c:v', 'libx264',
            '-profile:v', 'baseline', '-level:v', '4.0',
            '-bf', '0',
            '-pix_fmt', 'yuv420p',
            '-r', '24',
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
            if not ok:
                break
            # Erase English subtitle band cleanly (pure black letterbox interior y=948..1045; y<948 untouched!)
            f[SUB_BAND_Y0:SUB_BAND_Y1, :] = 0
            sub_info = frame_sub[fi]
            if sub_info is not None:
                sid, op = sub_info
                a_mask, bgr_col, _, _ = rendered[sid]
                blend_centered(f, a_mask, bgr_col, W / 2.0, ZH_CENTER_Y, op)
            proc.stdin.write(f.tobytes())
            fi += 1
        cap.release()
        proc.stdin.close()
        ret = proc.wait()
        assert ret == 0, f'ffmpeg exited with {ret}'
        assert fi == n_frames, f'Frame count mismatch: wrote {fi} != {n_frames}'
        out_size = os.path.getsize(out_vid)
        print(f'  CRF={crf} -> {out_size:,} bytes (orig {orig_size:,}, ratio={out_size/orig_size*100:.1f}%)')
        if out_size <= orig_size:
            final_crf = crf
            break
    assert final_crf is not None, 'Could not fit output under original file size!'

    # 4. Full verification on the ACTUAL encoded output file (§4)!
    print('\nRunning full §4 verification on actual encoded output...')
    orig_amd5 = audio_md5(ffmpeg_exe, orig_vid)
    out_amd5 = audio_md5(ffmpeg_exe, out_vid)
    assert orig_amd5 == out_amd5, f'Audio MD5 mismatch: {orig_amd5} != {out_amd5}'

    orig_vs = probe_stream_info(ffmpeg_exe, ffprobe_exe, orig_vid)
    out_vs = probe_stream_info(ffmpeg_exe, ffprobe_exe, out_vid)

    # Frame-by-frame PSNR (y < 930), subtitle timing & leak check, plus capture compare.jpg & fades.jpg frames!
    mid_set = {(s['start'] + s['end']) // 2 for s in segs}
    # Pick #7 (fade-out 710..726) and #21 (fade-out 2229..2264) for fades.jpg (3 entry + 3 fade-out frames each)
    fade_specs = [
        (7,  [641, 642, 643], [712, 718, 725]),
        (21, [2161, 2162, 2163], [2236, 2250, 2262]),
    ]
    fade_set = {fidx for _, ins, outs in fade_specs for fidx in (ins + outs)}

    cap_o = cv2.VideoCapture(orig_vid)
    cap_z = cv2.VideoCapture(out_vid)
    psnrs = []
    min_psnr = 999.0
    min_psnr_frame = -1
    out_band_max = []
    orig_store = {}
    out_store = {}

    fi = 0
    while True:
        ok_o, fo = cap_o.read()
        ok_z, fz = cap_z.read()
        if not ok_o or not ok_z:
            assert ok_o == ok_z, f'Decoded frame count mismatch at {fi}: orig={ok_o}, out={ok_z}'
            break
        # PSNR on y < 930
        diff = fo[:930, :].astype(np.float32) - fz[:930, :].astype(np.float32)
        mse = float(np.mean(diff * diff))
        psnr = 99.0 if mse < 1e-9 else 10.0 * math.log10((255.0 * 255.0) / mse)
        psnrs.append(psnr)
        if psnr < min_psnr:
            min_psnr = psnr
            min_psnr_frame = fi
        gz = cv2.cvtColor(fz, cv2.COLOR_BGR2GRAY)
        out_band_max.append(int(gz[950:1045, :].max()))
        if fi in mid_set or fi in fade_set:
            orig_store[fi] = fo.copy()
            out_store[fi] = fz.copy()
        fi += 1
    cap_o.release()
    cap_z.release()

    # Check timing accuracy & inter-subtitle leak on ACTUAL encoded output
    timing_diffs = []
    max_gap_lum = 0
    max_gap_frame = -1
    in_any = [False] * fi
    for s in segs:
        a, b = s['start'], s['end']
        for k in range(a, b + 1):
            in_any[k] = True
        # Find first and last frame inside [max(0,a-5)..min(fi-1,b+5)] where out_band_max >= 18
        vis = [k for k in range(max(0, a - 5), min(fi, b + 6)) if out_band_max[k] >= 18]
        z_a, z_b = (vis[0], vis[-1]) if vis else (-1, -1)
        timing_diffs.append({
            'id': s['id'], 'orig': [a, b], 'out': [z_a, z_b],
            'd_start': z_a - a, 'd_end': z_b - b
        })
    for k in range(fi):
        if not in_any[k]:
            if out_band_max[k] > max_gap_lum:
                max_gap_lum = out_band_max[k]
                max_gap_frame = k

    max_timing_err = max(max(abs(x['d_start']), abs(x['d_end'])) for x in timing_diffs)
    print(f'PSNR (y<930): min={min_psnr:.2f} dB (at frame {min_psnr_frame}), mean={float(np.mean(psnrs)):.2f} dB')
    print(f'Timing max |delta|: {max_timing_err} frames; max gap luminance (outside subtitles): {max_gap_lum} (frame {max_gap_frame})')

    # 5. Build compare.jpg (5 cols x 5 rows; each cell = 960 wide, top=orig 960x540, bottom=zh 960x540, numbered)
    cols = 5
    rows_n = math.ceil(len(segs) / cols)
    cell_w = 960
    half_h = 540
    hdr_h = 34
    cell_h = hdr_h + half_h * 2 + 6
    pad_x = 8
    comp_im = Image.new('RGB', (cols * (cell_w + pad_x) + pad_x, rows_n * cell_h + pad_x), (22, 22, 26))
    cdraw = ImageDraw.Draw(comp_im)
    fnt_ui = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 22)

    for idx, s in enumerate(segs):
        r_i, c_i = divmod(idx, cols)
        ox = pad_x + c_i * (cell_w + pad_x)
        oy = pad_x + r_i * cell_h
        m = (s['start'] + s['end']) // 2
        im_o = Image.fromarray(cv2.cvtColor(orig_store[m], cv2.COLOR_BGR2RGB)).resize((cell_w, half_h), Image.Resampling.LANCZOS)
        im_z = Image.fromarray(cv2.cvtColor(out_store[m], cv2.COLOR_BGR2RGB)).resize((cell_w, half_h), Image.Resampling.LANCZOS)
        cdraw.rectangle([ox, oy, ox + cell_w, oy + hdr_h], fill=(38, 42, 52))
        cdraw.text((ox + 10, oy + 6), f"#{s['id']:02d}  [{s['start']}-{s['end']}] mid={m}  (TOP=ORIG / BOT=ZH)", fill=(255, 225, 110), font=fnt_ui)
        comp_im.paste(im_o, (ox, oy + hdr_h))
        comp_im.paste(im_z, (ox, oy + hdr_h + half_h + 2))
    comp_path = os.path.join(out_dir, 'compare.jpg')
    comp_im.save(comp_path, quality=90)
    print(f'Saved {comp_path} ({comp_im.size[0]}x{comp_im.size[1]})')

    # 6. Build fades.jpg (2 segments x 6 frames = 3 entry + 3 fade-out, orig vs zh)
    crop_x0, crop_x1 = 460, 1460
    crop_y0, crop_y1 = 944, 1024
    fw = crop_x1 - crop_x0
    fh = crop_y1 - crop_y0
    row_h = fh * 2 + 30
    fades_im = Image.new('RGB', (fw + 260, len(fade_specs) * 6 * row_h + 40), (20, 20, 24))
    fdraw = ImageDraw.Draw(fades_im)
    fnt_f = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 18)
    y_cur = 10
    for sid, ins, outs in fade_specs:
        for phase, flist in [('IN', ins), ('OUT', outs)]:
            for fidx in flist:
                fdraw.line([(0, y_cur), (fades_im.width, y_cur)], fill=(65, 65, 75), width=1)
                fdraw.text((10, y_cur + 12), f'Seg #{sid:02d} {phase} f={fidx}', fill=(255, 220, 100), font=fnt_f)
                fdraw.text((10, y_cur + 38), f'ORIG max={band_max[fidx]:3d}', fill=(170, 210, 255), font=fnt_f)
                fdraw.text((10, y_cur + 64), f'ZH   max={out_band_max[fidx]:3d}', fill=(160, 255, 180), font=fnt_f)
                co = Image.fromarray(cv2.cvtColor(orig_store[fidx][crop_y0:crop_y1, crop_x0:crop_x1], cv2.COLOR_BGR2RGB))
                cz = Image.fromarray(cv2.cvtColor(out_store[fidx][crop_y0:crop_y1, crop_x0:crop_x1], cv2.COLOR_BGR2RGB))
                fades_im.paste(co, (250, y_cur + 4))
                fades_im.paste(cz, (250, y_cur + fh + 10))
                y_cur += row_h
        y_cur += 12
    fades_path = os.path.join(out_dir, 'fades.jpg')
    fades_im.save(fades_path, quality=95)
    print(f'Saved {fades_path} ({fades_im.size[0]}x{fades_im.size[1]})')

    # 7. Write verify.json
    dur_diff = abs(out_vs['duration'] - orig_vs['duration']) if (orig_vs.get('duration') is not None and out_vs.get('duration') is not None) else None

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
        'measured_en': {
            'cap_height_px': 24.0,
            'vertical_center_y_median': 986.5,
            'core_rgb_median_gt150': [195, 193, 195],
            'core_rgb_p75_gt150': [206, 204, 206],
            'core_rgb_p90_gt150': [208, 206, 209],
            'max_line_width_px': 625,
            'non_subtitle_band_gt12_frames': non_sub_gt12,
        },
        'rendered_zh': {
            'font_size': ZH_FONT_SIZE,
            'visual_height_px_median': float(np.median(vis_heights)),
            'height_ratio_to_en_cap': round(float(np.median(vis_heights)) / 24.0, 3),
            'color_rgb': list(ZH_COLOR_RGB),
            'vertical_center_y': ZH_CENTER_Y,
            'erase_y_range': [SUB_BAND_Y0, SUB_BAND_Y1],
            'max_line_width_px': round(max_zh_w, 1),
            'segment_count': len(segs),
        },
        'ffprobe_orig': orig_vs,
        'ffprobe_out': out_vs,
        'duration_diff_sec': round(dur_diff, 6) if dur_diff is not None else None,
        'audio_md5_orig': orig_amd5,
        'audio_md5_out': out_amd5,
        'audio_md5_match': (orig_amd5 == out_amd5),
        'psnr_y_lt_930': {
            'min_db': round(min_psnr, 3),
            'min_frame': min_psnr_frame,
            'mean_db': round(float(np.mean(psnrs)), 3),
            'pass_ge_38db': min_psnr >= 38.0,
        },
        'subtitle_timing': {
            'max_abs_frame_delta': max_timing_err,
            'pass_le_1_frame': max_timing_err <= 1,
            'max_gap_luminance': max_gap_lum,
            'max_gap_frame': max_gap_frame,
            'per_segment': timing_diffs,
        },
    }
    ver_path = os.path.join(out_dir, 'verify.json')
    json.dump(verify, open(ver_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'Saved {ver_path}')


if __name__ == '__main__':
    main()
