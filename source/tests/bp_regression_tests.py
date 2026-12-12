#!/usr/bin/env python3
"""Blue Prince 汉化回归测试：每个测试对应一类用户实际报过的 bug（见 经验总结.md / 交接说明_v4.md / neon_回报_v5.md）。
只读检查，不修改任何文件。任何 FAIL -> 退出码 1，不要部署。
用法: python3 bp_regression_tests.py [game_ja.tsv]   报告写到 tests/report.md
例外清单: tests/allow.json  {"T02": ["<key>", ...], ...}  只放人工核对过、确认无害的条目。"""
import os,re,sys,json,hashlib,collections
HERE=os.path.dirname(os.path.abspath(__file__))
MNT=os.path.abspath(os.path.join(HERE,'..','..','..'))            # .../mnt
GAME=os.path.join(MNT,'Blue Prince')
if not os.path.exists(GAME) and os.path.exists(r'E:\YOUXI\steamapps\common\Blue Prince'):
    GAME=r'E:\YOUXI\steamapps\common\Blue Prince'
TSV=sys.argv[1] if len(sys.argv)>1 else os.path.join(GAME,'BepInEx','BluePrinceJP','game_ja.tsv')
COPIES=[os.path.join(GAME,'BepInEx','BluePrinceJP','game_ja.tsv'),
        os.path.join(MNT,'!!!!!','BluePrinceZH','BepInEx','BluePrinceJP','game_ja.tsv'),
        os.path.join(MNT,'!!!!!','BluePrinceZH-private','game_files','BepInEx','BluePrinceJP','game_ja.tsv')]
ALLOW=json.load(open(os.path.join(HERE,'allow.json'),encoding='utf-8')) if os.path.exists(os.path.join(HERE,'allow.json')) else {}
T=collections.OrderedDict()
for l in open(TSV,encoding='utf-8'):
    l=l.rstrip('\n')
    if l and not l.startswith('#') and '\t' in l:
        k,v=l.split('\t',1); T[k]=v
SC=json.load(open(os.path.join(HERE,'scene_texts.json'),encoding='utf-8'))
def esc(s): return s.replace('\r','\\r').replace('\n','\\n')
BYKEY=collections.defaultdict(list)
for r in SC: BYKEY[r['text'].replace('\n','\\n')].append(r)
RES=[]
def test(tid,title,severity='FAIL'):
    def deco(fn):
        r=fn()
        if isinstance(r,str) and r.startswith('SKIP'):   # cannot run on this machine (e.g. Windows-only tool)
            RES.append((tid,title,'SKIP',[(r,)])); return fn
        hits=[h for h in r if (h[0] if isinstance(h,tuple) else h) not in set(ALLOW.get(tid,[]))]
        RES.append((tid,title,severity if hits else 'PASS',hits)); return fn
    return deco
FM=json.load(open(os.path.join(HERE,'font_metrics.json'),encoding='utf-8'))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
from metrics import NOTO_LH, BPJP_AUTO_SCALE   # unified NotoSansJP-Medium line-height (1.448 em) & auto-scale (0.80)
CJK=re.compile(r'[\u3000-\u9fff\uff00-\uffef]')
TAGS=re.compile(r'<[^>]+>')
_LEAD_SIZE_RE=re.compile(r'^(?:\\n|\\r|\s|<align=[^>]+>|<voffset=[^>]+>|<line-height=[^>]+>|<cspace=[^>]+>)*<size=([0-9.]+)(%?)>',re.I)
def _bpjp_base_scale(v):
    m=_LEAD_SIZE_RE.match(v)
    if not m: return BPJP_AUTO_SCALE
    return (float(m.group(1))/100.0) if m.group(2) else 1.0
LV_PATH=os.path.join(GAME,'BLUE PRINCE_Data','level2')
LV_BYTES=open(LV_PATH,'rb').read() if os.path.exists(LV_PATH) else b''

def _en_width(text,font_name,fsz,style=0):
    f=FM.get(font_name)
    if not f: return None
    ps=f['pointSize']; adv=f['adv']
    bold=bool(int(style or 0)&1); upper=bool(int(style or 0)&16); smallcaps=bool(int(style or 0)&32)
    bspace=f.get('boldSpacing',7.0)/100.0 if bold else 0.0
    clean=TAGS.sub('',text); w=0.0
    for ch in clean:
        if upper:
            c=ch.upper(); w+=adv.get(str(ord(c)),adv.get('32',ps*0.3))/ps+bspace
        elif smallcaps and ch.islower():
            c=ch.upper(); w+=0.8*(adv.get(str(ord(c)),ps*0.5)/ps)+bspace
        else:
            w+=adv.get(str(ord(ch)),adv.get('32',ps*0.3))/ps+bspace
    return w*fsz

def _zh_width(text,fsz,style=0):
    bold=bool(int(style or 0)&1)
    cjk_w=0.87 if bold else 0.80
    # handle inline <size=X> and <space=X>
    cur_sz=fsz; w=0.0; i=0; n=len(text)
    while i<n:
        if text[i]=='<':
            j=text.find('>',i)
            if j!=-1:
                tag=text[i+1:j]
                msz=re.fullmatch(r'size=([\d.]+)',tag)
                msp=re.fullmatch(r'space=(-?[\d.]+)',tag)
                if msz: cur_sz=float(msz.group(1))
                elif tag=='/size': cur_sz=fsz
                elif msp: w+=float(msp.group(1))
                i=j+1; continue
        ch=text[i]; i+=1
        if '\u3000'<=ch<='\u9fff' or '\uff00'<=ch<='\uffef': w+=cjk_w*cur_sz
        elif ch==' ': w+=0.22*cur_sz
        elif ch in ".,·:'\"": w+=0.28*cur_sz
        else: w+=(0.55 if bold else 0.50)*cur_sz
    return w

def _super_norm(s):
    s=s.replace('\\r','').replace('\r','').replace('\\n','\n')
    s=s.replace('\u2018',"'").replace('\u2019',"'").replace('\u201c','"').replace('\u201d','"')
    s=s.replace('\u00a0',' ').replace('\u2013','-').replace('\u2014','-')
    s=re.sub(r'[ \t]+',' ',s)
    s=re.sub(r' *\n *','\n',s)
    return s.strip().lower()

