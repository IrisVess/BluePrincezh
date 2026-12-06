# Title layout v3: Chinese fills the English title block (all lines), per-title geometry from the scene.
import sys,os,json,re,struct
sys.path.insert(0,'.')
from sfile import SFile,rebuild,replace_text
from yscene import YScene
from geom import part_info,rel
src=open('title_batch.py',encoding='utf-8').read()
exec(src[src.index('MAN={'):src.index('TITLE=')])
TITLE=re.compile(r"^(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{1,14}(?:</color>)?(?:(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{0,14}(?:</color>)?)*$")
FM=json.load(open('align/font_metrics.json'))['VersicaSerif SDF darkoutline']
PT=FM['pointSize']; ASC=FM['ascent']/PT; CAPH=0.708
ZH_INK=0.90; ZH_BOT=0.10; ZH_ADV=1.0; GAP=0.15
SPLIT={'升级磁盘':'升级|磁盘','皇家权杖':'皇家|权杖','象牙骰子':'象牙|骰子','断裂的拉杆':'断裂的|拉杆','幸运兔脚':'幸运|兔脚',
'金属探测器':'金属|探测器','零用钱代币':'零用钱|代币','通电电磁铁':'通电|电磁铁','幸运钱包':'幸运|钱包','撬锁扩音器':'撬锁|扩音器',
'翡翠手镯':'翡翠|手镯','月亮吊坠':'月亮|吊坠','绘图圆规':'绘图|圆规','艾瑞斯之钥':'艾瑞斯|之钥','骑士盾牌':'骑士|盾牌',
'霍利山金库':'霍利山|金库','奖杯之奖杯':'奖杯之|奖杯','诅咒人偶':'诅咒|人偶','优惠券册':'优惠券|册','8 号钥匙':'8 号|钥匙'}
def split2(z):
    if z in SPLIT: return SPLIT[z].split('|')
    for suf in ('钥匙','奖杯'):
        if z.endswith(suf) and len(z)>=4 and not z.startswith('8'): return [z[:-2],suf]
    return None
def adv(c): return FM['adv'].get(str(ord(c)),FM['adv'].get(str(ord('E'))))/PT
def width(txt,S,cs):
    t=re.sub(r'<[^>]+>','',txt.strip('"\'')); return sum(adv(c) for c in t)*S + cs*0.01*S*max(len(t)-1,0)
def extents(i,txt,S):
    """English text ink extents in its own frame (size units, origin = pivot)"""
    w=i['size'][0]*10; h=i['size'][1]*10; px,py=i['pivot']; ml,mt,mr,mb=[m*10 for m in i['margin']]
    L=-px*w+ml; R=(1-px)*w-mr; T=(1-py)*h-mt; W=width(txt,S,i['cs'])
    if i['h']==1: x0=L
    elif i['h']==4: x0=R-W
    elif i['h']==2: x0=(L+R)/2-W/2
    else: raise ValueError('halign %d'%i['h'])
    if i['v']!=256: raise ValueError('valign %d'%i['v'])
    base=T-ASC*S; return x0,x0+W,base,base+CAPH*S
