# Per-title layout: Chinese occupies the English title's first-line box.
import sys,os,json,re,struct
sys.path.insert(0,'.')
from sfile import SFile,rebuild,replace_text
from yscene import YScene
exec(open('title_batch.py',encoding='utf-8').read().split("TITLE=")[0].split("G=json.load")[1].split('\n',1)[1])  # MAN dict
TITLE=re.compile(r"^(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{1,14}(?:</color>)?(?:(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{0,14}(?:</color>)?)*$")
FM=json.load(open('align/font_metrics.json'))['VersicaSerif SDF darkoutline']
PT=FM['pointSize']; ASC=FM['ascent']/PT; CAPH=0.708
ZH_INK=0.98; ZH_BOT=0.10; ZH_ADV=1.0
G=json.load(open('title_groups.json'))
Y=YScene('../ExportedProject/Assets/Mount Holly Estate.unity')
def num(s,k):
    m=re.search(r'\n  '+k+r': \{x: ([-\d.eE]+), y: ([-\d.eE]+)',s); return float(m.group(1)),float(m.group(2))
def tinfo(pid):
    b=Y.blk(pid)[1]; go=int(re.search(r'm_GameObject: \{fileID: (-?\d+)\}',b).group(1))
    tb=Y.blk(Y.transform(go))[1]
    g=lambda k:float(re.search(r'\n  '+k+r': ([-\d.eE]+)',b).group(1))
    mg=re.search(r'\n  m_margin: \{x: ([-\d.eE]+), y: ([-\d.eE]+), z: ([-\d.eE]+), w: ([-\d.eE]+)\}',b)
    par=re.search(r'm_Father: \{fileID: (-?\d+)\}',tb).group(1)
    return dict(pos=num(tb,'m_AnchoredPosition'),size=num(tb,'m_SizeDelta'),scale=num(tb,'m_LocalScale')[0],
        h=int(g('m_HorizontalAlignment')),v=int(g('m_VerticalAlignment')),cs=g('m_characterSpacing'),
        margin=tuple(float(x) for x in mg.groups()) if mg else (0,0,0,0),parent=par,auto=int(g('m_enableAutoSizing')))
def adv(c): return FM['adv'].get(str(ord(c)),FM['adv'].get(str(ord('E'))))/PT
def width(txt,S,cs): 
    t=txt.strip('"\''); return sum(adv(c) for c in t)*S + cs*0.01*S*max(len(t)-1,0)
