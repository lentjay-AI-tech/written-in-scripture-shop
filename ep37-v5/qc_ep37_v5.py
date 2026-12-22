#!/usr/bin/env python3
import subprocess, json, re, os, hashlib, difflib, collections, sys
MP4="work/EP37-V5-2026-12-22.mp4"; SRT="work/EP37-V5-2026-12-22.srt"
OUT="qc-out"; os.makedirs(OUT,exist_ok=True)
R={}
def run(cmd, **kw):
    p=subprocess.run(cmd,capture_output=True,text=True,**kw); return p
def sh(cmd):
    p=run(cmd,shell=True); return p.stdout+p.stderr
# hash/size
h=hashlib.sha256()
with open(MP4,'rb') as f:
    for b in iter(lambda:f.read(1<<22),b''): h.update(b)
R['sha256']=h.hexdigest(); R['size']=os.path.getsize(MP4)
R['expected_sha']="1b65a242273e0075ef6c42b208220711ea1958bed0773a9698c7d4efb5b0856b"
R['hash_match']=R['sha256']==R['expected_sha']
probe=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-show_chapters","-of","json",MP4]).stdout)
R['probe']=probe
dur=float(probe['format']['duration']); R['duration']=dur
# decode all frames + black + freeze (one full video decode)
log=sh(f"ffmpeg -v info -i {MP4} -map 0:v -vf \"blackdetect=d=0.1:pix_th=0.10,freezedetect=n=-55dB:d=3\" -f null - 2>&1 | tail -n 300")
open(f"{OUT}/decode_video.log","w").write(log)
R['black']=re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)",log)
R['freeze']=re.findall(r"freeze_start: ([\d.]+).*?freeze_duration: ([\d.]+)",log,re.S)
m=re.search(r"frame=\s*(\d+).*?time=([\d:.]+)",log,re.S)
R['decoded_frames_tail']=m.groups() if m else None
R['decode_errors']=log.count("error") 
# frame count + PTS gaps (packets)
pk=run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","packet=pts_time,duration_time","-of","csv=p=0",MP4]).stdout.strip().splitlines()
pts=[]
for line in pk:
    try: pts.append(float(line.split(',')[0]))
    except: pass
pts.sort(); gaps=[(round(pts[i+1]-pts[i],4),round(pts[i],3)) for i in range(len(pts)-1)]
R['video_packets']=len(pts); R['pts_max_gap']=max(gaps) if gaps else None
R['pts_gaps_gt_2frame']=[g for g in gaps if g[0]>0.07][:20]
# audio: loudnorm + silence (full audio decode)
alog=sh(f"ffmpeg -v info -i {MP4} -map 0:a -af \"silencedetect=noise=-50dB:d=0.3,loudnorm=print_format=json\" -f null - 2>&1 | tail -n 400")
open(f"{OUT}/decode_audio.log","w").write(alog)
R['silence_50db_0.3s']=re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)",alog,re.S)
lm=re.search(r"\{\s*\"input_i\".*?\}",alog,re.S)
R['loudnorm']=json.loads(lm.group(0)) if lm else None
vlog=sh(f"ffmpeg -v info -i {MP4} -map 0:a -af volumedetect -f null - 2>&1 | grep -E 'mean_volume|max_volume'")
R['volumedetect']=vlog.strip()
# scene cuts
slog=sh(f"ffmpeg -v info -i {MP4} -map 0:v -vf \"select='gt(scene,0.35)',metadata=print\" -an -f null - 2>&1 | grep -E 'pts_time|lavfi.scene_score' | head -n 2000")
times=[float(x) for x in re.findall(r"pts_time:([\d.]+)",slog)]
R['scene_cuts_gt035']=len(times); R['scene_cut_times']=times
if times:
    iv=[times[0]]+[times[i+1]-times[i] for i in range(len(times)-1)]+[dur-times[-1]]
    R['scene_interval_max']=round(max(iv),2); R['scene_intervals_gt12s']=[round(x,2) for x in iv if x>12]
# SRT parse
srt=open(SRT,encoding='utf-8',errors='replace').read()
cues=[]
for blk in re.split(r"\n\s*\n",srt.strip()):
    mm=re.search(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)\n(.*)",blk,re.S)
    if mm:
        a=int(mm.group(1))*3600+int(mm.group(2))*60+float(mm.group(3).replace(',','.'))
        b=int(mm.group(4))*3600+int(mm.group(5))*60+float(mm.group(6).replace(',','.'))
        cues.append((a,b,mm.group(7).strip()))
