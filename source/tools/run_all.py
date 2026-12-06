"""Batch: compose every sheet in done/ -> final/, resumable, time-limited."""
import os, sys, json, subprocess, time
R = os.path.expanduser('~/mnt/!!!!!')
P = R + '/gemini_pack'
T = R + '/ExportedProject/Assets/Texture2D'
man = json.load(open(P + '/manifest.json'))
os.makedirs(P + '/final', exist_ok=True); os.makedirs(P + '/review_full', exist_ok=True)
logp = P + '/compose_log.txt'
done_sheets = set()
logp = P + '/compose_log_full3.txt'
os.environ['FULL'] = '1'
os.makedirs(P + '/final_full', exist_ok=True)
if os.path.exists(logp):
    for l in open(logp):
        if l.startswith('SHEET '): done_sheets.add(l.split()[1])
t0 = time.time(); limit = float(sys.argv[1]) if len(sys.argv) > 1 else 160
for f in sorted(os.listdir(P + '/done')):
    MATCH = json.load(open(P + '/match.json')) if os.path.exists(P + '/match.json') else {}
    sheet = MATCH.get(f, os.path.splitext(f)[0] + '.png')
    stem = os.path.splitext(sheet)[0]
    if sheet in done_sheets or not os.path.exists(P + '/sheets/' + sheet): continue
    if time.time() - t0 > limit: print('TIME'); break
    r = subprocess.run(['python3', R + '/tools/compose.py', P + '/manifest.json', P + '/sheets/' + sheet,
                        P + '/done/' + f, T, P + '/final_full', P + '/review_full/' + stem + '.jpg'],
                       capture_output=True, text=True)
    with open(logp, 'a') as lg:
        lg.write(f'SHEET {sheet} rc={r.returncode}\n' + r.stdout + (r.stderr[-500:] if r.returncode else ''))
    done_sheets.add(sheet)
print('sheets done', len(done_sheets))
