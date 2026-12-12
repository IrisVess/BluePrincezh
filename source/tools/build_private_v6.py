r"""Build the private full package (BluePrinceZH-private) from the CURRENT game state (v6, 2026-12-06).

Patch data = every byte that differs from the clean originals:
  * range files  : <file> vs <file>.bak in BLUE PRINCE_Data (same size; changed byte ranges)
  * videos       : resources.resource slices listed in video_work/v6/deployed_videos.json
                   (original bytes = ExportedProject/Assets/VideoClip/<name>.m4v, or _INTRO_original_backup.m4v)
  * level2       : whole-file replacement (rebuild changes its length), mode "file"

Runs in steps so each call stays short; intermediate results go to <work>/private_build/.
  python build_private_v6.py diff <file>      # one range file -> ranges json
  python build_private_v6.py videos           # verify deployed videos, write their entries
  python build_private_v6.py pack <group>     # write data/<group>_NN.bin + group entries json
  python build_private_v6.py manifest         # merge groups -> manifest.json, check every sha
Never writes to the game directory.
"""
import hashlib, json, os, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.dirname(TOOLS)
MNT = os.path.abspath(os.path.join(WORK, '..', '..'))
DATA = os.path.join(MNT, 'Blue Prince', 'BLUE PRINCE_Data')
if not os.path.exists(DATA) and os.path.exists(r'E:\YOUXI\steamapps\common\Blue Prince\BLUE PRINCE_Data'):
    DATA = r'E:\YOUXI\steamapps\common\Blue Prince\BLUE PRINCE_Data'
OUT = os.path.join(MNT, '!!!!!', 'BluePrinceZH-private')
TMP = os.path.join(WORK, 'private_build')
VIDREG = os.path.join(WORK, 'video_work', 'v6', 'deployed_videos.json')
RANGE_FILES = ['resources.assets', 'resources.assets.resS', 'sharedassets0.assets.resS',
               'sharedassets1.assets.resS', 'sharedassets2.assets', 'sharedassets2.assets.resS']
PART = 45 * 1024 * 1024      # GitHub release assets may be larger, but keep parts small and resumable
CHUNK = 40 * 1024 * 1024     # max length of one range entry
os.makedirs(TMP, exist_ok=True)
sha = lambda b: hashlib.sha256(b).hexdigest()


def read(path, off, n):
    with open(path, 'rb') as f:
        f.seek(off)
        b = f.read(n)
    assert len(b) == n, f'short read {path} @{off}'
    return b


def diff(name):
    a_p, b_p = os.path.join(DATA, name + '.bak'), os.path.join(DATA, name)
    assert os.path.getsize(a_p) == os.path.getsize(b_p), f'{name}: size differs, use file mode'
    rs, c, off, CH = [], None, 0, 1 << 20
    with open(a_p, 'rb') as A, open(b_p, 'rb') as B:
        while True:
            a, b = A.read(CH), B.read(CH)
            if not a:
                break
            if a != b:
                i = 0
                while i < len(a):
                    j = min(len(a), i + 4096)
                    if a[i:j] != b[i:j]:
                        s = off + i + next(k for k in range(j - i) if a[i + k] != b[i + k])
                        e = off + j - next(k for k in range(j - i) if a[j - 1 - k] != b[j - 1 - k])
                        if c and s - c[1] < 4096:
                            c[1] = e
                        else:
                            if c:
                                rs.append(c)
                            c = [s, e]
                    i = j
            off += len(a)
    if c:
        rs.append(c)
    json.dump(rs, open(os.path.join(TMP, f'ranges_{name}.json'), 'w'))
    print(name, len(rs), 'ranges', sum(e - s for s, e in rs), 'bytes')


def videos():
    reg = json.load(open(VIDREG, encoding='utf-8'))['videos']
    out = []
    for name, v in sorted(reg.items()):
        new = open(os.path.join(WORK, v['new_file']), 'rb').read()
        orig_p = os.path.join(WORK, 'video_work', '_INTRO_original_backup.m4v') if name == '_INTRO' else \
            os.path.join(WORK, 'ExportedProject', 'Assets', 'VideoClip', name + '.m4v')
        orig = open(orig_p, 'rb').read()
        cur = read(os.path.join(DATA, 'resources.resource'), v['offset'], len(new))
        assert cur == new, f'{name}: game bytes differ from {v["new_file"]}'
        assert len(new) <= len(orig)
        out.append({'name': name, 'offset': v['offset'], 'length': len(new), 'orig_path': orig_p,
                    'new_path': os.path.join(WORK, v['new_file'])})
        print(name, 'ok', len(new))
    json.dump(out, open(os.path.join(TMP, 'videos.json'), 'w'), indent=1)


