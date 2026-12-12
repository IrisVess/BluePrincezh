#!/usr/bin/env python3
"""
pack_v63.py — BluePrinceZH-private v6.3（由 pack_v62.py 改：路径兼容 Claude 设备 shell） 完整包同步、安全断言与 ZIP 打包脚本（2026-12-10）

职责：
1. 同步 BluePrinceZH-private/game_files/：
   - BepInEx be.793（winhttp.dll, .doorstop_version, doorstop_config.ini, BepInEx/core/* 含 XUnity.Common.dll）
   - BluePrinceJP.dll（严格校验为原版 .orig）
   - BluePrinceToggleFix.dll + BluePrinceLogicReadFix.dll + BluePrinceDisplayFix.dll（必装）
   - game_ja.tsv（最新 v19c 确定性构建产物）
   - com.blueprincejp.plugin.cfg（强制 LogTextFontTrace = false）
2. 同步 BluePrinceZH-private/source/（tools, tests, plugins/logic_read_fix + display_fix + toggle_fix），
   绝不包含 qa_mod / cheat999。
3. 严格防泄漏与完整性断言（违反即抛错退出，绝不产出残包/脏包）：
   - 断言无任何 BluePrinceQA / BluePrinceCheat999 / qa_mod / cheat999 / .orig / .v53_crash / LogOutput.log / interop
   - 断言关键 DLL/TSV MD5 与实机安装件及期望值 100% 一致
   - 断言 manifest.json 全部 27 个分片存在且 SHA-256 一致
4. 打包输出 E:\!!!!!\BluePrinceZH-release\BluePrinceZH-private-v6.2.zip 并计算 SHA-256 / MD5，
   同时回扫 zip 内文件清单再做一次防泄漏断言。
"""
import hashlib
import json
import os
import shutil
import sys
import zipfile

if os.name == 'nt':
    WORK = r'E:\!!!!!\_工作文件'
    GAME = r'E:\YOUXI\steamapps\common\Blue Prince'
    PRIV = r'E:\!!!!!\BluePrinceZH-private'
    OUT_DIR = r'E:\!!!!!\BluePrinceZH-release'
else:   # Claude's device shell: folders mounted under ~/mnt
    _M = os.path.expanduser('~/mnt')
    WORK, GAME = os.path.join(_M, '_工作文件'), os.path.join(_M, 'Blue Prince')
    PRIV, OUT_DIR = os.path.join(_M, 'BluePrinceZH-private'), os.path.join(_M, 'BluePrinceZH-release')
ZIP_PATH = os.path.join(OUT_DIR, 'BluePrinceZH-private-v6.3.zip')

FORBIDDEN_SUBSTRINGS = (
    'blueprinceqa',
    'cheat999',
    'qa_mod',
    'v53_crash',
    'blueprincejp.dll.orig',
    'blueprinceclaimticketzh',
    'logoutput.log',
    '/interop/',
    '\\interop\\',
)

EXPECTED_MD5 = {
    'BluePrinceJP.dll': '0B4F8750AD24BF7CBE667CF700FEB024',
    'BluePrinceLogicReadFix.dll': 'BFB05E6E10669316AC2A2BE5B03B8881',
    'BluePrinceDisplayFix.dll': '7150A13AA783A726F2C1E01514B796D8',
    'game_ja.tsv': '24497E36E57F50D0C6B3055CAA81695A',
}


