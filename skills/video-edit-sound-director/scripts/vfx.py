"""Local short-form VFX spotting, cue alignment, mixing and independent playback checks."""
import argparse
import hashlib
from fractions import Fraction
import json
import os
import subprocess as sp
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:
    sys.exit("Missing NumPy. Use an existing Python environment with numpy or another editor.")
R = 48000
BIN = {}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def executable(name):
    if name in BIN:
        return BIN[name]
    preferred = os.environ.get("VFX_FFMPEG_DIR")
    filename = name + (".exe" if os.name == "nt" else "")
    dirs = [preferred] if preferred else os.get_exec_path()
    for d in dirs:
        if not d or not Path(d.strip('"')).is_absolute():
            continue
        p = Path(d.strip('"')) / filename
        try:
            if not p.is_file():
                continue
            s = sp.run([str(p), "-version"], capture_output=True, timeout=6)
            if s.returncode == 0 and (name + " version").encode() in s.stdout:
                BIN[name] = str(p)
                return str(p)
        except (OSError, sp.TimeoutExpired):
            continue
    raise ValueError("No working " + name + ". Set VFX_FFMPEG_DIR to a trusted bin directory.")


def command(name, *args, data=None, verbose=False):
    cmd = [executable(name), "-v", "info" if verbose else "error", "-hide_banner"]
    cmd += [str(a) for a in args]
    r = sp.run(cmd, capture_output=True, input=data)
    require(r.returncode == 0, r.stderr.decode(errors="replace")[-1000:] or name + " failed")
    return r.stderr if verbose else r.stdout


def ff(*args, **kw):
    return command("ffmpeg", "-nostdin", "-xerror", *args, **kw)


def local(path):
    p = Path(path).resolve(strict=True)
    require(p.is_file(), "Expected a local media file")
    return p


def write(p, obj):
    with p.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)


def info(p):
    return json.loads(command("ffprobe", "-show_streams", "-of", "json",
                              "-protocol_whitelist", "file", p))["streams"]


def timeline(p):
    streams = info(p)
    v = next(s for s in streams if s["codec_type"] == "video")
    frames = json.loads(command("ffprobe", "-select_streams", "v:0",
        "-show_entries", "frame=best_effort_timestamp_time,duration_time",
        "-of", "json", "-protocol_whitelist", "file", p))["frames"]
    t = np.array([float(r["best_effort_timestamp_time"]) for r in frames])
    require(len(t) > 1 and np.all(np.diff(t) > 0), "Need increasing presentation timestamps")
    t -= t[0]
    dur = float(v.get("duration", 0)) or t[-1] + float(frames[-1].get("duration_time", np.median(np.diff(t))))
    require(t[-1] < dur <= 60.001, "Use a valid clip of up to 60 s or split into scenes")
    return streams, t, dur


