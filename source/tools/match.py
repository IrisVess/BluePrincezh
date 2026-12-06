"""Figure out which original sheet each Gemini output really is (users sometimes save under the wrong name)."""
import os, json, cv2, numpy as np
P = os.path.expanduser('~/mnt/!!!!!/gemini_pack')
def feat(path, s=96):
    im = cv2.imread(path, cv2.IMREAD_COLOR)
    im = cv2.resize(im, (s, s), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab -= lab.mean((0, 1)); lab /= lab.std() + 1e-6
    return lab.ravel()
sheets = sorted(f for f in os.listdir(P + '/sheets') if f.endswith('.png'))
SF = np.stack([feat(P + '/sheets/' + f) for f in sheets])
SF /= np.linalg.norm(SF, axis=1, keepdims=True)
out = {}; rep = []
for f in sorted(os.listdir(P + '/done')):
    v = feat(P + '/done/' + f); v /= np.linalg.norm(v)
    sim = SF @ v; o = np.argsort(-sim)
    best = sheets[o[0]]; named = os.path.splitext(f)[0] + '.png'
    if named in sheets and sim[sheets.index(named)] >= sim[o[0]] - 0.03: best = named
    out[f] = best
    if best != named:
        rep.append(f'{f}: looks like {best} (sim {sim[o[0]]:.3f}), named-sheet sim {sim[sheets.index(named)]:.3f}' if named in sheets else f'{f}: -> {best}')
json.dump(out, open(P + '/match.json', 'w'), indent=0)
from collections import Counter
c = Counter(out.values())
print('mismatched names:', len(rep)); print('\n'.join(rep))
print('sheets covered twice:', [k for k, v in c.items() if v > 1])
print('sheets missing:', [s for s in sheets if s not in c])