def md5_file(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest().upper()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest().lower()


def assert_clean_path(rel_path):
    low = rel_path.replace('\\', '/').lower()
    for bad in FORBIDDEN_SUBSTRINGS:
        if bad in low:
            raise AssertionError(f'FORBIDDEN LEAK DETECTED: {rel_path} (matched {bad!r})')


def sync_game_files():
    gf = os.path.join(PRIV, 'game_files')
    # 1. BepInEx be.793 root doorstop + core
    for fname in ('winhttp.dll', '.doorstop_version', 'doorstop_config.ini'):
        shutil.copy2(os.path.join(GAME, fname), os.path.join(gf, fname))

    src_core = os.path.join(GAME, 'BepInEx', 'core')
    dst_core = os.path.join(gf, 'BepInEx', 'core')
    os.makedirs(dst_core, exist_ok=True)
    for fname in os.listdir(src_core):
        sp = os.path.join(src_core, fname)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(dst_core, fname))
    assert os.path.isfile(os.path.join(dst_core, 'XUnity.Common.dll')), 'Missing XUnity.Common.dll in BepInEx/core!'

    # 2. Config (LogTextFontTrace = false)
    src_cfg = os.path.join(GAME, 'BepInEx', 'config', 'com.blueprincejp.plugin.cfg')
    dst_cfg = os.path.join(gf, 'BepInEx', 'config', 'com.blueprincejp.plugin.cfg')
    cfg_txt = open(src_cfg, encoding='utf-8').read()
    assert 'LogTextFontTrace = false' in cfg_txt, 'com.blueprincejp.plugin.cfg must have LogTextFontTrace = false!'
    shutil.copy2(src_cfg, dst_cfg)

    # 3. BluePrinceJP.dll (.orig) + game_ja.tsv (v19c)
    dst_bpjp = os.path.join(gf, 'BepInEx', 'plugins', 'BluePrinceJP', 'BluePrinceJP.dll')
    shutil.copy2(os.path.join(GAME, 'BepInEx', 'plugins', 'BluePrinceJP', 'BluePrinceJP.dll'), dst_bpjp)
    dst_tsv = os.path.join(gf, 'BepInEx', 'BluePrinceJP', 'game_ja.tsv')
    shutil.copy2(os.path.join(WORK, 'game_ja.tsv'), dst_tsv)

    # 4. Fix DLLs (strict whitelist: ToggleFix + LogicReadFix + DisplayFix ONLY)
    dst_fixes = os.path.join(gf, 'BepInEx', 'plugins', 'BluePrinceZHFixes')
    os.makedirs(dst_fixes, exist_ok=True)
    allowed_fixes = {
        'BluePrinceToggleFix.dll': os.path.join(WORK, 'tools', 'toggle_fix', 'out', 'BluePrinceToggleFix.dll'),
        'BluePrinceLogicReadFix.dll': os.path.join(WORK, 'tools', 'logic_read_fix', 'out', 'BluePrinceLogicReadFix.dll'),
        'BluePrinceDisplayFix.dll': os.path.join(WORK, 'tools', 'display_fix', 'out', 'BluePrinceDisplayFix.dll'),
    }
    # Remove any non-whitelisted files in BluePrinceZHFixes
    for existing in list(os.listdir(dst_fixes)):
        if existing not in allowed_fixes:
            os.remove(os.path.join(dst_fixes, existing))
    for dll_name, src_path in allowed_fixes.items():
        assert os.path.isfile(src_path), f'Missing fix DLL: {src_path}'
        shutil.copy2(src_path, os.path.join(dst_fixes, dll_name))

    # 5. Verify MD5s
    checks = {
        'BluePrinceJP.dll': dst_bpjp,
        'BluePrinceLogicReadFix.dll': os.path.join(dst_fixes, 'BluePrinceLogicReadFix.dll'),
        'BluePrinceDisplayFix.dll': os.path.join(dst_fixes, 'BluePrinceDisplayFix.dll'),
        'game_ja.tsv': dst_tsv,
    }
    for name, path in checks.items():
        got = md5_file(path)
        exp = EXPECTED_MD5[name]
        assert got == exp, f'MD5 mismatch for {name}: got={got}, expected={exp}'

    # 6. Full walk leak check on game_files/
    for root, _, files in os.walk(gf):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), gf)
            assert_clean_path(rel)
    print('[OK] game_files synced and verified (0 leaks, all MD5 matched)')