# ---------------------------------------------------------------------------------------------
@test('T01','透明占位用了 <alpha>（TMP 没有 </alpha>，后面整段会隐身：探测铲、结算标签）')
def _():
    return [(k,v[:80]) for k,v in T.items() if '<alpha' in v or '</alpha>' in v]
@test('T02','<pos> 用了 em 单位（插件会缩小中文字号，em 位置随之偏短：零钱包、营地）')
def _():
    return [(k,v[:100]) for k,v in T.items() if re.search(r'<pos=-?[\d.]+em>',v)]
@test('T02b','<space>/<voffset> 用了 em 单位（同上，未经截图核对的需要复查）','WARN')
def _():
    return [(k,v[:100]) for k,v in T.items() if re.search(r'<(space|voffset)=-?[\d.]+em>',v)]
@test('T03','同一行里 <pos> 重复或倒退（图标对齐被覆盖）')
def _():
    out=[]
    for k,v in T.items():
        for line in v.split('\\n'):
            ps=[(m.start(),m.group(1),m.group(2)) for m in re.finditer(r'<pos=(-?[\d.]+)(em|%)?>',line)]
            for (a,x,u),(b,y,u2) in zip(ps,ps[1:]):
                if (u or '')!=(u2 or '') or float(y)<=float(x) or not re.sub(r'<pos=[^>]+>','',line[a:b]).split('>',1)[-1].strip():
                    out.append((k,line[:100])); break
    return out
@test('T04','多余的闭合标签（残留 </size> 等会打乱后文样式：实验室信件）')
def _():
    out=[]
    for k,v in T.items():
        for t in ('size','color','b','i','u','s','voffset','nobr','sup','sub','mark','cspace','indent','align'):
            o=len(re.findall(r'<%s[=>]'%t,v)); c=v.count('</%s>'%t)
            ok=len(re.findall(r'<%s[=>]'%t,k)); ck=k.count('</%s>'%t)
            if c-o>max(0,ck-ok): out.append((k,'</%s> x%d > <%s> x%d'%(t,c,t,o))); break
    return out
@test('T05','被插件 skippedProtected 正则吞掉的条目（翻译表里有但游戏里不生效：SET OF GEMS、SPREAD GOLD）')
def _():
    dll=open(os.path.join(GAME,'BepInEx','plugins','BluePrinceJP','BluePrinceJP.dll'),'rb').read().decode('utf-16-le','ignore')
    pats=[p for p in re.findall(r'[\^\\][\x20-\x7e]{8,}',dll) if re.search(r'GEM|KEY|COIN',p) and (p.startswith('^') or '.*' in p)]
    rx=[]
    for p in pats:
        try: rx.append(re.compile(p))
        except re.error: pass
    return [(k,'matches '+r.pattern[:40]) for k in T for r in rx if r.search(k) and T[k]!=k and CJK.search(T[k])][:500]
@test('T06','场景原文含 \\r，翻译表只有去掉 \\r 的版本，插件查不到（放大镜说明、工头日志）')
def _():
    out=[]
    for r in SC:
        t=r['text']
        if '\r' not in t: continue
        norm=t.replace('\r','').replace('\n','\\n')
        if norm in T and esc(t) not in T and t.encode('utf-8') in LV_BYTES:
            out.append((norm[:60],'raw text with \\r still in level2'))
    return out
@test('T07','负行距组件里的多行中文没补偿 <line-height>（行距塌陷、下划线压字：实验室信件、剪贴簿）')
def _():
    out=[]
    for k,v in T.items():
        rs=BYKEY.get(k)
        if not rs or not CJK.search(v): continue
        ls=min((r['m_lineSpacing'] or 0) for r in rs)
        if ls>-40: continue
        multiline=('\\n' in TAGS.sub('',v)) or len(TAGS.sub('',v))>40
        if not multiline: continue
        m_pct=re.search(r'<line-height=([\d.]+)%>',v)
        m_abs=re.search(r'<line-height=([\d.]+)>',v)
        f=FM.get(rs[0]['font'])
        if not f: continue
        en=f['lineHeight']/f['pointSize']+ls/100
        sc=_bpjp_base_scale(v)
        if m_pct:
            zh=sc*(NOTO_LH*float(m_pct.group(1))/100)+ls/100
            tag_s=m_pct.group(0)
        elif m_abs:
            fsz=rs[0]['m_fontSize'] or 4.0
            zh=float(m_abs.group(1))/fsz+ls/100
            tag_s=m_abs.group(0)
        else:
            zh=sc*NOTO_LH+ls/100
            tag_s='无'
        if zh<0.25 or zh<0.6*en: out.append((k,'ls=%.1f sc=%.2f 英文行距=%.2fem 中文=%.2fem tag=%s'%(ls,sc,en,zh,tag_s)))
    return out
@test('T08','译文里有 NotoSansJP 字体没有的字（会显示成方块）')
def _():
    ttf=os.path.join(GAME,'BepInEx','BluePrinceJP','NotoSansJP-Medium.ttf')
    try:
        from fontTools.ttLib import TTFont
        cmap=set(TTFont(ttf,fontNumber=0).getBestCmap())
    except ImportError:
        import struct
        data=open(ttf,'rb').read(); nt=struct.unpack('>H',data[4:6])[0]; coff=None
        for i in range(nt):
            tag,_,off,_=struct.unpack('>4sIII',data[12+i*16:28+i*16])
            if tag==b'cmap': coff=off; break
        nsub=struct.unpack('>H',data[coff+2:coff+4])[0]; cmap=set()
        for i in range(nsub):
            _,_,soff=struct.unpack('>HHI',data[coff+4+i*8:coff+12+i*8]); off=coff+soff; fmt=struct.unpack('>H',data[off:off+2])[0]
            if fmt==4:
                s2=struct.unpack('>H',data[off+6:off+8])[0]; seg=s2//2
                ends=struct.unpack(f'>{seg}H',data[off+14:off+14+s2]); starts=struct.unpack(f'>{seg}H',data[off+16+s2:off+16+2*s2])
                for s,e in zip(starts,ends):
                    if s!=0xFFFF: cmap.update(range(s,e+1))
            elif fmt==12:
                ng=struct.unpack('>I',data[off+12:off+16])[0]
                for g in range(ng):
                    s,e,_=struct.unpack('>III',data[off+16+g*12:off+28+g*12]); cmap.update(range(s,e+1))
    out=[]
    for k,v in T.items():
        miss={c for c in TAGS.sub('',v.replace('\\n','')) if ord(c)>127 and ord(c) not in cmap}
        if miss: out.append((k,''.join(sorted(miss))))
    return out
