import sys,os,json,re
sys.path.insert(0,'.')
from sfile import SFile,rebuild,replace_text
FM=json.load(open('align/font_metrics.json'))['VersicaSerif SDF darkoutline']
G=json.load(open('title_groups.json'))
MAN={"KNIGHT’S SHIELD":"骑士盾牌","KEY SECRET GARDEN":"秘密花园钥匙","DEPOSIT BOX KEY":"保管箱钥匙","IVORY DIE":"象牙骰子",
"SCRAP PAPEROF":"碎纸片","TURNIP":"芜菁","WIND   UP- KEY":"发条钥匙","OLD SHOE":"旧鞋子","BRICK":"砖块","OLD CAN TIN":"旧锡罐",
"NAIL":"钉子","ROCK":"石头","THE BULLSEYE TROPHY":"靶心奖杯","FILE CABINET KEY":"文件柜钥匙","CROWNOF THE":"蓝图之冠",
"THE CURSED TROPHY":"诅咒奖杯","THE D   ARE TROPHY BIRD":"挑战鸟奖杯","THE D   Y       NE TROPHY OA":"第一天奖杯",
"THE DIPLOMA TROPHY":"毕业证书奖杯","THE TROPHY DRAFTING":"抽选奖杯","THE EXPLORERS TROPHY,":"探险家奖杯","THE FULL HOUSE TROPHY":"满屋奖杯",
"GEAR WRENCH":"齿轮扳手","THE INHERITANCE TROPHY":"继承奖杯","A SANCTUM K EY":"圣所钥匙","A SANCTUM KEY":"圣所钥匙","KEY 8":"8 号钥匙",
"LUNCH BOX":"午餐盒","ROYAL SCEPTER ROYAL SCEPTER":"皇家权杖","KEY ARIESOF":"艾瑞斯之钥","THE 8 TROPHY 8":"8 号奖杯",
"THE TROPHYOF INVENTION":"发明奖杯","THE TROPHY OF SIGILS":"纹章奖杯","THE TROPHY OF SPEED":"速度奖杯","THE TROPHYOF TROPHIES":"奖杯之奖杯",
"THE TROPHY OF WEALTH":"财富奖杯","POWERED ELECTROMAGNET":"通电电磁铁","PICK SOUND AMPLIFIER":"撬锁扩音器","COFFERS MT. HOLLY":"霍利山金库"}
TITLE=re.compile(r"^(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{1,14}(?:</color>)?(?:(?:<color=#[0-9A-Fa-f]{6}>)?[A-Z0-9’'\-\.,]{0,14}(?:</color>)?)*$")
D=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/')
S=SFile(D+'level2.bak')
changes={}; report=[]; skipped=[]
for g in G:
    name=g['name']; zh=g['zh'] or (MAN.get(name) if not name.startswith('PR<') else '棱镜钥匙')
    if name.startswith('CURSED EFFIGY'): zh='诅咒人偶'
    if not zh: skipped.append(name); continue
    ps=[p for p in g['parts'] if TITLE.match(p[2].strip('"\'').replace(' ','')) ]
    if not ps: skipped.append(name); continue
    main=None
    for k,(nm,pid,txt,size) in enumerate(ps):
        if nm.startswith('Item Name') and k>0 and ps[k-1][0].startswith('First Letter'):
            main=(pid,size,ps[k-1]); break
    if main is None:
        nm,pid,txt,size=next((p for p in ps if p[0].startswith('Item Name')),ps[0]); main=(pid,size,None)
    for nm,pid,txt,size in ps:
        raw=txt[1:-1] if len(txt)>1 and txt[0]==txt[-1] and txt[0] in '"\'' else txt
        if pid==main[0]:
            cap=main[2]
            if cap:
                c=cap[2].strip('"\''); w=FM['adv'].get(str(ord(c[0])),40)/FM['pointSize']*cap[3]/size
                new='<space=-%.2fem><size=120%%>%s</size>'%(w,zh)
            else:
                new='<size=%d%%>%s</size>'%(120 if nm.startswith('Item') else 60, zh)
        else: new=''
        if pid in changes: continue
        try: changes[pid]=replace_text(S,pid,raw,new)
        except Exception as ex: report.append(('ERR',name,nm,repr(raw),str(ex)))
print('groups',len(G),'objects to change',len(changes),'errors',len(report),'skipped',len(skipped))
for r in report[:15]: print(*r)
for s in skipped: print('SKIP',s)
nb=rebuild(S,changes); open('/tmp/level2.new','wb').write(nb)
T=SFile('/tmp/level2.new'); bad=0
for a,b in zip(S.objs,T.objs):
    want=changes.get(a[0]) or S.data(a)
    if a[0]!=b[0] or T.data(b)!=want: bad+=1
print('verify: objects',len(T.objs),'mismatches',bad)
if bad==0 and not report and len(sys.argv)>1 and sys.argv[1]=='write':
    open(D+'level2','wb').write(nb); print('written level2')