def sync_source():
    src_root = os.path.join(PRIV, 'source')
    # Sync key tool scripts
    dst_tools = os.path.join(src_root, 'tools')
    os.makedirs(dst_tools, exist_ok=True)
    for fn in (
        'metrics.py', 'fix_tsv.py', 'v6_fixes.py', 'v8_fixes.py',
        'v14_book_layout.py', 'doc_layout_audit.py', 'fix_textures.py',
        'build_private_v6.py', 'pack_v62.py', 'pack_v63.py', 'test_private_scripts.py',
        'v20_fixes.py', 'qa_size_fix.json', 'worksheet_names_fix.json', 'gemini_textures.py',
    ):
        sp = os.path.join(WORK, 'tools', fn)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(dst_tools, fn))

    # Sync regression tests
    dst_tests = os.path.join(src_root, 'tests')
    os.makedirs(dst_tests, exist_ok=True)
    for fn in ('bp_regression_tests.py', 'allow.json', 'cases.json', 'dll_expected.json', 'texture_text_inventory.json', 'input_words.json', 'text_match.py', 'report.md'):
        sp = os.path.join(WORK, 'tests', fn)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(dst_tests, fn))

    # Sync plugin sources (toggle_fix, logic_read_fix, display_fix — NEVER qa_mod / cheat999)
    dst_plugins = os.path.join(src_root, 'plugins')
    os.makedirs(dst_plugins, exist_ok=True)
    for pdir in ('toggle_fix', 'logic_read_fix', 'display_fix'):
        sp_dir = os.path.join(WORK, 'tools', pdir)
        dp_dir = os.path.join(dst_plugins, pdir)
        os.makedirs(dp_dir, exist_ok=True)
        for fn in os.listdir(sp_dir):
            sp = os.path.join(sp_dir, fn)
            if os.path.isfile(sp) and fn.endswith(('.cs', '.csproj', '.bat', '.md')):
                shutil.copy2(sp, os.path.join(dp_dir, fn))

    for root, _, files in os.walk(src_root):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), src_root)
            assert_clean_path(rel)
    print('[OK] source/ synced and verified (0 leaks)')


def verify_manifest():
    mpath = os.path.join(PRIV, 'manifest.json')
    m = json.load(open(mpath, encoding='utf-8'))
    assert m.get('version', '').startswith('v6.3'), f"Unexpected manifest version: {m.get('version')}"
    parts = m['parts']
    for p in parts:
        pp = os.path.join(PRIV, 'data', p['name'])
        assert os.path.isfile(pp), f'Missing data part: {pp}'
        got = sha256_file(pp)
        assert got == p['sha'], f"Part SHA mismatch: {p['name']} got={got} exp={p['sha']}"
    print(f"[OK] manifest.json verified: {m['version']}, {len(m['entries'])} entries, {len(parts)} parts")
    return m


