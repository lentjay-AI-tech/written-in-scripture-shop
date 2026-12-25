#!/usr/bin/env python3
# Thelma Schoonmaker independent full-watch QC Ep37 v11. No upload/delete.
import subprocess,json,re,os,hashlib,difflib,collections
MP4="work/EP37-V11-2026-12-25.mp4";SRT="work/EP37-V11-2026-12-25.srt";OUT="qc-out";os.makedirs(OUT,exist_ok=True)
R={}
def run(c,**k): return subprocess.run(c,capture_output=True,text=True,**k)
def sh(c): p=run(c,shell=True);return p.stdout+p.stderr
h=hashlib.sha256()
with open(MP4,'rb') as f:
 for b in iter(lambda:f.read(1<<22),b''):h.update(b)
R['sha256']=h.hexdigest();R['size']=os.path.getsize(MP4)
import pathlib as _pl; _fh=_pl.Path('art/final.sha256'); R['expected']=(_fh.read_text().split()[0] if _fh.exists() else ''); R['hash_match']=bool(R['expected']) and R['sha256']==R['expected']
probe=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-show_chapters","-of","json",MP4]).stdout)
R['probe_streams']=[{k:s.get(k) for k in("codec_type","codec_name","width","height","r_frame_rate","nb_frames","sample_rate","channels")} for s in probe['streams']]
R['chapters_embedded']=probe.get('chapters');dur=float(probe['format']['duration']);R['duration']=dur
# artifact side files (render claims, to cross-check only)
for fn in os.listdir("art"):
 if fn.endswith(".json"):
  try:R['art_'+fn]=json.load(open(f"art/{fn}"))
  except Exception as e:R['art_'+fn]=repr(e)
log=sh(f"ffmpeg -v info -i {MP4} -map 0:v -vf \"blackdetect=d=0.1:pix_th=0.10,freezedetect=n=-55dB:d=3\" -f null - 2>&1 | tail -n 200")
open(f"{OUT}/decode_video.log","w").write(log)
R['black']=re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",log)
R['freeze']=re.findall(r"freeze_start: ([\d.]+).*?freeze_duration: ([\d.]+)",log,re.S)
m=re.search(r"frame=\s*(\d+).*?time=([\d:.]+)",log,re.S);R['decoded_tail']=m.groups() if m else None
pk=run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","packet=pts_time","-of","csv=p=0",MP4]).stdout.splitlines()
pts=sorted(float(x.split(',')[0]) for x in pk if x.strip())
gaps=[(round(pts[i+1]-pts[i],4),round(pts[i],3)) for i in range(len(pts)-1)]
R['video_packets']=len(pts);R['pts_max_gap']=max(gaps);R['pts_gaps_gt2frame']=[g for g in gaps if g[0]>0.07][:20]
alog=sh(f"ffmpeg -v info -i {MP4} -map 0:a -af \"silencedetect=noise=-50dB:d=0.3,loudnorm=print_format=json\" -f null - 2>&1 | tail -n 300")
open(f"{OUT}/decode_audio.log","w").write(alog)
R['silence_50db_0.3s']=re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)",alog,re.S)
lm=re.search(r"\{\s*\"input_i\".*?\}",alog,re.S);R['loudnorm']=json.loads(lm.group(0)) if lm else None
R['volumedetect']=sh(f"ffmpeg -v info -i {MP4} -map 0:a -af volumedetect -f null - 2>&1 | grep -E 'mean_volume|max_volume'").strip()
slog=sh(f"ffmpeg -v info -i {MP4} -map 0:v -vf \"select='gt(scene,0.35)',metadata=print\" -an -f null - 2>&1 | grep pts_time | head -n 2000")
times=[float(x) for x in re.findall(r"pts_time:([\d.]+)",slog)];R['scene_cuts_gt035']=len(times)
if times:
 iv=[times[0]]+[times[i+1]-times[i] for i in range(len(times)-1)]+[dur-times[-1]]
 R['scene_interval_max']=round(max(iv),2);R['scene_intervals_gt12s']=[round(x,2) for x in iv if x>12]
# SRT
cues=[]
for blk in re.split(r"\n\s*\n",open(SRT,encoding='utf-8',errors='replace').read().strip()):
 mm=re.search(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)\n(.*)",blk,re.S)
 if mm:
  a=int(mm.group(1))*3600+int(mm.group(2))*60+float(mm.group(3).replace(',','.'));b=int(mm.group(4))*3600+int(mm.group(5))*60+float(mm.group(6).replace(',','.'))
  cues.append((a,b,mm.group(7).strip()))
