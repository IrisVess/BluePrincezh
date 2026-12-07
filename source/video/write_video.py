"""Write one localized VideoClip into BLUE PRINCE_Data in place and patch its size field.
usage: python3 write_video.py <name> <offset> <orig_size> <size_field_pos> <new_file>"""
import sys, os, struct, hashlib
name, off, osz, sfp, newf = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
D = os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data')
new = open(newf, 'rb').read()
assert len(new) <= osz, 'new video larger than original slot'
with open(os.path.join(D, 'resources.assets'), 'r+b') as a:
    a.seek(sfp - 8); cur_off, cur_sz = struct.unpack('<QQ', a.read(16))
    assert cur_off == off and cur_sz in (osz, len(new)), (cur_off, cur_sz)
with open(os.path.join(D, 'resources.resource'), 'r+b') as r:
    r.seek(off); r.write(new); r.flush(); os.fsync(r.fileno())
    r.seek(off); back = r.read(len(new))
assert hashlib.md5(back).hexdigest() == hashlib.md5(new).hexdigest(), 'readback mismatch'
with open(os.path.join(D, 'resources.assets'), 'r+b') as a:
    a.seek(sfp); a.write(struct.pack('<Q', len(new)))
    a.seek(sfp - 8); print(name, 'written', struct.unpack('<QQ', a.read(16)), hashlib.md5(new).hexdigest())
