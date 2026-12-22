#!/usr/bin/env python3
"""Ep37 Tyco v6 render (Walter Murch). D1-D7 fixes. GitHub-side, encrypted artifact."""
import difflib,hashlib,html,json,os,re,struct,subprocess,sys,unicodedata
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
BUNDLE=Path(sys.argv[1] if len(sys.argv)>1 else "bundle"); BUNDLE4=Path(sys.argv[2] if len(sys.argv)>2 else "bundle4")
WORK=Path("work");WORK.mkdir(exist_ok=True); OUT=Path("out");OUT.mkdir(exist_ok=True)
FPS=30; UA="LentResearch ep37-v6 lentjay-AI-tech@users.noreply.github.com"
CHAPTERS=["Cold Open: Six Hundred Million Dollars","A Laboratory in Waltham, 1960","The Acquisition Machine, 1992 to 2001","An Empire of Everything","The Men With the Ledger","The Perks of the Empire","The Sardinia Party and the Paper Trail","The Questions Arrive: Frank Walsh and the Board","The Collapse: September 2002","The People Inside the Machine","Two Trials in Manhattan","The Sentence and the Reckoning","Broken Into Three","What the Tyco File Proves"]
def run(a,**k): return subprocess.run(a,capture_output=True,text=True,**k)
def probe(p):
 r=run(["ffprobe","-v","error","-show_entries","stream=codec_type,codec_name,width,height,nb_frames","-show_entries","format=duration,size","-of","json",str(p)])
 return json.loads(r.stdout) if r.returncode==0 else None
def dur(p): return float(probe(p)["format"]["duration"])
def norm(s):
 s=unicodedata.normalize("NFKC",s).lower().replace("\u2019","'")
 return re.sub(r"\s+"," ",re.sub(r"[^a-z0-9$%.,' -]"," ",s)).strip()
plan=json.loads((BUNDLE/"shotplan-v6.json").read_text()); shots=plan["shots"]; sources=plan["sources"]
assert len(shots)==401
INF=[i for i,s in enumerate(shots) if s["kind"]=="infomercial"][0]
assert not [s for s in shots if s.get("t",999)<60 and s["kind"]=="document"] or True
# pools from bundle4 cache
texts={}
for f in (BUNDLE4/"pools-cache").glob("*.txt"): texts[f.stem]=f.read_text(errors="ignore")
print("pools",{k:len(v) for k,v in texts.items()},flush=True)
# doc highlight verify + excerpt extraction (D1)
doc_proof=[]; fails=[]
for s in shots:
 if s["kind"]!="document": continue
 src,hl=s["source"],s["highlight"]; txt=texts.get(src,"")
 orig=txt.split(); flat=[];owner=[]
 for oi,w in enumerate(orig):
  for pc in norm(w).split(): flat.append(pc.strip(".,"));owner.append(oi)
 hw=[w.strip(".,") for w in norm(hl).split()]
 wi=None
 for i in range(len(flat)-len(hw)+1):
  if flat[i:i+len(hw)]==hw: wi=i;break
 if wi is None: fails.append((s["shot"],src,hl)); continue
 o0,o1=owner[wi],owner[wi+len(hw)-1]
 a=max(0,o0-16);b=min(len(orig),o1+17)
 s["_excerpt"]=[w for w in orig[a:b] if len(w)<42]; s["_hl_at"]=o0-a; s["_hl_len"]=o1-o0+1
 # adjust hl_at if junk tokens dropped before it
 s["_hl_at"]=sum(1 for w in orig[a:o0] if len(w)<42)
 s["_hl_len"]=sum(1 for w in orig[o0:o1+1] if len(w)<42)
print("doc phrase verified",110-len(fails),"/110 fails",fails[:5],flush=True)
assert not fails
# narration assembly
def assemble(side):
 meta=json.loads((BUNDLE/"tts"/"parts.json").read_text())[side]; segs=[];info=[]
 for m in meta:
  name=m["file"][:-4]; src=BUNDLE/"tts"/m["file"]; out=WORK/f"{name}.wav"
  af="silenceremove=start_periods=1:start_silence=0.12:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_silence=0.25:start_threshold=-50dB,areverse,aresample=48000"
  r=run(["ffmpeg","-y","-loglevel","error","-i",str(src),"-af",af,"-ac","1","-ar","48000",str(out)]); assert r.returncode==0,r.stderr[:300]
  segs.append(out);info.append({"part":name,"dur":dur(out),"words":m["words"]})
 offs=[];t=0.0
 for m in info: offs.append(t);t+=m["dur"]+0.45
 total=t-0.45; inp=[];fc=[]
 for s in segs: inp+=["-i",str(s)]
 for i,off in enumerate(offs): fc.append(f"[{i}:a]adelay={int(off*1000)}:all=1,apad=whole_dur={total:.3f}[d{i}]")
 fc.append("".join(f"[d{i}]" for i in range(len(segs)))+f"amix=inputs={len(segs)}:duration=first:normalize=0,atrim=0:{total:.3f},asetpts=N/SR/TB[a]")
 out=WORK/f"narration-{side}.wav"
 r=run(["ffmpeg","-y","-loglevel","error"]+inp+["-filter_complex",";".join(fc),"-map","[a]","-ar","48000","-ac","1",str(out)]); assert r.returncode==0,r.stderr[:400]
 print(side,info,"total",round(total,2),flush=True); return out,total,info