@test('T09','靠开头 \\n 换行定位的标签被改了行结构（结算画面标签逐行错开）')
def _():
    out=[]
    for k,v in T.items():
        lead=lambda s:len(re.match(r'(\\n)*',s).group(0))//2
        if k.startswith('\\n') and lead(k)!=lead(v) and '<voffset' not in v and '<line-height' not in v[:20] and len(k)>12:
            out.append((k,v[:60]))
    return out
@test('T10','行尾透明锚点用了全角“。”（居中/右对齐行会被撑宽、图标偏半格）')
def _():
    return [(k,v[:100]) for k,v in T.items() if re.search(r'<color=#00000000>。',v)]
@test('T11','三处部署的翻译表不一致')
def _():
    md=[(p,hashlib.md5(open(p,'rb').read()).hexdigest()) for p in COPIES if os.path.exists(p)]
    return [] if len({m for _,m in md})==1 and len(md)==3 else [(os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(p)))),m) for p,m in md]
@test('T12','游戏里实际显示过、却没有翻译的文字（来自插件日志 FONTTRACE，升级为 FAIL）')
def _():
    sys.path.insert(0, HERE)
    import text_match
    log=os.path.join(GAME,'BepInEx','LogOutput.log')
    _, hits = text_match.classify_runtime_log(log, T, LV_BYTES, ALLOW.get('T12', []), ALLOW.get('T12_reasons', {}))
    return hits
@test('T13','译文以空格结尾但原文没有 / 原文 <nobr> 被丢（拼接文本错位）','WARN')
def _():
    return [(k,v[:60]) for k,v in T.items() if ('<nobr>' in k)!=('<nobr>' in v)]

# ---------------- NEW v5 TESTS (T14 - T19) ----------------
@test('T14','键规范化或 \\r 切分导致插件查不到译文（A6 霍利山右页同类 bug）')
def _():
    # Plugin TryGetGameTranslation looks up exact key or key.TrimEnd() in GameJaTranslations (exact case or OrdinalIgnoreCase)
    # Does NOT strip \r, does NOT normalize curly quotes/multi-spaces, and fails if TSV split a \r text into halves.
    TN_EXACT={k.rstrip():k for k in T}
    TN_LOW={k.rstrip().lower():k for k in T}
    T_SUPER=collections.defaultdict(list)
    for k in T: T_SUPER[_super_norm(k)].append(k)
    TN_TRIM_LOW={k.strip().lower():k for k in T}
    out=[]; seen=set()
    for r in SC:
        raw=r['text']
        if raw in seen or len(re.findall(r'[A-Za-z]',raw))<3: continue
        seen.add(raw)
        esc_raw=raw.replace('\t','\\t').replace('\n','\\n').replace('\r','\\r')
        if esc_raw.rstrip() in TN_EXACT or (('\r' not in raw) and esc_raw.rstrip().lower() in TN_LOW):
            continue
        # Only check texts that are STILL present raw in deployed level2!
        # Case A: matches after super_norm (curly quotes, \r, spaces, edge ws)
        sn=_super_norm(raw)
        if sn in T_SUPER:
            cand=T_SUPER[sn][0]
            if CJK.search(T[cand]) and (not LV_BYTES or raw.encode('utf-8') in LV_BYTES):
                out.append((f"id={r['id']}:{esc_raw[:50]}",f"super_norm hits TSV key {cand[:45]!r}"))
                continue
        # Case B: contains \r and ALL non-empty \r-split parts exist in TSV (A6 class!)
        if '\r' in raw:
            parts=[p for p in re.split(r'\r+',raw) if p.strip()]
            if len(parts)>=2 and all(p.replace('\n','\\n').strip().lower() in TN_TRIM_LOW for p in parts):
                if not LV_BYTES or raw.encode('utf-8') in LV_BYTES:
                    out.append((f"id={r['id']}:{esc_raw[:50]}",f"split into {len(parts)} TSV pieces on \\r"))
    return out

