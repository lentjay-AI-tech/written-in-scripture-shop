#!/usr/bin/env python3
# Thelma Schoonmaker QC judge machine full-watch proof, Ep37 rewrite.
# Downloads nothing itself: workflow fetches+decrypts artifact. No upload/publish.
import subprocess, json, re, hashlib, difflib, collections, os
from pathlib import Path
V=Path("work/EP37-REWRITE-2026-12-21.mp4"); SRT=Path("work/EP37-REWRITE-2026-12-21.srt")
OUT=Path("qcout"); OUT.mkdir(exist_ok=True); (OUT/"frames").mkdir(exist_ok=True)
def run(cmd,**kw):
    r=subprocess.run(cmd,capture_output=True,text=True,**kw); return r
res={}
res["sha256"]=hashlib.sha256(V.read_bytes()).hexdigest(); res["size"]=V.stat().st_size
print("SHA",res["sha256"],res["size"],flush=True)
pr=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(V)]).stdout)
res["probe"]={k:pr["format"].get(k) for k in ("duration","size","bit_rate")}
res["streams"]=[{k:s.get(k) for k in ("codec_name","codec_type","width","height","r_frame_rate","nb_frames","sample_rate","channels")} for s in pr["streams"]]
dur=float(pr["format"]["duration"]); res["duration_s"]=dur
# full decode both streams, error scan + frame count via -progress? use count_frames probe (decodes all)
r=run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=nb_read_frames","-of","csv=p=0",str(V)])
res["video_frames_decoded"]=r.stdout.strip(); res["decode_video_errors"]=r.stderr[:2000]
r=run(["ffmpeg","-v","error","-i",str(V),"-map","0:a","-f","null","-"])
res["decode_audio_rc"]=r.returncode; res["decode_audio_errors"]=r.stderr[:2000]
print("DECODE",res["video_frames_decoded"],res["decode_audio_rc"],flush=True)
# loudnorm measure
r=run(["ffmpeg","-i",str(V),"-map","0:a","-af","loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"])
m=re.search(r"\{\s*\"input_i\".*?\}",r.stderr,re.S); res["loudnorm"]=json.loads(m.group(0)) if m else None
# silence / black / freeze full duration
r=run(["ffmpeg","-i",str(V),"-map","0:a","-af","silencedetect=noise=-45dB:d=0.5","-f","null","-"])
res["silence_-45dB_0.5s"]=[[float(a),float(b),float(c)] for a,b,c in
  re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)",r.stderr,re.S)]
