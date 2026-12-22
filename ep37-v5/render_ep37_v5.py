#!/usr/bin/env python3
"""CFB Ep37 Tyco v5 render (Walter Murch seat, 2026-12-22). GitHub-side.
Gates: Commons source download/probe n/n; doc highlight verbatim in pools;
OCR garble gate on doc excerpt frames; whisper align; ASR del/sub split;
segments uniform 1920x1080/30 probe n/n; doc 3-stage pan/zoom/highlight-
advancing; stills KenBurns A/B; video 2 angles; hook60 zero docs;
infomercial spliceB mid; captions size60 populate-as-spoken mismatch0,
sidecar overlaps0; holes0; PTS0; black>3frames0; loudness measured on
FINAL MP4 post-AAC -14+-0.5 LUFS TP<=-1.0 with limiter loop.
No upload/publish/delete. Mode fetch = gates only."""
import difflib, hashlib, html, json, os, re, shutil, struct, subprocess, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

MODE = sys.argv[1] if len(sys.argv) > 1 else "render"
BUNDLE = Path(sys.argv[2] if len(sys.argv) > 2 else "bundle")      # v5 tts+plan
BUNDLE4 = Path(sys.argv[3] if len(sys.argv) > 3 else "bundle4")    # v4 infomercial/bed/pools
WORK = Path("work"); WORK.mkdir(exist_ok=True)
OUT = Path("out"); OUT.mkdir(exist_ok=True)
FPS = 30
UA = "LentResearch ep37-v5 lentjay-AI-tech@users.noreply.github.com"
POOLS = {
 "SECPR": "https://www.sec.gov/news/press/2002-135.htm",
 "CNN02": "https://cdn.gmtresearch.com/public-ckfinder/hall-of-shame/Tyco%20International%20Ltd/CNN-com_Three%20Tyco%20execs%20indicted%20for%20fraud_Sep12-2002.pdf",
 "NYT02": ["https://www.nytimes.com/2002/09/13/business/2-top-tyco-executives-charged-with-600-million-fraud-scheme.html",
           "https://cdn.gmtresearch.com/public-ckfinder/hall-of-shame/Tyco International Ltd/The New York Times_2 Top Tyco Executives Charged With $600 Million Fraud Scheme_Sep13-2002.pdf"],
 "COURT08": "https://www.nycourts.gov/Reporter/3dseries/2008/2008_07759.htm",
 "COURT07": "https://law.justia.com/cases/new-york/appellate-division-first-department/2007/2007-08887.html",
 "SEP07": ["https://www.sec.gov/Archives/edgar/data/1385187/000104746907003022/0001047469-07-003022.txt",
           "https://www.sec.gov/Archives/edgar/data/833444/000110465907052697/a07-17393_28k.htm"],
 "10K07": "https://www.sec.gov/Archives/edgar/data/833444/000104746907009551/a2180449z10-k.htm",
 "SETTLE07": ["https://www.sec.gov/Archives/edgar/data/833444/000110465907039682/a07-13818_4ex99d1.htm",
           "https://www.sec.gov/Archives/edgar/data/833444/000110465907039682/0001104659-07-039682.txt",
           "https://www.sec.gov/Archives/edgar/data/833444/000110465907039682/a07-13818_48k.htm",
           "https://www.claimsjournal.com/news/national/2007/05/17/79793.htm"],
 "HIST": ["https://www.encyclopedia.com/books/politics-and-business-magazines/tyco-international-ltd-0",
           "https://www.fundinguniverse.com/company-histories/tyco-international-ltd-history/"],
 "HIST2": "https://www.fundinguniverse.com/company-histories/tyco-international-ltd-history/",
 "FOOL03": "https://www.fool.com/investing/general/2003/10/30/tycos-toga-bash.aspx",
 "SEC02": "https://www.sec.gov/litigation/complaints/complr17722.htm",
 "SEC06": "https://www.sec.gov/litigation/complaints/2006/comp19657.pdf",
 "10K02": "https://www.sec.gov/Archives/edgar/data/833444/000104746902008641/a2094116z10-k.txt",
 "8K02": "https://www.sec.gov/Archives/edgar/data/833444/000091205702035700/a2089398z8-k.txt",
}
CHAPTERS = ["Cold Open: Six Hundred Million Dollars","A Laboratory in Waltham, 1960",
 "The Acquisition Machine, 1992 to 2001","An Empire of Everything","The Men With the Ledger",
 "The Perks of the Empire","The Sardinia Party and the Paper Trail","The Questions Arrive: Frank Walsh and the Board",
 "The Collapse: September 2002","The People Inside the Machine","Two Trials in Manhattan",
 "The Sentence and the Reckoning","Broken Into Three","What the Tyco File Proves"]
def run(a, **kw): return subprocess.run(a, capture_output=True, text=True, **kw)
def probe(p):
    r = run(["ffprobe","-v","error","-show_entries",
             "stream=codec_type,codec_name,width,height,nb_frames,r_frame_rate,sample_rate,channels",
             "-show_entries","format=duration,size","-of","json",str(p)])
    return json.loads(r.stdout) if r.returncode == 0 else None
def dur(p): return float(probe(p)["format"]["duration"])

def norm_map(text):
    out, mp, i, n = [], [], 0, len(text)
    prev_space = True
    while i < n:
        c = text[i]
        if text.startswith("{**", i):
            j = text.find("}", i)
            if j > i: i = j + 1; continue
        if c == "<":
            j = text.find(">", i)
            if j > i and j - i < 40: i = j + 1; continue
        c = unicodedata.normalize("NFKC", c)
        c = {"\u2019":"'","\u2018":"'","\u201c":'"',"\u201d":'"',"\u2014":"-",
             "\u2013":"-","\u00ad":"","\u00a0":" "}.get(c, c)
        if c.isspace():
            j = i
            while j < n and text[j].isspace(): j += 1
            if j < n and text[j] in ",.;:!?%)": i += 1; continue
            if not prev_space: out.append(" "); mp.append(i); prev_space = True
            i += 1; continue
        for ch in c.lower():
            out.append(ch); mp.append(i)
        prev_space = False; i += 1
    return "".join(out), mp
def norm(s): return norm_map(s)[0].strip()

def fetch_one(url):
    for u in [url, "https://web.archive.org/web/20240000000000id_/" + url]:
        r = subprocess.run(["curl","-sSL","--fail","--retry","2","--retry-delay","5","--retry-all-errors",
                            "--connect-timeout","15","--max-time","90","-A",UA,u],
                           capture_output=True, timeout=320)
        if r.returncode == 0 and len(r.stdout) > 500: return u, r.stdout
    return None, None
def fetch(url):
    urls = url if isinstance(url, list) else [url]
    used, datas = [], []
    for u in urls:
        import time; time.sleep(3)
        used_u, data = fetch_one(u)
        if data is not None: used.append(used_u); datas.append((u, data))
    return (used, datas) if datas else (None, None)
def to_text(name, data):
    p = WORK/"pools"/f"{name}.bin"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    if data[:4] == b"%PDF":
        subprocess.run(["pdftotext","-layout",str(p),str(p.with_suffix(".txt"))], check=True)
        return p.with_suffix(".txt").read_text(errors="ignore")
    h = data.decode("utf-8","ignore")
    if "<html" in h[:2000].lower() or "<body" in h[:4000].lower():
        h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
        h = re.sub(r"(?i)<br[^>]*>|</p>|</tr>|</div>|</li>", "\n\n", h)
        return html.unescape(re.sub(r"<[^>]+>", " ", h))
    return h

plan = json.loads((BUNDLE/"shotplan-v5-fixed.json").read_text())
shots = plan["shots"]; sources = plan["sources"]
assert len(shots) == 401, len(shots)
INF_IDX = [i for i,s in enumerate(shots) if s["kind"]=="infomercial"][0]
# hook60 zero docs (plan time)
hook_docs = [s["shot"] for s in shots if s["t"] < 60 and s["kind"]=="document"]
print("hook60 doc shots", hook_docs, flush=True); assert not hook_docs

