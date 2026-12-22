#!/usr/bin/env python3
import json,pathlib,re,subprocess,textwrap
POOLS={'SEC02':'https://www.sec.gov/litigation/complaints/complr17722.htm','SEC06':'https://www.sec.gov/litigation/complaints/2006/comp19657.pdf','10K02':'https://www.sec.gov/Archives/edgar/data/833444/000104746902008641/a2094116z10-k.txt','8K02':'https://www.sec.gov/Archives/edgar/data/833444/000091205702035700/a2089398z8-k.txt'}
UA='LentResearch ep37-visuals lentjay-AI-tech@users.noreply.github.com'
OUT=pathlib.Path('out-selected'); OUT.mkdir(exist_ok=True)
def fetch(url):
 for u in [url,'https://web.archive.org/web/20240000000000id_/'+url]:
  r=subprocess.run(['curl','-sSL','--fail','--retry','2','--connect-timeout','20','--max-time','240','-A',UA,u],capture_output=True,timeout=300)
  if r.returncode==0: return r.stdout
 raise RuntimeError(url)
texts={}
for name,url in POOLS.items():
 data=fetch(url)
 if name=='SEC06':
  pathlib.Path('/tmp/x.pdf').write_bytes(data); subprocess.run(['pdftotext','-layout','/tmp/x.pdf','/tmp/x.txt'],check=True); t=pathlib.Path('/tmp/x.txt').read_text(errors='ignore')
 elif name=='SEC02':
  import html; h=data.decode('utf-8','ignore'); h=re.sub(r'(?is)<(script|style).*?</\1>',' ',h); h=re.sub(r'(?i)<br[^>]*>|</p>|</tr>','\n\n',h); t=html.unescape(re.sub(r'<[^>]+>',' ',h))
 else: t=data.decode('utf-8','ignore')
 texts[name]=' '.join(t.split()); print(name,len(texts[name]))
from PIL import Image,ImageDraw,ImageFont
F=lambda s,b=False: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans'+('-Bold' if b else '')+'.ttf',s)
sel=json.load(open('ep37-bclass/selections-bclass.json')); manifest=[]
for s in sel:
 t=texts[s['pool']]; i=t.lower().find(s['phrase'].lower())
 assert i>=0, s
 excerpt=t[max(0,i-420):i+len(s['phrase'])+420]
 for angle,(w,h,fs,wrap,hl) in {'a-full':(1600,900,25,88,False),'b-zoom':(1600,900,34,62,True)}.items():
  img=Image.new('RGB',(w,h),'white'); d=ImageDraw.Draw(img)
  d.text((60,36),f"shot {s['shot']}  {s['pool']}  SEC public document  {angle}",fill='black',font=F(28,True))
  lines=textwrap.wrap(excerpt,wrap); y=110
  for ln in lines[:16]:
   if hl and any(k.lower() in ln.lower() for k in s['phrase'].split()[:3]): d.rectangle([52,y-3,w-52,y+fs+8],fill=(255,240,150))
   d.text((60,y),ln,fill=(15,15,15),font=F(fs)); y+=fs+13
  d.text((60,h-52),f"Credit: U.S. SEC  {POOLS[s['pool']]}",fill=(90,90,90),font=F(19))
  fn=f"shot{s['shot']:03d}-{s['pool']}-{angle}.jpg"; img.save(OUT/fn,quality=86)
 manifest.append({**s,'offset':i,'excerpt':excerpt,'files':[f"shot{s['shot']:03d}-{s['pool']}-a-full.jpg",f"shot{s['shot']:03d}-{s['pool']}-b-zoom.jpg"]})
 print(s['shot'],s['pool'],i)
json.dump(manifest,open(OUT/'manifest.json','w'),indent=1); print('rendered',len(manifest)*2)