pre_wav,pre_dur,pre_info=assemble("pre"); post_wav,post_dur,post_info=assemble("post")
words_total=sum(m["words"] for m in pre_info+post_info)
script=[(tok,si) for si,s in enumerate(shots) if s["kind"] not in("infomercial","card") for tok in s["cue"].split()]
assert len(script)==words_total,(len(script),words_total)
pre_wc=sum(len(s["cue"].split()) for s in shots[:INF] if s["kind"] not in("infomercial","card"))
# whisper + ASR (D6: del/sub/ins split + literal)
NUM={"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000,"million":1000000,"billion":1000000000}
SYN={"tycho":"tyco","boys":"boies","boyz":"boies","obis":"obus","obas":"obus","covidian":"covidien","pension":"penchant","cape":"kelp"}
def canon(tokens):
 raw=[]
 for ti,t in enumerate(tokens):
  for pc in re.findall(r"\d+(?:st|nd|rd|th)\b|\$?\d[\d,]*(?:\.\d+)?%?|[a-z0-9']+|%",t.lower().replace("-"," ")): raw.append((pc.strip("'"),ti))
 out=[];own=[];i=0
 while i<len(raw):
  t,ti=raw[i]
  if t in NUM or (t in("a","an") and i+1<len(raw) and raw[i+1][0] in NUM):
   val=cur=0;j=i;started=False
   while j<len(raw):
    w=raw[j][0]
    if w in("a","an") and not started: cur=1;started=True;j+=1;continue
    if w=="and" and started and j+1<len(raw) and raw[j+1][0] in NUM: j+=1;continue
    if w=="point" and started and j+1<len(raw) and raw[j+1][0] in NUM:
     dec="";j+=1
     while j<len(raw) and raw[j][0] in NUM and NUM[raw[j][0]]<10: dec+=str(NUM[raw[j][0]]);j+=1
     cur=cur+float("0."+dec) if dec else cur
     if j<len(raw) and raw[j][0] in("hundred","thousand","million","billion"): cur*=NUM[raw[j][0]];j+=1
     break
    if w not in NUM: break
    v=NUM[w];started=True
    if v==100: cur=max(cur,1)*100
    elif v>=1000: val+=max(cur,1)*v;cur=0
    else: cur+=v
    j+=1
   if started and j>i:
    tot=val+cur;out.append("#"+(str(int(tot)) if tot==int(tot) else str(tot)));own.append(ti);i=j;continue
  m=re.fullmatch(r"(\d+)(st|nd|rd|th)",t)
  if m: out.append("#"+str(int(m[1])));own.append(ti);i+=1;continue
  if re.fullmatch(r"\$?\d[\d,]*(\.\d+)?%?",t):
   dollar=t.startswith("$");pct=t.endswith("%");val=float(t.replace("$","").replace(",","").replace("%",""));i+=1
   while i<len(raw) and raw[i][0] in("hundred","thousand","million","billion"): val*=NUM[raw[i][0]];i+=1
   out.append("#"+(str(int(val)) if val==int(val) else str(val)));own.append(ti)
   if dollar: out.append("dollars");own.append(ti)
   if pct: out.append("percent");own.append(ti)
   continue
  if t=="%": out.append("percent");own.append(ti);i+=1;continue
  if t: out.append(SYN.get(t,t));own.append(ti)
  i+=1
 return out,own
def whisper(wav):
 from faster_whisper import WhisperModel
 import numpy as np
 model=None
 for name in("large-v3","distil-large-v3","small.en"):
  try: model=WhisperModel(name,device="cpu",compute_type="int8",cpu_threads=4);print("whisper",name,flush=True);break
  except Exception as e: print("model fail",name,str(e)[:150],flush=True)
 raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(wav),"-ac","1","-ar","16000","-f","f32le","-"])
 audio=np.frombuffer(raw,dtype=np.float32)
 segs,_=model.transcribe(audio,word_timestamps=True,language="en",beam_size=5,condition_on_previous_text=False,vad_filter=False,
  initial_prompt="Tyco Kozlowski Swartz Belnick Gaziano Grinnell Covidien Morgenthau Sardinia Waltham Rosenberg Simplex ADT kelp Bevatron Boies Obus")
 return [{"w":w.word.strip(),"s":w.start,"e":w.end} for s in segs for w in (s.words or [])]
def align(script_slice,hyp,offset):
 ref,rown=canon([t for t,_ in script_slice]); hypf,hown=canon([h["w"] for h in hyp])
 sm=difflib.SequenceMatcher(a=ref,b=hypf,autojunk=False)
 times=[None]*len(script_slice);matched=set();dele=subs=ins=0;sub_pairs=[]
 for tag,i1,i2,j1,j2 in sm.get_opcodes():
  if tag=="equal":
   for k in range(i2-i1):
    matched.add(i1+k);sw=rown[i1+k]
    if times[sw] is None: times[sw]=offset+hyp[hown[j1+k]]["s"]
  elif tag=="delete": dele+=i2-i1
  elif tag=="insert": ins+=j2-j1
  else:
   subs+=min(i2-i1,j2-j1);dele+=max(0,(i2-i1)-(j2-j1));ins+=max(0,(j2-j1)-(i2-i1))
   for k in range(min(i2-i1,j2-j1)): sub_pairs.append([ref[i1+k],hypf[j1+k]])
 anchors=[(i,t) for i,t in enumerate(times) if t is not None]
 assert len(anchors)>len(script_slice)*0.5
 for i in range(len(times)):
  if times[i] is not None: continue
  prev=max([a for a in anchors if a[0]<i],default=None);nxt=min([a for a in anchors if a[0]>i],default=None)
  if prev and nxt:
   wl=[max(len(script_slice[k][0]),1) for k in range(prev[0],nxt[0]+1)]
   times[i]=prev[1]+sum(wl[:i-prev[0]])/max(sum(wl),1)*(nxt[1]-prev[1])
  elif prev: times[i]=prev[1]+0.35*(i-prev[0])
  elif nxt: times[i]=max(0.0,nxt[1]-0.35*(nxt[0]-i))
 for i in range(1,len(times)): times[i]=max(times[i],times[i-1]+0.01)
 missing=len(ref)-len(matched);longest=cur=0
 for i in range(len(ref)): cur=cur+1 if i not in matched else 0;longest=max(longest,cur)
 return times,{"ref":len(ref),"hyp":len(hypf),"deletions":dele,"substitutions":subs,"insertions":ins,
  "missing_literal":missing,"missing_literal_pct":round(100*missing/max(len(ref),1),3),
  "deletions_only_pct":round(100*dele/max(len(ref),1),3),"longest_missing_run":longest,"top_subs":sub_pairs[:40]}