# ---------- GATE 1: doc pools + highlight verbatim ----------
texts, pool_summary = {}, {}
for name, url in POOLS.items():
    print("fetching", name, flush=True)
    used, datas = fetch(url)
    cache_file = BUNDLE4/"pools-cache"/f"{name}.txt"
    cache_text = cache_file.read_text(errors="ignore") if cache_file.exists() else ""
    if not datas and not cache_text:
        pool_summary[name] = {"url": url, "status": "FETCH_FAILED_ALL_ROUTES"}; continue
    live_text = "\n\n---\n\n".join(to_text(name, data) for _, data in datas) if datas else ""
    t = live_text + ("\n\n---\n\n" + cache_text if cache_text else "")
    texts[name] = t
    data = b"".join(d for _, d in datas) if datas else cache_text.encode()
    used = (used or []) + (["bundle4-pools-cache"] if cache_text else [])
    (WORK/"pools").mkdir(exist_ok=True); (WORK/"pools"/f"{name}.txt").write_text(t)
    pool_summary[name] = {"url": url, "source_used": used, "chars": len(t),
                          "sha256": hashlib.sha256(data).hexdigest()}
    print("pool", name, len(t), used, flush=True)
norms = {k: norm_map(v) for k, v in texts.items()}
fails, verified = [], 0
reuse_counter = {}
for s in shots:
    if s["kind"] != "document": continue
    src, phrase = s["source"], s["highlight"]
    if src not in norms:
        fails.append({"shot": s["shot"], "source": src, "phrase": phrase, "why": "pool fetch failed"}); continue
    nt, mp = norms[src]; np_ = norm(phrase)
    occ = [m.start() for m in re.finditer(re.escape(np_), nt)]
    if not occ:
        fails.append({"shot": s["shot"], "source": src, "phrase": phrase, "why": "phrase not in fetched text"}); continue
    key = (src, np_); k = reuse_counter.get(key, 0); reuse_counter[key] = k + 1
    pos = occ[min(k, len(occ)-1)]
    s["_hl_orig_start"] = mp[pos]; s["_hl_orig_end"] = mp[min(pos+len(np_)-1, len(mp)-1)] + 1
    s["_occurrences"] = len(occ); verified += 1
gate1 = {"pools": pool_summary, "doc_shots": sum(1 for s in shots if s["kind"]=="document"),
         "phrase_verified": verified, "phrase_fails": fails}
(OUT/"pool-verify.json").write_text(json.dumps(gate1, indent=1))
print(f"GATE1 phrase verified {verified}/{gate1['doc_shots']} fails {len(fails)}", flush=True)
for f in fails: print("FAIL", f, flush=True)
if MODE == "fetch":
    sys.exit(1 if fails else 0)
if fails:
    print("SEND_BACK: phrase gate failed, no render", flush=True); sys.exit(2)

# ---------- narration assembly (pre/post infomercial) ----------
def assemble(side, part_names):
    segs, meta = [], []
    for name in part_names:
        src = BUNDLE/"tts"/f"{name}.mp3"; out = WORK/f"{name}.wav"
        af = ("silenceremove=start_periods=1:start_silence=0.12:start_threshold=-50dB,"
              "areverse,silenceremove=start_periods=1:start_silence=0.25:start_threshold=-50dB,areverse,"
              "aresample=48000")
        r = run(["ffmpeg","-y","-loglevel","error","-i",str(src),"-af",af,"-ac","1","-ar","48000",str(out)])
        assert r.returncode == 0, (name, r.stderr[:300])
        segs.append(out); meta.append({"part": name, "dur": dur(out),
                                      "words": len((BUNDLE/"tts"/f"{name}.txt").read_text().split())})
    inputs, fc2 = [], []
    for s in segs: inputs += ["-i", str(s)]
    offsets, t = [], 0.0
    for m in meta: offsets.append(t); t += m["dur"] + 0.45
    total = t - 0.45
    for i, off in enumerate(offsets):
        fc2.append(f"[{i}:a]adelay={int(off*1000)}:all=1,apad=whole_dur={total:.3f}[d{i}]")
    fc2.append("".join(f"[d{i}]" for i in range(len(segs))) +
               f"amix=inputs={len(segs)}:duration=first:normalize=0,atrim=0:{total:.3f},asetpts=N/SR/TB[a]")
    out = WORK/f"narration-{side}.wav"
    r = run(["ffmpeg","-y","-loglevel","error"] + inputs +
            ["-filter_complex", ";".join(fc2), "-map", "[a]", "-ar", "48000", "-ac", "1", str(out)])
    assert r.returncode == 0, r.stderr[:500]
    print(side, "parts", meta, "total", round(total,2), flush=True)
    return out, total, meta, offsets

parts_meta = json.loads((BUNDLE/"tts"/"parts.json").read_text())
pre_names = [m["file"][:-4] for m in parts_meta["pre"]]
post_names = [m["file"][:-4] for m in parts_meta["post"]]
pre_wav, pre_dur, pre_meta, pre_off = assemble("pre", pre_names)
post_wav, post_dur, post_meta, post_off = assemble("post", post_names)
words_revoiced = sum(m["words"] for m in pre_meta+post_meta)

# ---------- whisper word timings + ASR gate (del/sub split) ----------
NUMWORDS = {"zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,
 "nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,
 "seventeen":17,"eighteen":18,"nineteen":19,"twenty":20,"thirty":30,"forty":40,"fifty":50,
 "sixty":60,"seventy":70,"eighty":80,"ninety":90,"hundred":100,"thousand":1000,"million":1000000,
 "billion":1000000000}
def canon_seq(tokens):
    raw=[]
    for ti,t in enumerate(tokens):
        for piece in re.findall(r"\d+(?:st|nd|rd|th)\b|\$?\d[\d,]*(?:\.\d+)?%?|[a-z0-9']+|%", t.lower().replace("-"," ")):
            raw.append((piece.strip("'"),ti))
    out=[];owners=[];i=0
    def emit(v,ti): out.append(v);owners.append(ti)
    while i<len(raw):
        t,ti=raw[i]
        if t=="o" and i+1<len(raw) and raw[i+1][0]=="clock": emit("o'clock",ti);i+=2;continue
        if t=="phd": emit("ph",ti);emit("d",ti);i+=1;continue
        if t=="%": emit("percent",ti);i+=1;continue
        if t in NUMWORDS or (t in ("a","an") and i+1<len(raw) and raw[i+1][0] in NUMWORDS):
            val=cur=0;started=False;j=i
            while j<len(raw):
                w=raw[j][0]
                if w in ("a","an") and not started: cur=1;started=True;j+=1;continue
                if w=="and" and started and j+1<len(raw) and raw[j+1][0] in NUMWORDS: j+=1;continue
                if w=="point" and started and j+1<len(raw) and raw[j+1][0] in NUMWORDS:
                    dec="";j+=1
                    while j<len(raw) and raw[j][0] in NUMWORDS and NUMWORDS[raw[j][0]]<10:
                        dec+=str(NUMWORDS[raw[j][0]]);j+=1
                    cur=cur+float("0."+dec) if dec else cur
                    if j<len(raw) and raw[j][0] in ("hundred","thousand","million","billion"):
                        cur*=NUMWORDS[raw[j][0]];j+=1
                    break
                if w not in NUMWORDS: break
                v=NUMWORDS[w];started=True
                if v==100: cur=max(cur,1)*100
                elif v>=1000: val+=max(cur,1)*v;cur=0
                else: cur+=v
                j+=1
            if started and j>i:
                total=val+cur
                emit("#"+(str(int(total)) if total==int(total) else str(total)),ti);i=j;continue
        mo=re.fullmatch(r"(\d+)(st|nd|rd|th)",t)
        if mo: emit("#"+str(int(mo[1])),ti);i+=1;continue
        if re.fullmatch(r"\$?\d[\d,]*(\.\d+)?%?",t):
            dollar=t.startswith("$");pct=t.endswith("%")
            val=float(t.replace("$","").replace(",","").replace("%",""));i+=1
            while i<len(raw) and raw[i][0] in ("hundred","thousand","million","billion"):
                val*=NUMWORDS[raw[i][0]];i+=1
            emit("#"+(str(int(val)) if val==int(val) else str(val)),ti)
            if dollar: emit("dollars",ti)
            if pct: emit("percent",ti)
            continue
        if t: emit(t,ti)
        i+=1
    return out,owners

