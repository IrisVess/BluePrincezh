"""Regression checks for every class of layout/translation bug found so far.
Inputs: built game_ja.tsv, plugin LogOutput.log (FONTTRACE), align/tmp_texts.json, align_icons report.
Usage: python3 qa_lessons.py <game_ja.tsv> <LogOutput.log> <outdir>"""
import json,re,sys,os,collections
tsvp,logp,out=sys.argv[1:4]; os.makedirs(out,exist_ok=True)
H=os.path.dirname(os.path.abspath(__file__))
def esc(s): return s.replace('\n','\\n')
T={}
for l in open(tsvp,encoding='utf-8'):
    l=l.rstrip('\n')
    if l and not l.startswith('#') and '\t' in l: k,v=l.split('\t',1); T[k]=v
norm=lambda s:s.strip().lower()
TN={norm(k):v for k,v in T.items()}
TT=json.load(open(os.path.join(H,'..','align','tmp_texts.json'),encoding='utf-8'))
def unq(s):
    s=s.strip()
    if len(s)>1 and s[0]==s[-1] and s[0] in '"\'': s=s[1:-1].replace("''","'") if s[0]=="'" else s[1:-1].replace('\\"','"')
    return s
FONT={}
for t in TT: FONT.setdefault(unq(t['text']),set()).add((t['font'],t['size'],t['align']))
R=collections.OrderedDict()
# A. text seen on screen in an ORIGINAL font (= not translated by the plugin)
seen=collections.OrderedDict()
for l in open(logp,encoding='utf-8',errors='replace'):
    m=re.search(r"\[FONTTRACE:TMP\] font='([^']*)'.*? obj='([^']*)'.*? text=(.*)$",l)
    if m: seen.setdefault((m.group(3).rstrip('\r'),m.group(1)),m.group(2))
texts=[t for t,_ in seen]
A=[]
for (txt,font),obj in seen.items():
    if 'NotoSansJP' in font or 'Zen' in font: continue
    letters=re.sub(r'<[^>]+>','',txt)
    if len(re.findall(r'[A-Za-z]',letters))<2: continue
    if re.search(r'[一-鿿]',txt): continue
    if any(o!=txt and o.startswith(txt) for o in texts if len(o)<len(txt)+40): continue   # typewriter prefix
    if norm(txt) in TN: continue          # translated (trace is logged before the swap)
    if re.fullmatch(r"[\dhm :.]+|[IVX\s\\n]+|[\d\\n]+|.*(TRUNK|FRUIT|GEMS?|KEYS?|COINS?)\W*", letters.replace('\\n',' ')): continue
    A.append(dict(text=txt,font=font,obj=obj,dropcap_headline=bool(re.search(r'[A-Z] {3,}[A-Z]',txt)) and 'VersicaSerif' in font))
R['A_untranslated_on_screen']=A
# B. Chinese row still containing long English words (partially translated)
B=[(k,v) for k,v in T.items() if re.search(r'[一-鿿]',v) and re.search(r'(?<![<=#/\w])[A-Za-z]{5,}(?![^<]*>)',re.sub(r'<[^>]+>','',v))
   and not re.search(r'\[(enter|esc|e|tab)\]',v,re.I)]
R['B_mixed_english_in_translation']=[dict(en=k[:120],zh=v[:120]) for k,v in B]
REVIEWED=set(json.load(open(os.path.join(H,'..','full','qa_reviewed.json'),encoding='utf-8'))) if os.path.exists(os.path.join(H,'..','full','qa_reviewed.json')) else set()
# C. icon gaps (3+ spaces in English) where the Chinese has no positioning at all
C=[]
for k,v in T.items():
    if k in REVIEWED: continue
    if len(k)<200 and re.search(r'\S {5,}\S',k) and '<pos=' not in v and '<space=' not in v and k in FONT:
        fonts={f for f,_,_ in FONT[k]}
        if any(re.match(r'(Versica|VersicaSerif|1820modern|Rank Font)',f) for f in fonts):
            C.append(dict(en=k[:120],zh=v[:120],fonts=sorted(fonts)))
R['C_icon_gap_unaligned']=C
TUNED=set(json.load(open(os.path.join(H,'..','full','screenshot_tuned_keys.json'),encoding='utf-8'))) if os.path.exists(os.path.join(H,'..','full','screenshot_tuned_keys.json')) else set()
# D. em-based offsets in fonts the plugin rescales (em shrinks ~0.7x -> offsets land short)
D=[]
for k,v in T.items():
    if re.search(r'<(pos|space|voffset)=-?[\d.]+em>',v) and k in FONT:
        fonts={f for f,_,_ in FONT[k]}
        if any(f.startswith('Versica SDF') for f in fonts) and k not in TUNED:
            D.append(dict(en=k[:100],zh=v[:140],fonts=sorted(fonts)))
R['D_em_offsets_check']=D
# E. newline-positioned labels: English uses leading/trailing \n for placement, Chinese changed the count
E_=[]
for k,v in T.items():
    if k.startswith('\\n') or k.endswith('\\n'):
        lead=lambda s:len(s)-len(s.lstrip('\\n')) if False else len(re.match(r'(\\n)*',s).group(0))//2
        if lead(k)!=lead(v) and not v.startswith(('<alpha','<line-height')) and k.rstrip('\\n') in [x.rstrip('\\n') for x in (k,)] and len(k)>12 and '<voffset' not in v[:40]:
            E_.append(dict(en=k[:80],zh=v[:80]))
R['E_newline_layout_changed']=E_
# F. line-count differences on multi-line strings in fixed-layout fonts (signs, notes, terminals)
F_=[]
for k,v in T.items():
    if '\\n' in k and k in FONT and k.count('\\n')!=v.count('\\n'):
        fonts={f for f,_,_ in FONT[k]}
        if fonts & {'rasteroids SDF','LD-remington SDF','Frames SDF'} or any('Hand' in f for f in fonts):
            F_.append(dict(en=k[:80],zh=v[:80],n_en=k.count('\\n'),n_zh=v.count('\\n'),fonts=sorted(fonts)))
R['F_linecount_mismatch_fixed_layout']=F_
json.dump(R,open(os.path.join(out,'qa_lessons.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=1)
for k,v in R.items(): print(f'{k}: {len(v)}')