R['srt_cues']=len(cues);R['srt_overlaps']=sum(1 for i in range(len(cues)-1) if cues[i+1][0]<cues[i][1]-0.001)
R['srt_max_lines']=max(c[2].count('\n')+1 for c in cues);R['srt_max_chars']=max(len(c[2].replace('\n',' ')) for c in cues)
R['srt_long']=[(round(a,2),round(b-a,2),t[:80]) for a,b,t in cues if b-a>7]
R['srt_gaps_gt2']=[(round(cues[i][1],2),round(cues[i+1][0]-cues[i][1],2)) for i in range(len(cues)-1) if cues[i+1][0]-cues[i][1]>2]
R['srt_first']=cues[:3];R['srt_last']=cues[-3:]
INF=(1298.73,1298.73+81.506);CHAP=[]
try:
 _v=json.load(open("art/verify.json")); _is=float(_v.get("infomercial_start") or _v.get("infomercial_start_s")); _id=float(_v.get("infomercial_dur") or _v.get("infomercial_dur_s") or 81.506); INF=(_is,_is+_id); R['inf_from_verify']=INF
except Exception as e: R['inf_verify_err']=repr(e)
for fn in os.listdir("art"):
 if fn.startswith("upload-package") and fn.endswith(".json"):
  try:
   _pkg=json.load(open(f"art/{fn}"));CHAP=_pkg.get('chapters') or []
   _starts=[]
   for c in CHAP:
    if isinstance(c,dict):
     v=c.get('start_seconds',c.get('start',c.get('time_seconds')))
     if isinstance(v,(int,float)):_starts.append(float(v))
     elif isinstance(v,str) and ':' in v:
      p=[float(x) for x in v.split(':')];_starts.append(sum(x*60**(len(p)-1-i) for i,x in enumerate(p)))
   _paid=[x for x in _starts if abs(x-INF[0])<180]
   if _paid:
    _p=min(_paid,key=lambda x:abs(x-INF[0]));_nxt=[x for x in _starts if x>_p+10]
    INF=(_p,_nxt[0] if _nxt else _p+81.506)
   R['pkg_chapter_starts']=_starts
  except Exception as e:R['inf_derive_err']=repr(e)
R['inf_window_bound']=INF
R['srt_at_inf']=[(round(a,2),t[:90]) for a,b,t in cues if INF[0]-3<a<INF[0]+6]
def norm(s):
 s=s.lower().replace('’',"'");s=re.sub(r"[^a-z0-9' ]"," ",s);return [w.strip("'") for w in s.split() if w.strip("'")]
ref=[];ref_t=[]
for a,b,t in cues:
 if INF[0]-0.1<=a<INF[1]+0.1:continue
 for w in norm(t):ref.append(w);ref_t.append(a)
R['ref_words_excl_inf']=len(ref)
# frames sheets
def sheet(name,times,cols=4,w=480):
 files=[]
 for i,t in enumerate(times):
  f=f"{OUT}/{name}_{i:03d}.jpg"
  run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",MP4,"-frames:v","1","-vf",f"scale={w}:-2,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{t:.0f}s':x=8:y=8:fontsize=28:fontcolor=yellow:box=1:boxcolor=black@0.7","-q:v","4",f])
  if os.path.exists(f):files.append(f)
 if files:
  rows=(len(files)+cols-1)//cols
  run(["ffmpeg","-v","error","-y","-i",f"{OUT}/{name}_%03d.jpg","-filter_complex",f"tile={cols}x{rows}:margin=4:padding=4","-frames:v","1","-q:v","4",f"{OUT}/{name}.jpg"])
  for f in files:os.remove(f)
 return f"{name}.jpg:{len(files)}"
