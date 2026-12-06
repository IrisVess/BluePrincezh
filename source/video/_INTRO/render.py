import cv2,numpy as np,json,sys,subprocess,os
from vlib import render,blend
S,E=int(sys.argv[1]),int(sys.argv[2])
V="../ExportedProject/Assets/VideoClip/_INTRO.m4v"
Z=json.load(open('subs_zh.json')); FR=json.load(open('frames.json'))
# ---- subtitles
SUBS=[]
for a,b,t in Z['subs']:
    mx=[FR[i][2] for i in range(a,b+1)]; P=float(np.percentile(mx,90))
    SUBS.append((a,b,P,render([(t,34)],color=(236,236,236))))
def sub_alpha(i,a,b,P):
    if a<=i<=b: return 1.0
    return None
# ---- credits
CRED=json.load(open('cred_env.json')) if os.path.exists('cred_env.json') else None
CC=[]
WIN={240:(204,388),432:(399,578),624:(579,819)}  # measured: text visible 208-383, 403-575, 582-815
if CRED:
    col=tuple(CRED['color'])
    CC.append((240,384,536,render([("Dogubomb 出品",34)],color=col,track=0.22)))
    CC.append((432,576,536,render([("联合 Raw Fury 呈现",34)],color=col,track=0.22)))
    CC.append((624,816,516,render([("游戏制作",26),("唐达·罗斯",42)],color=col,track=0.3,lead=1.7)))
# ---- paragraph
PA=(2236,2585)
if S<PA[1] and E>PA[0]:
    from para2 import bg_for,BOX,dis,fillflow
    from para import W,REFF,DOOR
    PTXT=render([(l,54) for l in Z['para'].split('\n')],color=(238,236,232),lead=1.5,shadow=3)
cap=cv2.VideoCapture(V); cap.set(cv2.CAP_PROP_POS_FRAMES,S)
enc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','1920x1080','-r','24','-i','-',
  '-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-profile:v','high','-level','4.1','-g','48','-x264-params','keyint=48:min-keyint=48:scenecut=0',f'chunk_{S:05d}.mp4'],stdin=subprocess.PIPE)
lastF=None; lastG=None; plog=[]
gx,gy=np.meshgrid(np.arange(1920,dtype=np.float32),np.arange(1080,dtype=np.float32))
for i in range(S,E):
    ok,f=cap.read()
    if not ok: break
    # credits
    for a,b,cy,(ta,sh,col) in CC:
        if WIN[a][0]<=i<=WIN[a][1]:
            mx=float(f[440:600,300:1620].max()); al=float(np.clip((mx-5)/(CRED['P'][str(a)]-5),0,1))
            f[440:600,300:1620]=0
            blend(f,ta,sh,col,960,cy,al)
    # subtitles
    if 1060<=i<=3700: f[945:1075]=0
    for a,b,P,(ta,sh,col) in SUBS:
        al=sub_alpha(i,a,b,P)
        if al is not None:
            f[945:1075]=0; blend(f,ta,sh,col,960,989,al)
    # paragraph
    if PA[0]<=i<PA[1]:
        ff=f.astype(np.float32)
        dk=cv2.warpAffine(REFF,W(i),(1920,1080),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REFLECT)
        if i<2508:
            g1=cv2.cvtColor(f,cv2.COLOR_BGR2GRAY); g2=cv2.cvtColor(np.clip(dk,0,255).astype(np.uint8),cv2.COLOR_BGR2GRAY)
            F=fillflow(dis.calc(g1,g2,None),BOX>0)
            dr=cv2.remap(dk,gx+F[...,0],gy+F[...,1],cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
            ex=BOX>0; wg=(~ex).astype(np.float32)
            num=cv2.GaussianBlur(ff.mean(2)*wg,(0,0),15); den=cv2.GaussianBlur(dr.mean(2)*wg,(0,0),15)
            G=np.clip((num+2)/(den+2),0.6,1.6)[...,None]
            b=dr*G; lastF,lastG=F,G
        if i>=2490:
            if i>=2508: F,G=lastF,lastG
            dr2=cv2.remap(dk,gx+F[...,0],gy+F[...,1],cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)*G
            sel=(BOX==0); sel[:250]=False; sel[800:]=False; sel[:,:150]=False; sel[:,1770:]=False
            X=np.stack([dr2[sel].ravel(),DOOR[sel].ravel(),np.ones(sel.sum()*3)],1); y=ff[sel].ravel()
            co=np.linalg.lstsq(X[::5],y[::5],rcond=None)[0]
            b2=co[0]*dr2+co[1]*DOOR+co[2]
            if i<2508:
                w=(i-2490)/18.0; b=b*(1-w)+b2*w
            else: b=b2
        dl=(ff-b).mean(2)
        p=float(np.percentile(dl[BOX>0],99.7)); al=float(np.clip((p-32)/(232-32),0,1)); plog.append((i,round(p,1),round(al,3)))
        thr=max(9.0,0.1*p)
        br=((dl>thr)&(BOX>0)).astype(np.uint8)
        br=cv2.morphologyEx(br,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
        near=cv2.dilate(br,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(41,41)))>0
        dk=((dl<-max(6.0,0.05*p))&near).astype(np.uint8)
        m=cv2.dilate(br|dk,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(13,13))).astype(np.float32)
        m=cv2.GaussianBlur(m,(0,0),1.5)[...,None]
        ff=ff*(1-m)+b*m
        f=np.clip(ff,0,255).astype(np.uint8)
        ta,sh,col=PTXT; blend(f,ta,sh,col,960,484,al,shadow_strength=0.75)
    enc.stdin.write(f.tobytes())
enc.stdin.close(); enc.wait()
if plog: json.dump(plog,open(f'plog_{S}.json','w'))
print('done',S,E)
