"""Local-only listening and cross-checks for existing, authorized audio. No composition."""
import argparse
import hashlib
import json
import re
import sys
import wave
from pathlib import Path
import numpy as np
import vfx as v

R=v.R

def read(path):
    return json.loads(v.local(path).read_text(encoding="utf-8-sig"))

def digest(p):
    h=hashlib.sha256()
    with v.local(p).open("rb") as fp:
        for buf in iter(lambda:fp.read(1048576), b""):
            h.update(buf)
    return h.hexdigest()

def search(root,queries,limit):
    root=root.resolve(strict=True)
    v.require(root.is_dir() and 1<=limit<=100,"Use an authorized library folder and limit 1..100")
    terms=[re.findall(r"\w+",q.casefold().replace("_"," ")) for q in queries]
    v.require(all(terms),"Provide useful terms")
    result=[]
    for p in root.rglob("*"):
        if p.suffix.lower() not in {".wav",".aif",".aiff",".flac",".ogg",".mp3",".m4a"}: continue
        if not p.is_file() or not p.resolve().is_relative_to(root): continue
        path=p.relative_to(root).as_posix()
        score=max(sum(2 if t in p.stem.casefold() else int(t in path.casefold()) for t in group)
                  / (2*len(group)) for group in terms)
        if score: result.append((-score,path))
    return [s for _,s in sorted(result)[:limit]]

