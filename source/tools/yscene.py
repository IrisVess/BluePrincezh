import re,mmap
class YScene:
    def __init__(s,path):
        f=open(path,'rb'); s.d=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ); s.pos={}
        for m in re.finditer(rb'\n--- !u!(\d+) &(-?\d+)',s.d): s.pos[int(m.group(2))]=(int(m.group(1)),m.start()+1)
    def blk(s,i):
        t,a=s.pos[i]; e=s.d.find(b'\n--- !u!',a+5); return t,s.d[a:e if e>0 else a+50000].decode('utf-8','replace')
    def go_name(s,go):
        m=re.search(r'\n  m_Name: ([^\n]*)',s.blk(go)[1]); return m.group(1) if m else ''
    def comps(s,go): return [int(x) for x in re.findall(r'component: \{fileID: (-?\d+)\}',s.blk(go)[1])]
    def transform(s,go):
        for c in s.comps(go):
            if s.pos.get(c,(0,))[0] in (4,224): return c
    def children(s,go):
        tr=s.transform(go); b=s.blk(tr)[1]
        m=re.search(r'm_Children:\n((?:  - \{fileID: -?\d+\}\n)*)',b+'\n')
        out=[]
        for cid in re.findall(r'fileID: (-?\d+)',m.group(1) if m else ''):
            gm=re.search(r'm_GameObject: \{fileID: (-?\d+)\}',s.blk(int(cid))[1]); out.append(int(gm.group(1)))
        return out
    def tmp_text(s,go):
        for c in s.comps(go):
            if s.pos.get(c,(0,))[0]==114:
                b=s.blk(c)[1]
                if '\n  m_text: ' in b:
                    t=re.search(r'\n  m_text: ([^\n]*)',b).group(1)
                    fs=re.search(r'\n  m_fontSize: ([^\n]*)',b); fa=re.search(r'm_fontAsset: \{fileID: -?\d+, guid: ([0-9a-f]+)',b)
                    return c,t,float(fs.group(1)) if fs else None
        return None
    def find_go(s,name):
        out=[]
        for m in re.finditer(rb'\n  m_Name: '+re.escape(name.encode())+rb'\n',s.d):
            a=s.d.rfind(b'\n--- !u!1 &',0,m.start()); out.append(int(re.match(rb'\n--- !u!1 &(-?\d+)',s.d[a:a+40]).group(1)))
        return out
    def walk(s,go,depth=0,path=''):
        r=[]; nm=s.go_name(go); p=path+'/'+nm
        t=s.tmp_text(go)
        if t: r.append((p,t[0],t[1],t[2]))
        for ch in s.children(go): r+=s.walk(ch,depth+1,p)
        return r