def whisper(wav):
    from faster_whisper import WhisperModel
    last = None
    for model_name in ("large-v3", "distil-large-v3", "small.en"):
        try:
            m = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=4)
            print("whisper model", model_name, flush=True); break
        except Exception as e:
            last = e; print("model fail", model_name, str(e)[:200], flush=True)
    else: raise last
    import numpy as np
    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(wav),"-ac","1","-ar","16000","-f","f32le","-"])
    audio = np.frombuffer(raw, dtype=np.float32)
    segs, info = m.transcribe(audio, word_timestamps=True, language="en",
                              beam_size=5, condition_on_previous_text=False, vad_filter=False,
                              initial_prompt="Tyco Kozlowski Swartz Belnick Gaziano Grinnell Covidien Morgenthau Sardinia Waltham Rosenberg Simplex ADT KELP Bevatron")
    words = []
    for s in segs:
        for w in (s.words or []): words.append({"w": w.word.strip(), "s": w.start, "e": w.end})
    return words, model_name

script_words = []
for si, s in enumerate(shots):
    if s["kind"] in ("infomercial","card"): continue
    for tok in s["cue"].split(): script_words.append((tok, si))
assert len(script_words) == words_revoiced, (len(script_words), words_revoiced)
pre_word_count = sum(len(s["cue"].split()) for s in shots[:INF_IDX] if s["kind"] not in ("infomercial","card"))

def align(script_slice, hyp_words, offset):
    ref_flat, ref_owner = canon_seq([t for t, _ in script_slice])
    hyp_flat, hyp_owner = canon_seq([hw["w"] for hw in hyp_words])
    sm = difflib.SequenceMatcher(a=ref_flat, b=hyp_flat, autojunk=False)
    times = [None]*len(script_slice); matched_ref = set()
    deletions = substitutions = insertions = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2-i1):
                matched_ref.add(i1+k)
                sw = ref_owner[i1+k]; hw = hyp_words[hyp_owner[j1+k]]
                if times[sw] is None: times[sw] = offset + hw["s"]
        elif tag == "delete": deletions += i2-i1
        elif tag == "insert": insertions += j2-j1
        elif tag == "replace":
            substitutions += min(i2-i1, j2-j1)
            deletions += max(0, (i2-i1)-(j2-j1)); insertions += max(0, (j2-j1)-(i2-i1))
    anchors = [(i, t) for i, t in enumerate(times) if t is not None]
    assert len(anchors) > len(script_slice)*0.5, f"alignment anchors {len(anchors)}/{len(script_slice)}"
    for i in range(len(times)):
        if times[i] is not None: continue
        prev = max([a for a in anchors if a[0] < i], default=None)
        nxt = min([a for a in anchors if a[0] > i], default=None)
        if prev and nxt:
            wlen = [max(len(script_slice[k][0]),1) for k in range(prev[0], nxt[0]+1)]
            frac = sum(wlen[:i-prev[0]]) / max(sum(wlen),1)
            times[i] = prev[1] + frac*(nxt[1]-prev[1])
        elif prev: times[i] = prev[1] + 0.35*(i-prev[0])
        elif nxt: times[i] = max(0.0, nxt[1] - 0.35*(nxt[0]-i))
    for i in range(1, len(times)): times[i] = max(times[i], times[i-1]+0.01)
    missing = len(ref_flat) - len(matched_ref)
    longest = cur = 0
    for i in range(len(ref_flat)):
        cur = cur+1 if i not in matched_ref else 0; longest = max(longest, cur)
    stats = {"ref_canon": len(ref_flat), "hyp_canon": len(hyp_flat), "matched": len(matched_ref),
             "missing": missing, "missing_pct": round(100*missing/max(len(ref_flat),1),3),
             "deletions": deletions, "substitutions": substitutions, "insertions": insertions,
             "longest_missing_run": longest, "anchors": len(anchors)}
    return times, stats

pre_hyp, model_name = whisper(pre_wav)
post_hyp, _ = whisper(post_wav)
def repair_gaps(wav, hyp, label):
    for attempt in range(3):
        gaps = [(hyp[i+1]["s"]-hyp[i]["e"], hyp[i]["e"], hyp[i+1]["s"]) for i in range(len(hyp)-1)
                if hyp[i+1]["s"]-hyp[i]["e"] > 3.0]
        if not gaps: break
        print(label, "whisper gaps>3s", gaps, flush=True)
        for gdur, gs, ge in gaps:
            seg = WORK/f"gap-{label}-{int(gs)}.wav"
            run(["ffmpeg","-y","-loglevel","error","-ss",f"{max(gs-1,0):.2f}","-to",f"{ge+1:.2f}",
                 "-i",str(wav),"-ac","1","-ar","48000",str(seg)])
            seg_hyp, _ = whisper(seg)
            off = max(gs-1,0)
            add = [{"w":h["w"],"s":h["s"]+off,"e":h["e"]+off} for h in seg_hyp
                   if gs-0.5 < h["s"]+off < ge+0.5]
            print(label, "gap repair", gs, ge, "added", len(add), flush=True)
            hyp = sorted(hyp+add, key=lambda h: h["s"])
    return hyp
pre_hyp = repair_gaps(pre_wav, pre_hyp, "pre")
post_hyp = repair_gaps(post_wav, post_hyp, "post")
json.dump({"model": model_name, "pre": pre_hyp, "post": post_hyp}, open(OUT/"whisper-words.json","w"))
INF_DUR = 81.506; GAP = 0.5
inf_start = pre_dur + GAP
post_offset = inf_start + INF_DUR + GAP
pre_times, pre_asr = align(script_words[:pre_word_count], pre_hyp, 0.0)
post_times, post_asr = align(script_words[pre_word_count:], post_hyp, post_offset)
word_times = pre_times + post_times
asr = {"model": model_name, "pre": pre_asr, "post": post_asr,
       "deletions": pre_asr["deletions"]+post_asr["deletions"],
       "substitutions": pre_asr["substitutions"]+post_asr["substitutions"],
       "insertions": pre_asr["insertions"]+post_asr["insertions"],
       "missing_pct": round(100*(pre_asr["missing"]+post_asr["missing"]) /
                            (pre_asr["ref_canon"]+post_asr["ref_canon"]),3),
       "longest_missing_run": max(pre_asr["longest_missing_run"], post_asr["longest_missing_run"])}
print("ASR", asr, flush=True)
narration_end = post_offset + post_dur
total_dur = narration_end + GAP + 4.0
print(f"pre {pre_dur:.2f} inf {inf_start:.2f}-{inf_start+INF_DUR:.2f} post@{post_offset:.2f} total {total_dur:.2f}", flush=True)

shot_word_start = {}
wi = 0
for si, s in enumerate(shots):
    if s["kind"] in ("infomercial","card"): continue
    shot_word_start[si] = wi; wi += len(s["cue"].split())
