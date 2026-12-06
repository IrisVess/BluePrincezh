import sys,os,json,re
sys.path.insert(0,'.')
from sfile import SFile,rebuild,replace_text
FM=json.load(open('align/font_metrics.json'))['VersicaSerif SDF darkoutline']
NAMES={'You Found Blueprint':'蓝图','You Found Ivory Dice':'象牙骰子','You Found Coin Purse':'零钱包'}
P=json.load(open('pilot_parts.json'))
D=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/')
S=SFile(D+'level2.bak')
changes={}; log=[]
for item,parts in P.items():
    groups={}
    for path,pid,txt,size in parts:
        grp=path.rsplit('/',1)[0]; nm=path.rsplit('/',1)[1]
        if re.match(r'(First Letter|Item Name)',nm): groups.setdefault(grp,[]).append((nm,pid,txt,size))
    for grp,ps in groups.items():
        main=None
        for k,(nm,pid,txt,size) in enumerate(ps):
            if nm.startswith('Item Name') and main is None and k>0 and ps[k-1][0].startswith('First Letter'):
                cap=ps[k-1]; main=(pid,txt,size,cap)
        for nm,pid,txt,size in ps:
            if main and pid==main[0]:
                cap=main[3]; w=FM['adv'][str(ord(cap[2]))]/FM['pointSize']*cap[3]/size
                new='<space=-%.2fem><size=120%%>%s</size>'%(w,NAMES[item])
            else: new=''
            changes[pid]=replace_text(S,pid,txt,new); log.append((item,grp.split('/')[-1],nm,txt,'->',new))
for l in log: print(*l)
nb=rebuild(S,changes)
# verify: reparse and compare every object
open('/tmp/level2.new','wb').write(nb)
T=SFile('/tmp/level2.new')
assert len(T.objs)==len(S.objs)
bad=0
for a,b in zip(S.objs,T.objs):
    assert a[0]==b[0]
    if a[0] in changes:
        if T.data(b)!=changes[a[0]]: bad+=1
    elif S.data(a)!=T.data(b): bad+=1
print('objects',len(T.objs),'changed',len(changes),'mismatches',bad,'size',len(nb))
if bad==0 and len(sys.argv)>1 and sys.argv[1]=='write':
    open(D+'level2','wb').write(nb); print('written level2')