@test('T15','译文水平宽度超界或与相邻元素重叠（B1 北极星、B2 借阅卡日期、B5 [R] 图标行）')
def _():
    out=[]
    # 15a: <pos=X> pre-segment overflow
    for k,v in T.items():
        if '<pos=' not in v or not CJK.search(v): continue
        rs=BYKEY.get(k)
        if not rs: continue
        fsz=rs[0]['m_fontSize'] or 3.6; st=rs[0]['m_fontStyle'] or 0
        for line in v.split('\\n'):
            m=re.search(r'<pos=([\d.]+)>',line)
            if not m: continue
            px=float(m.group(1)); pre=line[:m.start()]
            # skip if previous pos exists before this (handled piecewise)
            if '<pos=' in pre: continue
            w=_zh_width(pre,fsz,st)
            if w>px+0.8:
                out.append((k[:50],f"pre-pos width {w:.1f} > pos={px:.1f}: {line[:60]}"))
    # 15b: Checkout card dates (right-aligned LD-remington SDF) wider than English -> overflows left border (B2)
    date_rx=re.compile(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}\s+'\d{2}$")
    for k,v in T.items():
        if date_rx.match(k):
            ew=_en_width(k,'LD-remington SDF',3.0,1)
            zw=_zh_width(v,3.0,1)
            if ew and zw>ew*1.05:
                out.append((k,f"checkout date ZH width {zw:.2f} > EN {ew:.2f}: {v}"))
    # 15c: Centered leading-space slot offset (B1 North Star: ' North Star\n<size=4>     gold')
    k_ns=' North Star\\n<size=4>     gold'
    if k_ns in T:
        v_ns=T[k_ns]
        l2=v_ns.split('\\n')[1] if '\\n' in v_ns else ''
        # English line 2 '     gold' at size=4: prefix=10.58, word=8.01 -> word left edge = +1.28 from center
        # Measure ZH prefix before '金币' and word '金币'
        idx=l2.find('金币')
        if idx!=-1:
            pre=l2[:idx]; word=l2[idx:]
            pw=_zh_width(pre,4.0,0); ww=_zh_width(word,4.0,0)
            left_edge=pw-(pw+ww)/2.0
            if left_edge<1.0:
                out.append((k_ns,f"B1 centered left_edge={left_edge:.2f} < 1.0 (overlaps +1): {v_ns}"))
    # 15d: Library [R] notice line 3 gap/alignment (B5)
    k_lib='If you wish to read more\\nabout a specific room in\\nyour house, press      to\\npull up the directory.'
    if k_lib in T:
        v_lib=T[k_lib]
        ls_lib=v_lib.split('\\n')
        if len(ls_lib)>=3:
            l3=ls_lib[2]; m=re.search(r'<pos=([\d.]+)>',l3)
            if m:
                pw=_zh_width(l3[:m.start()],3.6,0)
                # [R] button starts ~46.5-47.5, ends ~57.1
                if pw<38.0 or pw>46.5:
                    out.append((k_lib[:40],f"B5 line3 pre-[R] width={pw:.1f} outside [38.0,46.5]: {l3}"))
            if '<line-height=' not in v_lib:
                out.append((k_lib[:40],'B5 missing <line-height> to match 1820modern SDF (1.42em) vertical alignment with [R]'))
    return out

@test('T16','纵向重叠或跨行挤压（B4 延伸/阅读、B2 借阅人重叠、B3 书名压红花纹）')
def _():
    out=[]
    # 16a: Multi-size <line-height=X%> trap (B4: base fsz=6, line2 <size=19>)
    for k,v in T.items():
        if '<line-height=' not in v or '<size=' not in v or '\\n' not in v or not CJK.search(v): continue
        rs=BYKEY.get(k)
        if not rs: continue
        base=rs[0]['m_fontSize'] or 4.0; ls=rs[0]['m_lineSpacing'] or 0.0
        mlh=re.search(r'<line-height=([\d.]+)%>',v)
        if not mlh: continue
        lh_pct=float(mlh.group(1))
        sc0=_bpjp_base_scale(v)
        lines=v.split('\\n')
        cur_sz=base*sc0
        for i in range(len(lines)-1):
            # size on line i and line i+1
            s_prev=cur_sz
            for ms in re.finditer(r'<(/?)size(?:=([\d.]+)(%?))?>',lines[i]):
                if ms.group(1)=='/': cur_sz=base*sc0
                else:
                    val=float(ms.group(2))
                    cur_sz=(base*val/100.0) if ms.group(3) else val
            s_next=cur_sz
            ms_next=re.search(r'<size=([\d.]+)(%?)>',lines[i+1])
            if ms_next:
                val=float(ms_next.group(1))
                s_next=(base*val/100.0) if ms_next.group(2) else val
            if s_next>base*1.5 and TAGS.sub('',lines[i]).strip() and TAGS.sub('',lines[i+1]).strip():
                adv=base*sc0*(NOTO_LH*lh_pct/100.0) + base*(ls/100.0)
                need=0.083*s_prev + 0.844*s_next
                if adv<need:
                    out.append((k[:50],f"multi-size line-height overlap: adv={adv:.2f} < need={need:.2f} (base={base}, sc={sc0:.2f}, next={s_next})"))
                    break
    # 16b: B2 M. Lowry (HandCURSE SDF fsz=50.0) spilling into Simon P. Jones row below
    if 'M. Lowry' in T:
        v=T['M. Lowry']
        if '<size=' not in v and '<voffset=' not in v:
            out.append(('M. Lowry',f"B2 cursive fsz=50.0 unadjusted -> overlaps row below: {v}"))
    # 16c: B3 Sightseer's Guide Title Page (fsz=15.0 GUIDE overlapping Ornaments SDF swirl + missing A/TO REDDINGTON)
    k_g='<size=6>SIGHTSEER S</size>\\nGUIDE'
    if k_g in T:
        v=T[k_g]
        # line 2 at base fsz=15 without smaller <size> or positive <voffset> overlaps red swirl
        l2=v.split('\\n')[-1]
        if '<voffset=' not in l2 and '<size=' not in l2:
            out.append((k_g,f"B3 line2 at fsz=15 overlaps red swirl ornament: {v}"))
    k_tr='<size=4>A</size>\\n\\n\\n\\n\\n\\n\\n\\n\\nTO  REDDINGTON'
    if k_tr not in T or 'REDDINGTON' in T.get(k_tr,''):
        out.append((k_tr,'B3 untranslated A / TO REDDINGTON on title page'))
    # 16d: Multi-size high <line-height> left unclosed/unlowered after subsequent line drops back to <= base size (v12: Shrine L2465)
    for k,v in T.items():
        if '<line-height=' not in v or '<size=' not in v or '\\n' not in v or not CJK.search(v): continue
        rs=BYKEY.get(k) or BYKEY.get(k.replace('\\r',''))
        if not rs: continue
        base=rs[0]['m_fontSize'] or 4.0; ls=rs[0]['m_lineSpacing'] or 0.0
        cur_sz=base; cur_lh=None; saw_large_high=False
        for ln_part in v.split('\\n'):
            for mt in re.finditer(r'<(/?)(line-height|size)(?:=([\d.]+)%?)?>', ln_part):
                cl, tg, vl = mt.group(1)=='/', mt.group(2), mt.group(3)
                if tg=='line-height': cur_lh = None if cl else (float(vl) if vl else cur_lh)
                else: cur_sz = base if cl else (float(vl) if vl else cur_sz)
            szs=[cur_sz]+[float(m2.group(1)) for m2 in re.finditer(r'<size=([\d.]+)>', ln_part)]
            lmax=max(szs)
            if cur_lh is not None and TAGS.sub('', ln_part).strip():
                eff=cur_lh+ls
                if lmax>base*1.5 and eff>140.0:
                    saw_large_high=True
                elif saw_large_high and lmax<=base*1.05 and eff>140.0:
                    out.append((k[:50],f"unclosed high line-height after size drop: tag={cur_lh}% eff={eff:.1f}% on size={lmax} (base={base})"))
                    break
    return out