def spot(p, out, first=0, last=None, step=1):
    streams, t, dur = timeline(p)
    last = len(t)-1 if last is None else last
    require(0 <= first <= last < len(t) and step >= 1, "Bad frame interval")
    out.mkdir(parents=True, exist_ok=False)
    w = 160
    cmd = [executable("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
           "-i", str(p), "-map", "0:v:0", "-an", "-vf",
           f"scale={w}:{w}:force_original_aspect_ratio=decrease,pad={w}:{w}:(ow-iw)/2:(oh-ih)/2",
           "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]
    from PIL import Image, ImageDraw
    rows, pages = [], []
    prev, count = None, 0
    with sp.Popen(cmd, stdout=sp.PIPE) as proc:
        for i, sec in enumerate(t):
            raw = proc.stdout.read(w*w*3)
            require(len(raw) == w*w*3, "Decoded frame count differs from timeline")
            x = np.frombuffer(raw, np.uint8).astype(np.int16)
            d = float(abs(x-prev).mean()) if i else 0
            rows.append(dict(frame=i, sec=round(float(sec), 6), change=round(d, 3)))
            prev = x
            if first <= i <= last and (i-first) % step == 0:
                idx = count % 30
                if idx == 0:
                    sheet = Image.new("RGB", (w*6, (w+18)*5), "#111820")
                    label = ImageDraw.Draw(sheet)
                    pages.append(f"frames-{i:05}.jpg")
                a, b = (idx % 6)*w, (idx//6)*(w+18)
                sheet.paste(Image.frombytes("RGB", (w,w), raw), (a,b))
                label.text((a+5,b+w), f"{i}   {sec:.4f} s", fill="white")
                count += 1
                if idx == 29 or i+step > last:
                    sheet.save(out/pages[-1], quality=91)
        require(not proc.stdout.read() and proc.wait()==0, "Unexpected decoded frames")
    picks = []
    for row in sorted(rows, key=lambda r: -r["change"]):
        if row["change"] > 0 and all(abs(row['sec']-q['sec']) > .095 for q in picks):
            picks.append(row)
        if len(picks) == 16:
            break
    meta = dict(duration=dur, n_frames=len(t), audio=sum(s['codec_type']=='audio' for s in streams),
                shown=[first,last,step], all_frames_shown=(first==0 and last==len(t)-1 and step==1),
                pages=pages, review_candidates=picks)
    write(out/"timeline.json", dict(**meta, frames=rows))
    return meta


def audio(p, seconds, start=0, stream=0):
    # Seek after opening: an input seek at zero may skip the first AAC priming packet.
    raw = ff("-protocol_whitelist", "file", "-i", p, "-ss", f"{start:.8f}", "-map", f"0:a:{stream}",
             "-t", f"{seconds:.8f}", "-ac", "2", "-ar", R, "-f", "f32le", "pipe:1")
    x = np.frombuffer(raw, "<f4").reshape(-1,2)
    require(len(x) and np.isfinite(x).all(), "Empty or invalid audio")
    return x


def amp(db):
    return 10.0 ** (np.asarray(db)/20)


def db(x):
    return 20*np.log10(np.maximum(x, 1e-10))


def rms(x):
    return np.sqrt(np.mean(x*x))


def level(x):
    return round(float(db(rms(x))), 2)


def fade(n, length):
    return .5-.5*np.cos(np.pi*np.clip(np.arange(n)/max(1,length),0,1))


def block(x, ms=1):
    n = ms*48
    return np.sqrt((np.pad(x, ((0,-len(x)%n),(0,0))).reshape(-1,n*2)**2).mean(1))


def marks(x):
    z = block(x,2)
    require(z.max()>1e-7, "Silent audio or unusable trim")
    j = int(np.where(z>=.18*z.max())[0][0])*2
    k = int(np.argmax(z))*2+1
    return dict(attack=j, peak=k, length_ms=round(len(x)/48,2), peak_db=round(float(db(abs(x).max())),1))


def scan(x):
    m = marks(x)
    z = block(x,10)
    bins = np.where(z>=.23*np.max(z))[0]
    spans = np.split(bins,np.where(np.diff(bins)>9)[0]+1)
    m["regions_ms"] = [[int(b[0])*10, int(b[np.argmax(z[b])])*10, int(b[-1]+1)*10] for b in spans if len(b)]
    return m


def meter(x):
    log = ff("-f", "f32le", "-ar", R, "-ac", 2, "-i", "pipe:0", "-af",
             "loudnorm=I=-14:TP=-1:LRA=10:print_format=json", "-f", "null", "-",
             data=x.astype("<f4").tobytes(), verbose=True)
    y = json.loads(log[log.rindex(b"{"):log.rindex(b"}")+1])
    a, b = float(y['input_i']), float(y['input_tp'])
    require(np.isfinite([a,b]).all(), "Too quiet or short to measure loudness")
    return dict(lufs=a, dbtp=b)


def band(x, lo, hi):
    require(0 <= lo < hi <= 24000, "Bad filter range")
    n = 1 << (len(x)+2048).bit_length()
    f = np.fft.rfftfreq(n, 1/R)
    a = np.exp(-(f/hi)**4)
    if lo:
        a *= 1-np.exp(-(f/lo)**4)
    return np.fft.irfft(np.fft.rfft(x,n,axis=0)*a[:,None],n,axis=0)[:len(x)]


def interp(x, indexes):
    k = np.arange(len(x))
    return np.column_stack([np.interp(indexes,k,y,left=0,right=0) for y in x.T])


def curve(data, sec):
    t,v = np.asarray(data, dtype=float).T
    require(len(t)>0 and np.all(np.diff(t)>0), "Envelope points out of order")
    return np.interp(sec,t,v)


def envelope(x, pairs):
    return x*amp(curve(pairs, np.arange(len(x))/R))[:,None]


def place(dest, x, pos):
    a,b = max(0,pos),min(len(dest),pos+len(x))
    require(a<b, "Cue outside the picture")
    dest[a:b] += x[a-pos:b-pos]


def cue(row, base, t, dest, notes, primary):
    f = row["frame"]
    require(set(row)<={"frame","file","role","why","duration","in_ms","speed","reverse","band",
        "fade_ms","pan","width","db","gain","align","delay_ms","room","primary"},
        "Unknown cue field. For protected stems use locked_stems, not cues.")
    require(type(f) is int and 0<=f<len(t), "Invalid cue frame")
    require(row["why"].strip() and row["role"].strip(), "State event and audible purpose")
    duration = row["duration"]
    start = row.get("in_ms",0)/1000
    s0,s1 = row.get("speed",[1,1])
    require(.01 <= duration <= 60 and start>=0 and .25<=min(s0,s1)<=max(s0,s1)<=3, "Bad trim/speed")
    needed = duration*(s0+s1)/2
    src = audio(local(base/row["file"]), needed+.003, start)
    require(len(src)/R+.005>=needed, f"{row['file']} too short for selected trim")
    hi = max(s0,s1)
    if hi>1:
        src = band(src,0,21000/hi)
    y = interp(src,np.cumsum(np.linspace(s0,s1,round(duration*R)))-s0)
    if row.get("reverse"):
        y = y[::-1]
    y = band(y,*row.get("band",[42,15500]))
    a,b = row.get("fade_ms",[2,50])
    require(a>=0 and b>=0, "Negative fade")
    y *= (fade(len(y),a*48)*fade(len(y),b*48)[::-1])[:,None]
    left,right = row.get("pan",[0,0])
    require(max(abs(left),abs(right))<=1, "Pan outside [-1,1]")
    pos = left+(right-left)*fade(len(y),len(y)-1)
    mid = y.mean(1)
    side = (y[:,0]-y[:,1])*.5*row.get("width",.82)
    y = np.column_stack([(mid+side)*np.sqrt(1-pos),(mid-side)*np.sqrt(1+pos)])
    z = block(y)
    k = min(len(z),65)
    strength = np.sqrt(np.convolve(z*z,np.ones(k)/k,"valid").max())
    require(strength>1e-7 and -65<=row["db"]<=-5, "Silent clip or invalid 65 ms level")
    y *= amp(row["db"])/strength
    y = envelope(y, row.get("gain",[[0,0]]))
    m = marks(y)
    anchor = row["align"]
    if anchor=="start":
        offset = 0
    elif anchor in ("attack","peak"):
        offset = m[anchor]
    else:
        require(isinstance(anchor,(float,int)) and 0<=anchor<m["length_ms"], "Bad alignment")
        offset = anchor
    at = round(t[f]*R + 48*(row.get("delay_ms",0)-offset))
    require(0<=at+round(offset*48)<len(dest), "Cue anchor outside clip")
    if at<0:
        notes.append(f"{row['role']} at {f}: trimmed {-at/48:.1f} ms of lead-in, check start")
    if at+len(y) > len(dest)+2400:
        notes.append(f"{row['role']} at {f}: tail reaches end, check cut")
    place(dest,y,at)
    if primary is not None:
        require(anchor in ("attack","peak"), f"Choose attack or peak for primary at {f}")
        first,last = max(0,at),min(len(dest),at+len(y))
        primary[f] = (first,y[first-at:last-at].copy(),anchor,row["role"])
    # Sparse early reflections. Keep the dry onset and the low end focused.
    wet = row.get("room",0)
    if wet:
        require(0<wet<=.4, "room is a linear send between 0 and 0.4")
        high = band(y,510,8500)
        for j,ms in enumerate([23,37,59,83,127,173]):
            if at+ms*48<len(dest):
                place(dest,(high[:,::-1] if j%2==0 else high)*wet*(.69**j),at+ms*48)
    return dict(frame=f, role=row["role"], why=row["why"], time=round(t[f],6),
                align=anchor, primary=primary is not None,
                start_sample=at, marked_ms=offset, detected=m,
                attack_vs_frame_ms=round(at/48+m["attack"]-t[f]*1000,2),
                peak_vs_frame_ms=round(at/48+m["peak"]-t[f]*1000,2))


def pcm_id(x):
    return hashlib.sha256(np.ascontiguousarray(x,dtype="<f4")).hexdigest()


def lock_presence(stems,locks,ref,y,notes):
    # Estimate leakage/cancellation. This is not a proof of perceived audibility.
    for entry,(role,stem) in zip(locks,stems):
        power=float(np.sum(stem*stem))
        if power<1e-9:
            notes.append(f"{role}: protected input has no measurable signal")
            continue
        for name,bus in (("preencode",ref),("decoded",y)):
            ratio=float(np.sum(stem*bus))/power
            entry[name+"_projection"]=round(ratio,4)
            require(ratio>.12,f"Protected {role} cancellation or masking in {name}")
            if ratio<.55:
                notes.append(f"Check masking or destructive interference on protected {role}")
        worst=[]
        for i in range(0,len(y),R//4):
            z=stem[i:i+R//4]
            if len(z)<R//20 or level(z)<-50:
                continue
            if float(np.sum(z*y[i:i+len(z)]))/float(np.sum(z*z))<.3:
                worst.append(round(i/R,3))
        if worst:
            notes.append(f"Review protected {role} in 250 ms windows starting at {worst} s")


def locked_pcm(row,base,n):
    require(set(row)<={"file","locked","role","expected_pcm_sha256"},
            "Locked stem rejects gain, filters, retiming, fades and all processing options")
    require(row.get("locked",True) is True,"Invalid stem lock")
    path=local(base/row["file"])
    streams=info(path)
    a=streams[0]
    require(len(streams)==1 and a["codec_name"] in ("pcm_s16le","pcm_s24le","pcm_f32le")
            and int(a["sample_rate"])==R and a["channels"]==2 and float(a.get("start_time",0))==0,
            "Locked stem needs zero-start stereo 48 kHz 16/24-bit or float32 PCM")
    data=audio(path,(n+2)/R)
    require(len(data)==n and round(float(a["duration"])*R)==n,"Locked stem length mismatch")
    require(row.get("expected_pcm_sha256",pcm_id(data))==pcm_id(data),"Locked PCM fingerprint differs")
    return data.astype(float)


def music(row, base, t, n, heroes):
    if row.get("locked") is True:
        return locked_pcm(row,base,n)
    require(set(row)<={"file","locked","read_seconds","in_ms","beats","end_s","end_reason",
                      "fade_out_ms","lufs","gain","duck_db"} and row.get("locked",False) is False,
            "Unknown music setting or invalid lock")
    # A row [picture frame, source beat in seconds] maps source time to picture.
    # Linear interpolation between marks, same slope in outer handles.
    length = row.get("read_seconds",90)
    require(0<length<=180, "Select a shorter music excerpt")
    raw = audio(local(base/row["file"]),length,row.get("in_ms",0)/1000)
    beats = row.get("beats")
    end = round(row.get("end_s",n/R)*R)
    release = round(row.get("fade_out_ms",150)*48)
    require(int(.4*R)<=end<=n and 0<release<end, "Check music end_s and fade_out_ms")
    require(end==n or (row.get("end_reason","").strip() and "fade_out_ms" in row),
            "An intentional early ending needs end_reason and fade_out_ms")
    u = np.arange(end)/R
    if beats:
        require(len(beats)>=2 and all(type(p[0]) is int and 0<=p[0]<len(t) for p in beats),"Check beat anchors")
        f = np.array([t[p[0]] for p in beats])
        b = np.array([p[1] for p in beats])
        require(np.all(np.diff(f)>0),"Order the music beats")
        slopes = np.diff(b)/np.diff(f)
        require(np.all(abs(slopes-1)<=.05), "Retiming exceeds 5%. Recut bars first.")
        j = np.clip(np.searchsorted(f,u)-1,0,len(slopes)-1)
        v = b[j]+(u-f[j])*slopes[j]
        require(f[-1]<end/R and v[0]*R>=-1 and v[-1]*R<=len(raw),
                "Music does not cover the full mapped interval, including the tail")
        x = interp(raw,v*R)
    else:
        require(len(raw)>=end, "Music is shorter than the requested interval")
        x = raw[:end].astype(float)
    x *= (fade(end,960)*fade(end,release)[::-1])[:,None]
    # Carve out a little midrange where impacts need definition.
    x -= .16*band(x,1260,4430)
    x *= amp(row.get("lufs",-18)-meter(x)["lufs"])
    duck = np.zeros(end)
    for h in heroes:
        d = u-t[h]
        duck = np.minimum(duck,np.interp(d,[-.09,-.005,.105,.38],[0,-row.get("duck_db",3),-row.get("duck_db",3),0]))
    x = envelope(x*amp(duck)[:,None],row.get("gain",[[0,0]]))
    require(level(x)>-65, "Music effectively muted after automation")
    return np.pad(x,((0,n-end),(0,0)))


def master(x, target, ceiling):
    # Gentle saturation and a look-ahead limiter with a smoothed control curve.
    x = np.tanh(x*.58)/.58
    gain = target-meter(x)["lufs"]
    for _ in range(3):
        y = x*amp(gain)
        pk = db(np.max(abs(np.pad(y,((0,-len(y)%48),(0,0))).reshape(-1,96)),axis=1))
        red = np.maximum(pk-ceiling,0)
        for i in range(1,len(red)):
            red[i]=max(red[i],red[i-1]*.973)
        ahead = np.max(np.lib.stride_tricks.sliding_window_view(np.pad(red,(4,9)),14),axis=1)
        ctrl = np.convolve(np.pad(ahead,3,mode="edge"),np.ones(7)/7,"valid")
        mult = amp(-np.interp(np.arange(len(x)),np.arange(len(ctrl))*48+23.5,ctrl))
        y *= mult[:,None]
        applied = mult*amp(gain)
        diff = target-meter(y)["lufs"]
        if abs(diff)<.1:
            break
        gain += diff
    return y,round(float(max(ctrl)),2),applied


def add_only(original, addition, ceiling):
    # Reserve peak headroom by turning down only the new material near overlaps.
    allowed = np.maximum(0, amp(ceiling)-np.sign(addition)*original)
    factor = np.minimum(1, allowed/np.maximum(abs(addition),1e-12)).min(axis=1)
    gain = np.pad(factor,(0,-len(factor)%48),constant_values=1).reshape(-1,48).min(1)
    for j in range(1,len(gain)):
        gain[j] = min(gain[j],1-(1-gain[j-1])*.975)
    g = np.min(np.lib.stride_tricks.sliding_window_view(np.pad(gain,(5,9),mode='edge'),15),axis=1)
    g = np.convolve(np.pad(g,3,mode='edge'),np.ones(7)/7,'valid')
    scale = np.interp(np.arange(len(original)),np.arange(len(g))*48+23.5,g)
    return original+addition*scale[:,None], round(float(-db(g.min())),2),scale


def video_data(p):
    return ff("-protocol_whitelist","file","-i",p,"-map","0:v:0","-c","copy","-f","hash","-hash","sha256","-")


def sync(reference, result, idx):
    # Normalized cross correlation over a short local window. Measures mux drift only.
    k = 480
    i = max(k, min(idx-480, len(result)-k-2880))
    u = reference[i:i+2880].mean(1)
    v = result[i-k:i+len(u)+k].mean(1)
    s = np.convolve(v*v,np.ones(len(u)),mode="valid")
    dots = np.correlate(v,u,mode="valid") / np.maximum(1e-12,np.sqrt(s*np.dot(u,u)))
    return dict(shift_samples=int(np.argmax(dots))-k, correlation=round(float(dots.max()),4))


def event_log(cfg,frames,notes):
    """Check declared coverage only. No algorithm here certifies visual judgement."""
    spans=cfg.get("coverage",[])
    if not spans:
        notes.append("No frame coverage log. Do not claim complete spotting.")
        return False
    seen=np.zeros(frames,bool)
    mapped=set()
    for a,b,why,roles in spans:
        require(type(a) is int and type(b) is int and 0<=a<=b<frames and why.strip()
                and isinstance(roles,list), "Invalid coverage range")
        seen[a:b+1]=True
        for role in roles:
            matches=[i for i,r in enumerate(cfg["cues"]) if r["role"]==role and a<=r["frame"]<=b]
            require(matches, f"No linked cue {role} in frames {a} through {b}")
            mapped.update(matches)
    require(seen.all() and len(mapped)==len(cfg["cues"]), "Missing frames or unlinked cues in coverage")
    return True


def guard_phase(voice,bus,name,notes):
    # How much of the dry waveform remains along its own direction after summing?
    power=float(np.sum(voice*voice))
    require(power>1e-14,"Primary effectively absent")
    ratio=float(np.sum(voice*bus))/power
    net=float(db(rms(bus)/rms(voice)))
    require(ratio>.12 and net>-16, f"Primary cancellation or masking at {name}: projection={ratio:.3f}, net={net:.1f} dB")
    if ratio<.55 or net < -6:
        notes.append(f"Inspect phase or masking at {name}: projection={ratio:.3f}")
    return round(ratio,4)


def primary_checks(primary,t,ref,x,control,scale,remaster,notes,fx,decoded=None):
    # Isolate each dry contribution with the ACTUAL mix gain, without re-normalizing.
    results=[]
    for h,(at,dry,anchor,role) in primary.items():
        s=slice(at,at+len(dry))
        own=dry*control[s,None]
        if remaster:
            without=np.tanh((x[s]-own)*.58)/.58*scale[s,None]
            own=ref[s]-without
        else:
            own=own*scale[s,None]
        m=marks(own)
        err=(at/R-t[h])*1000+m[anchor]
        next_ms=((t[h+1] if h+1<len(t) else len(ref)/R)-t[h])*1000
        prev_ms=(t[h]-t[h-1])*1000 if h else next_ms
        limit=min(15,prev_ms/2,next_ms/2)
        require(abs(err)+.011 < limit, f"Primary {role} {h} {anchor} offset {err:.2f} ms exceeds {limit:.2f} ms")
        if abs(err)+2 >= limit:
            notes.append(f"{role} at {h}: 2 ms analysis window overlaps tolerance boundary. Inspect onset manually.")
        i=m[anchor]*48
        window=slice(max(0,i-96),min(len(own),i+2400))
        dbfs=level(own[window])
        relative=round(dbfs-level(ref[s][window]),2)
        require(dbfs>-60 and relative>-36, f"Primary {role} on {h} effectively absent after automation")
        direct=own[window]
        phase=dict(fx=guard_phase(dry[window],fx[s][window],f"{role} FX",notes),
                   mix=guard_phase(direct,ref[s][window],f"{role} mix",notes))
        if decoded is not None:
            phase["decoded"]=guard_phase(direct,decoded[s][window],f"{role} decoded",notes)
            mono=direct.mean(1)
            require(level(mono)-dbfs>-16,f"Primary {role} cancels in mono")
            phase["mono"]=guard_phase(mono,decoded[s][window].mean(1),f"{role} mono",notes)
        if relative<-12:
            notes.append(f"{role} {h}: check masking against the complete mix")
        results.append(dict(frame=h,role=role,kind=anchor,offset_ms=round(err,3),
                            tolerance_ms=round(limit,3),previous_ms=round(prev_ms,3),following_ms=round(next_ms,3),
                            window_dbfs=dbfs,vs_mix_db=relative,projection=phase))
    return results


def profile(cfg):
    # Editorial targets for this series, not claims about platform normalization.
    key=cfg.get("platform","local").strip().casefold()
    names={"x":"x","twitter":"x","x (twitter)":"x","x / social":"x","youtube":"youtube",
           "youtube shorts":"youtube","local":"local","custom":"custom"}
    require(key in names,"Unknown platform. Choose X, YouTube, local or custom with a documented brief")
    kind=names[key]
    if kind=="custom":
        require(cfg.get("delivery_note","").strip() and "aac_kbps" in cfg and "peak_dbtp" in cfg,
                "Custom delivery requires delivery_note, peak_dbtp and aac_kbps")
    rate=cfg.get("aac_kbps",{"x":192,"youtube":384}.get(kind,320))
    peak=cfg.get("peak_dbtp",-1.5 if kind=="x" else -1.)
    require(type(rate) is int and 128<=rate<=384 and -6<=peak<=-1,"Unsupported AAC or peak target")
    return dict(profile=kind,aac_target_kbps=rate,peak_limit_dbtp=peak,
                delivery_note=cfg.get("delivery_note",""),platform_transcode="not verified")


def delivery_check(settings,streams,path,t,notes):
    video,sound=streams
    require(sound["codec_name"]=="aac" and sound.get("profile")=="LC"
            and int(sound["sample_rate"])==R and sound["channels"]==2,"Unexpected delivery audio format")
    settings.update(codec="AAC-LC",sample_rate=R,channels=2,
                    measured_kbps=round(int(sound.get("bit_rate",0))/1000,2))
    checks=[]
    if settings["profile"] in ("x","youtube"):
        if video["codec_name"]!="h264" or video.get("pix_fmt")!="yuv420p":
            checks.append("Check AVC and 4:2:0 compatibility. Video stream was copied.")
        if video.get("field_order")!="progressive":
            checks.append("Progressive video not confirmed")
        if settings["profile"]=="x":
            w,h=video["width"],video["height"]
            if not (32<=w<=1280 and 32<=h<=1024 and 1/3<=w/h<=3):
                checks.append("Verify actual X upload surface, account and dimensions before posting")
            if video.get("sample_aspect_ratio")!="1:1" or np.min(np.diff(t))<1/60-.00001:
                checks.append("Check X square pixels and maximum frame rate")
            if path.stat().st_size>512000000 or settings["measured_kbps"]<128:
                checks.append("Review X size tier or audio bitrate recommendation")
    settings["video_review"]=checks
    notes.extend(checks)


def actions(cfg,t):
    # Optional ledger from a separate visual pass. It cannot discover an unlisted punch.
    log=cfg.get("actions",[])
    seen=set()
    for entry in log:
        f,kind,role,evidence=entry
        require(type(f) is int and 0<=f<len(t) and evidence.strip() and role.strip(),"Invalid action entry")
        require(kind in ("hit","block","parry","landing","miss","pass","release"),
                "Use a documented action type")
        require(f not in seen and f in cfg["heroes"],f"Action {f} missing from heroes or duplicated")
        seen.add(f)
        group=[r for r in cfg["cues"] if r["frame"]==f]
        lead=[r for r in group if r.get("primary",len(group)==1) is True]
        method="peak" if kind in ("miss","pass") else "attack"
        require(len(lead)==1 and lead[0]["role"]==role and lead[0]["align"]==method,
                f"Missing or wrongly aligned {kind} at {f}: expected {role} with {method}")
        if kind=="miss":
            require(all(r["align"]!="attack" for r in group),
                    f"Miss at {f} contains a hard attack. Check contact or separate its timing.")
    if log:
        require(seen==set(cfg["heroes"]),"Action ledger must account for every primary frame")
    return log


def render(p, plan, out, monitor=False):
    cfg = json.loads(plan.read_text(encoding="utf-8-sig"))
    require(set(cfg)<={"platform","delivery_note","aac_kbps","peak_dbtp","source","original_gain_db",
                       "heroes","cues","actions","coverage","fx_gain","music","locked_stems","remaster",
                       "target_lufs","end_fade_ms"},"Unrecognized plan fields. No settings silently ignored.")
    settings=profile(cfg)
    base = plan.parent
    streams,t,dur = timeline(p)
    video = [s for s in streams if s["codec_type"]=="video"]
    aud = [s for s in streams if s["codec_type"]=="audio"]
    require(len(video)==1 and len(aud)<=1 and len(streams)==1+len(aud), "Handle alternate or subtitle streams in an editor")
    require(abs(float(video[0].get("start_time",0)))<.0001 and video[0]["codec_name"] in ("h264","hevc"),
            "Use zero-start AVC/HEVC or an editor that preserves all timestamps")
    require(.5<=dur and not out.exists(), "Use a new output folder and >=0.5 s video")
    n = round(dur*R)
    source = cfg.get("source","preserve")
    require(source in ("preserve","replace","silent","remix"), "Invalid source mode")
    require(cfg.get("original_gain_db",0)==0 or (source=="remix" and -24<=cfg["original_gain_db"]<=12),
            "Original gain is locked. Only authorized remix may set gain.")
    require(source!="remix" or aud,"No original audio to remix")
    require(not (source=="silent" and aud), "Audio exists. Resolve keep or replace first.")
    notes, rows, primary = [], [], {}
    action_list=actions(cfg,t)
    covered=event_log(cfg,len(t),notes)
    original = np.zeros((n,2))
    frozen=[]
    if aud and source in ("preserve","remix"):
        require(abs(float(aud[0].get("start_time",0)))<.0001 and aud[0]["channels"]<=2,
                "Preserve original audio offset or surround in a multitrack editor")
        end=float(aud[0]["start_time"])+float(aud[0]["duration"])
        require(end<=dur+1/R, "Preserve would truncate original audio. Keep full timeline in an editor.")
        track=audio(p,end)
        require(abs(len(track)-end*R)<=2, "Cannot verify original audio duration. Inspect in an editor.")
        place(original,track,0)
        original *= amp(cfg.get("original_gain_db",0))
        if source=="preserve":
            frozen.append(("original",original.copy()))
    heroes = cfg["heroes"]
    require(heroes and all(type(h) is int and 0<=h<len(t) for h in heroes),
            "List the major action frames")
    require(len(set(heroes))==len(heroes),"Duplicate hero frame")
    chosen=set()
    for h in heroes:
        hits=[i for i,r in enumerate(cfg["cues"]) if r["frame"]==h]
        main=[i for i in hits if cfg["cues"][i].get("primary",len(hits)==1) is True]
        require(len(main)==1, f"Designate exactly one primary cue on frame {h}")
        chosen.update(main)
    fx = np.zeros_like(original)
    for i,row in enumerate(cfg["cues"]):
        require(not row.get("primary") or i in chosen, "Add each primary frame to heroes")
        rows.append(cue(row,base,t,fx,notes,primary if i in chosen else None))
    control=amp(curve(cfg.get("fx_gain",[[0,0]]),np.arange(n)/R))
    fx_raw=fx.copy()
    fx*=control[:,None]
    song=cfg.get("music")
    score = music(song,base,t,n,heroes) if song else np.zeros_like(fx)
    locked_song=bool(song and song.get("locked"))
    if locked_song:
        frozen.append(("music",score))
    for row in cfg.get("locked_stems",[]):
        role=row["role"].strip()
        require(role and role not in ("music","original") and role not in [a for a,b in frozen],
                "Unique protected stem role required")
        frozen.append((role,locked_pcm(row,base,n)))
    require(not (frozen and source=="remix"),"Use preserve for fixed tracks or render remix separately")
    remaster = cfg.get("remaster",not frozen)
    require(isinstance(remaster,bool), "remaster must be true or false")
    require(not (frozen and remaster),"Locked audio cannot be remastered")
    x = fx.copy() if locked_song else fx+score
    if frozen:
        original=np.zeros_like(fx)
        for role,stem in frozen:
            original+=stem
        require(np.max(abs(original))<1,"Locked bus clips. Rebalance protected exports with approval.")
    locks=[dict(role=role,pcm_sha256=pcm_id(stem),samples=len(stem)) for role,stem in frozen]
    require(len(set(r["pcm_sha256"] for r in locks))==len(locks),"Duplicate protected stem")
    if remaster:
        x += original
    ends=fade(n,48)*fade(n,round(48*cfg.get("end_fade_ms",65)))[::-1]
    x *= ends[:,None]
    control*=ends
    target = cfg.get("target_lufs",-14)
    settings["integrated_target_lufs"]=target if remaster else None
    require(-30<=target<=-10, "Use a sensible programme loudness")
    require(remaster or 'target_lufs' not in cfg, "Explicit loudness target conflicts with add-only mode. Choose remaster or omit target.")
    out.mkdir(parents=True)
    if monitor:
        # Expose the inputs to the mix for an independent audition. Never feed
        # the normalized listening copies back into mastering or locked stems.
        for name, signal in [("effects",fx),("music",score if song else None)]:
            if signal is None:
                continue
            ff("-n","-f","f32le","-ar",R,"-ac",2,"-i","pipe:0","-c:a","pcm_f32le",
               out/(name+"-pre.wav"),data=signal.astype("<f4").tobytes())
        write(out/"monitor.json",dict(plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
              music_pcm=pcm_id(score) if song else None,fx_pcm=pcm_id(fx),
              scope="pre-master buses, excluding retained input and other locked stems, before final fades"))
    path = out/"preview.mp4"
    peak=settings["peak_limit_dbtp"]
    ceiling=peak-1.1
    for attempt in range(2):
        ref,reduction,scale = master(x,target,ceiling) if remaster else add_only(original,x,ceiling)
        if frozen:
            rebuilt=np.zeros_like(original)
            for entry,(role,stem) in zip(locks,frozen):
                require(pcm_id(stem)==entry["pcm_sha256"],"Locked stem was modified during mixing")
                rebuilt+=stem
            require(np.array_equal(rebuilt,original) and np.array_equal(ref,rebuilt+x*scale[:,None]),
                    "Protected signal does not match actual pre-encoder sum")
            require(np.max(abs(ref))<1,"Pre-encoder clipping")
        primary_checks(primary,t,ref,x,control,scale,remaster,[],fx_raw)
        ff("-n","-protocol_whitelist","file","-i",p,"-f","f32le","-ar",R,"-ac",2,"-i","pipe:0",
           "-map","0:v:0","-map","1:a:0","-map_metadata","-1","-map_chapters","-1",
           "-c:v","copy","-c:a","aac","-profile:a","aac_low","-b:a",str(settings["aac_target_kbps"])+"k","-movflags","+faststart",path,
           data=ref.astype("<f4").tobytes())
        y = audio(path,dur)
        post = meter(y)
        if post["dbtp"]<=peak or attempt:
            break
        ceiling -= post["dbtp"]-peak+.4
        path = out/"preview-lower-peak.mp4"
    dest,pts,end = timeline(path)
    require(len(t)==len(pts) and np.max(abs(t-pts))<=.0001 and abs(dur-end)<.0001
            and video_data(p)==video_data(path),"Video changed. Do not deliver.")
    require(len(y)>=n-1 and all(abs(float(s["start_time"]))<.0001 for s in dest)
            and abs(float(dest[1]["duration"])-dur)<.002,"Check stream start or duration")
    checks = []
    delivery_check(settings,dest,path,t,notes)
    aligned=primary_checks(primary,t,ref,x,control,scale,remaster,notes,fx_raw,y)
    lock_presence(frozen,locks,ref,y,notes)
    for h in heroes:
        i = round(t[h]*R)
        check = sync(ref,y,i)
        require(abs(check['shift_samples'])<=48 and check["correlation"]>.85, "Check encoded sync at "+str(h))
        k = slice(i,min(i+4800,n))
        gap = round(level(fx[k])-level(score[k]),2) if cfg.get("music") else None
        if gap is not None and gap<2:
            notes.append(f"{h}: compare music masking in first 100 ms")
        if gap is not None and gap>10 and level(score[k])>-42:
            notes.append(f"{h}: check whether the musical beat disappears under the hit")
        checks.append(dict(frame=h,fx_minus_music_100ms_db=gap,**check))
    if reduction>5:
        notes.append("Heavy limiting. Rebalance layers.")
    loss = round(level(y)-level(y.mean(1)),2)
    if loss>3:
        notes.append("Significant mono loss. Check width and phase.")
    require(post["dbtp"]<=peak and (not remaster or abs(post["lufs"]-target)<=1),
            "Outside delivery limits. Do not deliver. Resolve locked source or mastering conflict.")
    phone = band(y.mean(axis=1,keepdims=True),185,6200)
    ff("-n","-f","f32le","-ar",R,"-ac",1,"-i","pipe:0","-c:a","pcm_s16le",out/"mono-check.wav",
       data=np.clip(phone,-.999,.999).astype("<f4").tobytes())
    result = dict(file=path.name,video_and_pts_preserved=True,frames=len(t),duration=dur,
                  delivery=settings,locked_mix=dict(stems=locks,preencode_sum_verified=bool(locks),
                  basis="48k stereo float32 PCM, before lossy AAC"),
                  status="preview_only",coverage_declared=covered,visual_review="pending",
                  primary_direct_preencode=aligned,platform=cfg.get("platform","unspecified"),
                  music_timing="manual review required" if cfg.get("music") else "no new music",
                  source=source,remaster=remaster,post=post,peak_reduction_db=reduction,mono_loss_db=loss,
                  mux_checks_only=checks,review=notes,listening="pending")
    write(out/"audit.json",dict(**result,cues=rows,actions=action_list,coverage=cfg.get("coverage",[])))
    return result


def compare_stem(before,after):
    """Compare an unchanged, isolated, local PCM stem, never a final AAC mix."""
    def decode(path):
        streams=info(path)
        require(len(streams)==1 and streams[0]["codec_name"].startswith("pcm_"),
                "Compare isolated PCM files exported at the same timeline origin")
        a=streams[0]
        require(0<float(a["duration"])<=60.001 and a["channels"]<=2,
                "Compare stems of up to 60 seconds, mono or stereo")
        digest=ff("-protocol_whitelist","file","-i",path,"-map","0:a:0","-c:a","pcm_f64le",
                  "-f","hash","-hash","sha256","-")
        return a["sample_rate"],a["channels"],a.get("start_time","0"),digest
    require(before!=after,"Use distinct before and after exports")
    require(decode(before)==decode(after),"Protected stem changed. Stop and restore the locked stem.")
    return dict(decoded_pcm_identical=True,scope="two supplied isolated exports only")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="mode",required=True)
    cmd.add_parser("doctor")
    p = cmd.add_parser("compare-stem")
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    p = cmd.add_parser("spot")
    p.add_argument("video",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--first",type=int,default=0)
    p.add_argument("--last",type=int)
    p.add_argument("--step",type=int,default=1)
    p = cmd.add_parser("scan")
    p.add_argument("sound",type=Path)
    p.add_argument("--start",type=float,default=0)
    p.add_argument("--seconds",type=float,default=10)
    p = cmd.add_parser("render")
    p.add_argument("video",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--monitor",action="store_true",help="Save private floating point FX/music listening buses")
    args = cli.parse_args()
    if args.mode=="compare-stem":
        return compare_stem(local(args.before),local(args.after))
    if args.mode=="doctor":
        import importlib.util
        return dict(python=sys.version.split()[0],numpy=np.__version__,
                    pillow_for_spot=importlib.util.find_spec("PIL") is not None,
                    ffmpeg=executable("ffmpeg"),ffprobe=executable("ffprobe"))
    if args.mode=="spot":
        return spot(local(args.video),args.out,args.first,args.last,args.step)
    if args.mode=="scan":
        require(0<args.seconds<=90 and args.start>=0,"Invalid scan interval")
        return scan(audio(local(args.sound),args.seconds,args.start))
    return render(local(args.video),local(args.plan),args.out,monitor=args.monitor)


if __name__=="__main__":
    try:
        print(json.dumps(main(),ensure_ascii=True,indent=2,allow_nan=False))
    except (OSError,ValueError,IndexError,KeyError,TypeError,ImportError,StopIteration) as exc:
        sys.exit(f"Stopped: {type(exc).__name__} {exc}")