bounds = []
for si, s in enumerate(shots):
    if s["kind"] == "infomercial": bounds.append(inf_start)
    elif s["kind"] == "card": bounds.append(narration_end + GAP)
    else: bounds.append(max(0.0, word_times[shot_word_start[si]] - 0.04))
bounds[0] = 0.0
frame_bounds = [round(b*FPS) for b in bounds] + [round(total_dur*FPS)]
for i in range(1, len(frame_bounds)):
    if frame_bounds[i] <= frame_bounds[i-1]: frame_bounds[i] = frame_bounds[i-1] + 1
total_frames = frame_bounds[-1]; total_dur = total_frames / FPS
for si, s in enumerate(shots):
    s["_f0"], s["_f1"] = frame_bounds[si], frame_bounds[si+1]
    s["_t0"], s["_dur"] = s["_f0"]/FPS, (s["_f1"]-s["_f0"])/FPS
chapters = []
seen_ch = set()
for s in shots:
    if s["kind"] == "infomercial":
        chapters.append({"t": round(s["_t0"],3), "title": "Paid promotion: Collapse Watch tools"})
    elif s["ch"] not in seen_ch and s["kind"] != "card":
        seen_ch.add(s["ch"])
        chapters.append({"t": round(s["_t0"],3), "title": CHAPTERS[s["ch"]]})
chapters.sort(key=lambda c: c["t"])
json.dump(chapters, open(OUT/"chapters-retimed.json","w"), indent=1)
print("chapters", chapters, flush=True)
# hook60 retimed zero docs
hook_docs_rt = [s["shot"] for s in shots if s["_t0"] < 60 and s["kind"]=="document"]
print("hook60 retimed doc shots", hook_docs_rt, flush=True)

# ---------- captions: word-populate, size60, 1 line bottom ----------
def ass_ts(sec): return f"{int(sec//3600)}:{int(sec%3600//60):02d}:{sec%60:05.2f}"
def srt_ts(sec):
    ms = int(round(sec*1000)); return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
ASS_HDR = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
 "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
 "Style: Default,DejaVu Sans,60,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,2,0,2,40,40,36,1\n\n"
 "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
caption_lines = []
for si, s in enumerate(shots):
    if s["kind"] in ("infomercial","card"): continue
    toks = s["cue"].split(); w0 = shot_word_start[si]
    lines, cur, cur_idx = [], [], []
    for k, tok in enumerate(toks):
        if cur and len(" ".join(cur+[tok])) > 48:
            lines.append((cur, cur_idx)); cur, cur_idx = [], []
        cur.append(tok); cur_idx.append(w0+k)
    if cur: lines.append((cur, cur_idx))
    for li, (ltoks, idxs) in enumerate(lines):
        start = word_times[idxs[0]]
        end = (word_times[idxs[-1]+1] if idxs[-1]+1 < len(word_times) else narration_end)
        end = min(end, start + 6.0)
        if li == len(lines)-1: end = max(end, min(s["_t0"]+s["_dur"], start+0.8))
        caption_lines.append((start, max(end, start+0.3), " ".join(ltoks),
                              [(ltoks[k], word_times[idxs[k]]) for k in range(len(ltoks))]))
seg_ass_dir = WORK/"segass"; seg_ass_dir.mkdir(exist_ok=True)
for si, s in enumerate(shots):
    ev = []
    if s["kind"] not in ("infomercial","card"):
        for (start, end, text, words) in caption_lines:
            if end <= s["_t0"] or start >= s["_t0"]+s["_dur"]: continue
            for k, (w, wt) in enumerate(words):
                ev_start = max(wt, s["_t0"])
                ev_end = words[k+1][1] if k+1 < len(words) else end
                ev_end = min(ev_end, s["_t0"]+s["_dur"])
                if ev_end <= ev_start: continue
                shown = " ".join(x[0] for x in words[:k+1])
                ev.append(f"Dialogue: 0,{ass_ts(ev_start-s['_t0'])},{ass_ts(ev_end-s['_t0'])},Default,,0,0,0,,{shown}")
    (seg_ass_dir/f"shot{si:03d}.ass").write_text(ASS_HDR + "\n".join(ev) + "\n")
inf_srt = (BUNDLE4/"infomercial-captions.srt").read_text().strip().split("\n\n")
srt_entries = [(st, en, tx) for st, en, tx, _ in caption_lines]
for b in inf_srt:
    ls = b.splitlines(); m = re.match(r"(\d+):(\d+):([\d,]+) --> (\d+):(\d+):([\d,]+)", ls[1])
    st = int(m[1])*3600+int(m[2])*60+float(m[3].replace(",",".")) + inf_start
    en = int(m[4])*3600+int(m[5])*60+float(m[6].replace(",",".")) + inf_start
    srt_entries.append((st, en, " ".join(ls[2:])))
srt_entries.sort()
# sidecar overlaps = 0: clamp each end to next start
clamped = []
for i,(st,en,tx) in enumerate(srt_entries):
    if clamped and st < clamped[-1][0]+0.05: st = clamped[-1][0]+0.05
    if i+1 < len(srt_entries): en = min(en, max(srt_entries[i+1][0], st+0.04))
    clamped.append((st, max(en, st+0.04), tx))
for i in range(len(clamped)-1):
    if clamped[i][1] > clamped[i+1][0]:
        clamped[i] = (clamped[i][0], clamped[i+1][0], clamped[i][2])
srt_entries = clamped
srt_overlaps = sum(1 for i in range(len(srt_entries)-1) if srt_entries[i][1] > srt_entries[i+1][0])
srt_text = "\n\n".join(f"{i+1}\n{srt_ts(st)} --> {srt_ts(en)}\n{tx}"
                       for i, (st, en, tx) in enumerate(srt_entries)) + "\n"
(OUT/"EP37-V5-2026-12-22.srt").write_text(srt_text)
srt_tokens = []
for st, en, tx in srt_entries:
    if inf_start - 0.1 <= st < inf_start + INF_DUR + 0.1: continue
    srt_tokens += tx.split()
caption_mismatch = 0 if srt_tokens == [t for t, _ in script_words] else \
    sum(1 for a, b in zip(srt_tokens, [t for t,_ in script_words]) if a != b) + abs(len(srt_tokens)-len(script_words))
print(f"captions lines {len(caption_lines)} srt cues {len(srt_entries)} mismatch {caption_mismatch} overlaps {srt_overlaps}", flush=True)
assert caption_mismatch == 0 and srt_overlaps == 0

# ---------- fetch still/video assets (Commons, verified ledger in plan) ----------
asset_dir = WORK/"assets"; asset_dir.mkdir(exist_ok=True)
asset_files = {}; asset_gate = []
needed = {}
for s in shots:
    if s["kind"] in ("video","still"): needed[s["source"]] = s["kind"]
