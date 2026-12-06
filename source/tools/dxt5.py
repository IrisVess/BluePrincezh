import numpy as np
def _c565(c):
    r=((c>>11)&31)*255//31; g=((c>>5)&63)*255//63; b=(c&31)*255//31
    return np.stack([r,g,b],-1).astype(np.float32)
def decode(buf,w,h):
    """DXT5 -> RGBA uint8 (h,w,4), rows in storage order (Unity: bottom-up)"""
    bw,bh=w//4,h//4
    a=np.frombuffer(buf,np.uint8).reshape(bh,bw,16)
    a0=a[...,0].astype(np.int32); a1=a[...,1].astype(np.int32)
    abits=np.zeros((bh,bw),np.uint64)
    for k in range(6): abits|=a[...,2+k].astype(np.uint64)<<np.uint64(8*k)
    ai=np.stack([((abits>>np.uint64(3*i))&np.uint64(7)).astype(np.int32) for i in range(16)],-1)
    pal=np.zeros((bh,bw,8),np.float32); pal[...,0]=a0; pal[...,1]=a1
    m=a0>a1
    for i in range(1,7): pal[...,1+i]=np.where(m,((7-i)*a0+i*a1)/7,0)
    for i in range(1,5): pal[...,1+i]=np.where(m,pal[...,1+i],((5-i)*a0+i*a1)/5)
    pal[...,6]=np.where(m,pal[...,6],0); pal[...,7]=np.where(m,pal[...,7],255)
    alpha=np.take_along_axis(pal,ai,-1)
    c0=a[...,8].astype(np.int32)|(a[...,9].astype(np.int32)<<8); c1=a[...,10].astype(np.int32)|(a[...,11].astype(np.int32)<<8)
    C0=_c565(c0); C1=_c565(c1)
    cp=np.stack([C0,C1,(2*C0+C1)/3,(C0+2*C1)/3],2)
    bits=a[...,12].astype(np.uint32)|(a[...,13].astype(np.uint32)<<8)|(a[...,14].astype(np.uint32)<<16)|(a[...,15].astype(np.uint32)<<24)
    ci=np.stack([((bits>>(2*i))&3).astype(np.int32) for i in range(16)],-1)
    col=np.take_along_axis(cp,ci[...,None].repeat(3,-1),2)
    out=np.concatenate([col,alpha[...,None]],-1).reshape(bh,bw,4,4,4).transpose(0,2,1,3,4).reshape(h,w,4)
    return np.clip(out+0.5,0,255).astype(np.uint8)
