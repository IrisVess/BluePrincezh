r"""Fixture test for BluePrinceZH-private apply.ps1 / restore.ps1 (v6 manifest: segments + whole-file mode).

Creates  _工作文件\v6_stage\pstest\  with a fake game and a fake package that uses the REAL scripts
from E:\!!!!!\BluePrinceZH-private, then writes run_test.ps1. On Windows:
    python tools\test_private_scripts.py
    powershell -ExecutionPolicy Bypass -File _工作文件\v6_stage\pstest\run_test.ps1
Result lines go to pstest\result.txt; every line must start with PASS.
Never touches the real game.
"""
import hashlib, json, os, random, shutil

TOOLS = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(TOOLS)
PKG_SRC = os.path.join(os.path.dirname(WORK), 'BluePrinceZH-private')
T = os.path.join(WORK, 'v6_stage', 'pstest')
sha = lambda b: hashlib.sha256(b).hexdigest()

if os.path.exists(T):
    shutil.rmtree(T)
game = os.path.join(T, 'game', 'BLUE PRINCE_Data')
pkg = os.path.join(T, 'pkg')
os.makedirs(game)
os.makedirs(os.path.join(pkg, 'data'))
os.makedirs(os.path.join(pkg, 'game_files', 'BepInEx', 'BluePrinceJP'))
for f in ['apply.ps1', 'common.ps1', 'restore.ps1', 'apply.bat', 'restore.bat']:
    shutil.copy2(os.path.join(PKG_SRC, f), os.path.join(pkg, f))
open(os.path.join(pkg, 'game_files', 'BepInEx', 'BluePrinceJP', 'dummy.txt'), 'w').write('hello')

rnd = random.Random(6)
r_orig = bytes(rnd.randrange(256) for _ in range(1000))
r_new = bytearray(r_orig)
r_new[100:300] = bytes(rnd.randrange(256) for _ in range(200))
r_new[600:650] = bytes(rnd.randrange(256) for _ in range(50))
r_new = bytes(r_new)
lv_orig = bytes(rnd.randrange(256) for _ in range(500))
lv_new = bytes(rnd.randrange(256) for _ in range(520))      # whole-file mode, new file is LONGER
open(os.path.join(game, 'r.dat'), 'wb').write(r_orig)
open(os.path.join(game, 'lv.dat'), 'wb').write(lv_orig)

PART = 128          # tiny parts so entries span several parts
parts, cur, entries = [], bytearray(), []


def put(data):
    global cur
    segs, mv = [], memoryview(data)
    while len(mv):
        if len(cur) == PART:
            flush()
        take = min(PART - len(cur), len(mv))
        segs.append([f'p_{len(parts):02d}.bin', len(cur), take])
        cur += mv[:take]
        mv = mv[take:]
    return segs


def flush():
    global cur
    if cur:
        name = f'p_{len(parts):02d}.bin'
        open(os.path.join(pkg, 'data', name), 'wb').write(cur)
        parts.append({'name': name, 'sha': sha(bytes(cur)), 'size': len(cur)})
        cur = bytearray()


for s, e in [(100, 300), (600, 650)]:
    entries.append({'file': 'r.dat', 'offset': s, 'length': e - s, 'origSha': sha(r_orig[s:e]),
                    'newSha': sha(r_new[s:e]), 'segments': put(r_new[s:e])})
entries.append({'file': 'lv.dat', 'mode': 'file', 'origSize': len(lv_orig), 'origSha': sha(lv_orig),
                'newSize': len(lv_new), 'newSha': sha(lv_new), 'segments': put(lv_new)})
flush()
json.dump({'game': 'test', 'entries': entries, 'parts': parts}, open(os.path.join(pkg, 'manifest.json'), 'w'), indent=1)

exp = {'r_orig': sha(r_orig), 'r_new': sha(r_new), 'lv_orig': sha(lv_orig), 'lv_new': sha(lv_new)}
ps = r'''$ErrorActionPreference = "Continue"
$T = $PSScriptRoot
$G = Join-Path $T "game"; $D = Join-Path $G "BLUE PRINCE_Data"; $P = Join-Path $T "pkg"
$out = Join-Path $T "result.txt"; [System.IO.File]::WriteAllText($out, "")
function Get-Sha($f) { (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower() }
function Check($name, $cond) { $s = $(if ($cond) { "PASS" } else { "FAIL" }); "$s  $name" | Add-Content -Encoding UTF8 $out; Write-Host "$s  $name" }
$R = Join-Path $D "r.dat"; $L = Join-Path $D "lv.dat"

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $P "apply.ps1") -GamePath $G
Check "apply exit code 0" ($LASTEXITCODE -eq 0)
Check "range file patched" ((Get-Sha $R) -eq "%(r_new)s")
Check "whole file patched (longer)" ((Get-Sha $L) -eq "%(lv_new)s")
Check "game_files copied" (Test-Path (Join-Path $G "BepInEx\BluePrinceJP\dummy.txt"))
Check "backup has 3 items" ((Get-ChildItem (Join-Path $P "backup")).Count -eq 3)

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $P "apply.ps1") -GamePath $G
Check "second apply exit 0 (already patched)" ($LASTEXITCODE -eq 0)
Check "second apply leaves files patched" (((Get-Sha $R) -eq "%(r_new)s") -and ((Get-Sha $L) -eq "%(lv_new)s"))

& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $P "restore.ps1") -GamePath $G
Check "restore exit 0" ($LASTEXITCODE -eq 0)
Check "range file restored" ((Get-Sha $R) -eq "%(r_orig)s")
Check "whole file restored (shorter again)" ((Get-Sha $L) -eq "%(lv_orig)s")

$part = Join-Path $P "data\p_00.bin"; $bak = [System.IO.File]::ReadAllBytes($part)
$bad = [byte[]]$bak.Clone(); $bad[0] = $bad[0] -bxor 0xFF; [System.IO.File]::WriteAllBytes($part, $bad)
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $P "apply.ps1") -GamePath $G
Check "corrupt part -> apply fails" ($LASTEXITCODE -ne 0)
Check "corrupt part -> game untouched" (((Get-Sha $R) -eq "%(r_orig)s") -and ((Get-Sha $L) -eq "%(lv_orig)s"))
[System.IO.File]::WriteAllBytes($part, $bak)
''' % exp
open(os.path.join(T, 'run_test.ps1'), 'wb').write(b'\xef\xbb\xbf' + ps.replace('\n', '\r\n').encode('utf-8'))
print('fixture ready:', T, '| entries', len(entries), '| parts', len(parts))