D=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/')
S=SFile(D+'level2.bak')
changes={}; report=[]; skipped=[]; log=[]
for g in G:
    name=g['name']; zh=g['zh'] or (MAN.get(name) if not name.startswith('PR<') else '棱镜钥匙')
    if name.startswith('CURSED EFFIGY'): zh='诅咒人偶'
    if not zh: skipped.append(name); continue
    ps=[p for p in g['parts'] if TITLE.match(p[2].strip('"\'').replace(' ',''))]
    if not ps: skipped.append(name); continue
    cap=None; mainp=None
    for k,p in enumerate(ps):
        if p[0].startswith('Item Name') and k>0 and ps[k-1][0].startswith('First Letter'):
            mainp=p; cap=ps[k-1]; break
    if mainp is None: mainp=next((p for p in ps if p[0].startswith('Item Name')),ps[0])
    mi=tinfo(mainp[1]); Sm=mainp[3]; u=0.1*mi['scale']          # parent units per size unit
    if mi['auto']: report.append(('AUTO',name)); continue
    Wm=width(mainp[2],Sm,mi['cs'])
    # main box: right-aligned? compute text left/right relative to main box right edge (size units)
    boxW=mi['size'][0]*10
    if mi['h']==4: m_left,m_right=-Wm,0.0
    elif mi['h']==1: m_left,m_right=-boxW,-boxW+Wm
    else: m_left,m_right=-boxW/2-Wm/2,-boxW/2+Wm/2
    top_m=0.0; base_m=-ASC*Sm; capTop_m=base_m+CAPH*Sm
    left,right,bot,topk=m_left,m_right,base_m,capTop_m
    if cap:
        ci=tinfo(cap[1]); Sc=cap[3]
        if ci['parent']!=mi['parent'] or abs(ci['scale']-mi['scale'])>1e-4 or ci['h']!=mi['h'] or ci['size']!=mi['size']:
            report.append(('GEOM',name)); continue
        dx=(ci['pos'][0]-mi['pos'][0])/u; dy=(ci['pos'][1]-mi['pos'][1])/u
        Wc=width(cap[2],Sc,0)
        c_right=dx if mi['h']==4 else None
        if c_right is None: report.append(('HALIGN',name,mi['h'])); continue
        c_left=c_right-Wc; c_base=dy-ASC*Sc; c_top=c_base+CAPH*Sc
        left=min(left,c_left); right=max(right,c_right); bot=min(bot,c_base); topk=max(topk,c_top)
    Hext=topk-bot; Wext=right-left
    n=len(zh)
    Sz=Hext/ZH_INK
    Wmax=max(Wext, max(width(p[2],p[3],0) for p in ps if p[0].startswith('Item Name'))+0)  # allow widest word
    if n*ZH_ADV*Sz>Wmax: Sz=Wmax/(n*ZH_ADV)
    Wz=n*ZH_ADV*Sz
    # vertical: Baseline alignment -> baseline at box middle
    mid=-(mi['size'][1]*10)/2 - (mi['margin'][1]-mi['margin'][3])*10/2
    zb=bot+ZH_BOT*Sz + (Hext-ZH_INK*Sz)/2            # center vertically in the title box
    voff=(zb-mid)/Sz
    # horizontal: Left alignment -> text starts at box left (+margin)
    zl=left+(Wext-Wz)/2 if Wz<=Wext else left
    lead=(zl-(-boxW+mi['margin'][0]*10))/Sm
    new='<space=%.3fem><size=%d%%><voffset=%.3fem>%s</voffset></size>'%(lead,round(Sz/Sm*100),voff,zh)
    log.append((name,zh,round(Sz,2),round(Sz/Sm*100),round(Hext,2),round(Wext,1),round(Wz,1),round(voff,3),round(lead,2)))
    raw0=lambda t: t[1:-1] if len(t)>1 and t[0]==t[-1] and t[0] in '"\'' else t
    for nm,pid,txt,size in ps:
        if pid in changes: continue
        raw=raw0(txt)
        try:
            if pid==mainp[1]:
                b=bytearray(replace_text(S,pid,raw,new))
                pat=struct.pack('<iii',mi['h'],mi['v'],65535); idx=[i for i in range(0,len(b)-11,4) if b[i:i+12]==pat]
                if len(idx)!=1: raise ValueError('align pattern %d'%len(idx))
                b[idx[0]:idx[0]+12]=struct.pack('<iii',1,2048,65535); changes[pid]=bytes(b)
            else: changes[pid]=replace_text(S,pid,raw,'')
        except Exception as ex: report.append(('ERR',name,nm,repr(raw),str(ex)))
for pid in (318618,318994,318665,317137,316502,316825):
    try: changes[pid]=replace_text(S,pid,'KEYS','钥匙')
    except Exception as ex: report.append(('ERRKEY',pid,str(ex)))
print('groups',len(G),'objects',len(changes),'problems',len(report),'skipped',len(skipped))
for r in report: print(*r)
for l in log: print(*l)
json.dump(log,open('title_layout_log.json','w'),ensure_ascii=False)
nb=rebuild(S,changes); open('/tmp/level2.new','wb').write(nb)
T=SFile('/tmp/level2.new'); bad=0
for a,b in zip(S.objs,T.objs):
    want=changes.get(a[0]) or S.data(a)
    if a[0]!=b[0] or T.data(b)!=want: bad+=1
print('verify: objects',len(T.objs),len(S.objs),'mismatches',bad)
if bad==0 and not [r for r in report if r[0].startswith('ERR')] and len(sys.argv)>1 and sys.argv[1]=='write':
    open(D+'level2','wb').write(nb); print('written level2')