R['srt_cues']=len(cues)
R['srt_overlaps']=sum(1 for i in range(len(cues)-1) if cues[i+1][0]<cues[i][1]-0.001)
R['srt_max_lines']=max((c[2].count('\n')+1 for c in cues),default=0)
R['srt_max_chars']=max((len(c[2].replace('\n',' ')) for c in cues),default=0)
R['srt_long_cues']=[(round(a,2),round(b-a,2),t[:90]) for a,b,t in cues if b-a>7][:20]
R['srt_gaps_gt2s']=[(round(cues[i][1],2),round(cues[i+1][0]-cues[i][1],2)) for i in range(len(cues)-1) if cues[i+1][0]-cues[i][1]>2]
def norm(s):
    s=s.lower().replace('’',"'"); s=re.sub(r"[^a-z0-9' ]"," ",s); return [w.strip("'") for w in s.split() if w.strip("'")]
narr=open("ep37-v5/narration-v5-fixed.txt").read()
narr="\n".join(l for l in narr.splitlines() if not l.startswith('#'))
ref=norm(narr); R['ref_words']=len(ref)
srt_words=[]
for a,b,t in cues: srt_words += [(w,a) for w in norm(t)]
R['srt_words']=len(srt_words)
sm=difflib.SequenceMatcher(a=ref,b=[w for w,_ in srt_words],autojunk=False)
ops=[o for o in sm.get_opcodes() if o[0]!='equal']
R['srt_vs_ref_ops']=[(tag,i1,i2,j1,j2," ".join(ref[i1:i2])[:120]," ".join(w for w,_ in srt_words[j1:j2])[:160],
                      round(srt_words[j1][1],2) if j1<len(srt_words) else None) for tag,i1,i2,j1,j2 in ops]
# infomercial insertion = largest insert op
ins=[o for o in ops if o[0] in ('insert','replace')]
info=None
if ins:
    o=max(ins,key=lambda o:o[4]-o[3])
    if o[4]-o[3]>20:
        info=(srt_words[o[3]][1], srt_words[o[4]-1][1]); R['srt_insertion_window']=info; R['srt_insertion_words']=o[4]-o[3]
# shotplan denominators recomputed
plan=json.load(open("ep37-v5/shotplan-v5-fixed.json")); shots=plan['shots']
R['plan_kinds']=dict(collections.Counter(s['kind'] for s in shots))
run_=mx=0
for s in shots:
    run_=run_+1 if s['kind']=='document' else 0; mx=max(mx,run_)
R['plan_max_doc_run']=mx
R['plan_hook60_docs']=sum(1 for s in shots if s['t']<60 and s['kind']=='document')
R['plan_doc_time_pct']=round(100*sum(s['dur'] for s in shots if s['kind']=='document')/sum(s['dur'] for s in shots),2)
R['plan_chapter_starts']={str(ch):min(s['t'] for s in shots if s['ch']==ch) for ch in range(14)}
R['plan_infomercial']=[s for s in shots if s['kind']=='infomercial']
# frames / contact sheets
def sheet(name,times,cols=4,w=480):
    files=[]
    for i,t in enumerate(times):
        f=f"{OUT}/{name}_{i:03d}.jpg"
        run(["ffmpeg","-v","error","-ss",str(t),"-i",MP4,"-frames:v","1","-vf",
             f"scale={w}:-2,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{t:.0f}s':x=8:y=8:fontsize=28:fontcolor=yellow:box=1:boxcolor=black@0.7","-q:v","4",f])
        if os.path.exists(f): files.append(f)
    if files:
        rows=(len(files)+cols-1)//cols
        run(["ffmpeg","-v","error","-i",f"{OUT}/{name}_%03d.jpg","-filter_complex",f"tile={cols}x{rows}:margin=4:padding=4","-frames:v","1","-q:v","4",f"{OUT}/{name}.jpg"])
        for f in files: os.remove(f)
    return f"{name}.jpg:{len(files)}"
