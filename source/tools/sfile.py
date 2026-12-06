"""Minimal Unity SerializedFile (v22, no type tree) reader/writer for resizing object data."""
import struct
class SFile:
    def __init__(s,path):
        s.d=bytearray(open(path,'rb').read()); d=s.d
        s.meta_size=struct.unpack('>I',d[0x14:0x18])[0]; s.file_size=struct.unpack('>Q',d[0x18:0x20])[0]; s.data_off=struct.unpack('>Q',d[0x20:0x28])[0]
        assert d[0x28]==0 and struct.unpack('>I',d[8:12])[0]==22
        p=0x30
        e=d.index(0,p); s.ver=d[p:e].decode(); p=e+1
        p+=4; tt=d[p]; p+=1; assert tt==0
        n=struct.unpack('<i',d[p:p+4])[0]; p+=4
        s.types=[]
        for _ in range(n):
            cid,stripped,sidx=struct.unpack('<iBh',d[p:p+7]); p+=7
            if cid==114: p+=16
            p+=16; s.types.append(cid)
        cnt=struct.unpack('<i',d[p:p+4])[0]; p+=4
        s.objs=[]
        for _ in range(cnt):
            p=(p+3)&~3
            pid,start,size,tidx=struct.unpack('<qqIi',d[p:p+24]); s.objs.append([pid,start,size,tidx,p]); p+=24
        s.after_objs=p
    def cls(s,o): return s.types[o[3]]
    def data(s,o): a=s.data_off+o[1]; return bytes(s.d[a:a+o[2]])
    def find_obj(s,file_off):
        r=file_off-s.data_off
        for o in s.objs:
            if o[1]<=r<o[1]+o[2]: return o

def align(x,a): return (x+a-1)//a*a

def rebuild(S,newdata):
    """newdata: {pathID: bytes}. Returns new file bytes; layout rule: objects in original order,
    each start aligned to 8 after previous end (verified against the original)."""
    objs=sorted(S.objs,key=lambda o:o[1])
    meta=bytearray(S.d[:S.data_off]); out=bytearray(); 
    pos=0; table={}
    for o in objs:
        b=newdata.get(o[0]) or S.data(o)
        if pos: pos=align(pos,16)
        if len(out)<pos: out+=b'\x00'*(pos-len(out))
        table[o[0]]=(pos,len(b)); out+=b; pos+=len(b)
    tail=S.file_size-(S.data_off+objs[-1][1]+objs[-1][2])
    out+=b'\x00'*tail
    for o in S.objs:
        st,sz=table[o[0]]; p=o[4]
        struct.pack_into('<qqI',meta,p,o[0],st,sz)
    struct.pack_into('>Q',meta,0x18,S.data_off+len(out))
    return bytes(meta)+bytes(out)

def replace_text(S,pid,old,new):
    o=[x for x in S.objs if x[0]==pid][0]; b=bytearray(S.data(o))
    ob=old.encode('utf-8'); nb=new.encode('utf-8')
    pat=struct.pack('<I',len(ob))+ob
    idx=[i for i in range(len(b)-len(pat)+1) if b[i:i+len(pat)]==pat and i%4==0]
    if len(idx)!=1: raise ValueError('pid %d: %d matches for %r'%(pid,len(idx),old))
    i=idx[0]; end_old=align(i+4+len(ob),4)
    assert all(x==0 for x in b[i+4+len(ob):end_old]), 'non-zero padding'
    rep=struct.pack('<I',len(nb))+nb; rep+=b'\x00'*(align(len(rep),4)-len(rep))
    return bytes(b[:i])+rep+bytes(b[end_old:])