Y=YScene('../ExportedProject/Assets/Mount Holly Estate.unity')
G=json.load(open('title_groups.json'))
D=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/')
S=SFile(D+'level2.bak')
changes={}; report=[]; log=[]
for g in G:
    name=g['name']; zh=g['zh'] or (MAN.get(name) if not name.startswith('PR<') else '棱镜钥匙')
    if name.startswith('CURSED EFFIGY'): zh='诅咒人偶'
    zh=(zh or '').strip()
    if not zh: report.append(('SKIP',name)); continue
    ps=[p for p in g['parts'] if TITLE.match(p[2].strip('"\'').replace(' ',''))]
    if not ps: report.append(('SKIP',name)); continue
    mainp=None
    for k,p in enumerate(ps):
        if p[0].startswith('Item Name') and k>0 and ps[k-1][0].startswith('First Letter'): mainp=p; break
    if mainp is None: mainp=next((p for p in ps if p[0].startswith('Item Name')),ps[0])
    try:
        mi=part_info(Y,mainp[1]); Sm=mainp[3]
        if mi['auto']: raise ValueError('autosize')
        ls=float(re.search(r'\n  m_lineSpacing: ([-\d.eE]+)',Y.blk(mainp[1])[1]).group(1)); pg=float(re.search(r'\n  m_paragraphSpacing: ([-\d.eE]+)',Y.blk(mainp[1])[1]).group(1))
        parts=[]
        for p in ps:
            i=part_info(Y,p[1])
            if max(abs(i['rot']-mi['rot']).ravel())>1e-3: report.append(('ROTSKIP',name,p[0])); continue
            k=i['scale'][0]/mi['scale'][0]; o=rel(mi,i)
            x0,x1,bb,tt=extents(i,p[2],p[3])
            parts.append(dict(cap=p[0].startswith('First Letter'),L=o[0]+k*x0,R=o[0]+k*x1,B=o[1]+k*bb,T=o[1]+k*tt,cap_h=CAPH*p[3]*k))
        # words -> lines (by baseline of the word's first part)
        words=[]
        for q in parts:
            if q['cap'] or not words: words.append([q])
            else: words[-1].append(q)
        elines=[]
        for w in words:
            b0=w[0]['B']
            for ln in elines:
                if abs(ln['b0']-b0)<4: ln['parts']+=w; break
            else: elines.append(dict(b0=b0,parts=list(w)))
        for ln in elines:
            P=ln['parts']; ln['L']=min(q['L'] for q in P); ln['R']=max(q['R'] for q in P)
            ln['B']=min(q['B'] for q in P); ln['T']=max(q['T'] for q in P)
            rest=[q['cap_h'] for q in P if not q['cap']] or [q['cap_h'] for q in P]
            ln['rest']=max(rest)
        elines.sort(key=lambda l:-l['b0'])          # top to bottom
        w_=mi['size'][0]*10; h_=mi['size'][1]*10; px,py=mi['pivot']; ml,mt,mr,mb=[x*10 for x in mi['margin']]
        aL=-px*w_+ml; aR=(1-px)*w_-mr; AW=aR-aL-1.0     # main text area (wrapping width)
        cs=mi['cs']*0.01*Sm
        def lw(t,Sz): return len(t)*ZH_ADV*Sz+cs*(len(t)-1)
        Ht=1.1*max(l['rest'] for l in elines)          # target CJK ink height: a bit taller than the small capitals
        S1=Ht/ZH_INK
        cand=[[zh]]
        sp=split2(zh)
        if sp and len(elines)>=2: cand.append(sp)
        best=None
        for lines in cand:
            n=max(len(t) for t in lines); Sz=min(S1,(AW+(-cs)*(n-1))/(n*ZH_ADV))
            score=Sz*(1.0 if len(lines)==1 else 0.93)
            if best is None or score>best[0]: best=(score,Sz,lines)
        _,Sz,lines=best; m=len(lines)
        if m==1:
            blk=dict(L=min(l['L'] for l in elines),R=max(l['R'] for l in elines),B=min(l['B'] for l in elines),T=max(l['T'] for l in elines))
            slots=[blk]
        else:
            slots=elines[-m:]
        segs=[]; bases=[]
        for t,sl in zip(lines,slots):
            wz=lw(t,Sz); x=(sl['L']+sl['R'])/2-wz/2; x=max(aL,min(x,aR-1.0-wz))
            zb=(sl['B']+sl['T'])/2-ZH_INK*Sz/2+ZH_BOT*Sz
            bases.append(zb); segs.append((x,t))
        mid=(0.5-py)*h_
        voff=bases[0]-mid
        txt=''
        for k2,(x,t) in enumerate(segs):
            if k2: txt+='<line-height=%.2f>\n'%((bases[k2-1]-bases[k2])-(ls+pg)*Sm/100)
            txt+='<space=%.2f>%s'%(x-aL,t)
        new='<voffset=%.2f><size=%d%%>'%(voff,round(Sz/Sm*100))+txt+'</size></voffset>'
        H=max(l['T'] for l in elines)-min(l['B'] for l in elines); W=AW; capmax=Ht
        log.append((name,'|'.join(lines),round(Sz,2),round(H,1),round(W,1),round(capmax,1),new))
    except Exception as ex:
        report.append(('GEOM',name,str(ex))); continue
    raw0=lambda t: t[1:-1] if len(t)>1 and t[0]==t[-1] and t[0] in '"\'' else t
    for nm,pid,txt,size in ps:
        if pid in changes: continue
        raw=raw0(txt)
        try:
            if pid==mainp[1]:
                b=bytearray(replace_text(S,pid,raw,new))
                pat=struct.pack('<iii',mi['h'],mi['v'],65535); idx=[i for i in range(0,len(b)-11,4) if b[i:i+12]==pat]
                if len(idx)!=1: raise ValueError('align pattern %d'%len(idx))
                b[idx[0]:idx[0]+12]=struct.pack('<iii',1,2048,65535)
                wp=idx[0]+36
                if struct.unpack('<i',b[wp:wp+4])[0]!=1 or abs(struct.unpack('<f',b[wp+4:wp+8])[0]-0.4)>1e-3: raise ValueError('wrap field not found')
                b[wp:wp+4]=struct.pack('<i',0); changes[pid]=bytes(b)
            else: changes[pid]=replace_text(S,pid,raw,'')
        except Exception as ex: report.append(('ERR',name,nm,repr(raw),str(ex)))
