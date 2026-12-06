import numpy as np,cv2,json,os,dxt5,sys
G=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/sharedassets1.assets.resS'); OFF=4095680; N=4194304
P=os.path.expanduser('~/mnt/!!!!!/gemini_pack/')
boxes=json.load(open(P+'logos/boxes.json'))
f=open(G,'rb'); f.seek(OFF); buf=bytearray(f.read(N)); f.close()
atlas=dxt5.decode(bytes(buf),2048,2048)[::-1].copy()   # top-down RGBA
new=atlas.astype(np.float32).copy()
M=np.array([255,0,255],np.float32)
touched=[]
for n in ['you_found','you_bought','you_assembled','you_dug_up']:
    x0,y0,x1,y1=boxes[n]; W,H=x1-x0,y1-y0
    g=cv2.cvtColor(cv2.imread(P+f'logodone/{n}_zh.png'),cv2.COLOR_BGR2RGB).astype(np.float32)
    g=cv2.resize(g,(W,H),interpolation=cv2.INTER_AREA)
    d=np.sqrt(((g-M)**2).sum(-1)); a=np.clip((d-60)/90,0,1)
    a=cv2.GaussianBlur(a,(0,0),0.6)
    col=np.where(a[...,None]>0.05,(g-(1-a[...,None])*M)/np.maximum(a[...,None],0.05),0); col=np.clip(col,0,255)
    orig=atlas[y0:y1,x0:x1].astype(np.float32)
    om=(orig[...,3]>8).astype(np.uint8)
    nc,lab,st,_=cv2.connectedComponentsWithStats(om)
    big=1+np.argmax(st[1:,4]); frag=((lab>0)&(lab!=big)).astype(np.uint8)
    frag=cv2.dilate(frag,np.ones((7,7),np.uint8))>0
    out=np.dstack([col,a*255])
    out[frag]=orig[frag]
    new[y0:y1,x0:x1]=out; touched.append((x0,y0,x1,y1))
    print(n,'logo px',int((a>0.5).sum()),'frag px',int(frag.sum()))
S=new[::-1]  # storage orientation
cnt=0
for x0,y0,x1,y1 in touched:
    sy0,sy1=2048-y1,2048-y0
    for rb in range(sy0//4,(sy1+3)//4):
        for cb in range(x0//4,(x1+3)//4):
            px=S[rb*4:rb*4+4,cb*4:cb*4+4].reshape(16,4)
            o=(rb*512+cb)*16; buf[o:o+16]=dxt5.encode_block(px); cnt+=1
chk=dxt5.decode(bytes(buf),2048,2048)[::-1]
err=np.abs(chk.astype(np.float32)-new)[...,:3][new[...,3]>128].mean()
print('blocks',cnt,'mean rgb err on opaque px',round(float(err),2))
prev=[]
for x0,y0,x1,y1 in touched:
    c=chk[y0:y1,x0:x1].astype(np.float32); a=c[...,3:]/255; bg=np.full_like(c[...,:3],(90,110,130))
    prev.append(cv2.resize((c[...,:3]*a+bg*(1-a)).astype(np.uint8),(300,int(300*(y1-y0)/(x1-x0)))))
Hm=max(p.shape[0] for p in prev); prev=[np.pad(p,((0,Hm-p.shape[0]),(0,10),(0,0))) for p in prev]
cv2.imwrite(os.path.expanduser('~/mnt/!!!!!/video_work/logo_preview.jpg'),cv2.cvtColor(np.hstack(prev),cv2.COLOR_RGB2BGR))
if len(sys.argv)>1 and sys.argv[1]=='write':
    with open(G,'r+b') as f: f.seek(OFF); f.write(bytes(buf))
    print('written')