for src_name, kind in needed.items():
    info = sources[src_name]; url = info["url"].split("?")[0]
    ext = ".webm" if kind == "video" else (".svg" if url.endswith(".svg") else ".jpg")
    dest = asset_dir/(src_name+ext)
    candidates = [url]
    if ".480p." in url: candidates = [url.replace(".480p.", ".720p."), url]
    ok = False
    for u in candidates:
        r = subprocess.run(["curl","-sSL","--fail","--retry","3","--retry-delay","5","--connect-timeout","20",
                            "--max-time","600","-A",UA,"-o",str(dest),u], capture_output=True, timeout=700)
        if r.returncode == 0 and dest.exists() and dest.stat().st_size > 500:
            if ext == ".svg":
                # rasterize logo onto dark card via ffmpeg (librsvg) or PIL fallback text card
                png = asset_dir/(src_name+".png")
                r2 = run(["ffmpeg","-y","-loglevel","error","-i",str(dest),
                          "-vf","scale=1600:-1:flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x10131c",
                          "-frames:v","1",str(png)])
                if r2.returncode == 0 and png.exists() and probe(png): dest = png; ok = True; break
                # fallback: nominative text card (logo name, own typeset)
                from PIL import Image as _Im, ImageDraw as _Dr, ImageFont as _Fo
                _img=_Im.new('RGB',(1920,1080),(16,19,28)); _d=_Dr.Draw(_img)
                _d.rectangle([0,0,1920,12],fill=(190,30,35))
                _label=info['label'].replace(' logo','').upper()
                _d.text((960,470),_label,fill=(245,245,248),font=_Fo.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',120),anchor='ma')
                _d.text((960,640),'Closed for Business case file',fill=(170,180,200),font=_Fo.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',40),anchor='ma')
                _img.save(png)
                if probe(png): dest = png; ok = True; break
                continue
            if probe(dest): ok = True; break
    asset_gate.append({"source": src_name, "kind": kind, "url": url, "ok": ok,
                       "bytes": dest.stat().st_size if dest.exists() else 0,
                       "credit": info.get("credit",""), "commons_title": info.get("commons_title","")})
    print("asset", src_name, kind, ok, dest.stat().st_size if dest.exists() else 0, flush=True)
    assert ok, f"asset fetch failed {src_name} {url}"
    asset_files[src_name] = dest
json.dump(asset_gate, open(OUT/"asset-gate.json","w"), indent=1)
print(f"ASSET GATE {sum(a['ok'] for a in asset_gate)}/{len(asset_gate)}", flush=True)
# contact sheets for judge/frame-verify record
sheet_dir = OUT/"contact"; sheet_dir.mkdir(exist_ok=True)
for i, (src_name, dest) in enumerate(sorted(asset_files.items())):
    run(["ffmpeg","-y","-loglevel","error","-ss","2","-i",str(dest),"-frames:v","1","-update","1",
         "-vf","scale=480:-2",str(sheet_dir/f"{src_name}.jpg")])

# ---------- doc 3-stage images + own/end cards + OCR garble gate ----------
from PIL import Image, ImageDraw, ImageFont
FD = "/usr/share/fonts/truetype/dejavu/"
def font(name, size): return ImageFont.truetype(FD+name, size)
def wrap_words(draw, words, fnt, max_w):
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur+[w])
        if cur and draw.textlength(trial, font=fnt) > max_w:
            lines.append(cur); cur = [w]
        else: cur.append(w)
    if cur: lines.append(cur)
    return lines
def clean_excerpt(t):
    t = re.sub(r"<[^>]{1,30}>", " ", t)
    t = re.sub(r"https?://\S+", " ", t)
    t = t.replace("Click here to rapidly navigate through this document", " ")
    words = []
    for w in t.split():
        if sum(c.isalnum() or c in ".,;:'\"()$%/-" for c in w) >= max(1, len(w)-1) and len(w) < 40:
            words.append(w)
    t = " ".join(words)
    return t.strip(" .;,-") + ("…" if t else "")
DOC_TITLES = {"SEC02":"SEC Complaint, Sep 12 2002","SEC06":"SEC Complaint, 2006","8K02":"Tyco Form 8-K, Sep 2002",
 "10K02":"Tyco FY2002 Form 10-K","10K07":"Tyco FY2007 Form 10-K","SEP07":"Tyco Form 8-K, Jun 29 2007",
 "SECPR":"SEC Press Release, Sep 12 2002","NYT02":"The New York Times, Sep 13 2002","CNN02":"CNN/Money, Sep 12 2002",
 "COURT07":"NY Appellate Division Opinion, 2007","COURT08":"NY Court of Appeals Opinion, 2008",
 "SETTLE07":"Tyco Settlement 8-K, 2007","HIST":"International Directory of Company Histories",
 "HIST2":"FundingUniverse Company History","FOOL03":"The Motley Fool, Oct 30 2003"}
def doc_image(s, stage, hl_upto=None):
    """stage1 full-page context (small type), stage2 zoom, stage3 excerpt>=70% width type>=48px.
    hl_upto: highlight first N highlight-words (advancing bar)."""
    src = s["source"]; text = texts[src]
    hs, he = s["_hl_orig_start"], s["_hl_orig_end"]
    pad = {1:1500, 2:520, 3:340}[stage]
    a0 = max(0, hs-pad); a0 = text.find(" ", a0) + 1 if a0 else 0
    excerpt = clean_excerpt(text[a0:he+pad])
    hl_words = norm(s["highlight"]).split()
    img = Image.new("RGB", (1920,1080), (13,17,28)); d = ImageDraw.Draw(img)
    d.rectangle([0,0,1920,10], fill=(190,30,35))
    d.text((90,42), "CLOSED FOR BUSINESS  •  CASE FILE: TYCO", fill=(235,235,240),
           font=font("DejaVuSans-Bold.ttf", 30))
    d.text((90,92), DOC_TITLES.get(src, src)[:96], fill=(170,180,200), font=font("DejaVuSans.ttf", 27))
    d.rounded_rectangle([90,150,1830,950], radius=18, fill=(247,243,232))
    d.rectangle([90,150,104,950], fill=(190,30,35))
    fs = {1:26, 2:38, 3:50}[stage]
    fnt = font("DejaVuSerif.ttf", fs); lh = int(fs*1.42)
    card_w = 1830-90
    text_w = int(card_w*0.86) if stage == 3 else 1580   # excerpt block >=70% frame width
    x0 = 90 + (card_w-text_w)//2 if stage == 3 else 160
    words = excerpt.split()
    lines = wrap_words(d, words, fnt, text_w)
    max_lines = (950-210)//lh
    flat = [norm(w).strip(".,;:\"'()") for w in words]
    hl_flat = [w.strip(".,;:\"'()") for w in hl_words]
    hl_pos = -1
    for i in range(len(flat)-len(hl_flat)+1):
        if flat[i:i+len(hl_flat)] == hl_flat: hl_pos = i; break
    line_of_word = []
    for li, ln in enumerate(lines):
        for _ in ln: line_of_word.append(li)
    hl_line = line_of_word[hl_pos] if hl_pos >= 0 else 0
    start_line = max(0, min(hl_line - max_lines//3, max(0, len(lines)-max_lines)))
    if stage == 1: start_line = max(0, min(hl_line - max_lines//2, max(0, len(lines)-max_lines)))
    y = 205
    word_i = sum(len(l) for l in lines[:start_line])
    upto = len(hl_flat) if hl_upto is None else hl_upto
    for ln in lines[start_line:start_line+max_lines]:
        x = x0
        for w in ln:
            wlen = d.textlength(w+" ", font=fnt)
            if hl_pos >= 0 and hl_pos <= word_i < hl_pos+upto:
                d.rectangle([x-3, y+2, x+wlen-6, y+fs+8], fill=(255,224,92))
            d.text((x,y), w, fill=(22,22,26), font=fnt)
            x += wlen; word_i += 1
        y += lh
    credit = sources[src]["credit"][:72]
    d.text((90,956), credit, fill=(150,160,180), font=font("DejaVuSans.ttf", 20))
    d.text((1830,956), "EXHIBIT", fill=(120,130,150), font=font("DejaVuSans-Bold.ttf", 23), anchor="ra")
    return img
OWN_TEXT = {
 14: ("SUBSCRIBE", "Closed for Business", "A new case file every night at 8 PM ET"),
 392: ("LIKE  •  SUBSCRIBE  •  SHARE", "If this case file earned it", "Share it with one person who still trusts a rising stock price"),
 393: ("COLLAPSE CASE FILES", "Volume Eight — $29", "Boardroom Blunders checklist $19  •  Bundle $39"),
 394: ("BUY LINKS ARE LIVE", "Description + pinned comment", "Taking Down the Lion by Catherine S. Neal"),
 399: ("EVERY NIGHT", "8 PM ET", "Closed for Business — subscribe"),
 400: ("LIKE  •  SUBSCRIBE  •  SHARE", "Closed for Business", "New episodes drop every night at 8 o'clock"),
}
def card_image(big, mid, small):
    img = Image.new("RGB", (1920,1080), (10,12,20)); d = ImageDraw.Draw(img)
    d.rectangle([0,0,1920,12], fill=(190,30,35)); d.rectangle([0,1068,1920,1080], fill=(190,30,35))
    d.text((960,300), big, fill=(245,245,248), font=font("DejaVuSans-Bold.ttf", 84), anchor="ma")
    d.text((960,470), mid, fill=(255,205,60), font=font("DejaVuSans-Bold.ttf", 64), anchor="ma")
    d.text((960,640), small, fill=(190,198,215), font=font("DejaVuSans.ttf", 38), anchor="ma")
    d.text((960,900), "CLOSED FOR BUSINESS", fill=(140,150,170),
           font=font("DejaVuSans-Bold.ttf", 30), anchor="ma")
    return img
img_dir = WORK/"docimg"; img_dir.mkdir(exist_ok=True)
ocr_results = []
for si, s in enumerate(shots):
    if s["kind"] == "document":
        doc_image(s,1).save(img_dir/f"shot{si:03d}-s1.jpg", quality=88)
        doc_image(s,2).save(img_dir/f"shot{si:03d}-s2.jpg", quality=88)
        hl_n = len(norm(s["highlight"]).split())
        steps = min(hl_n, 14)
        s["_hl_steps"] = steps
        for k in range(1, steps+1):
            upto = max(1, round(hl_n*k/steps))
            doc_image(s,3,hl_upto=upto).save(img_dir/f"shot{si:03d}-s3-{k:02d}.jpg", quality=88)
        # OCR garble gate on final stage3 frame: highlight words must OCR-match
        r = run(["tesseract", str(img_dir/f"shot{si:03d}-s3-{steps:02d}.jpg"), "stdout", "--psm","6"])
        ocr_norm = norm(r.stdout)
        hl_norm = norm(s["highlight"])
        hl_tokens = [t.strip(".,;:\"'()$%") for t in hl_norm.split() if len(t.strip(".,;:\"'()$%"))>2]
        found = sum(1 for t in hl_tokens if t in ocr_norm)
        ratio = found/max(len(hl_tokens),1)
        ocr_results.append({"shot": s["shot"], "source": s["source"], "highlight": s["highlight"],
                            "ocr_found": found, "ocr_tokens": len(hl_tokens), "ratio": round(ratio,3)})
    elif s["kind"] == "own-card":
        big, mid, small = OWN_TEXT[s["shot"]]
        card_image(big, mid, small).save(img_dir/f"shot{si:03d}-a.jpg", quality=90)
    elif s["kind"] == "card":
        card_image("CLOSED FOR BUSINESS", "New case file every night at 8 PM ET",
                   "Subscribe — like — share").save(img_dir/f"shot{si:03d}-a.jpg", quality=90)
ocr_fails = [o for o in ocr_results if o["ratio"] < 0.6]
json.dump(ocr_results, open(OUT/"ocr-gate.json","w"), indent=1)
print(f"OCR GATE doc frames {len(ocr_results)} fails(ratio<0.6) {len(ocr_fails)}", flush=True)
for o in ocr_fails: print("OCR FAIL", o, flush=True)
print("doc/own/end images done", flush=True)

# ---------- segments: uniform 1920x1080/30, -an, probe gate ----------
seg_dir = WORK/"segments"; seg_dir.mkdir(exist_ok=True)
credit_dir = WORK/"credits"; credit_dir.mkdir(exist_ok=True)
occ_counter = {}
for si, s in enumerate(shots):
    if s["kind"] in ("still","video"):
        occ_counter[s["source"]] = occ_counter.get(s["source"],0)+1
        s["_occ"] = occ_counter[s["source"]]
        info = sources[s["source"]]
        (credit_dir/f"shot{si:03d}.txt").write_text((info["label"]+" — "+info["credit"])[:150])
    elif s["kind"] == "document":
        (credit_dir/f"shot{si:03d}.txt").write_text(sources[s["source"]]["credit"][:150])
    else:
        (credit_dir/f"shot{si:03d}.txt").write_text("Closed for Business")
def seg_ok(out, frames):
    if not out.exists() or out.stat().st_size < 10000: return False
    pr = probe(out)
    if not pr or len(pr.get("streams",[])) != 1: return False
    st = pr["streams"][0]
    return (st["codec_type"] == "video" and (st["width"],st["height"]) == (1920,1080)
            and abs(int(st.get("nb_frames") or 0) - frames) <= 1
            and abs(float(pr["format"]["duration"]) - frames/FPS) <= 0.10)
def render_seg(si):
    s = shots[si]; frames = s["_f1"]-s["_f0"]; dur_s = frames/FPS
    out = seg_dir/f"shot{si:03d}.mp4"
    if seg_ok(out, frames): return si, "reuse-probed"
    sub = f",subtitles={seg_ass_dir}/shot{si:03d}.ass"
    credit = (f",drawtext=fontfile={FD}DejaVuSans.ttf:textfile={credit_dir}/shot{si:03d}.txt:"
              f"fontsize=22:fontcolor=white@0.85:box=1:boxcolor=black@0.45:boxborderw=8:x=24:y=24")
    kind = s["kind"]
    if kind == "document":
        # 3-stage: 15% full-page pan, 25% zoom, 60% excerpt highlight advancing
        steps = s["_hl_steps"]
        d1 = max(frames*0.15, 12); d2 = max(frames*0.25, 12); d3 = frames-d1-d2
        if d3 < steps: d1 = max(6, frames*0.10); d2 = max(6, frames*0.15); d3 = frames-d1-d2
        per = [int(d3//steps)]*steps
        for i in range(int(d3)-sum(per)): per[i % steps] += 1
        inp, fc, labels = [], [], []
        stage_frames = [(f"s1", int(d1)), (f"s2", int(d2))] + [(f"s3-{k+1:02d}", per[k]) for k in range(steps)]
        for idx,(tag,nf) in enumerate(stage_frames):
            inp += ["-loop","1","-framerate",str(FPS),"-i",str(img_dir/f"shot{si:03d}-{tag}.jpg")]
            zdir = "min(1.06,1+0.06*on/%d)" % max(nf,1) if idx % 2 == 0 else "max(1.0,1.06-0.06*on/%d)" % max(nf,1)
            fc.append(f"[{idx}:v]scale=2048:1152,zoompan=z='{zdir}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={nf}:s=1920x1080:fps={FPS},setsar=1,format=yuv420p[v{idx}]")
            labels.append(f"[v{idx}]")
        fc.append("".join(labels)+f"concat=n={len(labels)}:v=1:a=0{sub}[v]")
        args = ["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-filter_complex",";".join(fc),
                "-map","[v]","-an"]
    elif kind == "own-card":
        inp = ["-loop","1","-framerate",str(FPS),"-i",str(img_dir/f"shot{si:03d}-a.jpg")]
        vf = (f"scale=2048:1152,zoompan=z='min(1.08,1+0.08*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={FPS},"
              f"setsar=1,format=yuv420p{sub}")
        args = ["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-vf",vf,"-map","0:v:0","-an"]
    elif kind == "card":
        inp = ["-loop","1","-framerate",str(FPS),"-i",str(img_dir/f"shot{si:03d}-a.jpg")]
        args = ["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+[
                "-vf", f"scale=1920:1080,setsar=1,fps={FPS},format=yuv420p", "-map","0:v:0","-an"]
    elif kind == "still":
        src = asset_files[s["source"]]
        is_b = s["angle"].startswith("B")
        if is_b:
            # detail crop 125-140%: pre-crop offset by occurrence, then KB
            crop = "crop=iw*0.72:ih*0.72:iw*0.14:ih*0.10,"
            z = "min(1.12,1+0.12*on/%d)" % frames
        else:
            crop = ""
            z = "min(1.12,1+0.12*on/%d)" % frames if si % 2 == 0 else "max(1.0,1.12-0.12*on/%d)" % frames
        inp = ["-i", str(src)]
        vf = (f"{crop}scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,"
              f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps={FPS},"
              f"setsar=1,format=yuv420p{credit}{sub}")
        args = ["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-vf",vf,"-map","0:v:0","-an"]
    elif kind == "video":
        src = asset_files[s["source"]]
        src_dur = dur(src)
        occ = s.get("_occ",1)
        # different window per occurrence; B = punch-in second half
        start = (occ*17.0) % max(src_dur-dur_s-1, 1) if src_dur > dur_s+2 else 0
        half = frames//2
        inp = ["-stream_loop","-1","-ss",f"{start:.2f}","-t",f"{dur_s+1:.3f}","-i",str(src)]
        vf = (f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,"
              f"crop=1920:1080,fps={FPS},setsar=1,format=yuv420p,split[va][vb];"
              f"[vb]scale=2400:1350,crop=1920:1080[vb2];"
              f"[va]trim=end_frame={half},setpts=PTS-STARTPTS[v1];"
              f"[vb2]trim=start_frame={half},setpts=PTS-STARTPTS[v2];"
              f"[v1][v2]concat=n=2:v=1:a=0{credit}{sub}[v]")
        args = ["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-filter_complex",vf,
                "-map","[v]","-an"]
    elif kind == "infomercial":
        inp = ["-i", str(BUNDLE4/"cfb-infomercial-caption-fixed-2026-12-19.mp4")]
        vf = f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps={FPS},tpad=stop_mode=clone:stop_duration=2,setsar=1,format=yuv420p"
        args = ["ffmpeg","-y","-loglevel","error","-threads","1"]+inp+["-vf",vf,"-map","0:v:0","-an"]
    else: raise ValueError(kind)
    args += ["-c:v","libx264","-crf","23","-preset","superfast","-pix_fmt","yuv420p",
             "-video_track_timescale","30000","-frames:v",str(frames),str(out)]
    for att in (1,2):
        r = run(args)
        if r.returncode == 0 and seg_ok(out, frames): return si, f"built{att}"
        print("seg fail", si, kind, att, r.stderr[-300:], flush=True)
    return si, "FAIL"
fails, done = [], 0
with ThreadPoolExecutor(max_workers=4) as ex:
    for f in as_completed({ex.submit(render_seg, i): i for i in range(len(shots))}):
        si, how = f.result(); done += 1
        if how == "FAIL": fails.append(si)
        if done % 50 == 0: print(f"segments {done}/401 fails={fails}", flush=True)
print(f"SEGMENTS {done}/401 fails {fails}", flush=True)
assert not fails, fails
gate = []
for si, s in enumerate(shots):
    pr = probe(seg_dir/f"shot{si:03d}.mp4"); st = pr["streams"]
    gate.append({"shot": s["shot"], "kind": s["kind"], "source": s["source"],
                 "frames": int(st[0]["nb_frames"]), "plan_frames": s["_f1"]-s["_f0"],
                 "dur": float(pr["format"]["duration"]), "streams": [x["codec_type"] for x in st]})
json.dump(gate, open(OUT/"segment-gate.json","w"), indent=1)
seg_pass = sum(1 for g in gate if abs(g["frames"]-g["plan_frames"]) <= 1 and g["streams"] == ["video"])
print(f"segment gate {seg_pass}/401", flush=True); assert seg_pass == 401

# ---------- audio: narration + infomercial spliceB + bed, loudnorm ----------
def rms_db(path):
    r = run(["ffmpeg","-v","info","-i",str(path),"-ac","1","-ar","16000",
             "-af","astats=metadata=1:reset=0","-f","null","-"])
    return float(re.findall(r"RMS level dB:\s*(-?[\d.]+)", r.stderr)[-1])
narr_rms = rms_db(pre_wav); bed_target = narr_rms - 22.0
print(f"narration RMS {narr_rms:.2f} bed target {bed_target:.2f}", flush=True)
spec = json.loads((BUNDLE4/"bed-spec.json").read_text())["segments"]
scale = (pre_dur+post_dur) / 2361.23
splice_spec_t = pre_dur / scale
bed_segs = []
for st, en, tr in spec:
    nst, nen = st*scale, en*scale
    if st >= splice_spec_t: nst += INF_DUR + 2*GAP; nen += INF_DUR + 2*GAP
    elif en > splice_spec_t: nen += INF_DUR + 2*GAP
    bed_segs.append([nst, nen, tr])
bed_segs[-1][1] = total_dur
verdict_shot = [s for s in shots if "twenty-two of twenty-three" in s["cue"]]
verdict_t = verdict_shot[0]["_t0"] if verdict_shot else total_dur*0.8
bed_files = []
for i, (st, en, tr) in enumerate(bed_segs):
    length = en - st
    if length <= 0.1: continue
    seg = WORK/f"bedseg{i}.wav"
    if tr is None:
        r = run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                 "-t",f"{length:.3f}",str(seg)])
    else:
        fades = ([f"afade=t=in:st=0:d=1.5"] if i > 0 else []) + \
                ([f"afade=t=out:st={length-1.5:.3f}:d=1.5"] if i < len(bed_segs)-1 else [])
        af = (f"loudnorm=I={bed_target:.1f}:TP=-1.5:LRA=11,aresample=48000,"
              "silenceremove=start_periods=1:start_silence=0:start_threshold=-50dB,"
              + (",".join(fades)+"," if fades else "") + f"atrim=0:{length:.3f},asetpts=N/SR/TB")
        r = run(["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",str(BUNDLE4/"bed"/tr),
                 "-af",af,"-t",f"{length:.3f}","-ar","48000","-ac","2",str(seg)])
    assert r.returncode == 0, f"bed {i} {r.stderr[:300]}"
    bed_files.append(seg)
(WORK/"bed-concat.txt").write_text("".join(f"file '{s.resolve()}'\n" for s in bed_files))
r = run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(WORK/"bed-concat.txt"),
         "-c","copy",str(WORK/"bed.wav")]); assert r.returncode == 0, r.stderr[:300]
ie = inf_start + INF_DUR
vol = ("volume='if(between(t,%.3f,%.3f),(%.3f-t)/1.5,"
       "if(between(t,%.3f,%.3f),0,"
       "if(between(t,%.3f,%.3f),(t-%.3f)/1.5,"
       "if(between(t,%.3f,%.3f),0,1))))':eval=frame") % (
       inf_start-1.5, inf_start, inf_start, inf_start, ie, ie, ie+1.5, ie,
       verdict_t, verdict_t+8.8)
mix = WORK/"mix-pre-loudnorm.wav"
fc = (f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad=whole_dur={total_dur:.3f}[n1];"
      f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
      f"adelay={int(post_offset*1000)}:all=1,apad=whole_dur={total_dur:.3f}[n2];"
      f"[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
      f"adelay={int(inf_start*1000)}:all=1,apad=whole_dur={total_dur:.3f}[inf];"
      f"[3:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,{vol},"
      f"apad=whole_dur={total_dur:.3f}[b];"
      f"[n1][n2][inf][b]amix=inputs=4:duration=first:normalize=0,atrim=0:{total_dur:.3f},asetpts=N/SR/TB[a]")
r = run(["ffmpeg","-y","-loglevel","error","-i",str(pre_wav),"-i",str(post_wav),
         "-i",str(BUNDLE4/"cfb-infomercial-caption-fixed-2026-12-19.mp4"),"-i",str(WORK/"bed.wav"),
         "-filter_complex",fc,"-map","[a]","-ar","48000","-ac","2",str(mix)])
assert r.returncode == 0, r.stderr[:800]
print("mix built", flush=True)
def loudnorm_measure(path):
    r = run(["ffmpeg","-i",str(path),"-af","loudnorm=I=-14:TP=-1:LRA=11:print_format=json","-f","null","-"])
    return json.loads(re.search(r'\{\s*"input_i".*?\}', r.stderr, re.S).group(0))
m = loudnorm_measure(mix); print("loudnorm pass1", m, flush=True)
ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
      f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
      f"offset={m['target_offset']}:linear=true,aresample=48000")
final_audio = WORK/"final-audio.wav"
r = run(["ffmpeg","-y","-loglevel","error","-i",str(mix),"-af",ln,"-ar","48000","-ac","2",str(final_audio)])
assert r.returncode == 0, r.stderr[:500]
print("loudnorm pass2 measure", loudnorm_measure(final_audio), flush=True)

# ---------- final mux + loudness on FINAL MP4 post-AAC, limiter loop ----------
(WORK/"concat.txt").write_text("".join(f"file '{(seg_dir/f'shot{i:03d}.mp4').resolve()}'\n"
                                       for i in range(len(shots))))
final = OUT/"EP37-V5-2026-12-22.mp4"
def mux(audio_path):
    r = run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",str(WORK/"concat.txt"),
             "-i",str(audio_path),"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","192k",
             "-ar","48000","-ac","2","-t",f"{total_dur:.3f}","-movflags","+faststart",str(final)])
    assert r.returncode == 0, r.stderr[:800]
