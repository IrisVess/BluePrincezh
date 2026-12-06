"""Extract every TextMeshPro text in the exported scenes with the layout fields that caused bugs:
font, size, style (bold/upper), lineSpacing, alignment, wrapping. Output: scene_texts.json"""
import re,os,json,glob,yaml,sys
A=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','ExportedProject','Assets')
guid={}
for m in glob.glob(os.path.join(A,'MonoBehaviour','*.asset.meta')):
    g=re.search(r'guid: ([0-9a-f]+)',open(m,encoding='utf-8',errors='replace').read())
    if g: guid[g.group(1)]=os.path.basename(m)[:-len('.asset.meta')]
F=['m_fontSize','m_fontStyle','m_lineSpacing','m_paragraphSpacing','m_HorizontalAlignment','m_VerticalAlignment','m_TextWrappingMode','m_characterSpacing','m_wordSpacing','m_isOrthographic','m_enableAutoSizing']
out=[]
for scene in ('Mount Holly Estate.unity','Main Menu.unity'):
    d=open(os.path.join(A,scene),encoding='utf-8',errors='replace').read()
    for blk in re.split(r'\n--- !u!',d):
        if not blk.startswith('114 ') or '\n  m_text:' not in blk: continue
        m=re.search(r'\n  m_text:(.*?)(?=\n  m_\w+:)',blk,re.S)
        try: txt=yaml.safe_load('t:'+m.group(1))['t']
        except Exception: continue
        if txt is None: txt=''
        r={'scene':scene[:-6],'id':int(blk.split('&')[1].split('\n')[0]),'text':str(txt)}
        for f in F:
            v=re.search(r'\n  '+f+r': ([^\n]*)',blk); r[f]=float(v.group(1)) if v and re.fullmatch(r'-?[\d.eE+-]+',v.group(1).strip()) else None
        fa=re.search(r'm_fontAsset: \{fileID: -?\d+, guid: ([0-9a-f]+)',blk); r['font']=guid.get(fa.group(1),'?') if fa else '?'
        out.append(r)
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'scene_texts.json'),'w',encoding='utf-8'),ensure_ascii=False)
print('texts',len(out),'with \\r',sum('\r' in r['text'] for r in out),'bold',sum(int(r['m_fontStyle'] or 0)&1 for r in out),'ls<=-40',sum((r['m_lineSpacing'] or 0)<=-40 for r in out))
