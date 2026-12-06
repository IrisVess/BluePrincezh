import re,json
import numpy as np
def qrot(q):
    x,y,z,w=q
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
def v3(s,k):
    m=re.search(r'\n  '+k+r': \{x: ([-\d.eE]+), y: ([-\d.eE]+), z: ([-\d.eE]+)(?:, w: ([-\d.eE]+))?\}',s)
    return [float(g) for g in m.groups() if g is not None]
def v2(s,k):
    m=re.search(r'\n  '+k+r': \{x: ([-\d.eE]+), y: ([-\d.eE]+)\}',s); return float(m.group(1)),float(m.group(2))
def part_info(Y,pid):
    b=Y.blk(pid)[1]; go=int(re.search(r'm_GameObject: \{fileID: (-?\d+)\}',b).group(1))
    tb=Y.blk(Y.transform(go))[1]
    g=lambda k:float(re.search(r'\n  '+k+r': ([-\d.eE]+)',b).group(1))
    lp=v3(tb,'m_LocalPosition'); ap=v2(tb,'m_AnchoredPosition'); pos=np.array([ap[0],ap[1],lp[2]])
    mg=re.search(r'\n  m_margin: \{x: ([-\d.eE]+), y: ([-\d.eE]+), z: ([-\d.eE]+), w: ([-\d.eE]+)\}',b)
    return dict(pos=pos,rot=qrot(v3(tb,'m_LocalRotation')),scale=np.array(v3(tb,'m_LocalScale')),size=v2(tb,'m_SizeDelta'),
        pivot=v2(tb,'m_Pivot'),h=int(g('m_HorizontalAlignment')),v=int(g('m_VerticalAlignment')),cs=g('m_characterSpacing'),
        margin=tuple(float(x) for x in mg.groups()) if mg else (0,0,0,0),
        parent=re.search(r'm_Father: \{fileID: (-?\d+)\}',tb).group(1),auto=int(g('m_enableAutoSizing')))
def rel(a,b):
    """position of b's pivot in a's text plane, in a's size units (1 local unit = 10 size units)"""
    d=b['pos']-a['pos']; loc=a['rot'].T@d/a['scale']; return loc*10
