#!/usr/bin/env python3
"""Reproducible v6 video subtitle localization & verification pipeline (Blue Prince).

Usage:
  python render_v6.py "ALZARA 2" segments.json

Reads original read-only video from:
  E:\\!!!!!\\_工作文件\\ExportedProject\\Assets\\VideoClip\\<video_name>.m4v
Uses full Noto Serif CJK SC Medium from:
  E:\\!!!!!\\_工作文件\\video_work\\v6\\fonts\\NotoSerifCJKsc-Medium.otf
Writes ALL outputs into segments.json's directory:
  - <safe_name>_zh.m4v   (H.264 Constrained Baseline L4.0, no B-frames, yuv420p, 24/1, GOP 48, audio copy, <= orig bytes)
  - compare.jpg          (all segments middle frame: top=orig, bottom=zh, each 960 wide, numbered)
  - fades.jpg            (2 segments: 3 entry + 3 exit/fade frames orig vs zh)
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

ZH_FONT_SIZE = 29
ZH_COLOR_RGB = (206, 204, 206)
ZH_CENTER_Y = 986
SUB_BAND_Y0 = 948
SUB_BAND_Y1 = 1045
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


def pick_fade_specs(segs, band_max, n_frames):
    """Automatically select 2 representative segments (preferring multi-frame fades) with 3 entry + 3 exit frames each."""
    scored = []
    for s in segs:
        a, b = s['start'], s['end']
        in_f = [k for k in range(a, min((a + b) // 2 + 1, a + 30)) if 18 <= band_max[k] <= 195]
        out_f = [k for k in range(max(a, b - 40), b + 1) if 18 <= band_max[k] <= 195]
        scored.append((len(in_f) + len(out_f), s['id'], a, b, in_f, out_f))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen = scored[:2]
    chosen.sort(key=lambda x: x[1])
    specs = []
    for _, sid, a, b, in_f, out_f in chosen:
        if len(in_f) >= 3:
            ins = [in_f[0], in_f[len(in_f) // 2], in_f[-1]]
        else:
            ins = [max(0, a - 1), a, min(b, a + 1)]
        if len(out_f) >= 3:
            outs = [out_f[len(out_f) // 6], out_f[len(out_f) // 2], out_f[-2 if len(out_f) >= 4 else -1]]
        else:
            outs = [max(a, b - 1), b, min(n_frames - 1, b + 1)]
        specs.append((sid, ins, outs))
    return specs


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
    segs = json.load(open(seg_path, encoding='utf-8'))

    # 1. Font cmap & single-line width verification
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

    # 2. Pass 1: measure per-frame subtitle band brightness, letterbox purity & exact EN metrics
    cap = cv2.VideoCapture(orig_vid)
    assert cap.isOpened()
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    mid_set = {(s['start'] + s['end']) // 2 for s in segs}
    band_max = []
    non_sub_gt12 = []
    en_rgbs = []
    en_widths = []
    en_cap_hs = []
    en_cys = []
    n_frames = 0
    while True:
        ok, f = cap.read()
        if not ok: break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        band_max.append(int(g[950:1045, :].max()))
        out_max = int(max(g[940:956, :].max(), g[1015:1080, :].max(), g[940:1080, :400].max(), g[940:1080, 1520:].max()))
        if out_max > 12:
            non_sub_gt12.append((n_frames, out_max))
        if n_frames in mid_set:
            roi = f[948:1022, :]
            gr = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            m150 = gr > 150
            if m150.any():
                en_rgbs.append(roi[m150][:, ::-1])
            ys, xs = np.where(gr > 40)
            if len(xs):
                en_widths.append(int(xs.max() - xs.min() + 1))
            # Measure first uppercase letter height if left glyph has height >= 20
            ncc, _, stats, _ = cv2.connectedComponentsWithStats((gr > 80).astype(np.uint8))
            comps = [stats[c] for c in range(1, ncc) if stats[c, cv2.CC_STAT_AREA] >= 20]
            if comps:
                comps.sort(key=lambda st: st[cv2.CC_STAT_LEFT])
                c0 = comps[0]
                if 18 <= c0[cv2.CC_STAT_HEIGHT] <= 32:
                    en_cap_hs.append(int(c0[cv2.CC_STAT_HEIGHT]))
                    en_cys.append(948 + c0[cv2.CC_STAT_TOP] + (c0[cv2.CC_STAT_HEIGHT] - 1) / 2.0)
        n_frames += 1
    cap.release()

    all_rgb = np.vstack(en_rgbs)
    en_med_rgb = [int(round(np.median(all_rgb[:, c]))) for c in range(3)]
    en_p75_rgb = [int(round(np.percentile(all_rgb[:, c], 75))) for c in range(3)]
    en_p90_rgb = [int(round(np.percentile(all_rgb[:, c], 90))) for c in range(3)]
    en_cap_h = float(np.median(en_cap_hs)) if en_cap_hs else 24.0
    en_cy = float(np.median(en_cys)) if en_cys else 986.5
    print(f'[{video_name}] {n_frames}f ({W}x{H}), segs={len(segs)}, non_sub_gt12={len(non_sub_gt12)}, '
          f'EN cap_h={en_cap_h:.1f}px cy={en_cy:.1f} p75={en_p75_rgb}, ZH h={float(np.median(vis_heights)):.1f}px max_w={max_zh_w:.1f}px')

    # Per-frame active segment & exact fade-following opacity lookup
    frame_sub = [None] * n_frames
    for s in segs:
        a_f, b_f = s['start'], s['end']
        P = float(np.percentile([band_max[k] for k in range(a_f, b_f + 1)], 90))
        for k in range(a_f, b_f + 1):
            bm = band_max[k]
            op = 1.0 if bm >= P * 0.94 else float(np.clip((bm - 4.0) / max(1.0, P - 4.0), 0.0, 1.0))
            frame_sub[k] = (s['id'], op)

    orig_vs = probe_stream_info(ffprobe_exe, orig_vid)
    fps_str = orig_vs['r_frame_rate'] or '24/1'

    # 3. Render & encode with auto-CRF loop (start CRF 16, increase if > orig bytes)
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
        assert proc.wait() == 0, f'ffmpeg failed at CRF={crf}'
        assert fi == n_frames
        out_size = os.path.getsize(out_vid)
        print(f'  CRF={crf} -> {out_size:,} bytes (orig {orig_size:,}, ratio={out_size/orig_size*100:.1f}%)')
        if out_size <= orig_size:
            final_crf = crf
            break
    assert final_crf is not None

    # 4. Full §4 verification on ACTUAL encoded output
    orig_amd5 = audio_md5(ffmpeg_exe, orig_vid)
    out_amd5 = audio_md5(ffmpeg_exe, out_vid)
    assert orig_amd5 == out_amd5, f'Audio MD5 mismatch: {orig_amd5} != {out_amd5}'
    out_vs = probe_stream_info(ffprobe_exe, out_vid)

    fade_specs = pick_fade_specs(segs, band_max, n_frames)
    fade_set = {fidx for _, ins, outs in fade_specs for fidx in (ins + outs)}

    cap_o = cv2.VideoCapture(orig_vid)
    cap_z = cv2.VideoCapture(out_vid)
    psnrs = []
    min_psnr, min_psnr_frame = 999.0, -1
    out_band_max = []
    orig_store, out_store = {}, {}

    fi = 0
    while True:
        ok_o, fo = cap_o.read()
        ok_z, fz = cap_z.read()
        if not ok_o or not ok_z:
            assert ok_o == ok_z
            break
        diff = fo[:930, :].astype(np.float32) - fz[:930, :].astype(np.float32)
        mse = float(np.mean(diff * diff))
        psnr = 99.0 if mse < 1e-9 else 10.0 * math.log10((255.0 * 255.0) / mse)
        psnrs.append(psnr)
        if psnr < min_psnr:
            min_psnr, min_psnr_frame = psnr, fi
        gz = cv2.cvtColor(fz, cv2.COLOR_BGR2GRAY)
        out_band_max.append(int(gz[950:1045, :].max()))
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
    print(f'  PSNR(y<930): min={min_psnr:.2f}dB (f={min_psnr_frame}), mean={float(np.mean(psnrs)):.2f}dB | '
          f'timing max|d|={max_timing_err}, gap_max={max_gap_lum} (f={max_gap_frame}), audio={out_amd5[:12]}.. MATCH')

    # 5. compare.jpg
    cols = 5
    rows_n = math.ceil(len(segs) / cols)
    cell_w, half_h, hdr_h, pad_x = 960, 540, 34, 8
    cell_h = hdr_h + half_h * 2 + 6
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
    comp_im.save(os.path.join(out_dir, 'compare.jpg'), quality=90)

    # 6. fades.jpg
    crop_x0, crop_x1, crop_y0, crop_y1 = 460, 1460, 944, 1024
    fw, fh = crop_x1 - crop_x0, crop_y1 - crop_y0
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
        'measured_en': {
            'cap_height_px': en_cap_h,
            'vertical_center_y_median': round(en_cy, 1),
            'core_rgb_median_gt150': en_med_rgb,
            'core_rgb_p75_gt150': en_p75_rgb,
            'core_rgb_p90_gt150': en_p90_rgb,
            'max_line_width_px': max(en_widths),
            'non_subtitle_band_gt12_frames': non_sub_gt12,
        },
        'rendered_zh': {
            'font_size': ZH_FONT_SIZE,
            'visual_height_px_median': float(np.median(vis_heights)),
            'height_ratio_to_en_cap': round(float(np.median(vis_heights)) / en_cap_h, 3),
            'color_rgb': list(ZH_COLOR_RGB),
            'vertical_center_y': ZH_CENTER_Y,
            'erase_y_range': [SUB_BAND_Y0, SUB_BAND_Y1],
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
    json.dump(verify, open(os.path.join(out_dir, 'verify.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'[{video_name}] ALL DONE -> {out_dir}\n')


if __name__ == '__main__':
    main()