sheets=[sheet("hook",[1,5,9,13,17,21,25,29,33,37,41,45,49,53,57],3)]
allt=list(range(10,int(dur)-5,25))
for k in range(5):sheets.append(sheet(f"all{k+1}",allt[k*22:(k+1)*22],4))
chap=R.get('pkg_chapter_starts') or [0,68,277,473,620,852,1064,1369,1450,1600,1800,1900,2030,2130,2260]
sheets.append(sheet("chapters",[c+6 for c in chap],4))
sheets.append(sheet("infomercial",[INF[0]+3,INF[0]+20,INF[0]+40,INF[0]+60,INF[0]+78],3))
sheets.append(sheet("end",[dur-55,dur-45,dur-35,dur-25,dur-15,dur-6,dur-2],4))
sheets.append(sheet('spot',[535,560,635,685,960,985,1010,1035,1285,1585,1835,1885,1935,1960,2085,2110,2185,2235],3))
R['sheets']=sheets
# every-10s scan: phash repeats + OCR excerpt/credit/banned
from PIL import Image
scan=[]
for t in range(5,int(dur)-2,10):
 f=f"{OUT}/scan.png";run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",MP4,"-frames:v","1","-vf","scale=640:360","-update","1",f])
 im=Image.open(f).convert("L").resize((16,9));px=list(im.getdata());avg=sum(px)/len(px)
 ph=''.join('1' if p>avg else '0' for p in px)
 ocr=run(["tesseract",f,"stdout","--psm","6"]).stdout.replace("\n"," ")
 scan.append((t,ph,ocr[:300]))
json.dump(scan,open(f"{OUT}/scan10s.json","w"))
def ham(a,b):return sum(x!=y for x,y in zip(a,b))
clusters=[]
used=set()
for i,(t,ph,ocr) in enumerate(scan):
 if i in used:continue
 grp=[j for j in range(len(scan)) if ham(ph,scan[j][1])<=8]
 if len(grp)>=4:
  for j in grp:used.add(j)
  clusters.append({"n":len(grp),"times":[scan[j][0] for j in grp],"ocr0":scan[grp[0]][2][:160]})
R['repeat_clusters_ham8_min4']=sorted(clusters,key=lambda c:-c['n'])[:25]
R['excerpt_frames_10s']=[t for t,ph,o in scan if 'EXCERPT' in o.upper()]
R['excerpt_pct_scan']=round(100*len(R['excerpt_frames_10s'])/len(scan),1)
for kw in ["handcuff","ADT","TE Connectivity","Rome","Capitoline","SECURITY SERVIC"]:
 R['ocr_kw_'+kw]=[t for t,ph,o in scan if kw.lower() in o.lower()][:30]
