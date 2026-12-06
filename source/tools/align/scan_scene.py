import re,json,mmap,sys,os,glob
# map font asset guid -> name
g2n={}
for m in glob.glob('MonoBehaviour/*.asset.meta'):
    t=open(m,encoding='utf-8',errors='replace').read(400)
    mm=re.search(r'guid: ([0-9a-f]{32})',t)
    if mm: g2n[mm.group(1)]=os.path.basename(m)[:-11]
out=[]
for scene in sys.argv[1:]:
    f=open(scene,'rb'); d=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
    for m in re.finditer(rb'\n  m_text: ',d):
        s=m.start(); e=d.find(b'\n--- !u!',s); blk=d[s:e if e>0 else s+20000].decode('utf-8','replace')
        def gv(k,cast=float):
            r=re.search(r'\n  '+k+r': ([^\n]*)',blk); return cast(r.group(1)) if r else None
        txt=blk[len('\n  m_text: '):]
        # m_text is a YAML scalar possibly quoted / multi-line; take until next top-level key
        txt=re.split(r'\n  m_[A-Za-z]+:',txt,1)[0]
        fa=re.search(r'm_fontAsset: \{fileID: \d+, guid: ([0-9a-f]{32})',blk)
        out.append({'text':txt,'font':g2n.get(fa.group(1)) if fa else None,'size':gv('m_fontSize'),'cs':gv('m_characterSpacing'),'ws':gv('m_wordSpacing'),'ls':gv('m_lineSpacing'),'align':gv('m_HorizontalAlignment',int),'wrap':gv('m_enableWordWrapping',int),'scene':os.path.basename(scene)})
json.dump(out,open(os.path.expanduser('~/mnt/!!!!!/tools/align/tmp_texts.json'),'w'),ensure_ascii=False)
print(len(out))
