import hashlib,json,os,struct,numpy as np
G=os.path.expanduser('~/mnt/Blue Prince/BLUE PRINCE_Data/'); OUT=os.path.expanduser('~/mnt/!!!!!/BluePrinceZH-private/')
VW=os.path.expanduser('~/mnt/!!!!!/video_work/')
sha=lambda b: hashlib.sha256(b).hexdigest()
PART=45*1024*1024
parts=[]; cur=bytearray(); entries=[]
def add(target,off,orig,new):
    global cur
    if len(cur)+len(new)>PART and cur: parts.append(bytes(cur)); cur=bytearray()
    entries.append({'file':target,'offset':off,'length':len(new),'origSha':sha(orig),'newSha':sha(new),'part':len(parts),'partOffset':len(cur)})
    cur+=new
def diff_ranges(a_path,b_path):
    A=open(a_path,'rb'); B=open(b_path,'rb'); CH=1<<16; off=0; rs=[]; c=None
    while True:
        a=A.read(CH); b=B.read(CH)
        if not a: break
        if a!=b:
            d=np.nonzero(np.frombuffer(a,np.uint8)!=np.frombuffer(b,np.uint8))[0]; s,e=off+int(d[0]),off+int(d[-1])+1
            if c and s-c[1]<4096: c[1]=e
            else:
                if c: rs.append(c)
                c=[s,e]
        off+=len(a)
    if c: rs.append(c)
    return rs
for name in ['sharedassets0.assets.resS','sharedassets1.assets.resS']:
    rs=diff_ranges(G+name+'.bak',G+name)
    fa=open(G+name+'.bak','rb'); fb=open(G+name,'rb')
    for s,e in rs:
        fa.seek(s); fb.seek(s); add(name,s,fa.read(e-s),fb.read(e-s))
    print(name,len(rs),'ranges',sum(e-s for s,e in rs))
# intro video inside resources.resource
OFF=935454256; K=8264572
new=open(VW+'_INTRO_zh_final.m4v','rb').read(); orig=open(VW+'_INTRO_original_backup.m4v','rb').read()
CH=40*1024*1024
for k in range(0,len(new),CH):
    add('resources.resource',OFF+k,orig[k:k+CH][:len(new[k:k+CH])],new[k:k+CH])
add('resources.assets',K+8,struct.pack('<Q',len(orig)),struct.pack('<Q',len(new)))
if cur: parts.append(bytes(cur))
for i,p in enumerate(parts): open(OUT+f'data/part{i:02d}.bin','wb').write(p)
json.dump({'game':'Blue Prince','note':'private backup of personal image/video localisation','entries':entries,'parts':[{'name':f'part{i:02d}.bin','sha':sha(p),'size':len(p)} for i,p in enumerate(parts)]},open(OUT+'manifest.json','w'),indent=1)
print('parts',len(parts),[len(p)//1048576 for p in parts],'entries',len(entries))
