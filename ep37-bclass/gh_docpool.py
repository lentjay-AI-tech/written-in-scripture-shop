#!/usr/bin/env python3
"""GH-side: fetch $0 SEC doc pools, render every page, paragraph index, IA access check.
No cue/script text in this job. Fair use: SEC public documents, credited."""
import hashlib, json, pathlib, re, subprocess, urllib.request, urllib.error
POOLS={
 'SEC02':'https://www.sec.gov/litigation/complaints/complr17722.htm',
 'SEC06':'https://www.sec.gov/litigation/complaints/2006/comp19657.pdf',
 '10K02':'https://www.sec.gov/Archives/edgar/data/833444/000104746902008641/a2094116z10-k.txt',
 '8K02':'https://www.sec.gov/Archives/edgar/data/833444/000091205702035700/a2089398z8-k.txt'}
OUT=pathlib.Path('out'); (OUT/'pages').mkdir(parents=True,exist_ok=True)
UA={'User-Agent':'LentResearch ep37-visuals lentjay-AI-tech@users.noreply.github.com','Accept-Encoding':'identity'}
def fetch(url):
    r=subprocess.run(['curl','-sSL','--fail','--retry','2','--retry-delay','5','--connect-timeout','20','--max-time','240','-A',UA['User-Agent'],'-w','\n%{http_code}',url],capture_output=True,timeout=300)
    if r.returncode: raise RuntimeError(f'curl {r.returncode} {r.stderr.decode()[:200]}')
    data,code=r.stdout.rsplit(b'\n',1); return int(code),data
summary={}
texts={}
for name,url in POOLS.items():
    st=data=None; src=None
    for label,u in [('direct-sec',url),('wayback-snapshot-of-sec-url','https://web.archive.org/web/20240000000000id_/'+url),('wayback-http','http://web.archive.org/web/2id_/'+url)]:
        try:
            st,data=fetch(u); src=label; break
        except Exception as e: print(name,label,'failed',e)
    if data is None:
        summary[name]={'url':url,'status':'FETCH_FAILED_ALL_ROUTES'}; continue
    (OUT/f'{name}.bin').write_bytes(data)
    if name=='SEC06':
        subprocess.run(['pdftotext','-layout',str(OUT/f'{name}.bin'),str(OUT/f'{name}.txt')],check=True)
        text=(OUT/f'{name}.txt').read_text(errors='ignore')
    elif name=='SEC02':
        h=data.decode('utf-8','ignore')
        h=re.sub(r'(?is)<(script|style).*?</\1>',' ',h); h=re.sub(r'(?i)<br[^>]*>|</p>|</tr>','\n\n',h)
        text=re.sub(r'<[^>]+>',' ',h)
        import html; text=html.unescape(text)
    else:
        text=data.decode('utf-8','ignore')
    text=re.sub(r'[ \t]+',' ',text); text=re.sub(r'\n{3,}','\n\n',text)
    texts[name]=text; (OUT/f'{name}.txt').write_text(text)
    summary[name]={'url':url,'source_used':src,'status':st,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'chars':len(text)}
    print(name,st,len(data),len(text))
# paragraph index
paras=[]
for name,text in texts.items():
    off=0
    for i,p in enumerate(re.split(r'\n\s*\n',text)):
        p2=' '.join(p.split())
        if len(p2)>=40: paras.append({'pool':name,'para':i,'offset':text.find(p[:60],off) if p[:60] else off,'text':p2})
        off+=len(p)+2
json.dump(paras,open(OUT/'paragraph-index.json','w'))
print('paragraphs',len(paras))
# render all pages 1600x900
from PIL import Image,ImageDraw,ImageFont
import textwrap
font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',21)
hfont=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',24)
for name,text in texts.items():
    lines=[]
    for para in text.split('\n'):
        lines+=textwrap.wrap(para,92) or ['']
    pages=[lines[i:i+34] for i in range(0,len(lines),34)]
    d=OUT/'pages'/name; d.mkdir(exist_ok=True)
    for pi,page in enumerate(pages):
        img=Image.new('RGB',(1600,900),'white'); dr=ImageDraw.Draw(img)
        dr.text((60,28),f'{name}  SEC public document  page {pi+1}/{len(pages)}',fill='black',font=hfont)
        y=82
        for ln in page: dr.text((60,y),ln,fill=(20,20,20),font=font); y+=23
        dr.text((60,862),f'Credit: U.S. SEC  {POOLS[name]}',fill=(90,90,90),font=font)
        img.save(d/f'p{pi+1:04d}.png',optimize=True)
    summary[name]['rendered_pages']=len(pages); print(name,'pages',len(pages))
# IA download-access check only (metadata + 1-byte range probe, no video download)
ia={'identifier':'CNBC_20120606_010000_60_Minutes_on_CNBC'}
try:
    st,data=fetch('https://archive.org/metadata/CNBC_20120606_010000_60_Minutes_on_CNBC')
    meta=json.loads(data); ia['metadata_status']=st
    ia['access_restricted']=meta.get('metadata',{}).get('access-restricted-item')
    ia['collection']=meta.get('metadata',{}).get('collection')
    files=meta.get('files',[])
    ia['files']=[{'name':f.get('name'),'format':f.get('format'),'size':f.get('size'),'source':f.get('source')} for f in files]
    vids=[f for f in files if re.search(r'\.(mp4|mpeg|mpg|avi|mov)$',f.get('name',''),re.I)]
    ia['video_files']=len(vids)
    if vids:
        v=max(vids,key=lambda f:int(f.get('size') or 0))
        url=f"https://archive.org/download/{ia['identifier']}/{v['name']}"
        req=urllib.request.Request(url,headers={**UA,'Range':'bytes=0-0'})
        try:
            with urllib.request.urlopen(req,timeout=60) as r:
                ia['probe']={'file':v['name'],'status':r.status,'content_type':r.headers.get('Content-Type'),'content_range':r.headers.get('Content-Range'),'final_url':r.geturl()}
                r.read(1)
        except urllib.error.HTTPError as e:
            ia['probe']={'file':v['name'],'status':e.code,'error':str(e)}
except Exception as e:
    ia['error']=repr(e)
json.dump(ia,open(OUT/'ia-access-check.json','w'),indent=1); print('IA',json.dumps(ia)[:1200])
json.dump(summary,open(OUT/'summary.json','w'),indent=1)
