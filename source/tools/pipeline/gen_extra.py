"""Generate rows for strings the game builds at runtime (house names) and a few fragments.
Writes full/extra_rows.json (added if missing) and full/override_rows.json (forced)."""
import json,itertools
H=json.load(open('/mnt/user-data/uploads/!!!!!/_工作文件/tools/houselists.json',encoding='utf-8'))
sp,sh,sf=H['PREFIX NAMES33544'],H['HOUSE NAMES33544'],H['SUFFIX NAMES33544']
zp,zh_=H['PREFIX NAMES65761'],H['HOUSE NAMES65761']
P={'':'','Abandoned':'废弃的','Pitiful':'寒酸的','Pitiful ':'寒酸的','Cramped':'局促的','Humble':'简朴的','Snug Little':'温馨小巧的',
'Small':'小','Quaint':'别致的','Cozy':'舒适的','Charming':'迷人的','Rustic':'乡村','Mid-sized':'中等','Ordinary':'普通',
'Prosaic':'平淡无奇的','Respectable':'体面的','Sizeable':'宽敞的','Stately':'庄严的','Impressive':'气派的','Grand':'宏伟的',
'Baronial':'男爵级','Lavish':'奢华的','Opulent':'富丽的','Palatial':'宫殿般的','Resplendent':'金碧辉煌的','Perfect':'完美的',
'Academic':'学术','Dreamy':'梦幻','Her Ladyship\'s':'夫人的','Garden':'花园','West Facing':'朝西的','East Facing':'朝东的',
'Sports':'运动','Sacred':'神圣','Archaeological':'考古','Corporate':'企业','Architect\'s':'建筑师的','Temporal':'时间',
'Crimson':'绯红','Scarlet':'猩红','Noteworthy':'引人注目的','Clockwork':'发条','Perplexing':'令人困惑的','Red':'红色','Royal':'皇家'}
HS={'':'宅子','Project':'工程','Bungalow':'平房','Cottage':'农舍','Villa':'别墅','Manor':'庄园','Chateau':'府邸',
'University':'大学','Dreamhouse':'梦想之家','Shopping Center':'购物中心','Concert Hall':'音乐厅','Menagerie':'动物园',
'Campus':'校园','Athletic Center':'体育中心','Cathedral':'大教堂','Excavation Site':'发掘现场','Warehouse':'仓库','Hotel':'酒店',
'Schoolhouse':'校舍','Museum':'博物馆','Hunting Lodge':'狩猎小屋','Banquet Hall':'宴会厅','Bed & Breakfast':'民宿',
'House of Games':'游戏之屋','House of Cogs':'齿轮之屋','Jigsaw House':'拼图之屋','Inn':'旅馆','Castle':'城堡'}
SF={'':'','of Dreams':'梦中的','of the Dead':'亡者的','of Prayers':'祈祷的','of Unfathomable Riches':'藏有无尽财富的',
'of Fire & Ice':'冰与火的','of Tomorrow':'明日的','of Games':'游戏的'}
size_pairs=set(zip(zp,zh_))
rows={}
def add(p,h,s):
    en='<nobr>'+p+' '+h+' '+s
    z=SF[s]+P[p]+HS[h]
    if s=='of Games' and h=='House of Games': z=P[p]+'游戏之屋'
    rows[en]='<nobr>'+z+' '
for p,h in sorted(size_pairs): add(p,h,'')
for p in sorted(set(zp)):
    for h in sorted(set(zh_)): add(p,h,'')
for i in range(len(sp)):
    ps=[sp[i]] if sp[i] else sorted(set(zp)); hs=[sh[i]] if sh[i] else sorted(set(zh_))
    for p in ps:
        for h in hs: add(p,h,sf[i])