@test('T17','贴图文字清查与部署一致性（A1 收发室、A8 地图及全量含英文贴图）')
def _():
    inv_path=os.path.join(HERE,'texture_text_inventory.json')
    if not os.path.exists(inv_path):
        return [('texture_text_inventory.json','missing inventory file')]
    inv=json.load(open(inv_path,encoding='utf-8'))
    out=[]
    data_dir=os.path.join(GAME,'BLUE PRINCE_Data')
    fh_cache={}
    def read_md5(ress,off,sz):
        p=os.path.join(data_dir,ress)
        if not os.path.exists(p): return None
        if p not in fh_cache: fh_cache[p]=open(p,'rb')
        f=fh_cache[p]; f.seek(off); return hashlib.md5(f.read(sz)).hexdigest()
    for item in inv.get('textures',[]):
        st=item.get('status')
        if st=='pending':
            out.append((item['name'],'status is pending'))
        elif st in ('localized_v4','localized_v5'):
            cur=read_md5(item['ress'],item['offset'],item['size'])
            exp=item.get('expected_md5')
            bak=item.get('bak_md5')
            if cur is None:
                out.append((item['name'],f"missing {item['ress']}"))
            elif cur!=exp:
                out.append((f"{item['name']} ({item['w']}x{item['h']})",f"MD5 mismatch: got={cur[:10]} exp={str(exp)[:10]} ({item.get('note','')[:40]})"))
            elif cur==bak:
                out.append((f"{item['name']} ({item['w']}x{item['h']})",'still identical to .bak (unpatched)'))
    for f in fh_cache.values(): f.close()
    return out

@test('T18','玩家需手打的英文密码/密钥词条不得丢失英文原词（D1 SWANSONG 等）')
def _():
    iw_path=os.path.join(HERE,'input_words.json')
    if not os.path.exists(iw_path):
        return [('input_words.json','missing input_words.json')]
    cfg=json.load(open(iw_path,encoding='utf-8'))
    out=[]
    for wobj in cfg.get('words',[]):
        w=wobj['word']; cs=wobj.get('case_sensitive',False)
        flags=0 if cs else re.I
        pat=re.compile(r'(?<![A-Za-z])'+re.escape(w)+r'(?![A-Za-z])',flags)
        for k,v in T.items():
            if pat.search(k):
                if not pat.search(v):
                    out.append((f"{w} in {k[:45]!r}",f"missing English word {w!r} in {v[:50]!r}"))
    return out

@test('T19','BluePrinceJP.dll 必须是原版 .orig（用户决定：不再使用补丁 DLL），游戏目录与私有包一致')
def _():
    cfg=json.load(open(os.path.join(HERE,'dll_expected.json'),encoding='utf-8'))
    orig=cfg['orig_md5']
    p_game=os.path.join(GAME,'BepInEx','plugins','BluePrinceJP','BluePrinceJP.dll')
    p_priv=os.path.join(MNT,'!!!!!','BluePrinceZH-private','game_files','BepInEx','plugins','BluePrinceJP','BluePrinceJP.dll')
    out=[]
    for label,p in [('game.orig',p_game+'.orig'),('game',p_game),('private',p_priv)]:
        if not os.path.exists(p):
            out.append((label,'missing'))
            continue
        m=hashlib.md5(open(p,'rb').read()).hexdigest()
        if m!=orig:
            out.append((label,f'MD5 {m} != original {orig}'))
    return out

@test('T20','历史案例库回归校验（tests/cases.json：旧27 + v5 18 + 第10节21 + 第11节2 + 第13节1 = 69项）')
def _():
    cp=os.path.join(HERE,'cases.json')
    if not os.path.exists(cp):
        return [('cases.json','missing tests/cases.json')]
    cases=json.load(open(cp,encoding='utf-8')).get('cases',[])
    inv_p=os.path.join(HERE,'texture_text_inventory.json')
    tex_by_name={}
    if os.path.exists(inv_p):
        for t in json.load(open(inv_p,encoding='utf-8')).get('textures',[]):
            tex_by_name.setdefault(t['name'],[]).append(t)
    res_map={tid:st for tid,_,st,_ in RES}
    out=[]
    for c in cases:
        cid=c['id']; kind=c['kind']
        if kind=='tsv_contains':
            k=c['key']
            if k not in T:
                if not c.get('optional_key'):
                    out.append((cid,f'missing TSV key: {k[:60]}'))
                continue
            v=T[k]
            for s in c.get('must_contain',[]):
                if s not in v:
                    out.append((cid,f'TSV value missing {s!r}: {v[:70]}'))
            for s in c.get('must_not_contain',[]):
                if s in v:
                    out.append((cid,f'TSV value has forbidden {s!r}: {v[:70]}'))
        elif kind=='tsv_prefix_contains':
            pref=c['prefix']
            hits=[v for k,v in T.items() if k.startswith(pref)]
            if not hits:
                out.append((cid,f'no TSV key starting with {pref[:50]!r}'))
            else:
                for s in c.get('must_contain',[]):
                    if not any(s in v for v in hits):
                        out.append((cid,f'prefix match missing {s!r}'))
        elif kind=='level2_contains':
            if c['needle'].encode('utf-8') not in LV_BYTES:
                out.append((cid,f'level2 missing {c["needle"]!r}'))
        elif kind=='texture_localized':
            ts=tex_by_name.get(c['texture'],[])
            if not ts or not all(t['status'] in ('localized_v4','localized_v5') for t in ts):
                out.append((cid,f'texture {c["texture"]} not localized'))
        elif kind=='test_pass':
            for gid in c.get('guarded_by',[]):
                if res_map.get(gid)=='FAIL':
                    out.append((cid,f'guarding test {gid} FAILED'))
    return out