mux(final_audio)
final_loud = loudnorm_measure(final)
print("FINAL MP4 loudness post-AAC", final_loud, flush=True)
base_audio = final_audio; li0 = float(final_loud["input_i"]); cum_gain = -14.2 - li0
for attempt in range(4):
    li, tp = float(final_loud["input_i"]), float(final_loud["input_tp"])
    if abs(li+14) <= 0.5 and tp <= -1.0: break
    if attempt > 0: cum_gain += (-14.2 - li)
    gain = cum_gain
    ceil_db = -2.0 - attempt*0.7
    limit = 10**(ceil_db/20)
    fixed = WORK/f"final-audio-fix{attempt}.wav"
    r = run(["ffmpeg","-y","-loglevel","error","-i",str(base_audio),
             "-af",f"aresample=48000,volume={gain:.2f}dB,alimiter=limit={limit:.4f}:attack=1:release=20:level=false,volume=-0.8dB,aresample=48000",
             "-ar","48000","-ac","2",str(fixed)])
    assert r.returncode == 0, r.stderr[:500]
    final_audio = fixed; mux(final_audio)
    final_loud = loudnorm_measure(final)
    print(f"FINAL MP4 loudness fix{attempt} gain{gain:.2f} ceil{ceil_db:.2f}", final_loud, flush=True)