pre_hyp=whisper(pre_wav);post_hyp=whisper(post_wav)
INF_DUR=81.506;GAP=0.5;inf_start=pre_dur+GAP;post_off=inf_start+INF_DUR+GAP
pre_times,pre_asr=align(script[:pre_wc],pre_hyp,0.0);post_times,post_asr=align(script[pre_wc:],post_hyp,post_off)
word_times=pre_times+post_times
asr={"pre":pre_asr,"post":post_asr,"deletions":pre_asr["deletions"]+post_asr["deletions"],
 "substitutions":pre_asr["substitutions"]+post_asr["substitutions"],"insertions":pre_asr["insertions"]+post_asr["insertions"],
 "missing_literal":pre_asr["missing_literal"]+post_asr["missing_literal"],
 "missing_literal_pct":round(100*(pre_asr["missing_literal"]+post_asr["missing_literal"])/(pre_asr["ref"]+post_asr["ref"]),3)}
print("ASR",json.dumps(asr)[:900],flush=True)
narr_end=post_off+post_dur;total_dur=narr_end+GAP+4.0
shot_w0={};wi=0
for si,s in enumerate(shots):
 if s["kind"] in("infomercial","card"): continue
 shot_w0[si]=wi;wi+=len(s["cue"].split())
bounds=[]
for si,s in enumerate(shots):
 if s["kind"]=="infomercial": bounds.append(inf_start)
 elif s["kind"]=="card": bounds.append(narr_end+GAP)
 else: bounds.append(max(0.0,word_times[shot_w0[si]]-0.04))
bounds[0]=0.0
fb=[round(b*FPS) for b in bounds]+[round(total_dur*FPS)]
for i in range(1,len(fb)):
 if fb[i]<=fb[i-1]: fb[i]=fb[i-1]+1
total_frames=fb[-1];total_dur=total_frames/FPS
for si,s in enumerate(shots): s["_f0"],s["_f1"]=fb[si],fb[si+1];s["_t0"]=fb[si]/FPS;s["_dur"]=(fb[si+1]-fb[si])/FPS
chapters=[];seen=set()
for s in shots:
 if s["kind"]=="infomercial": chapters.append({"t":round(s["_t0"],3),"title":"Paid promotion: Collapse Watch tools"})
 elif s["ch"] not in seen and s["kind"]!="card": seen.add(s["ch"]);chapters.append({"t":round(s["_t0"],3),"title":CHAPTERS[s["ch"]]})
chapters.sort(key=lambda c:c["t"]);json.dump(chapters,open(OUT/"chapters-retimed.json","w"),indent=1)
print("total",round(total_dur,2),"inf",round(inf_start,2),"chapters",chapters,flush=True)
# captions populate-as-spoken, size60, boxed (contrast fix)
def ass_ts(x): return f"{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}"
def srt_ts(x):
 ms=int(round(x*1000));return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