@test('T21','第8.3节全表质量门禁（术语一致 / 数字一致 / 非双语谜题残留长英文）')
def _():
    out=[]
    # 1. Core proper-noun terminology consistency across all 33,900+ rows
    TERMS={
        'Featherfall Keep':['落羽堡'],
        'Reddington':['雷丁顿'],
        'Trinsdale':['特林斯代尔'],
        'Mount Holly':['霍利山','霍利山庄'],
        'Mainway Station':['主干道车站'],
        'Hundred Bells':['百钟茶室','百钟'],
        'Orinda':['奥林达'],
        'Fenn Aries':['芬恩艾瑞斯','芬恩·艾瑞斯'],
        'SWANSONG':['SWANSONG'],
    }
    NUM_RE=re.compile(r'(?<![A-Za-z#])\d+(?:\.\d+)?(?![A-Za-z])')
    LONG_EN=re.compile(r'(?:[A-Za-z]{3,}\s+){3,}[A-Za-z]{3,}')
    ZH_NUM=set('零一二三四五六七八九十两百千')
    SMALL_NUMS={'0','1','2','3','4','5','6','7','8','9','10','11','12','20','30','38','40','45','46','50','80','100','110','200','083'}
    for k,v in T.items():
        if not CJK.search(v): continue
        # 1a. Terminology check
        for en,zhs in TERMS.items():
            if en in k and len(k)>=len(en) and not any(z in v for z in zhs):
                out.append((f'TERM:{en}',f'{k[:45]} -> {v[:45]}'))
        # 1b. Number integrity check (strip complete & incomplete typewriter tags like <color=#1432)
        pk=re.sub(r'<[^>]*$','',TAGS.sub('',k.replace('\\n',' ').replace('\\t',' ')))
        pv=re.sub(r'<[^>]*$','',TAGS.sub('',v.replace('\\n',' ').replace('\\t',' ')))
        if not (k.endswith(' ') and len(k)<35):
            nk=set(NUM_RE.findall(pk)); nv=set(NUM_RE.findall(pv))
            rem=[x for x in (nk-nv) if x not in SMALL_NUMS]
            if rem and not any(c in ZH_NUM for c in pv):
                out.append((f'NUM:{rem}',f'{k[:45]} -> {v[:45]}'))
        # 1c. Unexpected residual >=4-word English span in non-Parlor-bilingual rows
        if not (re.search(r'BOX|STATEMENT',k) and re.match(r'^<size=[\d.]+>',k)):
            m=LONG_EN.search(pv)
            if m:
                out.append(('RESIDUAL_EN',f'{k[:45]} | {m.group(0)[:45]}'))
    return out

@test('T22','第8.5节全量文本审计门禁（audit/s1..s6 全部 pending == 0）')
def _():
    adir=os.path.join(MNT,'!!!!!','_工作文件','audit')
    out=[]
    for fn in ('s1_tmp.json','s2_ugui.json','s3_fsm.json','s4_assets.json','s6_runtime.json'):
        p=os.path.join(adir,fn)
        if not os.path.exists(p):
            out.append((fn,'missing audit artifact'))
            continue
        items=json.load(open(p,encoding='utf-8'))
        pends=[x for x in items if x.get('status')=='pending']
        if pends:
            out.append((fn,f'{len(pends)} pending items (e.g. {pends[0].get("text","")[:50]!r})'))
    return out

@test('T23','第10.1/11.1节白名单防作弊封闭枚举与高风险审批门禁（禁止 dropcap / 严格机械校验 / 驳回即 FAIL）')
def _():
    import text_match
    adir=os.path.join(MNT,'!!!!!','_工作文件','audit')
    ap_path=os.path.join(HERE,'allow_approved.json')
    if not os.path.exists(ap_path):
        return [('allow_approved.json','missing tests/allow_approved.json')]
    approved_entries=json.load(open(ap_path,encoding='utf-8')).get('entries',[])
    approved_set=set()
    out=[]
    for e in approved_entries:
        st=str(e.get('review_status',''))
        if st.startswith('rejected'):
            out.append(('REJECTED_ALLOW_APPROVED',f'{e.get("path","")} | {e.get("review_note",st)[:60]}'))
        else:
            approved_set.add((e['path'],e['text']))
    allowed_enums=text_match.ALLOWED_WHITELIST_ENUM
    W2=re.compile(r'[A-Za-z]{2,}')
    for fn in ('s1_tmp.json','s2_ugui.json','s3_fsm.json','s4_assets.json','s6_runtime.json'):
        p=os.path.join(adir,fn)
        if not os.path.exists(p):
            out.append((fn,'missing audit artifact'))
            continue
        for x in json.load(open(p,encoding='utf-8')):
            if x.get('status')!='whitelisted':
                continue
            en=x.get('enum','')
            rsn=x.get('reason','')
            txt=x.get('text','')
            plain=TAGS.sub('',txt).replace('\\n',' ').replace('\\r',' ').replace('\\t',' ').strip()
            # 1. Strict closed enum + forbid dropcap/split
            if en not in allowed_enums:
                out.append((f'{fn}:BAD_ENUM',f'enum={en!r} | {txt[:50]!r}'))
                continue
            if 'dropcap' in en or 'split_' in en or 'dropcap' in rsn.lower():
                out.append((f'{fn}:FORBIDDEN_DROPCAP',f'{en} | {txt[:50]!r}'))
            # 2. numbers_or_symbols: strictly < 3 ASCII letters
            if en=='numbers_or_symbols':
                n_let=len(re.findall(r'[A-Za-z]',plain))
                if n_let>=3:
                    out.append((f'{fn}:NUMSYM_GE3_LETTERS',f'letters={n_let} | {txt[:50]!r}'))
            # 3. single_or_two_letter_code: len(plain) <= 2
            if en=='single_or_two_letter_code' and len(plain)>2:
                out.append((f'{fn}:CODE_GT2',f'len={len(plain)} | {txt[:50]!r}'))
            # 4. inactive_dev_or_protected: strictly m_IsActive == 0
            if en=='inactive_dev_or_protected' and x.get('m_IsActive',1)!=0:
                out.append((f'{fn}:ACTIVE_DEV_WHITELIST',f'm_IsActive={x.get("m_IsActive")} | {x.get("path","")} | {txt[:40]!r}'))
            # 5. sdk_debug_calibration: strictly Fury Studios
            if en=='sdk_debug_calibration' and not str(x.get('file','')).startswith('Fury Studios'):
                out.append((f'{fn}:NON_SDK_CALIBRATION',f'{x.get("file","")} | {txt[:40]!r}'))
            # 6. High-risk UI Documents/ & Popups/ guard: active + >=2 English words MUST be in allow_approved.json
            if fn=='s1_tmp.json':
                gp=x.get('path','')
                if ('UI Documents/' in gp or 'Popups/' in gp) and x.get('m_IsActive',1)==1:
                    if len(W2.findall(plain))>=2 and (gp,txt) not in approved_set:
                        out.append(('UNAPPROVED_UIDOC_WL',f'[{en}] {gp} | {txt[:60]!r}'))
    return out