for pid in (318618,318994,318665,317137,316502,316825):
    try: changes[pid]=replace_text(S,pid,'KEYS','钥匙')
    except Exception as ex: report.append(('ERRKEY',pid,str(ex)))

# ---- house prerequisite fragments (built at runtime by PlayMaker; patched in place) ----
FRAG=json.load(open('frag_zh.json',encoding='utf-8'))
import mmap
for en,zh in FRAG.items():
    pat=struct.pack('<I',len(en.encode()))+en.encode(); hits=0; i=S.data_off
    while True:
        i=S.d.find(pat,i)
        if i<0: break
        o=S.find_obj(i); i+=1
        if o is None or (i-1-S.data_off-o[1])%4: continue
        cur=changes.get(o[0])
        if cur is not None:
            b=bytearray(cur); ob=en.encode(); p=struct.pack('<I',len(ob))+ob
            idx=[k for k in range(0,len(b)-len(p)+1,4) if b[k:k+len(p)]==p]
            if len(idx)!=1: report.append(('ERRFRAG',en,len(idx))); continue
            k=idx[0]; endo=k+4+len(ob); endo=(endo+3)//4*4; nb=zh.encode(); rep=struct.pack('<I',len(nb))+nb; rep+=b'\x00'*((-len(rep))%4)
            changes[o[0]]=bytes(b[:k])+rep+bytes(b[endo:])
        else:
            try: changes[o[0]]=replace_text(S,o[0],en,zh)
            except Exception as ex: report.append(('ERRFRAG',en,str(ex))); continue
        hits+=1
    print('frag',hits,repr(en[:40]))
    if hits==0: report.append(('ERRFRAG-NOHIT',en))
print('groups',len(G),'objects',len(changes),'problems',len(report))
for r in report: print(*r)
for l in log[:400]: print(*l[:6])
json.dump(log,open('title_layout_log.json','w'),ensure_ascii=False,indent=0)
nb=rebuild(S,changes); open('/tmp/level2.new','wb').write(nb)
T2=SFile('/tmp/level2.new'); bad=0
for a,b in zip(S.objs,T2.objs):
    want=changes.get(a[0]) or S.data(a)
    if a[0]!=b[0] or T2.data(b)!=want: bad+=1
print('verify: objects',len(T2.objs),len(S.objs),'mismatches',bad)
if bad==0 and not [r for r in report if r[0].startswith('ERR')] and len(sys.argv)>1 and sys.argv[1]=='write':
    open(D+'level2','wb').write(nb); print('written level2')