rows['ST. HOLLY']='圣霍利山'
INV='<alpha=#00>.</alpha>'
pres={'A FEW UNIMPRESSIVE':'几颗毫不起眼的','A STAFF PREPARED':'员工准备的','THE':INV,',':INV,'of':INV,'KIT':INV,'A S':'一颗',
'AN AEROSOL CAN OF':'一罐喷雾式的','A GARDEN READY':'园艺专用的','AN  ADJUSTABLE':'一把可调节的','ONE OF THE LOST':'失落的',
'IT CONTAINS':'内含','IT CONTAINS\\n  <i><size=3.5>AND</i>':'内含\\n  <i><size=3.5>以及</i>','A LONG BURIED':'一把埋藏已久的',
'A RATHER CRUDE':'一面相当粗糙的','THE PROVERBIAL':'俗话说的','THREE ORDINARY':'三颗普通的','A RATHER DIRTY':'一枚相当脏的',
'THREE OLD':'三把旧','AN UNREMARKABLE':'一块平平无奇的','A WORTHLESS OLD':'一块毫无价值的旧','A  FORMIDABLE':'一把令人生畏的',
'A SELF IGNITING':'一支可自燃的','A VERY VALUABLE':'一枚非常珍贵的'}
rows.update(pres)
# end-of-day stats labels: original layout pushes each label down with newlines (1.7244 em of size 2 = 3.449 units);
# the CJK font has a shorter line advance, so place each label with an explicit baseline offset instead.
PITCH=95.4375/67+0.30   # 1820modern lineHeight/pointSize + lineSpacing 30
ovr={}
for k,(en,zh) in enumerate([('\\nRank Reached:\\n','抵达排数：'),('\\n\\nSteps Taken:\\n','已走步数：'),('\\n\\n\\nItems Found:\\n','找到的物品：'),('\\n\\n\\n\\nNew Rooms:','新房间：')],1):
    ovr[en]='%s<voffset=%.3f>%s</voffset>'%(INV,-k*PITCH*2,zh)
ovr['A HOBBYIST']='一位业余爱好者的'

# terminal YES/NO: put 否 where NO starts (rasteroids, size 2: 8.634 em -> 17.27 units) so the cursor lines up
ovr['YES          NO']='是<pos=17.27>否'

rows.setdefault('PROFILE LOADED','存档已载入'); rows.setdefault('Scanning Disk','正在扫描磁盘')

# main-menu drop-cap headlines: rest-of-word object carries the Chinese, shifted left onto the cap position
# (unitless <space> = size units, independent of the plugin's font rescale); cap object hidden
ovr['ODE    ELECTION']='<space=-10.9><size=140%>模式选择</size>'
ovr['M       S']=INV
ovr['ELECT    LUEPRINT    ILE']='<space=-6.85><size=140%>选择蓝图存档</size>'
ovr['S       B           F']=INV
json.dump(dict(sorted(rows.items())),open('full/extra_rows.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)
json.dump(ovr,open('full/override_rows.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)

# greenhouse lever note: the handwritten WEST overlay sits between two lines; keep a gap there
NOTE_EN=' THE   <size=8>ANTECHAMBER</size>  LEVER\\n       IN  THE   GREENHOUSE  IS\\n               BROKEN   <b>AGAIN.</b>\\n\\nI  DON T  THINK  THERE  IS  ENOUGH\\nTIME  TO  PUT IN  ANOTHER  \\nWORK  ORDER  BEFORE SIMON   ARRIVES,  SO JUST MAKE  SURE  THE               AND   <size=8><b>EAST</b></size>\\nLEVERS  ARE  OPERATIONAL.'
ovr[NOTE_EN]=(' 温室里的   <size=8>前厅</size>  拉杆\\n       居然\\n               <b>又坏了。</b>\\n\\n我  觉得  在  西蒙  到达  之前\\n来不及  再提交  一份  工单  了，\\n'
    +' '*22+'所以  只要  确保\\n'+' '*21+'和   <size=8><b>东侧</b></size>\\n拉杆  能正常  运转  就行。')
# terminal upgrade-disk screen: "<ROOM> data has been" is built at runtime from the room name
import re as _re
_tsv={}
for _l in open('full/deployed_game_ja.tsv',encoding='utf-8'):
    if '\t' in _l and not _l.startswith('#'):
        _k,_v=_l.rstrip('\n').split('\t',1); _tsv[_k]=_v
_n=0
for _k,_v in _tsv.items():
    if _re.fullmatch(r"[A-Z][A-Z0-9' &\-]{2,24}",_k) and _re.fullmatch(r'[一-鿿·]{1,8}',_v):
        for _suf_en,_suf_zh in (('',''),('\\n','\\n')):
            rows.setdefault(_k+' data has been'+_suf_en,_v+'的数据已'+_suf_zh); _n+=1
print('data-has-been rows',_n)
json.dump(dict(sorted(rows.items())),open('full/extra_rows.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)
json.dump(ovr,open('full/override_rows.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)
print('extra',len(rows),'override',len(ovr))
for k in ['<nobr>Garden Cottage ','<nobr>Cozy Cottage ','<nobr>Dreamy Dreamhouse of Dreams','<nobr>Perplexing Jigsaw House ']: print(repr(k),repr(rows.get(k)))
print(ovr)