@test('T24','寄存凭证 Claim Ticket 网格顶点缓冲必须与 sharedassets2.assets.bak 原样一致（3D 共享图集不改，见经验总结 22）')
def _():
    d=json.load(open(os.path.join(HERE,'dll_expected.json'),encoding='utf-8'))
    sa2=os.path.join(GAME,'BLUE PRINCE_Data','sharedassets2.assets')
    off,sz=d['claimticket_vb_offset'],d['claimticket_vb_size']
    out=[]
    for label,p in [('sharedassets2.assets',sa2),('sharedassets2.assets.bak',sa2+'.bak')]:
        if not os.path.exists(p):
            out.append((label,'missing')); continue
        with open(p,'rb') as fh:
            fh.seek(off); m=hashlib.md5(fh.read(sz)).hexdigest()
        if m!=d['claimticket_vb_orig_md5']:
            out.append((label,f'Claim Ticket VB MD5 {m} != {d["claimticket_vb_orig_md5"]}'))
    return out

@test('T25','第13.3节 DLL 静态 Cecil 元数据与 IL 引用完整性门禁（禁非法 System.Void/自引用/未解析引用）')
def _():
    import subprocess
    exe=os.path.join(MNT,'!!!!!','_工作文件','tools','check_dll_static','bin','Release','net8.0','check_dll_static.exe')
    if not os.path.exists(exe):
        return [('check_dll_static.exe','missing static verifier executable')]
    if os.name!='nt':
        return 'SKIP: check_dll_static.exe is a Windows executable; run this test on Windows'
    p_bpjp=os.path.join(GAME,'BepInEx','plugins','BluePrinceJP','BluePrinceJP.dll')
    p_orig=p_bpjp+'.orig'
    p_lrf=os.path.join(GAME,'BepInEx','plugins','BluePrinceZHFixes','BluePrinceLogicReadFix.dll')
    p_df=os.path.join(GAME,'BepInEx','plugins','BluePrinceZHFixes','BluePrinceDisplayFix.dll')
    out=[]
    for label,cmd in [
        ('BluePrinceJP.dll',[exe,p_bpjp,'--ref-orig',p_orig,'--game-dir',GAME]),
        ('BluePrinceLogicReadFix.dll',[exe,p_lrf,'--game-dir',GAME]),
        ('BluePrinceDisplayFix.dll',[exe,p_df,'--game-dir',GAME]),
    ]:
        try:
            proc=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace')
        except OSError as ex:
            return f'SKIP: cannot run {os.path.basename(exe)} here ({ex.strerror})'
        if proc.returncode!=0:
            for ln in (proc.stdout+'\n'+proc.stderr).splitlines():
                if ln.strip():
                    out.append((label,ln.strip()[:140]))
    return out

@test('T26','冷启动冒烟（LogOutput.log）：插件已加载、翻译表已载入、进入过 Mount Holly Estate、无本插件报错')
def _():
    log_p=os.path.join(GAME,'BepInEx','LogOutput.log')
    if not os.path.exists(log_p):
        return [('LogOutput.log','missing')]
    lines=open(log_p,encoding='utf-8',errors='replace').read().splitlines()
    full='\n'.join(lines)
    out=[]
    m=re.search(r'Loaded (\d+) game content translations',full)
    if 'BluePrinceJP loaded' not in full: out.append(('LOAD','BluePrinceJP loaded 未出现'))
    if not m or int(m.group(1))<30000: out.append(('TSV',f'翻译表载入条数异常: {m.group(1) if m else None}'))
    if '[SCENE] Loaded: Mount Holly Estate' not in full: out.append(('SCENE','未进入 Mount Holly Estate'))
    for i,ln in enumerate(lines):
        if '[Error' in ln and any(k in ln for k in ('BluePrinceJP','BluePrinceZHFixes','ToggleFix','Cheat999')):
            out.append((f'L{i+1}',ln[:120]))
        # HarmonyX AccessTools.GetTypesFromAssembly TypeLoadException warnings are known noise (待办: toggle_fix PluginType)
        if 'Exception' in ln and 'BluePrince' in ln and 'AccessTools' not in ln:
            out.append((f'L{i+1}',ln[:120]))
    return out

@test('T27','v6 图标留空：中文压进图标位 / 图标前留大空洞 / 已测图标位的行照抄英文空格（洒水壶、容量有限、洗衣房、漫步设置、计时表、银汤匙、晚餐）')
def _():
    sys.path.insert(0,HERE)
    import icon_gap_check
    allow=set(ALLOW.get('T27',[]))   # keys whose icon position was checked on an in-game screenshot
    return [x for x in icon_gap_check.check(T) if (x[0] if isinstance(x,tuple) else x.split(' | ')[0]) not in allow]