r=run(["ffmpeg","-i",str(V),"-map","0:v","-vf","blackdetect=d=0.5:pix_th=0.10","-an","-f","null","-"])
res["black_0.5s"]=[[float(a),float(b),float(c)] for a,b,c in
  re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",r.stderr)]
r=run(["ffmpeg","-i",str(V),"-map","0:v","-vf","freezedetect=n=-60dB:d=3","-an","-f","null","-"])
fz=re.findall(r"freeze_start: ([\d.]+).*?freeze_end: ([\d.]+).*?freeze_duration: ([\d.]+)",r.stderr,re.S)
res["freeze_3s_count"]=len(fz); res["freeze_3s_longest"]=sorted([[float(a),float(b),float(c)] for a,b,c in fz],key=lambda x:-x[2])[:10]
print("LOUD",res["loudnorm"],"sil",len(res["silence_-45dB_0.5s"]),"black",res["black_0.5s"],"freeze",len(fz),flush=True)
# per-minute audio RMS (holes/bed check): astats per 60s chunk via volumedetect
rms=[]
for t in range(0,int(dur),60):
    r=run(["ffmpeg","-ss",str(t),"-t","60","-i",str(V),"-map","0:a","-af","volumedetect","-f","null","-"])
    mm=re.search(r"mean_volume: ([-\d.]+) dB",r.stderr); mx=re.search(r"max_volume: ([-\d.]+) dB",r.stderr)
    rms.append([t,float(mm.group(1)) if mm else None,float(mx.group(1)) if mx else None])
res["per_minute_mean_max_db"]=rms
# SRT audit
srt=SRT.read_text(); cues=[]
for b in srt.strip().split("\n\n"):
    ls=b.splitlines()
    if len(ls)>=3:
        mm=re.match(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)",ls[1])
        st=int(mm[1])*3600+int(mm[2])*60+float(mm[3].replace(",","."))
        en=int(mm[4])*3600+int(mm[5])*60+float(mm[6].replace(",","."))
        cues.append((st,en," ".join(ls[2:])))
res["srt_cues"]=len(cues); res["srt_first"]=cues[:3]; res["srt_last"]=cues[-3:]
res["srt_max_chars"]=max(len(c[2]) for c in cues)
res["srt_overlaps"]=sum(1 for i in range(len(cues)-1) if cues[i+1][0]<cues[i][1]-0.01)
# infomercial window from verify/chapters in artifact if present
chapters=[]
for p in ("work/chapters-retimed.json","artifact/chapters-retimed.json"):
    if Path(p).exists(): chapters=json.loads(Path(p).read_text())
res["chapters"]=chapters
inf=[c for c in chapters if "Paid promotion" in c["title"]]
inf_t=inf[0]["t"] if inf else 1566.806; res["infomercial_start"]=inf_t
# frames: chapter starts+20s, every 180s, hook/inf/end specials
spots={}
for i,c in enumerate(chapters): spots[f"ch{i:02d}-{c['t']:.0f}"]=min(c["t"]+20,dur-2)
for t in range(90,int(dur),180): spots[f"t{t}"]=float(t)
for name,t in [("hook5",5),("hook15",15),("hook30",30),("hook60",60),
               ("inf-pre",inf_t-3),("inf-mid",inf_t+40),("inf-post",inf_t+85),
               ("end-25",dur-25),("end-10",dur-10),("end-2",dur-2)]:
    spots[name]=float(t)
for name,t in sorted(spots.items(),key=lambda x:x[1]):
    run(["ffmpeg","-y","-v","error","-ss",f"{t:.2f}","-i",str(V),"-frames:v","1","-update","1",
         "-vf","scale=960:540","-q:v","5",str(OUT/"frames"/f"{name}.jpg")])
res["frames_extracted"]=sorted(spots.items(),key=lambda x:x[1])
# contact sheets via PIL
from PIL import Image,ImageDraw
files=sorted((OUT/"frames").glob("*.jpg"),key=lambda p:spots[p.stem])
for si in range(0,len(files),12):
    batch=files[si:si+12]; sheet=Image.new("RGB",(960*3,300*4),"black"); d=ImageDraw.Draw(sheet)
    for i,f in enumerate(batch):
        im=Image.open(f).resize((960,270)); x,y=(i%3)*960,(i//3)*300
        sheet.paste(im,(x,y+30)); d.text((x+8,y+6),f"{f.stem}  {spots[f.stem]:.0f}s",fill="yellow")
    sheet.save(OUT/f"sheet{si//12+1}.jpg",quality=78)
print("FRAMES",len(files),flush=True)
# Independent ASR on final mix, align to SRT tokens outside infomercial
from faster_whisper import WhisperModel
import numpy as np
raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(V),"-ac","1","-ar","16000","-f","f32le","-"])
audio=np.frombuffer(raw,dtype=np.float32)
model=WhisperModel("large-v3",device="cpu",compute_type="int8",cpu_threads=4)
segs,info=model.transcribe(audio,word_timestamps=True,language="en",beam_size=5,
    condition_on_previous_text=False,vad_filter=False,
    initial_prompt="Tyco Kozlowski Swartz Belnick Gaziano Grinnell Covidien Morgenthau Sardinia Waltham Rosenberg Simplex ADT KELP")
hyp=[]
for s in segs:
    for w in (s.words or []): hyp.append({"w":w.word.strip(),"s":round(w.start,2),"e":round(w.end,2)})
(OUT/"asr-words.json").write_text(json.dumps(hyp))
def canon(tokens):
    out=[]
    for t in tokens:
        for p in re.findall(r"[a-z0-9']+",t.lower().replace("-"," ")):
            out.append(p.strip("'"))
    return [x for x in out if x]
ref_toks=[]; 
for st,en,tx in cues:
    if inf_t-0.1<=st<inf_t+81.6: continue
    ref_toks+=tx.split()
ref=canon(ref_toks)
hyp_out=[h for h in hyp if not (inf_t-0.5<=h["s"]<inf_t+82)]
hyp_c=canon([h["w"] for h in hyp_out])
sm=difflib.SequenceMatcher(a=ref,b=hyp_c,autojunk=False)
ops=collections.Counter(); examples=[]
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    ops[tag]+=max(i2-i1,j2-j1) if tag!="equal" else (i2-i1)
    if tag!="equal" and len(examples)<60:
        examples.append({"tag":tag,"ref":" ".join(ref[i1:i2]),"hyp":" ".join(hyp_c[j1:j2])})
res["asr_final_mix"]={"ref_canon":len(ref),"hyp_canon":len(hyp_c),"ops":dict(ops),
  "missing_or_substituted_ref":len(ref)-ops["equal"],
  "missing_pct":round(100*(len(ref)-ops["equal"])/len(ref),3),"examples":examples}
print("ASR",res["asr_final_mix"]["missing_pct"],ops,flush=True)
(OUT/"qc.json").write_text(json.dumps(res,indent=1))
print(json.dumps({k:res[k] for k in ("sha256","duration_s","video_frames_decoded","loudnorm","srt_cues","infomercial_start")},indent=1))