def build_zip(manifest):
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp_zip = ZIP_PATH + '.tmp'
    if os.path.exists(tmp_zip):
        os.remove(tmp_zip)

    root_files = ['apply.bat', 'apply.ps1', 'restore.bat', 'restore.ps1', 'common.ps1', 'README.md', 'manifest.json']
    part_names = [p['name'] for p in manifest['parts']]

    added = 0
    with zipfile.ZipFile(tmp_zip, 'w', allowZip64=True) as zf:
        for fn in root_files:
            fp = os.path.join(PRIV, fn)
            assert os.path.isfile(fp), f'Missing root file: {fp}'
            zf.write(fp, fn, compress_type=zipfile.ZIP_DEFLATED)
            added += 1

        # data/*.bin (only active manifest parts, NOT data/_old; stored uncompressed since DXT/H.264/Unity assets)
        for pn in part_names:
            fp = os.path.join(PRIV, 'data', pn)
            arc = f'data/{pn}'
            assert_clean_path(arc)
            zf.write(fp, arc, compress_type=zipfile.ZIP_STORED)
            added += 1

        # game_files/**
        gf = os.path.join(PRIV, 'game_files')
        for root, dirs, files in os.walk(gf):
            dirs.sort()
            for fn in sorted(files):
                fp = os.path.join(root, fn)
                arc = 'game_files/' + os.path.relpath(fp, gf).replace('\\', '/')
                assert_clean_path(arc)
                zf.write(fp, arc, compress_type=zipfile.ZIP_DEFLATED)
                added += 1

        # source/**
        sr = os.path.join(PRIV, 'source')
        for root, dirs, files in os.walk(sr):
            dirs[:] = sorted(d for d in dirs if d not in ('__pycache__', 'obj', 'bin'))
            for fn in sorted(files):
                if fn.endswith('.pyc'):
                    continue
                fp = os.path.join(root, fn)
                arc = 'source/' + os.path.relpath(fp, sr).replace('\\', '/')
                assert_clean_path(arc)
                zf.write(fp, arc, compress_type=zipfile.ZIP_DEFLATED)
                added += 1

    # Re-scan zip namelist to double-assert ZERO forbidden files and presence of all mandatory files
    with zipfile.ZipFile(tmp_zip, 'r') as zf:
        names = set(zf.namelist())
        for nm in names:
            assert_clean_path(nm)
            assert not nm.startswith('data/_old/'), f'Leaked data/_old: {nm}'
            assert not nm.startswith('screenshots/'), f'Leaked screenshots: {nm}'
            assert not nm.startswith('backup/'), f'Leaked backup: {nm}'
        must_have = [
            'apply.bat', 'apply.ps1', 'restore.bat', 'restore.ps1', 'common.ps1', 'README.md', 'manifest.json',
            'game_files/winhttp.dll',
            'game_files/.doorstop_version',
            'game_files/doorstop_config.ini',
            'game_files/BepInEx/core/BepInEx.Core.dll',
            'game_files/BepInEx/core/XUnity.Common.dll',
            'game_files/BepInEx/config/com.blueprincejp.plugin.cfg',
            'game_files/BepInEx/BluePrinceJP/game_ja.tsv',
            'game_files/BepInEx/plugins/BluePrinceJP/BluePrinceJP.dll',
            'game_files/BepInEx/plugins/BluePrinceZHFixes/BluePrinceToggleFix.dll',
            'game_files/BepInEx/plugins/BluePrinceZHFixes/BluePrinceLogicReadFix.dll',
            'game_files/BepInEx/plugins/BluePrinceZHFixes/BluePrinceDisplayFix.dll',
        ]
        for req in must_have:
            assert req in names, f'Missing mandatory file in zip: {req}'

    os.replace(tmp_zip, ZIP_PATH)
    z_size = os.path.getsize(ZIP_PATH)
    z_sha = sha256_file(ZIP_PATH)
    z_md5 = md5_file(ZIP_PATH)
    print(f'[OK] Built {ZIP_PATH}')
    print(f'     Entries: {added} | Size: {z_size:,} bytes ({z_size / (1024*1024):.2f} MB)')
    print(f'     SHA-256: {z_sha}')
    print(f'     MD5:     {z_md5}')

    # Print key file MD5 table
    print('\n=== KEY PACKAGE FILE MD5s ===')
    key_rels = [
        'game_files/BepInEx/BluePrinceJP/game_ja.tsv',
        'game_files/BepInEx/plugins/BluePrinceJP/BluePrinceJP.dll',
        'game_files/BepInEx/plugins/BluePrinceZHFixes/BluePrinceLogicReadFix.dll',
        'game_files/BepInEx/plugins/BluePrinceZHFixes/BluePrinceDisplayFix.dll',
        'game_files/BepInEx/plugins/BluePrinceZHFixes/BluePrinceToggleFix.dll',
        'game_files/BepInEx/core/BepInEx.Core.dll',
        'game_files/BepInEx/core/BepInEx.Unity.IL2CPP.dll',
        'game_files/BepInEx/core/XUnity.Common.dll',
        'game_files/winhttp.dll',
        'game_files/.doorstop_version',
        'game_files/BepInEx/config/com.blueprincejp.plugin.cfg',
        'apply.ps1',
        'restore.ps1',
        'manifest.json',
        'README.md',
    ]
    for r in key_rels:
        p = os.path.join(PRIV, r.replace('/', os.sep))
        print(f'  {r:<74}  {os.path.getsize(p):>10,} B  MD5={md5_file(p)}')


if __name__ == '__main__':
    sync_game_files()
    sync_source()
    m = verify_manifest()
    build_zip(m)