sheets=[]
sheets.append(sheet("hook",[1,6,11,16,21,26,31,36,41,46,51,56],3))
allt=list(range(10,int(dur)-5,25))
for k in range(4): sheets.append(sheet(f"all{k+1}",allt[k*22:(k+1)*22],4))
sheets.append(sheet("chapters",[min(s['t'] for s in shots if s['ch']==ch)+6 for ch in range(14)],4))
docs=[s for s in shots if s['kind']=='document']
sheets.append(sheet("docs",[docs[i]['t']+docs[i]['dur']*0.75 for i in range(0,len(docs),10)],4))
istart=info[0] if info else 1281.07
sheets.append(sheet("infomercial",[istart+3,istart+20,istart+40,istart+60,istart+78],3))
sheets.append(sheet("end",[dur-55,dur-45,dur-35,dur-25,dur-15,dur-6,dur-2],4))
R['sheets']=sheets; R['info_start_used']=istart
# OCR bottom caption strip vs SRT at 24 samples + doc highlight OCR 12
def ocr_frame(t,crop):
    f=f"{OUT}/ocr.png"
    run(["ffmpeg","-v","error","-ss",str(t),"-i",MP4,"-frames:v","1","-vf",crop,"-y",f])
    return run(["tesseract",f,"stdout","--psm","6"]).stdout.strip()
cap=[]
for i in range(24):
    t=30+i*(dur-120)/24
    if info and info[0]-5<t<info[1]+5: continue
    cue=[c for c in cues if c[0]<=t<=c[1]]
    txt=ocr_frame(t,"crop=iw:ih*0.22:0:ih*0.78,scale=1280:-2")
    cap.append((round(t,1),cue[0][2].replace('\n',' ')[:90] if cue else None,txt.replace('\n',' ')[:140]))
R['caption_ocr_samples']=cap
dococr=[]
for i in range(0,len(docs),10):
    s=docs[i]; t=s['t']+s['dur']*0.8
    txt=ocr_frame(t,"scale=1600:-2")
    dococr.append((s['shot'],round(t,1),s.get('highlight'),txt.replace('\n',' ')[:220]))
R['doc_ocr_samples']=dococr
# ASR independent
try:
    from faster_whisper import WhisperModel
    model=WhisperModel("small.en",device="cpu",compute_type="int8")
    run(["ffmpeg","-v","error","-y","-i",MP4,"-map","0:a","-ac","1","-ar","16000","work/audio16k.wav"])
    import wave as _w, numpy as _np
    _wf=_w.open("work/audio16k.wav"); _audio=_np.frombuffer(_wf.readframes(_wf.getnframes()),dtype=_np.int16).astype(_np.float32)/32768.0
    segs,info_m=model.transcribe(_audio,beam_size=1,vad_filter=True,word_timestamps=True,language="en")
    words=[]
    for seg in segs:
        for w in (seg.words or []): words.append((norm(w.word)[0] if norm(w.word) else "",round(w.start,2),round(w.end,2)))
    words=[w for w in words if w[0]]
    json.dump(words,open(f"{OUT}/asr_words.json","w"))
    R['asr_total_words']=len(words)
    lo,hi=(info if info else (1281.07,1362.58))
    hyp=[w for w in words if not (lo-2<=w[1]<=hi+2)]
    R['asr_hyp_words_excl_info']=len(hyp); R['asr_excluded_window']=[lo,hi]
    sm2=difflib.SequenceMatcher(a=ref,b=[w[0] for w in hyp],autojunk=False)
    dele=subs=insn=0; examples=[]; maxrun=0
    for tag,i1,i2,j1,j2 in sm2.get_opcodes():
        if tag=='equal': continue
        if tag=='delete': dele+=i2-i1; maxrun=max(maxrun,i2-i1)
        elif tag=='insert': insn+=j2-j1
        else:
            k=min(i2-i1,j2-j1); subs+=k; dele+=(i2-i1)-k; insn+=(j2-j1)-k
            if i2-i1>k: maxrun=max(maxrun,(i2-i1)-k)
        if len(examples)<40:
            examples.append((tag,round(hyp[j1][1],1) if j1<len(hyp) else None," ".join(ref[i1:i2])[:100]," ".join(w[0] for w in hyp[j1:j2])[:100]))
    R['asr']={'deletions':dele,'substitutions':subs,'insertions':insn,'max_deletion_run':maxrun,
              'missing_del_sub_pct_ref':round(100*(dele+subs)/len(ref),3),
              'deletions_only_pct_ref':round(100*dele/len(ref),3),'examples':examples}
    gaps=[(round(words[i][2],2),round(words[i+1][1]-words[i][2],2)) for i in range(len(words)-1) if words[i+1][1]-words[i][2]>1.5]
    R['asr_word_gaps_gt1.5s']=gaps
except Exception as e:
    R['asr_error']=repr(e)
json.dump(R,open(f"{OUT}/qc.json","w"),indent=1,default=str)
print(json.dumps({k:v for k,v in R.items() if k not in ('probe','scene_cut_times','caption_ocr_samples','doc_ocr_samples')},indent=1,default=str)[:30000])