@test('T28','v19 双修复 DLL（BluePrinceLogicReadFix + BluePrinceDisplayFix）产物与安装件 MD5 一致，且 BluePrinceJP.dll 仍为原版 .orig')
def _():
    out=[]
    md5=lambda p: hashlib.md5(open(p,'rb').read()).hexdigest()
    work=os.path.abspath(os.path.join(HERE,'..'))
    dll_specs=[
        ('LogicReadFix',
         os.path.join(work,'tools','logic_read_fix','out','BluePrinceLogicReadFix.dll'),
         os.path.join(work,'staging','logic_read_fix','BluePrinceLogicReadFix.dll'),
         os.path.join(GAME,'BepInEx','plugins','BluePrinceZHFixes','BluePrinceLogicReadFix.dll')),
        ('DisplayFix',
         os.path.join(work,'tools','display_fix','out','BluePrinceDisplayFix.dll'),
         os.path.join(work,'staging','display_fix','BluePrinceDisplayFix.dll'),
         os.path.join(GAME,'BepInEx','plugins','BluePrinceZHFixes','BluePrinceDisplayFix.dll')),
    ]
    for tag,p_build,p_stage,p_game in dll_specs:
        if not os.path.exists(p_build):
            out.append((f'{tag}:BUILD_DLL',f'构建产物缺失: {p_build}'))
        if not os.path.exists(p_stage):
            out.append((f'{tag}:STAGE_DLL',f'暂存产物缺失: {p_stage}'))
        if os.path.exists(p_build) and os.path.exists(p_stage):
            hb, hs = md5(p_build), md5(p_stage)
            if hb != hs:
                out.append((f'{tag}:STAGE_MD5',f'staging MD5({hs[:12]}) != build MD5({hb[:12]})'))
            if os.path.exists(p_game):
                hg = md5(p_game)
                if hg != hb:
                    out.append((f'{tag}:GAME_MD5',f'已安装 {tag} DLL MD5({hg[:12]}) != build MD5({hb[:12]})'))
            else:
                out.append((f'{tag}:GAME_MISSING',f'游戏目录缺少 {p_game}'))
    p_bpjp=os.path.join(GAME,'BepInEx','plugins','BluePrinceJP','BluePrinceJP.dll')
    p_orig=p_bpjp+'.orig'
    if not os.path.exists(p_orig):
        out.append(('ORIG','缺少 BluePrinceJP.dll.orig'))
    elif not os.path.exists(p_bpjp):
        out.append(('BPJP','缺少 BluePrinceJP.dll'))
    elif md5(p_bpjp) != md5(p_orig):
        out.append(('BPJP_MODIFIED',f'BluePrinceJP.dll ({md5(p_bpjp)[:12]}) != .orig ({md5(p_orig)[:12]})'))
    return out

@test('T29','TSV 与 BluePrinceDisplayFix.dll 强依赖一一对应校验（防遗漏安装导致双重涂黑/首字碰撞，且防初版奥林迪亚史泄涂黑）')
def _():
    out=[]
    work=os.path.abspath(os.path.join(HERE,'..'))
    df_src_path=os.path.join(work,'tools','display_fix','Plugin.cs')
    if not os.path.exists(df_src_path):
        return [('DISPLAYFIX_SRC',f'源码缺失: {df_src_path}')]
    df_src=open(df_src_path,encoding='utf-8').read()
    # 1. TSV 强依赖项 <-> DisplayFix 处理分支 1:1 核验
    deps=[
        ('THE_WILL_P3_REDACTION',
         lambda: any('<mark=#000000FF>' in v for k,v in T.items() if 'Think, Ponder, Realize, and Ruminate' in k),
         'will_p3_dots',
         'THE WILL - DOC'),
        ('CURSE_DROPCAP_M',
         lambda: any(v.startswith('<size=100%><line-height=110%>\u3000\u3000很多年前') for k,v in T.items() if k.startswith('       any years ago,')),
         'cb_dropcap_m',
         'CURSE OF BLACKBRIDGE - doc'),
    ]
    for dep_id, tsv_pred, branch_marker, ancestor_marker in deps:
        if tsv_pred():
            if branch_marker not in df_src or ancestor_marker not in df_src:
                out.append((dep_id,f'TSV 依赖 {branch_marker}/{ancestor_marker}，但 DisplayFix 源码缺少对应分支'))
    # 2. 奥林迪亚史正文在 TSV 中绝不得含 <mark=（避免污染初版 first edition，涂黑必须完全由 DisplayFix 按 Second Ed 隔离注入）
    for k,v in T.items():
        if ('ORINDIA' in k or 'Orinda Aries' in k or 'King Desilets' in k) and '<mark=' in v:
            out.append(('ORINDIA_TSV_MARK_LEAK',f'奥林迪亚史共享键含 <mark=> 将污染初版: {k[:55]}'))
    if 'OrindiaRedacted' not in df_src or 'HISTORY OF ORINDIA - doc' not in df_src:
        out.append(('ORINDIA_DF_MISSING','DisplayFix 缺少 OrindiaRedacted 第二版隔离分支'))
    # 3. 确认热路径预筛与错误日志存在（禁止静默 catch { }）
    if 'CandidateNames.Contains(' not in df_src:
        out.append(('DF_NO_PREFILTER','DisplayFix 缺少 CandidateNames.Contains 预筛'))
    if re.search(r'catch\s*\{\s*\}', df_src):
        out.append(('DF_SILENT_CATCH','DisplayFix 存在静默吞异常 catch { }'))
    return out

# ---------------------------------------------------------------------------------------------
fail=0; lines=['# 回归测试报告','','翻译表: `%s`  行数 %d'%(TSV,len(T)),'']
for tid,title,st,hits in RES:
    lines.append('## %s [%s] %s  (%d)'%(tid,st,title,len(hits)))
    for h in hits[:40]: lines.append('- `%s`'%(' | '.join(str(x) for x in (h if isinstance(h,tuple) else (h,)))).replace('`',"'")[:300])
    if len(hits)>40: lines.append('- … 共 %d 条'%len(hits))
    lines.append('')
    if st=='FAIL': fail+=1
    print('%-4s %-5s %4d  %s'%(tid,st,len(hits),title))
open(os.path.join(HERE,'report.md'),'w',encoding='utf-8').write('\n'.join(lines))
print('FAILED' if fail else 'ALL PASS', '->', os.path.join(HERE,'report.md'))
sys.exit(1 if fail else 0)