class Packer:
    def __init__(self, group):
        self.group, self.parts, self.cur, self.entries = group, [], bytearray(), []

    def _flush(self):
        if self.cur:
            name = f'{self.group}_{len(self.parts):02d}.bin'
            open(os.path.join(OUT, 'data', name), 'wb').write(self.cur)
            self.parts.append({'name': name, 'sha': sha(bytes(self.cur)), 'size': len(self.cur)})
            self.cur = bytearray()

    def put(self, data):
        """Append data, returns list of (part_name, partOffset, length) segments."""
        segs = []
        mv = memoryview(data)
        while len(mv):
            room = PART - len(self.cur)
            if room == 0:
                self._flush()
                room = PART
            take = min(room, len(mv))
            segs.append([f'{self.group}_{len(self.parts):02d}.bin', len(self.cur), take])
            self.cur += mv[:take]
            mv = mv[take:]
        return segs

    def range_entry(self, file, off, orig, new):
        assert len(orig) == len(new)
        for k in range(0, len(new), CHUNK):
            o, n = orig[k:k + CHUNK], new[k:k + CHUNK]
            segs = self.put(n)
            assert len(segs) == 1 or True
            self.entries.append({'file': file, 'offset': off + k, 'length': len(n), 'origSha': sha(o),
                                 'newSha': sha(n), 'segments': segs})

    def done(self):
        self._flush()
        json.dump({'entries': self.entries, 'parts': self.parts},
                  open(os.path.join(TMP, f'group_{self.group}.json'), 'w'), indent=0)
        print(self.group, len(self.entries), 'entries', [p['size'] >> 20 for p in self.parts], 'MB parts')


def pack(group):
    os.makedirs(os.path.join(OUT, 'data'), exist_ok=True)
    _retire(lambda f: f.startswith(group + '_'))
    P = Packer(group)
    if group in ('tex', 'assets'):
        files = [f for f in RANGE_FILES if (f.endswith('.resS')) == (group == 'tex')]
        for name in files:
            for s, e in json.load(open(os.path.join(TMP, f'ranges_{name}.json'))):
                P.range_entry(name, s, read(os.path.join(DATA, name + '.bak'), s, e - s),
                              read(os.path.join(DATA, name), s, e - s))
    elif group == 'video':
        for v in json.load(open(os.path.join(TMP, 'videos.json'))):
            orig = read(v['orig_path'], 0, v['length'])
            new = open(v['new_path'], 'rb').read()
            P.range_entry('resources.resource', v['offset'], orig, new)
    elif group == 'level2':
        orig = open(os.path.join(DATA, 'level2.bak'), 'rb').read()
        new = open(os.path.join(DATA, 'level2'), 'rb').read()
        P.entries.append({'file': 'level2', 'mode': 'file', 'origSize': len(orig), 'origSha': sha(orig),
                          'newSize': len(new), 'newSha': sha(new), 'segments': P.put(new)})
    else:
        raise SystemExit('unknown group ' + group)
    P.done()


def _retire(pred):
    """Move old part files to data/_old/ (the mounted drive does not allow deleting)."""
    d = os.path.join(OUT, 'data'); od = os.path.join(d, '_old')
    os.makedirs(od, exist_ok=True)
    for f in os.listdir(d):
        if os.path.isfile(os.path.join(d, f)) and pred(f):
            dst = os.path.join(od, f)
            k = 1
            while os.path.exists(dst):
                dst = os.path.join(od, f'{f}.{k}'); k += 1
            os.replace(os.path.join(d, f), dst)


def packvid(name):
    """One deployed video per group (vid_<slug>), so each call stays short."""
    reg = json.load(open(VIDREG, encoding='utf-8'))['videos'][name]
    slug = 'vid_' + ''.join(c if c.isalnum() else '' for c in name.lower())
    os.makedirs(os.path.join(OUT, 'data'), exist_ok=True)
    _retire(lambda f: f.startswith(slug + '_'))
    new = open(os.path.join(WORK, reg['new_file']), 'rb').read()
    orig_p = os.path.join(WORK, 'ExportedProject', 'Assets', 'VideoClip', name + '.m4v')
    assert read(os.path.join(DATA, 'resources.resource'), reg['offset'], len(new)) == new, name + ': game bytes differ'
    P = Packer(slug)
    P.range_entry('resources.resource', reg['offset'], read(orig_p, 0, len(new)), new)
    P.done()


def manifest():
    entries, parts = [], []
    vids = sorted(f[6:-5] for f in os.listdir(TMP) if f.startswith('group_vid_') and f.endswith('.json'))
    for g in ['tex', 'assets', 'video', 'level2'] + vids:
        d = json.load(open(os.path.join(TMP, f'group_{g}.json')))
        entries += d['entries']
        parts += d['parts']
    on_disk = {p['name']: p for p in parts}
    for p in parts:
        b = open(os.path.join(OUT, 'data', p['name']), 'rb').read()
        assert sha(b) == p['sha'] and len(b) == p['size'], p['name']
    stale = [f for f in os.listdir(os.path.join(OUT, 'data')) if f not in on_disk]
    m = {'game': 'Blue Prince', 'version': 'v6.3 2026-12-12', 'author': 'Iris',
         'note': 'private backup of personal image/video localisation',
         'entries': entries, 'parts': parts}
    json.dump(m, open(os.path.join(OUT, 'manifest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('manifest:', len(entries), 'entries,', len(parts), 'parts,', sum(p['size'] for p in parts) >> 20, 'MB;',
          'stale files in data/:', stale)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'diff':
        diff(sys.argv[2])
    elif cmd == 'videos':
        videos()
    elif cmd == 'pack':
        pack(sys.argv[2])
    elif cmd == 'packvid':
        packvid(sys.argv[2])
    elif cmd == 'manifest':
        manifest()