def _to565(c):
    c=np.clip(c,0,255); return (int(c[0])*31//255+ (1 if (int(c[0])*31%255)>127 else 0))<<11 | (int(round(c[1]*63/255)))<<5 | int(round(c[2]*31/255))
def encode_block(px):
    """px (16,4) float RGBA -> 16 bytes DXT5"""
    al=px[:,3]; amax,amin=int(round(al.max())),int(round(al.min()))
    if amax==amin:
        a0,a1=amax,amin; idx=np.zeros(16,np.int64)
    else:
        a0,a1=amax,amin
        pal=np.array([a0,a1]+[((7-i)*a0+i*a1)/7 for i in range(1,7)])
        idx=np.abs(al[:,None]-pal[None]).argmin(1)
    ab=0
    for i,v in enumerate(idx): ab|=int(v)<<(3*i)
    rgb=px[:,:3]; w=(al>8).astype(np.float32)+1e-3
    mean=(rgb*w[:,None]).sum(0)/w.sum(); d=rgb-mean
    cov=(d*w[:,None]).T@d
    ev=np.linalg.eigh(cov)[1][:,-1]
    t=d@ev; lo=mean+ev*t.min(); hi=mean+ev*t.max()
    c0,c1=_to565(hi),_to565(lo)
    if c0<c1: c0,c1=c1,c0
    if c0==c1:
        cidx=np.zeros(16,np.int64)
    else:
        C0=_c565(np.array(c0)); C1=_c565(np.array(c1))
        pal=np.stack([C0,C1,(2*C0+C1)/3,(C0+2*C1)/3])
        cidx=((rgb[:,None,:]-pal[None])**2).sum(-1).argmin(1)
    cb=0
    for i,v in enumerate(cidx): cb|=int(v)<<(2*i)
    return bytes([a0,a1])+ab.to_bytes(6,'little')+c0.to_bytes(2,'little')+c1.to_bytes(2,'little')+cb.to_bytes(4,'little')

def _q565(c):
    c=np.clip(c,0,255)
    r=np.round(c[...,0]*31/255).astype(np.int64); g=np.round(c[...,1]*63/255).astype(np.int64); b=np.round(c[...,2]*31/255).astype(np.int64)
    return (r<<11)|(g<<5)|b
def encode_blocks(px):
    """px: (N,16,4) float RGBA -> (N,16) uint8 DXT5, vectorized"""
    N=px.shape[0]; out=np.zeros((N,16),np.uint8)
    al=np.clip(np.round(px[...,3]),0,255)
    a0=al.max(1); a1=al.min(1)
    pal=np.stack([a0,a1]+[((7-i)*a0+i*a1)/7 for i in range(1,7)],1)          # (N,8)
    ai=np.abs(al[:,:,None]-pal[:,None,:]).argmin(2).astype(np.int64)
    ai[a0==a1]=0
    abits=np.zeros(N,np.int64)
    for i in range(16): abits|=ai[:,i]<<(3*i)
    out[:,0]=a0.astype(np.uint8); out[:,1]=a1.astype(np.uint8)
    for k in range(6): out[:,2+k]=((abits>>(8*k))&255).astype(np.uint8)
    rgb=px[...,:3]; w=(px[...,3]>8).astype(np.float64)+1e-3
    mean=(rgb*w[...,None]).sum(1)/w.sum(1)[:,None]; d=rgb-mean[:,None]
    cov=np.einsum('nk,nki,nkj->nij',w,d,d)
    v=np.ones((N,3))/np.sqrt(3)
    for _ in range(8):
        v=np.einsum('nij,nj->ni',cov,v); n=np.linalg.norm(v,axis=1,keepdims=True); v=np.where(n>1e-9,v/np.maximum(n,1e-9),1/np.sqrt(3))
    t=np.einsum('nki,ni->nk',d,v)
    tmin=np.where(w>0.5,t,np.inf).min(1); tmax=np.where(w>0.5,t,-np.inf).max(1)
    tmin=np.where(np.isfinite(tmin),tmin,0); tmax=np.where(np.isfinite(tmax),tmax,0)
    hi=mean+v*tmax[:,None]; lo=mean+v*tmin[:,None]
    c0=_q565(hi); c1=_q565(lo)
    sw=c0<c1; c0,c1=np.where(sw,c1,c0),np.where(sw,c0,c1)
    def dec(c): return np.stack([((c>>11)&31)*255//31,((c>>5)&63)*255//63,(c&31)*255//31],-1).astype(np.float64)
    C0=dec(c0); C1=dec(c1)
    cp=np.stack([C0,C1,(2*C0+C1)/3,(C0+2*C1)/3],1)                              # (N,4,3)
    ci=((rgb[:,:,None,:]-cp[:,None,:,:])**2).sum(-1).argmin(2).astype(np.int64)
    ci[c0==c1]=0
    cbits=np.zeros(N,np.int64)
    for i in range(16): cbits|=ci[:,i]<<(2*i)
    out[:,8]=(c0&255).astype(np.uint8); out[:,9]=(c0>>8).astype(np.uint8); out[:,10]=(c1&255).astype(np.uint8); out[:,11]=(c1>>8).astype(np.uint8)
    for k in range(4): out[:,12+k]=((cbits>>(8*k))&255).astype(np.uint8)
    return out
def to_blocks(img):   # (H,W,4) storage-orientation -> (N,16,4), N row-major blocks
    H,W=img.shape[:2]
    return img.reshape(H//4,4,W//4,4,4).transpose(0,2,1,3,4).reshape(-1,16,4)