def audition(manifest,out):
    # Level-match the strongest 65 ms. Retain the same safety trim for all excerpts.
    rows=read(manifest)
    v.require(isinstance(rows,list) and 1<=len(rows)<=100,"Expected a list of 1..100 candidates")
    ids=set()
    tape=[]
    log=[]
    pos=0
    for row in rows:
        v.require(set(row)=={"id","file","start","seconds"},"Candidate needs id,file,start,seconds")
        key=row["id"]
        v.require(isinstance(key,str) and key.strip() and key not in ids,"Unique nonempty trial id required")
        ids.add(key)
        p=v.local(manifest.parent/row["file"])
        start,span=row["start"],row["seconds"]
        v.require(0<=start and .025<=span<=10 and pos/R+span<=180,"Check timing or split long reels")
        x=v.audio(p,span,start).astype(float)
        v.require(len(x)>=.025*R,"Select a longer excerpt for "+key)
        z=v.block(x)
        k=min(len(z),65)
        strongest=float(np.sqrt(np.max(np.convolve(z*z,np.ones(k)/k,'valid'))))
        v.require(strongest>1e-7,"Silent candidate "+key)
        matched=x*(v.amp(-20)/strongest)
        length=len(x)
        marks=v.marks(x)
        log.append(dict(id=key,file=row["file"],source_in_s=start,
            reel_start_s=round(pos/R,5),played_s=round(length/R,5),
            short_read=length+48<round(span*R),peak65_dbfs=round(float(v.db(strongest)),2),
            **marks))
        tape.append(matched*v.fade(length,24)[:,None]*v.fade(length,min(960,length//5))[::-1,None])
        tape.append(np.zeros((int(.18*R),2)))
        pos+=length+len(tape[-1])
    y=np.vstack(tape)
    gain=min(1,.82/np.max(abs(y)))
    out.mkdir(parents=True,exist_ok=False)
    with wave.open(str(out/"listen.wav"),"wb") as w:
        w.setparams((2,2,R,0,"NONE",""))
        w.writeframes(np.rint(y*gain*32767).astype("<i2").tobytes())
    v.write(out/"index.json",dict(common_gain=float(gain),candidates=log,heard="unverified"))
    return dict(rows=len(log),seconds=round(pos/R,3),listening_required=True)

def accents(path,start,seconds):
    # Salient rises in three bands are hints, never a beat grid or a proof of sync.
    v.require(0<=start and .25<=seconds<=90,"Bad scan interval")
    x=v.audio(v.local(path),seconds,start).astype(float)
    v.require(len(x)>=R//4 and v.level(x)>-85,"No usable audio")
    rows=[]
    for band,lo,hi in [("low",38,180),("middle",180,2000),("top",2000,11000)]:
        a=v.block(v.band(x,lo,hi),5)
        floor=np.percentile(a,10)
        prev=np.convolve(np.pad(a,(6,0)),np.ones(6)/6,"valid")[:-1]
        d=(a-prev)*np.sqrt(np.maximum(a,0))
        keep=[]
        for i in np.argsort(-d):
            if d[i]<=max(1e-8,.04*np.max(d)) or a[i]<=max(1e-5,1.35*floor): break
            if any(abs(i-j)<16 for j in keep): continue
            keep.append(i)
            if len(keep)>=max(4,round(len(x)/R*4)): break
        rows.append(dict(band=band,candidate_seconds=[round(start+.005*int(i),5) for i in sorted(keep)]))
    return dict(scope="5 ms block rises, inspect and listen",bands=rows)
def check(video,plan,take,brief):
    cfg=read(plan)
    spec=read(brief)
    audit=read(take/"audit.json")
    mon=read(take/"monitor.json")
    v.require(mon["plan_sha256"]==digest(plan),"Plan changed since rendering")
    dest=v.local(take/audit["file"])
    _,t,dur=v.timeline(v.local(video))
    streams,pts,end=v.timeline(dest)
    v.require(len(t)==len(pts) and np.max(abs(t-pts))<=.0001 and abs(end-dur)<.0001
              and v.video_data(video)==v.video_data(dest),"Different video or timing")
    v.require(len(streams)==2 and streams[1]["codec_type"]=="audio" and
              abs(float(streams[1]["duration"])-dur)<.002 and abs(float(streams[1]["start_time"]))<.0001,
              "Unexpected audio stream or timing")
    n=round(dur*R)
    y=v.audio(dest,dur)
    v.require(len(y)==n,"Incomplete decoded audio")
    v.require(set(spec)<={"source","platform","music","events","accents","original","receipt","edit"},
              "Unknown brief field")
    v.require(spec["source"]==cfg["source"]==audit["source"] and
              spec["platform"].casefold()==v.profile(cfg)["profile"]==audit["delivery"]["profile"],
              "Original audio or platform differs from brief")
    v.require(audit["coverage_declared"] and v.event_log(cfg,len(t),[]),"Incomplete picture log")
    mode=spec["music"]
    v.require(mode in ("new","existing","none","locked"),"Unknown music choice")
    song=cfg.get("music")
    v.require((mode=="none")== (not song),"Music mismatch")
    if song: v.require(bool(song.get("locked"))==(mode=="locked"),"Wrong music protection")
    lead={i["frame"]:i for i in audit["primary_direct_preencode"]}
    v.require(set(lead)==set(cfg["heroes"]) and len(lead)==len(cfg["heroes"]),"Hero ledger mismatch")
    v.require(spec["events"],"List key visual events before arranging")
    seen=set()
    for h,how,why in spec["events"]:
        v.require(type(h) is int and h not in seen and h in lead and lead[h]["kind"]==how
                  and why.strip() and abs(lead[h]["offset_ms"])<lead[h]["tolerance_ms"],
                  f"Missing, repeated or misaligned key event {h}")
        seen.add(h)
    fx=v.audio(take/"effects-pre.wav",dur)
    v.require(len(fx)==n and mon["fx_pcm"]==v.pcm_id(fx),"Different FX bus")
    music=None
    flags=[]
    accents_log=[]
    if song:
        music=v.music(song,plan.parent,t,n,cfg["heroes"])
        v.require(mon["music_pcm"]==v.pcm_id(music)==v.pcm_id(v.audio(take/"music-pre.wav",dur)),
                  "Music input no longer matches rendered bus")
        if mode=="new":
            v.require(spec.get("receipt","").strip() and spec.get("edit","").strip(),
                      "Record nonsecret new generation evidence and editing steps")
            original=v.local(brief.parent/spec["original"])
            v.require(original!=v.local(video) and original!=dest and
                      v.info(original)[0]["codec_type"]=="audio","Check new source")
            v.require(len(spec["accents"])>=2,"Record two independently heard accents")
        last=-1
        last_s=-1
        for h,s,why in spec.get("accents",[]):
            v.require(type(h) is int and last<h<len(t) and last_s<s<dur and why.strip(),
                      "Order anchors by frame and heard time on the final music bus")
            delta=round(float(s-t[h])*1000,2)
            i=round(s*R)
            level=v.level(music[max(0,i-1440):i+3840])
            if abs(delta)>35 or level<-55: flags.append(f"Inspect music accent at {h}")
            accents_log.append(dict(frame=h,reported_delta_ms=delta,bus_dbfs=level))
            last,last_s=h,s
    metrics=v.meter(y)
    if audit["remaster"]:
        v.require(abs(metrics["lufs"]-cfg.get("target_lufs",-14))<=1,"Loudness mismatch")
    v.require(metrics["dbtp"]<=v.profile(cfg)["peak_limit_dbtp"],"True peak exceeded")
    if cfg["source"] in ("replace","silent") and not cfg.get("locked_stems") and mode!="locked" and audit["remaster"]:
        z=fx.astype(float)+(music if music is not None else 0)
        z*=(v.fade(n,48)*v.fade(n,round(48*cfg.get("end_fade_ms",65)))[::-1])[:,None]
        # Compare locally recombined buses to the actual AAC, after matching the master.
        ceiling=v.profile(cfg)["peak_limit_dbtp"]-1.1
        if audit["file"]=="preview-lower-peak.mp4":
            ceiling-=v.meter(v.audio(take/"preview.mp4",dur))["dbtp"]-v.profile(cfg)["peak_limit_dbtp"]+.4
        ref=v.master(z,cfg.get("target_lufs",-14),ceiling)[0]
        for i in range(0,n,R//2):
            a,b=ref[i:i+R//2],y[i:i+R//2].astype(float)
            if max(v.level(a),v.level(b))<-60: continue
            rel=v.level(b-a)-v.level(a)
            v.require(rel<-6,"Unexpected output vs stems near "+str(i/R))
            if rel>-12: flags.append("Review decoded difference near "+str(i/R))
        match="pre-master float buses remixed and compared to decoded output per 0.5s"
    else:
        match="not recombined for this source mode, check preservation and stems separately"
    return dict(file_sha256=digest(dest),scope=match,declared_mode=mode,
                source_sha256=digest(original) if mode=="new" else None,
                music_input_sha256=digest(plan.parent/song["file"]) if song else None,
                music_accents=accents_log,decoded=metrics,declared_events_checked=len(seen),
                review=flags+audit["review"],still_requires="independent source, listening, accent and visual checks")

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cmd=cli.add_subparsers(dest="mode",required=True)
    p=cmd.add_parser("search")
    p.add_argument("root",type=Path)
    p.add_argument("queries",nargs="+")
    p.add_argument("--limit",type=int,default=20)
    p=cmd.add_parser("audition")
    p.add_argument("manifest",type=Path)
    p.add_argument("out",type=Path)
    p=cmd.add_parser("accents")
    p.add_argument("path",type=Path)
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--seconds",type=float,default=60)
    p=cmd.add_parser("check")
    for key in ["video","plan","take","brief"]:
        p.add_argument(key,type=Path)
    a=vars(cli.parse_args())
    mode=a.pop("mode")
    return {"search":search,"audition":audition,"accents":accents,"check":check}[mode](**a)

if __name__=="__main__":
    try:
        print(json.dumps(main(),ensure_ascii=True,indent=2,allow_nan=False))
    except (OSError,ValueError,IndexError,KeyError,TypeError,ImportError,StopIteration) as exc:
        sys.exit(f"Stopped: {type(exc).__name__} {exc}")