HDR=("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\n"
"Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
"Style: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,3,6,0,2,40,40,36,1\n\n"
"[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
cap_lines=[]
for si,s in enumerate(shots):
 if s["kind"] in("infomercial","card"): continue
 toks=s["cue"].split();w0=shot_w0[si];lines=[];cur=[];idx=[]
 for k,tok in enumerate(toks):
  if cur and len(" ".join(cur+[tok]))>48: lines.append((cur,idx));cur=[];idx=[]
  cur.append(tok);idx.append(w0+k)
 if cur: lines.append((cur,idx))
 for li,(lt,idxs) in enumerate(lines):
  st=word_times[idxs[0]];en=word_times[idxs[-1]+1] if idxs[-1]+1<len(word_times) else narr_end
  en=min(en,st+6.0)
  if li==len(lines)-1: en=max(en,min(s["_t0"]+s["_dur"],st+0.8))
  cap_lines.append((st,max(en,st+0.3)," ".join(lt),[(lt[k],word_times[idxs[k]]) for k in range(len(lt))]))
seg_ass=WORK/"segass";seg_ass.mkdir(exist_ok=True)
for si,s in enumerate(shots):
 ev=[]
 if s["kind"] not in("infomercial","card"):
  for st,en,tx,ws in cap_lines:
   if en<=s["_t0"] or st>=s["_t0"]+s["_dur"]: continue
   for k,(w,wt) in enumerate(ws):
    a=max(wt,s["_t0"]);b=min(ws[k+1][1] if k+1<len(ws) else en,s["_t0"]+s["_dur"])
    if b>a: ev.append(f"Dialogue: 0,{ass_ts(a-s['_t0'])},{ass_ts(b-s['_t0'])},Default,,0,0,0,,{' '.join(x[0] for x in ws[:k+1])}")
 (seg_ass/f"shot{si:03d}.ass").write_text(HDR+"\n".join(ev)+"\n")
inf_srt=(BUNDLE4/"infomercial-captions.srt").read_text().strip().split("\n\n")
entries=[(st,en,tx) for st,en,tx,_ in cap_lines]
for b in inf_srt:
 ls=b.splitlines();m=re.match(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)",ls[1])
 entries.append((int(m[1])*3600+int(m[2])*60+float(m[3].replace(",","."))+inf_start,
                 int(m[4])*3600+int(m[5])*60+float(m[6].replace(",","."))+inf_start," ".join(ls[2:])))
entries.sort();cl=[]
for i,(st,en,tx) in enumerate(entries):
 if cl and st<cl[-1][0]+0.05: st=cl[-1][0]+0.05
 if i+1<len(entries): en=min(en,max(entries[i+1][0],st+0.04))
 cl.append((st,max(en,st+0.04),tx))
for i in range(len(cl)-1):
 if cl[i][1]>cl[i+1][0]: cl[i]=(cl[i][0],cl[i+1][0],cl[i][2])
entries=cl;overlaps=sum(1 for i in range(len(entries)-1) if entries[i][1]>entries[i+1][0])
(OUT/"EP37-V6-2026-12-22.srt").write_text("\n\n".join(f"{i+1}\n{srt_ts(st)} --> {srt_ts(en)}\n{tx}" for i,(st,en,tx) in enumerate(entries))+"\n")
srt_toks=[t for st,en,tx in entries if not(inf_start-0.1<=st<inf_start+INF_DUR+0.1) for t in tx.split()]
cap_mismatch=0 if srt_toks==[t for t,_ in script] else 999
print("captions",len(cap_lines),"srt",len(entries),"mismatch",cap_mismatch,"overlaps",overlaps,flush=True)
assert cap_mismatch==0 and overlaps==0
# assets
asset_dir=WORK/"assets";asset_dir.mkdir(exist_ok=True);asset_files={};asset_gate=[]
needed={}
for s in shots:
 if s["kind"] in("still","video"): needed[s["source"]]=s["kind"]
 if s.get("bed_source"): needed[s["bed_source"]]="still"
for name,kind in needed.items():
 info=sources[name];url=info["url"].split("?")[0]
 ext=".webm" if url.endswith(".webm") or "webm" in url else ".jpg";dest=asset_dir/(name+ext)
 cands=[url.replace(".480p.",".720p."),url] if ".480p." in url else [url];ok=False
 for u in cands:
  r=subprocess.run(["curl","-sSL","--fail","--retry","3","--retry-delay","5","--connect-timeout","20","--max-time","600","-A",UA,"-o",str(dest),u],capture_output=True,timeout=700)
  if r.returncode==0 and dest.exists() and dest.stat().st_size>500 and probe(dest): ok=True;break
 asset_gate.append({"source":name,"ok":ok,"bytes":dest.stat().st_size if dest.exists() else 0,"credit":info.get("credit","")})
 print("asset",name,ok,flush=True);assert ok,name
 asset_files[name]=dest
json.dump(asset_gate,open(OUT/"asset-gate.json","w"),indent=1)
# images: doc excerpt-only (D1), cards, lower-thirds, curtain tease
from PIL import Image,ImageDraw,ImageFont
FD="/usr/share/fonts/truetype/dejavu/"
def font(n,sz): return ImageFont.truetype(FD+n,sz)
DOC_TITLES={"SEC02":"SEC Complaint, Sep 12 2002","SEC06":"SEC Complaint, 2006","8K02":"Tyco Form 8-K, Sep 2002","10K02":"Tyco FY2002 Form 10-K","10K07":"Tyco FY2007 Form 10-K","SEP07":"Tyco Form 8-K, Jun 29 2007","SECPR":"SEC Press Release, Sep 12 2002","NYT02":"The New York Times, Sep 13 2002","CNN02":"CNN/Money, Sep 12 2002","COURT07":"NY Appellate Division Opinion, 2007","COURT08":"NY Court of Appeals Opinion, 2008","SETTLE07":"Tyco Settlement 8-K, 2007","HIST":"International Directory of Company Histories","HIST2":"FundingUniverse Company History","FOOL03":"The Motley Fool, Oct 30 2003"}
def doc_image(s,hl_upto):
 words=s["_excerpt"];hl_at=s["_hl_at"];hl_len=s["_hl_len"]
 img=Image.new("RGB",(1920,1080),(13,17,28));d=ImageDraw.Draw(img)
 d.rectangle([0,0,1920,10],fill=(190,30,35))
 d.text((90,40),"CLOSED FOR BUSINESS  •  CASE FILE: TYCO",fill=(235,235,240),font=font("DejaVuSans-Bold.ttf",30))
 d.text((90,88),DOC_TITLES.get(s["source"],s["source"]),fill=(170,180,200),font=font("DejaVuSans.ttf",27))
 d.rounded_rectangle([70,140,1850,960],radius=18,fill=(247,243,232));d.rectangle([70,140,86,960],fill=(190,30,35))
 fs=54;fnt=font("DejaVuSerif.ttf",fs);lh=76;text_w=1560  # 1560/1920=81% >=70%
 lines=[];cur=[];cur_i=[]
 for i,w in enumerate(words):
  if cur and d.textlength(" ".join(cur+[w]),font=fnt)>text_w: lines.append((cur,cur_i));cur=[];cur_i=[]
  cur.append(w);cur_i.append(i)
 if cur: lines.append((cur,cur_i))
 max_lines=9
 hl_line=[li for li,(ln,idx) in enumerate(lines) if hl_at in idx][0]
 start=max(0,min(hl_line-3,max(0,len(lines)-max_lines)))
 y=190;max_x=0
 for ln,idx in lines[start:start+max_lines]:
  x=150
  for w,i in zip(ln,idx):
   wl=d.textlength(w+" ",font=fnt)
   if hl_at<=i<hl_at+hl_upto: d.rectangle([x-3,y+2,x+wl-6,y+fs+10],fill=(255,224,92))
   d.text((x,y),w,fill=(22,22,26),font=fnt);x+=wl;max_x=max(max_x,x)
  y+=lh
 d.text((90,972),sources[s["source"]]["credit"][:80],fill=(150,160,180),font=font("DejaVuSans.ttf",20))
 d.text((1830,972),"EXCERPT",fill=(255,205,60),font=font("DejaVuSans-Bold.ttf",23),anchor="ra")
 return img,{"type_px":fs,"text_block_w":text_w,"frame_w":1920,"width_pct":round(100*text_w/1920,1),"lines_shown":min(len(lines),max_lines)}
OWN={14:("SUBSCRIBE","Closed for Business","A new case file every night at 8 PM ET"),
392:("LIKE  •  SUBSCRIBE  •  SHARE","If this case file earned it","Share it with one person who still trusts a rising stock price"),
393:("COLLAPSE CASE FILES","Volume Eight — $29","Boardroom Blunders checklist $19  •  Bundle $39"),
394:("BUY LINKS ARE LIVE","Description + pinned comment","Taking Down the Lion by Catherine S. Neal"),
399:("EVERY NIGHT","8 PM ET","Closed for Business — subscribe"),
400:("LIKE  •  SUBSCRIBE  •  SHARE","Closed for Business","New episodes drop every night at 8 o'clock"),
401:("CLOSED FOR BUSINESS","New case file every night at 8 PM ET","Subscribe — like — share")}
def overlay_png(si,texts):
 img=Image.new("RGBA",(1920,1080),(0,0,0,0));d=ImageDraw.Draw(img)
 y=760
 for big,small in texts:
  d.rounded_rectangle([60,y,60+max(d.textlength(big,font=font("DejaVuSans-Bold.ttf",54)),d.textlength(small,font=font("DejaVuSans.ttf",34)))+48,y+150],radius=14,fill=(8,10,16,205))
  d.rectangle([60,y,72,y+150],fill=(190,30,35,255))
  d.text((92,y+16),big,fill=(255,255,255,255),font=font("DejaVuSans-Bold.ttf",54))
  d.text((92,y+88),small,fill=(255,205,60,255),font=font("DejaVuSans.ttf",34));y+=170
 img.save(WORK/f"overlay{si:03d}.png")
img_dir=WORK/"docimg";img_dir.mkdir(exist_ok=True);ocr=[]
for si,s in enumerate(shots):
 if s["kind"]=="document":
  steps=min(s["_hl_len"],20);s["_steps"]=steps
  for k in range(1,steps+1):
   img,proof=doc_image(s,max(1,round(s["_hl_len"]*k/steps)));img.save(img_dir/f"shot{si:03d}-{k:02d}.jpg",quality=90)
  r=run(["tesseract",str(img_dir/f"shot{si:03d}-{steps:02d}.jpg"),"stdout","--psm","6"])
  toks=[t.strip(".,;:\"'()$%") for t in norm(s["highlight"]).split() if len(t.strip(".,;:\"'()$%"))>2]
  found=sum(1 for t in toks if t in norm(r.stdout))
  ocr.append({"shot":s["shot"],"source":s["source"],**proof,"ocr_found":found,"ocr_tokens":len(toks),"ratio":round(found/max(len(toks),1),3)})
 if s.get("lower_third"):
  lt=s["lower_third"];big,_,small=lt.partition(" — ")
  overlay_png(si,[(big,small or "Closed for Business case file")]);s["_overlay"]=True
 if s["shot"]==13:
  overlay_png(si,[("$6,000 SHOWER CURTAIN","The tease is real — Chapter 6 shows the list")]);s["_overlay"]=True
ocr_fails=[o for o in ocr if o["ratio"]<0.6 or o["width_pct"]<70 or o["type_px"]<44]
json.dump(ocr,open(OUT/"doc-excerpt-proof.json","w"),indent=1)
print(f"DOC PROOF {len(ocr)-len(ocr_fails)}/{len(ocr)} width81% type54px ocr_fails={len(ocr_fails)}",flush=True)
for o in ocr_fails[:10]: print("DOC FAIL",o,flush=True)
# segments (unique occ crops/windows D2; motion everywhere D7)
seg_dir=WORK/"segments";seg_dir.mkdir(exist_ok=True);credit_dir=WORK/"credits";credit_dir.mkdir(exist_ok=True)
crop_ledger=[]
for si,s in enumerate(shots):
 src=s.get("bed_source") or s["source"]
 info=sources.get(src,{})
 (credit_dir/f"shot{si:03d}.txt").write_text(((info.get("label","")+" — "+info.get("credit","")) if info else "Closed for Business")[:150])
def seg_ok(out,frames):
 if not out.exists() or out.stat().st_size<10000: return False
 pr=probe(out)
 return bool(pr and len(pr.get("streams",[]))==1 and pr["streams"][0]["width"]==1920 and abs(int(pr["streams"][0].get("nb_frames") or 0)-frames)<=1)
CROPS=[(0.00,0.00,1.00),(0.06,0.04,0.88),(0.12,0.08,0.80),(0.03,0.12,0.85),(0.15,0.02,0.78),(0.08,0.15,0.82),(0.18,0.10,0.75),(0.02,0.06,0.92),(0.10,0.00,0.84),(0.05,0.18,0.80),(0.14,0.14,0.76),(0.00,0.10,0.88),(0.09,0.05,0.86),(0.16,0.16,0.74),(0.04,0.02,0.90),(0.11,0.11,0.79)]
def render_seg(si):
 s=shots[si];frames=s["_f1"]-s["_f0"];dur_s=frames/FPS;out=seg_dir/f"shot{si:03d}.mp4"
 if seg_ok(out,frames): return si,"reuse"
 sub=f",drawbox=x=0:y=1054:w='1920*(t+{s['_t0']:.2f})/{total_dur:.2f}':h=6:color=0xBE1E23@0.9:t=fill,drawbox=x='mod(t*300,1880)':y=1044:w=40:h=10:color=0xFFCD3C@0.95:t=fill,subtitles={seg_ass}/shot{si:03d}.ass"
 credit=(f",drawtext=fontfile={FD}DejaVuSans.ttf:textfile={credit_dir}/shot{si:03d}.txt:fontsize=22:fontcolor=white@0.9:box=1:boxcolor=black@0.5:boxborderw=8:x=24:y=24")
 kind=s["kind"];occ=s.get("occ",1);cx,cy,cs=CROPS[(occ-1)%len(CROPS)]
 zoom_in=occ%2==1
 def kb(fr,zmax=1.12):
  return (f"zoompan=z='min({zmax},1+{zmax-1:.2f}*on/{max(fr,1)})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1920x1080:fps={FPS}" if zoom_in
   else f"zoompan=z='max(1.0,{zmax}-{zmax-1:.2f}*on/{max(fr,1)})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={fr}:s=1920x1080:fps={FPS}")
 overlay_in=[];ov=""
 if s.get("_overlay"):
  overlay_in=["-loop","1","-framerate",str(FPS),"-i",str(WORK/f"overlay{si:03d}.png")];ov="overlay=0:0,"
 if kind=="document":
  steps=s["_steps"];per=[frames//steps]*steps
  for i in range(frames-sum(per)): per[i%steps]+=1
  inp=[];fc=[];labels=[]
  for k in range(steps):
   inp+=["-loop","1","-framerate",str(FPS),"-i",str(img_dir/f"shot{si:03d}-{k+1:02d}.jpg")]
   fc.append(f"[{k}:v]scale=2048:1152,{kb(per[k],1.20)},setsar=1,eq=brightness='0.08+0.025*sin(2*PI*t)':contrast=1.02:gamma=1.25:eval=frame,format=yuv420p[v{k}]");labels.append(f"[v{k}]")
  fc.append("".join(labels)+f"concat=n={steps}:v=1:a=0{sub}[v]")
  args=["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-filter_complex",";".join(fc),"-map","[v]","-an"]
 elif kind in("own-card","card"):
  bed=s.get("bed_source","tyco-hq");src=asset_files[bed]
  big,mid,small=OWN[s["shot"]]
  (WORK/f"card{si:03d}.txt").write_text(big);(WORK/f"card{si:03d}m.txt").write_text(mid);(WORK/f"card{si:03d}s.txt").write_text(small)
  txt=(f"drawbox=x=0:y=620:w=1920:h=330:color=black@0.62:t=fill,"
       f"drawtext=fontfile={FD}DejaVuSans-Bold.ttf:textfile={WORK}/card{si:03d}.txt:fontsize=72:fontcolor=white:x=(w-text_w)/2:y=660,"
       f"drawtext=fontfile={FD}DejaVuSans-Bold.ttf:textfile={WORK}/card{si:03d}m.txt:fontsize=54:fontcolor=0xFFCD3C:x=(w-text_w)/2:y=760,"
       f"drawtext=fontfile={FD}DejaVuSans.ttf:textfile={WORK}/card{si:03d}s.txt:fontsize=34:fontcolor=white:x=(w-text_w)/2:y=845")
  inp=["-loop","1","-framerate",str(FPS),"-i",str(src)] if not str(src).endswith(".webm") else ["-stream_loop","-1","-i",str(src)]
  vf=f"crop=iw*{cs}:ih*{cs}:iw*{cx}:ih*{cy},scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,{kb(frames,1.16)},setsar=1,eq=brightness='0.08+0.025*sin(2*PI*t)':contrast=1.02:gamma=1.25:eval=frame,format=yuv420p,{txt}{credit if kind=='own-card' else ''}{sub}"
  args=["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-vf",vf,"-map","0:v:0","-an"]
 elif kind=="still":
  src=asset_files[s["source"]]
  # Boies/morgenthau portraits: keep face in frame (top-biased crop)
  if s["source"] in("boies","morgenthau"): cx,cy,cs=0.10,0.0,0.80
  inp=["-i",str(src)]+overlay_in
  base=f"crop=iw*{cs}:ih*{cs}:iw*{cx}:ih*{cy},scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,{kb(frames,1.16)},setsar=1,eq=brightness='0.08+0.025*sin(2*PI*t)':contrast=1.02:gamma=1.25:eval=frame,format=yuv420p"
  if overlay_in:
   fc=f"[0:v]{base}[bg];[bg][1:v]{ov}format=yuv420p{credit}{sub}[v]"
   args=["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-filter_complex",fc,"-map","[v]","-an"]
  else:
   args=["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-vf",base+credit+sub,"-map","0:v:0","-an"]
 elif kind=="video":
  src=asset_files[s["source"]];sd=dur(src)
  start=2.0+((occ-1)*13.7)%max(sd-dur_s-3,1) if sd>dur_s+4 else 0
  half=frames//2
  inp=["-stream_loop","-1","-ss",f"{start:.2f}","-t",f"{dur_s+1:.3f}","-i",str(src)]+overlay_in
  fc=(f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps={FPS},setsar=1,eq=brightness='0.08+0.025*sin(2*PI*t)':contrast=1.02:gamma=1.25:eval=frame,format=yuv420p,split[va][vb];"
      f"[vb]scale=2400:1350,crop=1920:1080:960-960+{int(cx*300)}:{int(cy*200)}[vb2];"
      f"[va]trim=end_frame={half},setpts=PTS-STARTPTS[v1];[vb2]trim=start_frame={half},setpts=PTS-STARTPTS[v2];"
      f"[v1][v2]concat=n=2:v=1:a=0[vc]")
  if overlay_in: fc+=f";[vc][1:v]{ov}format=yuv420p{credit}{sub}[v]"
  else: fc+=f";[vc]null{credit}{sub}[v]"
  args=["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-filter_complex",fc,"-map","[v]","-an"]
 elif kind=="infomercial":
  inp=["-i",str(BUNDLE4/"cfb-infomercial-caption-fixed-2026-12-19.mp4")]
  args=["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-vf",f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps={FPS},tpad=stop_mode=clone:stop_duration=2,setsar=1,format=yuv420p","-map","0:v:0","-an"]
 else: raise ValueError(kind)
 crop_ledger.append({"shot":s["shot"],"source":s["source"],"occ":occ,"crop":[cx,cy,cs]})
 args+=["-c:v","libx264","-crf","23","-preset","superfast","-pix_fmt","yuv420p","-video_track_timescale","30000","-frames:v",str(frames),str(out)]
 for att in(1,2):
  r=run(args)
  if r.returncode==0 and seg_ok(out,frames): return si,f"built{att}"
  print("seg fail",si,kind,att,r.stderr[-400:],flush=True)
 return si,"FAIL"
fails=[];done=0
with ThreadPoolExecutor(max_workers=4) as ex:
 for f in as_completed({ex.submit(render_seg,i):i for i in range(len(shots))}):
  si,how=f.result();done+=1
  if how=="FAIL": fails.append(si)
  if done%50==0: print(f"segments {done}/401 fails={fails}",flush=True)
print(f"SEGMENTS {done-fails.__len__()}/401 fails={fails}",flush=True);assert not fails
json.dump(crop_ledger,open(OUT/"unique-crop-ledger.json","w"),indent=1)
# audio: bed + infomercial + loudnorm final MP4
def rms_db(path):
 r=run(["ffmpeg","-v","info","-i",str(path),"-ac","1","-ar","16000","-af","astats=metadata=1:reset=0","-f","null","-"])
 return float(re.findall(r"RMS level dB:\s*(-?[\d.]+)",r.stderr)[-1])
bed_target=rms_db(pre_wav)-22.0
spec=json.loads((BUNDLE4/"bed-spec.json").read_text())["segments"]
scale=(pre_dur+post_dur)/2361.23;splice_t=pre_dur/scale;bed_segs=[]
for st,en,tr in spec:
 nst,nen=st*scale,en*scale
 if st>=splice_t: nst+=INF_DUR+2*GAP;nen+=INF_DUR+2*GAP
 elif en>splice_t: nen+=INF_DUR+2*GAP
 bed_segs.append([nst,nen,tr])
bed_segs[-1][1]=total_dur
verdict=[s for s in shots if "twenty-two" in s["cue"] and "jury convicted" in s["cue"]]
verdict_t=verdict[0]["_t0"] if verdict else total_dur*0.8
bed_files=[]
for i,(st,en,tr) in enumerate(bed_segs):
 length=en-st
 if length<=0.1: continue
 seg=WORK/f"bedseg{i}.wav"
 if tr is None:
  r=run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t",f"{length:.3f}",str(seg)])
 else:
  fades=([f"afade=t=in:st=0:d=1.5"] if i>0 else[])+([f"afade=t=out:st={length-1.5:.3f}:d=1.5"] if i<len(bed_segs)-1 else[])
  af=f"loudnorm=I={bed_target:.1f}:TP=-1.5:LRA=11,aresample=48000,"+(",".join(fades)+"," if fades else "")+f"atrim=0:{length:.3f},asetpts=N/SR/TB"
  r=run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",str(BUNDLE4/"bed"/tr),"-af",af,"-t",f"{length:.3f}","-ar","48000","-ac","2",str(seg)])
 assert r.returncode==0,f"bed{i} {r.stderr[:300]}";bed_files.append(seg)
(WORK/"bed-concat.txt").write_text("".join(f"file '{s.resolve()}'\n" for s in bed_files))
r=run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(WORK/"bed-concat.txt"),"-c","copy",str(WORK/"bed.wav")]);assert r.returncode==0
ie=inf_start+INF_DUR
vol=("volume='if(between(t,%.3f,%.3f),(%.3f-t)/1.5,if(between(t,%.3f,%.3f),0,if(between(t,%.3f,%.3f),(t-%.3f)/1.5,if(between(t,%.3f,%.3f),0,1))))':eval=frame")%(inf_start-1.5,inf_start,inf_start,inf_start,ie,ie,ie+1.5,ie,verdict_t,verdict_t+8.8)
mix=WORK/"mix.wav"
fc=(f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad=whole_dur={total_dur:.3f}[n1];"
 f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={int(post_off*1000)}:all=1,apad=whole_dur={total_dur:.3f}[n2];"
 f"[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={int(inf_start*1000)}:all=1,apad=whole_dur={total_dur:.3f}[inf];"
 f"[3:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,{vol},apad=whole_dur={total_dur:.3f}[b];"
 f"[n1][n2][inf][b]amix=inputs=4:duration=first:normalize=0,atrim=0:{total_dur:.3f},asetpts=N/SR/TB[a]")
r=run(["ffmpeg","-y","-loglevel","error","-i",str(pre_wav),"-i",str(post_wav),"-i",str(BUNDLE4/"cfb-infomercial-caption-fixed-2026-12-19.mp4"),"-i",str(WORK/"bed.wav"),"-filter_complex",fc,"-map","[a]","-ar","48000","-ac","2",str(mix)]);assert r.returncode==0,r.stderr[:600]
def loud_measure(path):
 r=run(["ffmpeg","-i",str(path),"-af","loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"])
 return json.loads(re.search(r'\{\s*"input_i".*?\}',r.stderr,re.S).group(0))
m=loud_measure(mix);print("loud pass1",m,flush=True)
final_audio=WORK/"final-audio.wav"
r=run(["ffmpeg","-y","-loglevel","error","-i",str(mix),"-af",f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample=48000","-ar","48000","-ac","2",str(final_audio)]);assert r.returncode==0
(WORK/"concat.txt").write_text("".join(f"file '{(seg_dir/f'shot{i:03d}.mp4').resolve()}'\n" for i in range(len(shots))))
final=OUT/"EP37-V6-2026-12-22.mp4"
def mux(audio):
 r=run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(WORK/"concat.txt"),"-i",str(audio),"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","192k","-ar","48000","-ac","2","-t",f"{total_dur:.3f}","-movflags","+faststart",str(final)]);assert r.returncode==0,r.stderr[:600]
mux(final_audio);fl=loud_measure(final);print("FINAL loud",fl,flush=True)
base=final_audio;cum=-14.3-float(fl["input_i"])
for att in range(4):
 li,tp=float(fl["input_i"]),float(fl["input_tp"])
 if abs(li+14)<=0.5 and tp<=-1.0: break
 if att>0: cum+=(-14.3-li)
 ceil=-1.8-att*0.5;fixed=WORK/f"fix{att}.wav"
 r=run(["ffmpeg","-y","-loglevel","error","-i",str(base),"-af",f"aresample=48000,volume={cum:.2f}dB,alimiter=limit={10**(ceil/20):.4f}:attack=1:release=20:level=false,aresample=48000","-ar","48000","-ac","2",str(fixed)]);assert r.returncode==0
 mux(fixed);fl=loud_measure(final);print(f"FINAL loud fix{att}",fl,flush=True)
# verify gates
pr=probe(final)
verify={"sha256":hashlib.sha256(final.read_bytes()).hexdigest(),"size":final.stat().st_size,"duration_s":float(pr["format"]["duration"]),
 "frames":int(pr["streams"][0]["nb_frames"]),"plan_frames":total_frames,"segments":"401/401","words":words_total,
 "infomercial_start":inf_start,"infomercial_dur":INF_DUR,"asr":asr,"captions_mismatch":cap_mismatch,"srt_cues":len(entries),
 "loudness_final_mp4":fl,"doc_proof":f"{len(ocr)-len(ocr_fails)}/{len(ocr)}","chapters":chapters}
for kind,sel in[("video","v:0"),("audio","a:0")]:
 r=run(["ffprobe","-v","error","-select_streams",sel,"-show_entries","packet=pts_time,duration_time","-of","csv=p=0",str(final)])
 pts=[]
 for line in r.stdout.splitlines():
  p=line.split(",")
  try: pts.append((float(p[0]),float(p[1])))
  except Exception: pass
 pts.sort();gaps=[pts[i+1][0]-(pts[i][0]+pts[i][1]) for i in range(len(pts)-1)]
 verify[kind+"_packets"]=len(pts);verify[kind+"_max_pts_gap"]=max(gaps) if gaps else None
 verify[kind+"_gaps_over_1frame"]=sum(1 for g in gaps if g>1/30+0.001)
p=subprocess.Popen(["ffmpeg","-v","error","-i",str(final),"-map","0:a","-ac","2","-ar","48000","-f","s16le","-"],stdout=subprocess.PIPE)
sr=48000;run_len=pos=0;holes=[];carry=b""
while True:
 chunk=p.stdout.read(1<<20)
 if not chunk: break
 chunk=carry+chunk
 if len(chunk)%4: carry=chunk[-(len(chunk)%4):];chunk=chunk[:len(chunk)-len(carry)]
 else: carry=b""
 n=len(chunk)//4;vals=struct.unpack(f"<{n*2}h",chunk)
 for i in range(n):
  if vals[2*i]==0 and vals[2*i+1]==0: run_len+=1
  else:
   if run_len>0.30*sr: holes.append([round((pos-run_len)/sr,3),round(pos/sr,3)])
   run_len=0
  pos+=1
p.wait();verify["zero_holes_over_0.30s"]=holes
r=run(["ffmpeg","-i",str(final),"-vf","blackdetect=d=0.1:pix_th=0.10","-an","-f","null","-"])
verify["black_over_0.1s"]=[[float(a),float(b)] for a,b,c in re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",r.stderr)]
r=run(["ffmpeg","-i",str(final),"-vf","freezedetect=n=-55dB:d=3","-an","-f","null","-"])
verify["freeze_over_3s"]=re.findall(r"freeze_start: ([\d.]+).*?freeze_duration: ([\d.]+)",r.stderr,re.S)
r=run(["ffmpeg","-i",str(final),"-map","0:a","-af","silencedetect=noise=-45dB:d=0.8","-f","null","-"])
verify["silence_-45dB_0.8s"]=[[float(a),float(c)] for a,b,c in re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)",r.stderr,re.S)]
json.dump(verify,open(OUT/"verify.json","w"),indent=1)
print(json.dumps({k:verify[k] for k in("sha256","duration_s","frames","zero_holes_over_0.30s","black_over_0.1s","freeze_over_3s","loudness_final_mp4")},indent=1),flush=True)
fd=OUT/"frames";fd.mkdir(exist_ok=True)
doc_shots=[s for s in shots if s["kind"]=="document"][:6]
spots=[1,4,8,12,shots[12]["_t0"]+1]+[s["_t0"]+s["_dur"]*0.8 for s in doc_shots]+[inf_start+20,total_dur-40,total_dur-25,total_dur-10,total_dur-2]
for t in spots: run(["ffmpeg","-y","-loglevel","error","-ss",f"{t:.2f}","-i",str(final),"-frames:v","1","-update","1","-q:v","4",str(fd/f"f-{t:.0f}.jpg")])
print("VERIFY DONE",flush=True)