print("FINAL", final, final.stat().st_size, flush=True)

# ---------- verify: probe, PTS, holes, black, silence ----------
pr = probe(final)
verify = {"sha256": hashlib.sha256(final.read_bytes()).hexdigest(), "size": final.stat().st_size,
          "probe": pr, "duration_s": float(pr["format"]["duration"]),
          "frames": int(pr["streams"][0]["nb_frames"]), "plan_frames": total_frames,
          "shots_rendered": seg_pass, "shots_total": 401, "words_revoiced": words_revoiced,
          "pre_dur": pre_dur, "post_dur": post_dur, "infomercial_start": inf_start,
          "infomercial_dur": INF_DUR, "asr": asr, "captions_mismatch": caption_mismatch,
          "caption_lines": len(caption_lines), "srt_cues": len(srt_entries), "srt_overlaps": srt_overlaps,
          "loudness_final_mp4_post_aac": final_loud,
          "pool_gate": {"verified": verified, "doc_shots": gate1["doc_shots"], "fails": len(fails)},
          "asset_gate": {"ok": sum(a["ok"] for a in asset_gate), "total": len(asset_gate)},
          "ocr_gate": {"doc_frames": len(ocr_results), "fails_ratio_lt_0.6": len(ocr_fails)},
          "hook60_doc_shots": hook_docs_rt, "chapters": chapters, "verdict_dropout_t": verdict_t}
