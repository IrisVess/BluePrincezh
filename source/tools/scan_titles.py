import sys,re,json; sys.path.insert(0,'.')
from yscene import YScene
Y=YScene('../ExportedProject/Assets/Mount Holly Estate.unity')
N=json.load(open('names_upper.json'))
items={}
for m in re.finditer(rb'\n  m_Name: (You [^\n]+)\n',Y.d):
    nm=m.group(1).decode('utf-8','replace')
    a=Y.d.rfind(b'\n--- !u!1 &',0,m.start()); go=int(re.match(rb'\n--- !u!1 &(-?\d+)',Y.d[a:a+40]).group(1))
    parts=[p for p in Y.walk(go) if re.match(r'(First Letter|Item Name)',p[0].rsplit('/',1)[1])]
    if parts: items.setdefault(nm,[]).extend(parts)
groups=[]; missing=set()
for item,parts in items.items():
    g={}
    for path,pid,txt,size in parts: g.setdefault(path.rsplit('/',1)[0],[]).append((path.rsplit('/',1)[1],pid,txt,size))
    for grp,ps in g.items():
        if not any(p[0].startswith('First Letter') for p in ps): continue
        words=[]; 
        for nm,pid,txt,size in ps:
            t=txt.strip('"\'')
            if nm.startswith('First Letter') or not words: words.append(t)
            else: words[-1]+=t
        name=' '.join(words).upper()
        zh=N.get(name)
        if zh is None: missing.add((item,name))
        groups.append({'item':item,'group':grp,'name':name,'zh':zh,'parts':ps})
json.dump(groups,open('title_groups.json','w'),ensure_ascii=False,indent=0)
print('items',len(items),'groups',len(groups),'missing names',len(missing))
for x in sorted(missing): print('  MISSING',x)
