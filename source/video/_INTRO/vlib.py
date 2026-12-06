import cv2,numpy as np,json
from PIL import Image,ImageDraw,ImageFont
FONT='serif_sc_sub.otf'
_fc={}
def font(sz):
    if sz not in _fc: _fc[sz]=ImageFont.truetype(FONT,sz)
    return _fc[sz]
def render(lines,color=(235,235,235),track=0,lead=1.5,shadow=0):
    """lines: list of (text,size). returns float RGBA (H,W,4) 0..1 with color premult not applied"""
    ws=[];hs=[]
    for t,sz in lines:
        f=font(sz); w=sum(f.getlength(c) for c in t)+track*sz*max(len(t)-1,0); ws.append(w); hs.append(sz)
    W=int(max(ws))+40; H=int(sum(h*lead for h in hs))+40
    im=Image.new('L',(W,H),0); d=ImageDraw.Draw(im); y=20
    for (t,sz),w in zip(lines,ws):
        f=font(sz); x=(W-w)/2
        for c in t:
            d.text((x,y),c,font=f,fill=255); x+=f.getlength(c)+track*sz
        y+=sz*lead
    a=np.asarray(im).astype(np.float32)/255
    # crop to content
    ys,xs=np.where(a>0.02); a=a[ys.min():ys.max()+1, xs.min():xs.max()+1]
    a=np.pad(a,8)
    sh=None
    if shadow:
        sh=cv2.GaussianBlur(a,(0,0),shadow)
    return a,sh,np.array(color[::-1],np.float32)  # BGR
def blend(frame,a,sh,col,cx,cy,alpha,scale=1.0,shadow_strength=0.6):
    if alpha<=0.003: return
    if scale!=1.0:
        a=cv2.resize(a,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_CUBIC)
        if sh is not None: sh=cv2.resize(sh,(a.shape[1],a.shape[0]))
    h,w=a.shape; x0=int(round(cx-w/2)); y0=int(round(cy-h/2))
    roi=frame[y0:y0+h,x0:x0+w].astype(np.float32)
    if sh is not None:
        s=(sh*shadow_strength*alpha)[...,None]; roi=roi*(1-s)
    k=(a*alpha)[...,None]; roi=roi*(1-k)+col*k
    frame[y0:y0+h,x0:x0+w]=np.clip(roi,0,255).astype(np.uint8)
def erase_text(frame,y0,y1,x0,x1,thr=14):
    g=cv2.cvtColor(frame[y0:y1,x0:x1],cv2.COLOR_BGR2GRAY)
    op=cv2.morphologyEx(g,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
    th=cv2.subtract(g,op)
    m=(th>thr).astype(np.uint8)*255
    m=cv2.dilate(m,np.ones((5,5),np.uint8))
    frame[y0:y1,x0:x1]=cv2.inpaint(frame[y0:y1,x0:x1],m,5,cv2.INPAINT_TELEA)
    return th