# doc OCR full-res at excerpt samples: word heights + text width
docmeas=[]
for t in R['excerpt_frames_10s'][::max(1,len(R['excerpt_frames_10s'])//12 or 1)][:12]:
 f=f"{OUT}/doc.png";run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",MP4,"-frames:v","1","-update","1",f])
 tsv=run(["tesseract",f,"stdout","--psm","6","tsv"]).stdout.splitlines()
 words=[]
 for ln in tsv[1:]:
  p=ln.split("\t")
  if len(p)>=12 and p[11].strip() and p[10] not in("-1",""):
   try:
    x,y,w,hh,conf=int(p[6]),int(p[7]),int(p[8]),int(p[9]),float(p[10])
   except:continue
   if conf>40 and 130<y<970 and hh>15:words.append((x,y,w,hh,p[11]))
 if words:
  hs=sorted(w[3] for w in words);med=hs[len(hs)//2]
  docmeas.append({"t":t,"words":len(words),"median_word_h_px":med,"max_word_h":max(hs),
   "text_x_span":[min(w[0] for w in words),max(w[0]+w[2] for w in words)],
   "span_pct":round(100*(max(w[0]+w[2] for w in words)-min(w[0] for w in words))/1920,1),
   "sample":" ".join(w[4] for w in words[:25])})
R['doc_ocr_measure']=docmeas
# hook OCR full-res
hookocr=[]
for t in [2,8,14,20,26,32,38,44,50,56]:
 f=f"{OUT}/hook.png";run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",MP4,"-frames:v","1","-update","1",f])
 hookocr.append((t,run(["tesseract",f,"stdout","--psm","6"]).stdout.replace("\n"," | ")[:320]))
R['hook_ocr']=hookocr
# end motion: mean abs frame diff per second final 70s (320x180 gray)
import numpy as np
raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(dur-70),"-i",MP4,"-vf","fps=1,scale=320:180,format=gray","-f","rawvideo","-"])
fr=np.frombuffer(raw,dtype=np.uint8);n=len(fr)//(320*180);fr=fr[:n*320*180].reshape(n,-1).astype(np.int16)
R['end_motion_meanabs_per_s']=[round(float(np.abs(fr[i+1]-fr[i]).mean()),2) for i in range(n-1)]
# caption OCR samples
cap=[]
for i in range(24):
 t=30+i*(dur-120)/24
 if INF[0]-5<t<INF[1]+5:continue
 cue=[c for c in cues if c[0]<=t<=c[1]]
 f=f"{OUT}/ocr.png";run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",MP4,"-frames:v","1","-vf","crop=iw:ih*0.22:0:ih*0.78,scale=1280:-2","-update","1",f])
 cap.append((round(t,1),cue[0][2].replace('\n',' ')[:90] if cue else None,run(["tesseract",f,"stdout","--psm","6"]).stdout.replace("\n"," ")[:140]))
R['caption_ocr']=cap
# ASR independent large-v3, no initial prompt
try:
 from faster_whisper import WhisperModel
 model=WhisperModel("large-v3",device="cpu",compute_type="int8",cpu_threads=4)
 raw2=subprocess.check_output(["ffmpeg","-v","error","-i",MP4,"-map","0:a","-ac","1","-ar","16000","-f","f32le","-"])
 audio=np.frombuffer(raw2,dtype=np.float32)
 segs,_=model.transcribe(audio,beam_size=5,vad_filter=False,word_timestamps=True,language="en",condition_on_previous_text=False)
 words=[]
 for seg in segs:
  for w in (seg.words or []):
   nw=norm(w.word)
   if nw:words.append((nw[0],round(w.start,2),round(w.end,2)))
 json.dump(words,open(f"{OUT}/asr_words.json","w"));R['asr_total']=len(words)
 hyp=[w for w in words if not(INF[0]-2<=w[1]<=INF[1]+2)];R['asr_hyp_excl_inf']=len(hyp)
 # digit expansion canon (render-style, WITHOUT proper-noun SYN forgiveness first)
 NUM={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000,"million":1000000,"billion":1000000000}
 SYN={"tycho":"tyco","boys":"boies","boyz":"boies","obis":"obus","obas":"obus","covidian":"covidien","pension":"penchant","cape":"kelp","celp":"kelp","kozlovsky":"kozlowski","kozlowsky":"kozlowski","morgenthaw":"morgenthau","morgen":"morgenthau","swart":"swartz","dollars":"dollar","theatre":"theater","adviser":"advisor","toilette":"toilet","jr":"junior","phd":"ph","ticom":"tycom","mollenkraut":"mallinckrodt","besides":"beside","subpoena":"subpoenaed","spinoffs":"spin","benchwork":"bench","iii":"third"}
 SPLIT={"simplexgrinnell":["simplex","grinnell"],"swissair":["swiss","air"],"healthcare":["health","care"]}
 def canon(tokens,syn=False):
  # tokens already norm words; numbers in SRT norm lost $/%/digits kept as digits
  out=[];i=0
  while i<len(tokens):
   t=tokens[i]
   if t in NUM or (t in("a","an") and i+1<len(tokens) and tokens[i+1] in NUM):
    val=cur=0;j=i;started=False
    while j<len(tokens):
     w=tokens[j]
     if w in("a","an") and not started:cur=1;started=True;j+=1;continue
     if w=="and" and started and j+1<len(tokens) and tokens[j+1] in NUM:j+=1;continue
     if w=="point" and started and j+1<len(tokens) and tokens[j+1] in NUM:
      dec="";j+=1
      while j<len(tokens) and tokens[j] in NUM and NUM[tokens[j]]<10:dec+=str(NUM[tokens[j]]);j+=1
      cur=cur+float("0."+dec) if dec else cur
      if j<len(tokens) and tokens[j] in("hundred","thousand","million","billion"):cur*=NUM[tokens[j]];j+=1
      break
     if w not in NUM:break
     v=NUM[w];started=True
     if v==100:cur=max(cur,1)*100
     elif v>=1000:val+=max(cur,1)*v;cur=0
     else:cur+=v
     j+=1
    if started and j>i:
     tot=val+cur;out.append("#"+(str(int(tot)) if tot==int(tot) else str(tot)));i=j;continue
   if re.fullmatch(r"\d+",t):
    val=float(t);i+=1
    while i<len(tokens) and tokens[i] in("hundred","thousand","million","billion"):val*=NUM[tokens[i]];i+=1
    out.append("#"+str(int(val)));continue
   tt=t[:-2] if t.endswith("'s") else t
   if syn and tt in SPLIT: out.extend(SPLIT[tt])
   else:
    _m=SYN.get(tt,tt) if syn else tt
    if syn and len(_m)>4 and _m.endswith("s") and not _m.endswith(("ss","us","is")): _m=_m[:-1]
    out.append(_m)
   i+=1
  return out
 def align(refc,hypc,hypt):
  sm=difflib.SequenceMatcher(a=refc,b=hypc,autojunk=False);dele=subs=insn=0;ex=[];maxrun=0;matched=0
  for tag,i1,i2,j1,j2 in sm.get_opcodes():
   if tag=='equal':matched+=i2-i1;continue
   if tag=='delete':dele+=i2-i1;maxrun=max(maxrun,i2-i1)
   elif tag=='insert':insn+=j2-j1
   else:
    k=min(i2-i1,j2-j1);subs+=k;dele+=(i2-i1)-k;insn+=(j2-j1)-k
    maxrun=max(maxrun,i2-i1)  # replace span: all ref tokens in span unmatched
   if len(ex)<50:ex.append((tag,round(hypt[j1],1) if j1<len(hypt) else None," ".join(refc[i1:i2])[:100]," ".join(hypc[j1:j2])[:100]))
  return {"ref":len(refc),"hyp":len(hypc),"deletions":dele,"substitutions":subs,"insertions":insn,
   "missing_literal_del_sub":dele+subs,"missing_literal_pct":round(100*(dele+subs)/len(refc),3),
   "deletions_only_pct":round(100*dele/len(refc),3),"max_del_run":maxrun,"examples":ex}
 hypt=[w[1] for w in hyp]
 R['asr_raw']=align(ref,[w[0] for w in hyp],hypt)
 R['asr_digit_canon']=align(canon(ref),canon([w[0] for w in hyp]),hypt)
 R['asr_digit_syn_canon']=align(canon(ref,True),canon([w[0] for w in hyp],True),hypt)
 R['asr_word_gaps_gt1.5']=[(round(words[i][2],2),round(words[i+1][1]-words[i][2],2)) for i in range(len(words)-1) if words[i+1][1]-words[i][2]>1.5]
except Exception as e:
 import traceback;R['asr_error']=traceback.format_exc()[-2000:]
# v7extra

# --- v7 specific independent checks ---
import shutil,urllib.request,ssl
R['art_files']=sorted((fn,os.path.getsize(f"art/{fn}")) for fn in os.listdir("art"))
for fn in os.listdir("art"):
 if 'thumb' in fn.lower() and fn.lower().endswith(('.jpg','.png','.webp')):
  shutil.copy(f"art/{fn}",f"{OUT}/thumbnail_{fn}")
  R['thumbnail_file']=fn;R['thumbnail_sha256']=hashlib.sha256(open(f"art/{fn}",'rb').read()).hexdigest()
  R['thumbnail_probe']=run(["ffprobe","-v","error","-show_entries","stream=width,height","-of","csv=p=0",f"art/{fn}"]).stdout.strip()
pkg=None
for fn in os.listdir("art"):
 if fn.startswith("upload-package") and fn.endswith(".json"):
  try:pkg=json.load(open(f"art/{fn}"));R['package_file']=fn
  except Exception as e:R['package_err']=repr(e)
if pkg:
 R['pkg_title']=pkg.get('title');R['pkg_paid_note']=pkg.get('paid_promotion_note');R['pkg_paid']=pkg.get('paid_promotion')
 R['pkg_chapters']=pkg.get('chapters');R['pkg_end']=pkg.get('end_screen');R['pkg_captions']=pkg.get('captions')
 R['pkg_thumbnail']=pkg.get('thumbnail');R['pkg_scores_present']={k:pkg.get(k) for k in ('scores_this_seat','title_score') if k in pkg}
 R['pkg_link_summary']=pkg.get('link_verification_summary');R['pkg_bound']=pkg.get('bound_to')
 R['pkg_desc_first']=str(pkg.get('description',''))[:400];R['pkg_tags_n']=len(pkg.get('tags') or [])
 links=[]
 for L in (pkg.get('links_included') or []):
  u=L.get('url') if isinstance(L,dict) else str(L)
  if not u:continue
  try:
   req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'})
   with urllib.request.urlopen(req,timeout=25) as resp:links.append((L.get('name','')[:60] if isinstance(L,dict) else '',resp.status,u[:120]))
  except Exception as e:links.append((L.get('name','')[:60] if isinstance(L,dict) else '',repr(e)[:120],u[:120]))
 R['links_live_judge']=links;R['links_live_200']=f"{sum(1 for x in links if x[1]==200)}/{len(links)}"
def summarize(obj,depth=0):
 if isinstance(obj,dict):
  out={'keys':list(obj.keys())[:30],'n':len(obj)}
  for k,v in list(obj.items())[:40]:
   if isinstance(v,(int,float,str,bool)) or v is None:out[k]=str(v)[:200]
   elif depth<2:out[k]=summarize(v,depth+1)
  return out
 if isinstance(obj,list):
  return {'list_n':len(obj),'first':summarize(obj[0],depth+1) if obj else None}
 return str(obj)[:200]
for fn in os.listdir("art"):
 if fn.endswith(".json") and any(s in fn for s in ('ledger','doc','proof','link','credit','unique','source')):
  try:R['sum_'+fn]=summarize(json.load(open(f"art/{fn}")))
  except Exception as e:R['sum_'+fn]=repr(e)
# repeat max from any ledger counts
def find_counts(o,path=""):
 res=[]
 if isinstance(o,dict):
  for k,v in o.items():
   if isinstance(v,int) and any(s in k.lower() for s in ('count','uses','used','shots','repeat','n')):res.append((v,path+"/"+k))
   res+=find_counts(v,path+"/"+k)
 elif isinstance(o,list):
  for i,v in enumerate(o[:500]):res+=find_counts(v,f"{path}[{i}]")
 return res
for fn in os.listdir("art"):
 if 'ledger' in fn and fn.endswith('.json'):
  try:
   cs=sorted(find_counts(json.load(open(f"art/{fn}"))),reverse=True)
   R['ledger_maxcounts_'+fn]=cs[:15]
  except Exception as e:R['ledger_maxcounts_'+fn]=repr(e)
for kw in ["ambulance","spice","AIR FORCE","Monet","Renoir","IDRAS","wafer","mosque","St John","watermark","sewing basket","gilt","December 3","Article Article","<Page","fi-om","hancial","Email to a friend","Monte Moro","Vanuatu","ID:001","430","MILLION","Print Article","Comments","AD3d","NHS","WAGO","Sao Paulo","chandelier","mausoleum","Kozlowski","Prada","1897","container crane","MRI","tree roots","Sprinkler","stone","yacht","cliff","park","Nominating","Alarmanlage","USAID","Siemens","subway"]:
 R['scan_kw_'+kw]=[t for t,ph,o in scan if kw.lower() in o.lower()][:40]
R['hook_430_ocr']=[x for x in R.get('hook_ocr',[]) if '430' in x[1]]
# grade signalstats sampled
gs=[]
for t in range(30,int(dur)-30,120):
 log2=sh(f"ffmpeg -v info -ss {t} -i {MP4} -frames:v 1 -vf signalstats,metadata=print -f null - 2>&1")
 d={}
 for key in ('YAVG','UAVG','VAVG','SATAVG','YMIN','YMAX'):
  m=re.search(rf"lavfi.signalstats.{key}=([\d.]+)",log2)
  if m:d[key]=float(m.group(1))
 gs.append((t,d))
R['grade_signalstats']=gs
if gs:
 for key in ('YAVG','SATAVG'):
  vals=[d[key] for t,d in gs if key in d]
  if vals:R['grade_'+key+'_mean']=round(sum(vals)/len(vals),2)

yl=[]
for t in range(5,int(dur)-2,10):
 f=f"{OUT}/scan.png";run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",MP4,"-frames:v","1","-vf","scale=640:360","-update","1",f])
 im=Image.open(f).convert("RGB");px=list(im.getdata())
 y=sum(1 for r,g,b in px if r>180 and g>140 and b<90)
 if y>200:yl.append((t,y))
R['yellow_pixel_frames_gt200']=yl[:60];R['yellow_frames_n']=len(yl)
json.dump(R,open(f"{OUT}/qc.json","w"),indent=1,default=str)
print(json.dumps({k:v for k,v in R.items() if not k.startswith('art_')},indent=1,default=str)[:28000])
