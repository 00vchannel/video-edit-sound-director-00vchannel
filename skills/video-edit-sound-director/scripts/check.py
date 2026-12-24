"""Local regression probes on non-musical test data. No internet or source project needed."""
import sys, json, wave
from pathlib import Path
import numpy as np
import vfx as v


def main(out):
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    rng=np.random.default_rng(59)
    # Technical stimuli only. No library assets, no usable soundtrack.
    def wav(name,values):
        with wave.open(str(out/name),'wb') as w:
            w.setparams((2,2,v.R,0,'NONE',''))
            w.writeframes(values.astype('<i2').tobytes())
    x=np.zeros((12000,2),dtype=int)
    x[2304:4896]=rng.integers(-4400,4400,size=(2592,1))
    wav("positive.wav",x)
    wav("negative.wav",-x)
    marker=np.zeros((96000,2))
    for p in [.25,.94,1.73]:
        i=round(p*v.R)
        marker[i:i+48]=rng.choice([-5500,5500],size=(48,2))
    wav("markers.wav",marker)
    base=np.repeat(rng.integers(-2100,2100,size=(96000,1)),2,axis=1)
    wav("base.wav",base)
    v.ff("-n","-f","lavfi","-i","color=black:s=320x180:r=25:d=2",
         "-i",out/"base.wav","-c:v","libx264","-c:a","aac",out/"card.mp4")
    def layer(f,name,method="attack"):
        return dict(frame=f,role=name,file="positive.wav",duration=.2,align=method,db=-17,why="probe")
    act=[[5,"miss","a","probe"],[13,"block","b","probe"],[21,"hit","c","probe"],
         [25,"hit","d","probe"],[32,"hit","e","probe"],[43,"landing","f","probe"]]
    layers=[layer(i,r,"peak" if k=="miss" else "attack") for i,k,r,_ in act]
    cfg=dict(source="preserve",platform="X",actions=act,heroes=[r[0] for r in act],
             coverage=[[0,49,"diagnostic only",[r[2] for r in act]]],cues=layers,
             music={"file":"markers.wav","locked":True})
    def attempt(name,plan,error=None):
        f=out/(name+'.json')
        v.write(f,plan)
        try:
            result=v.render(out/"card.mp4",f,out/name)
        except ValueError as exc:
            if not error or error.lower() not in str(exc).lower():
                raise
            print("Expected rejection:",name,str(exc))
            return
        v.require(not error,"Missing rejection: "+name)
        return result
    r=attempt("valid",cfg)
    v.require(len(r["primary_direct_preencode"])==6 and
              all(abs(s["offset_ms"])<.1 for s in r["primary_direct_preencode"]),"Marker drift")
    v.require(r["locked_mix"]["preencode_sum_verified"] and
              len(r["locked_mix"]["stems"])==2,"Lock verification not run")
    m=v.audio(out/"markers.wav",2)
    locked=v.music(cfg["music"],out,np.arange(50)/25,96000,[])
    v.require(np.array_equal(m,locked),"Locked input changed")
    attempt("gain",dict(cfg,original_gain_db=-120),"gain")
    attempt("lost",dict(cfg,cues=layers[:3]+layers[4:]),"missing")
    attempt("processing",dict(cfg,music=dict(cfg["music"],duck_db=0)),"locked")
    attempt("muted",dict(cfg,cues=[dict(a,gain=[[0,-140]]) if a["frame"]==25 else a for a in layers]),"silent")
    inv=[dict(a,primary=True) if a["frame"]==25 else a for a in layers]
    inv.append(dict(layers[3],role="invert",file="negative.wav",primary=False))
    attempt("null",dict(cfg,cues=inv,coverage=[[0,49,"diagnostic",[s["role"] for s in inv]]]),"cancel")
    # Nonuniform neighboring display times. Test the same primary timing routine used for render.
    a=v.audio(out/"positive.wav",.2)
    pts=np.array([.984,.992,1.,1.040])
    at=round(.986*v.R)-2304
    b=np.zeros_like(m)
    v.place(b,a,at)
    try:
        v.primary_checks({2:(at,a,"attack","vfr")},pts,b,b,np.ones(len(b)),np.ones(len(b)),False,[],b)
    except ValueError as e:
        v.require("offset" in str(e),"Unexpected VFR error")
    else:
        raise ValueError("Early VFR cue passed")
    v.require(v.profile({"platform":"X"})["aac_target_kbps"]!=v.profile({"platform":"YouTube"})["aac_target_kbps"],
              "Platform defaults not selected")
    print("OK: local probes only. No visual or listening approval.")


if __name__=="__main__":
    if len(sys.argv)!=2:
        sys.exit("Usage: python -B check.py NEW_TEST_FOLDER")
    main(Path(sys.argv[1]))
