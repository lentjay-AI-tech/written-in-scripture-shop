#!/usr/bin/env python3
"""GH-side: fetch expanded Ep37 doc pools ($0), verify every highlight phrase
from shotplan-v4 exists in fetched text, render 2-angle doc pages.
Run on GitHub (fleet-render-probe), NOT locally. SEC direct may 403 from
datacenter: Wayback snapshot of exact URL is the proven fallback (B-class job).
Fail any phrase = SEND_BACK to Ken Burns seat, no generic substitute."""
import json, pathlib, re, subprocess, sys
POOLS = {
 "SECPR": "https://www.sec.gov/news/press/2002-135.htm",
 "CNN02": "https://cdn.gmtresearch.com/public-ckfinder/hall-of-shame/Tyco%20International%20Ltd/CNN-com_Three%20Tyco%20execs%20indicted%20for%20fraud_Sep12-2002.pdf",
 "NYT02": "https://cdn.gmtresearch.com/public-ckfinder/hall-of-shame/Tyco%20International%20Ltd/The%20New%20York%20Times_2%20Top%20Tyco%20Executives%20Charged%20With%20$600%20Million%20Fraud%20Scheme_Sep13-2002.pdf",
 "COURT08": "https://www.nycourts.gov/Reporter/3dseries/2008/2008_07759.htm",
 "COURT07": "https://law.justia.com/cases/new-york/appellate-division-first-department/2007/2007-08887.html",
 "SEP07": "https://www.sec.gov/Archives/edgar/data/833444/000110465907052697/a07-17393_28k.htm",
 "10K07": "https://www.sec.gov/Archives/edgar/data/833444/000104746907009551/a2180449z10-k.htm",
 "SETTLE07": "https://www.sec.gov/Archives/edgar/data/833444/000110465907039682/a07-13818_4ex99d1.htm",
 "HIST": "https://www.encyclopedia.com/books/politics-and-business-magazines/tyco-international-ltd-0",
 "HIST2": "https://www.fundinguniverse.com/company-histories/tyco-international-ltd-history/",
 "FOOL03": "https://www.fool.com/investing/general/2003/10/30/tycos-toga-bash.aspx",
}
UA = "LentResearch ep37-visuals lentjay-AI-tech@users.noreply.github.com"
def fetch(url):
    for u in [url, "https://web.archive.org/web/20240000000000id_/" + url]:
        r = subprocess.run(["curl","-sSL","--compressed","--fail","--retry","2","--connect-timeout","20","--max-time","240","-A",UA,u],
                           capture_output=True, timeout=300)
        if r.returncode == 0 and len(r.stdout) > 500:
            return u, r.stdout
    return None, None
def to_text(name, data):
    p = pathlib.Path(f"out-expanded/{name}.bin"); p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    if data[:4] == b"%PDF":
        subprocess.run(["pdftotext","-layout",str(p),str(p.with_suffix(".txt"))], check=True)
        return p.with_suffix(".txt").read_text(errors="ignore")
    h = data.decode("utf-8","ignore")
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h); h = re.sub(r"(?i)<br[^>]*>|</p>|</tr>", "\n\n", h)
    import html; return html.unescape(re.sub(r"<[^>]+>", " ", h))
if __name__ == "__main__":
    plan = json.loads(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "shotplan-v4-rewrite-2026-12-21.json").read_text())
    texts, summary = {}, {}
    for name, url in POOLS.items():
        used, data = fetch(url)
        if data is None:
            summary[name] = {"url": url, "status": "FETCH_FAILED_ALL_ROUTES"}; continue
        texts[name] = " ".join(to_text(name, data).split())
        pathlib.Path(f"out-expanded/{name}.txt").write_text(texts[name])
        summary[name] = {"url": url, "source_used": used, "chars": len(texts[name])}
    fails = []
    for s in plan["shots"]:
        if s["kind"] == "document" and s["source"] in POOLS:
            t = texts.get(s["source"], "")
            if s["highlight_phrase"].lower() not in t.lower():
                fails.append({"shot": s["shot"], "source": s["source"], "phrase": s["highlight_phrase"]})
    pathlib.Path("out-expanded/verify-summary.json").write_text(json.dumps({"pools": summary, "phrase_fails": fails}, indent=1))
    print("pools fetched", len(texts), "/", len(POOLS), "phrase fails", len(fails))
    sys.exit(1 if fails else 0)
