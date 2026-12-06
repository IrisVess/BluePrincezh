import numpy as np,cv2,json,os,sys,dxt5
D=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/')
P=os.path.expanduser('~/mnt/!!!!!/gemini_pack/物品栏与抽选/')
L=json.load(open(P+'layout.json'))
def unmix(bgr):
    I=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB).astype(np.float64)
    BG=np.median(I.reshape(-1,3),0)
    dist=np.linalg.norm(I-BG,axis=2)
    s=max(np.percentile(dist,99.5),0.8*np.linalg.norm(np.array([255,255,255])-BG))
    a=np.clip(dist/s,0,1); a[a<0.08]=0
    col=np.where(a[...,None]>0.01,BG+(I-BG)/np.maximum(a[...,None],0.01),0)
    return np.dstack([np.clip(col,0,255),a*255])
def changed_blocks(new,base):
    nb=dxt5.to_blocks(new[::-1]); bb=dxt5.to_blocks(base[::-1])
    both_clear=(nb[...,3].max(1)<8)&(bb[...,3].max(1)<8)
    diff=np.abs(nb-bb).max((1,2))
    return np.where((diff>6)&~both_clear)[0], nb
def patch(buf,new,base):
    idx,nb=changed_blocks(new,base)
    enc=dxt5.encode_blocks(nb[idx])
    b=bytearray(buf)
    for j,i in enumerate(idx): b[i*16:i*16+16]=enc[j].tobytes()
    return bytes(b),len(idx)
def read(path,off):
    f=open(path,'rb'); f.seek(off); return f.read(4194304)
out={}
# ---------- inventory atlas (2 copies)
R0=D+'sharedassets0.assets.resS'
for tag,off in [('copy1',8437792),('copy2',37601280)]:
    buf=read(R0,off); base=dxt5.decode(buf,2048,2048)[::-1].astype(np.float64); new=base.copy()
    for k,(x0,y0,x1,y1) in L['inventory']['tiles'].items():
        g=P+f'生成/物品栏_{k}_zh.png'; o=cv2.imread(P+f'物品栏_{k}.png'); z=cv2.imread(g)
        if z is None or np.abs(cv2.resize(z,(o.shape[1],o.shape[0])).astype(int)-o.astype(int)).mean()<1: continue
        z=cv2.resize(z,(x1-x0,y1-y0),interpolation=cv2.INTER_AREA)
        new[y0:y1,x0:x1]=unmix(z)
    if tag=='copy2':
        new[1692:1813,1585:2048]=base[1692:1813,1585:2048]
    nbuf,n=patch(buf,new,base); out[('inv',tag)]=(R0,off,nbuf)
    chk=dxt5.decode(nbuf,2048,2048)[::-1].astype(np.float64); m=new[...,3]>128
    print(tag,'blocks changed',n,'mean rgb err',round(np.abs(chk-new)[...,:3][m].mean(),2))
    if tag=='copy1':
        a=chk[...,3:]/255; v=(chk[...,:3]*a+np.array([30,63,138])*(1-a)); cv2.imwrite('../video_work/inv_preview.jpg',cv2.cvtColor(cv2.resize(v,(1400,1400)).astype(np.uint8),cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,88])
# ---------- draftsheet
R1=D+'resources.assets.resS'; off=25128960
buf=read(R1,off); base=dxt5.decode(buf,2048,2048)[::-1].astype(np.float64); new=base.copy()
from PIL import Image,ImageDraw,ImageFont
def render_select(w,h,bx0,by0,bx1,by1):
    S=4; F=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',30*S,index=2)
    txt='选择要抽选的房间'; th=(by1-by0+1)*S; tw=(bx1-bx0+1)*S
    gw=[F.getbbox(c)[2]-F.getbbox(c)[0] for c in txt]; gap=(tw-sum(gw))/(len(txt)-1)
    fill=Image.new('L',(w*S,h*S),0); d=ImageDraw.Draw(fill); x=bx0*S
    bb=F.getbbox('选'); y=by0*S+(th-(bb[3]-bb[1]))//2-bb[1]
    for c,g in zip(txt,gw):
        d.text((x-F.getbbox(c)[0],y),c,font=F,fill=255); x+=g+gap
    fa=np.asarray(fill).astype(np.float32)/255
    ol=cv2.dilate(fa,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*S*2+1,2*S*2+1)))
    fa=cv2.resize(fa,(w,h),interpolation=cv2.INTER_AREA); ol=cv2.resize(ol,(w,h),interpolation=cv2.INTER_AREA)
    rgb=np.repeat((fa/np.maximum(ol,1e-3)*255)[...,None],3,2)
    return np.dstack([np.clip(rgb,0,255),ol*255])
for k,(x0,y0,x1,y1,s) in L['draftsheet']['crops'].items():
    if k=='抽选标题_SELECT':
        new[y0:y1,x0:x1]=render_select(x1-x0,y1-y0,42,32,654,57); continue
    z=cv2.imread(P+f'生成/{k}_zh.png'); z=cv2.resize(z,(x1-x0,y1-y0),interpolation=cv2.INTER_AREA)
    new[y0:y1,x0:x1]=unmix(z)
nbuf,n=patch(buf,new,base); out[('draft',)]=(R1,off,nbuf)
chk=dxt5.decode(nbuf,2048,2048)[::-1].astype(np.float64)
print('draftsheet blocks changed',n)
crops=[]
for k,(x0,y0,x1,y1,s) in L['draftsheet']['crops'].items():
    c=chk[y0:y1,x0:x1]; a=c[...,3:]/255; v=c[...,:3]*a+np.array([30,63,138])*(1-a)
    v=cv2.resize(v,None,fx=3 if s==1 else 2,fy=3 if s==1 else 2); crops.append(cv2.cvtColor(v.astype(np.uint8),cv2.COLOR_RGB2BGR))
W=max(c.shape[1] for c in crops); cv2.imwrite('../video_work/draft_preview.jpg',np.vstack([np.pad(c,((0,10),(0,W-c.shape[1]),(0,0))) for c in crops]))
if len(sys.argv)>1 and sys.argv[1]=='write':
    if not os.path.exists(R1+'.bak'):
        import shutil; shutil.copyfile(R1,R1+'.bak')
    for (path,off,nb) in out.values():
        with open(path,'r+b') as f: f.seek(off); f.write(nb)
        with open(path,'rb') as f: f.seek(off); assert f.read(len(nb))==nb
    print('written', len(out),'textures')