for kind, sel in [("video","v:0"),("audio","a:0")]:
    r = run(["ffprobe","-v","error","-select_streams",sel,"-show_entries",
             "packet=pts_time,duration_time","-of","csv=p=0",str(final)])
    pts = []
    for line in r.stdout.splitlines():
        p = line.split(",")
        try: pts.append((float(p[0]), float(p[1])))
        except Exception: pass
    pts.sort(); gaps = [(pts[i+1][0]-(pts[i][0]+pts[i][1]), pts[i][0]) for i in range(len(pts)-1)]
    verify[f"{kind}_packets"] = len(pts)
    verify[f"{kind}_max_pts_gap_s"] = max(gaps)[0] if gaps else None
    verify[f"{kind}_gaps_over_1frame"] = sum(1 for g,_ in gaps if g > 1/30+0.001)
p = subprocess.Popen(["ffmpeg","-v","error","-i",str(final),"-map","0:a","-ac","2","-ar","48000",
                      "-f","s16le","-"], stdout=subprocess.PIPE)
sr, run_len, pos, holes, carry = 48000, 0, 0, [], b""
while True:
    chunk = p.stdout.read(1<<20)
    if not chunk: break
    chunk = carry+chunk
    if len(chunk) % 4: carry = chunk[-(len(chunk)%4):]; chunk = chunk[:len(chunk)-len(carry)]
    else: carry = b""
    frames_n = len(chunk)//4; vals = struct.unpack(f"<{frames_n*2}h", chunk)
    for i in range(frames_n):
        if vals[2*i] == 0 and vals[2*i+1] == 0: run_len += 1
        else:
            if run_len > 0.30*sr: holes.append([round((pos-run_len)/sr,3), round(pos/sr,3), round(run_len/sr,3)])
            run_len = 0
        pos += 1
if run_len > 0.30*sr: holes.append([round((pos-run_len)/sr,3), round(pos/sr,3), round(run_len/sr,3)])
p.wait(); verify["zero_runs_over_0.30s"] = holes
r = run(["ffmpeg","-i",str(final),"-map","0:a","-af","silencedetect=noise=-45dB:d=0.8","-f","null","-"])
verify["silencedetect_-45dB_d0.8"] = [[float(a),float(b),float(c)] for a,b,c in
    re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", r.stderr, re.S)]
# black >3 frames (0.1s at 30fps)
r = run(["ffmpeg","-i",str(final),"-vf","blackdetect=d=0.1:pix_th=0.10","-an","-f","null","-"])
blacks = [[float(a),float(b),float(c)] for a,b,c in
          re.findall(r"black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)", r.stderr)]
verify["black_over_3frames"] = blacks
json.dump(verify, open(OUT/"verify.json","w"), indent=1)
print(json.dumps({k: verify[k] for k in ("sha256","duration_s","frames","plan_frames",
      "zero_runs_over_0.30s","black_over_3frames","video_gaps_over_1frame","audio_gaps_over_1frame")}, indent=1), flush=True)
frames_dir = OUT/"frames"; frames_dir.mkdir(exist_ok=True)
spots = [2, 30, 58, shots[14]["_t0"]+1, shots[100]["_t0"]+1, shots[200]["_t0"]+1,
         inf_start-3, inf_start+20, inf_start+INF_DUR+3, verdict_t+2,
         shots[350]["_t0"]+1, shots[399]["_t0"]+1, total_dur-2]
for t in spots:
    run(["ffmpeg","-y","-loglevel","error","-ss",f"{t:.2f}","-i",str(final),
         "-frames:v","1","-update","1","-q:v","4",str(frames_dir/f"f-{t:.0f}.jpg")])
print("VERIFY DONE", flush=True)
