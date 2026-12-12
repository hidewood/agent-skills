"""Align narrator WAVs to a locked timeline and retain source quotes and the music/FX bed."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

RATE = 48000


def pcm(path, channels):
    raw = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(path),"-ar",str(RATE),
                                   "-ac",str(channels),"-f","f32le","-"])
    return np.frombuffer(raw,"<f4").reshape(-1,channels)


def compact(wave):
    # Remove padding and shorten internal digital silence, leaving short breaths.
    active = np.flatnonzero(abs(wave)>max(.003,abs(wave).max()*.014))
    if not len(active):
        raise ValueError("No speech")
    wave = wave[max(0,active[0]-240):active[-1]+480]
    silence = np.flatnonzero(abs(wave)>.004)
    keep = np.ones(len(wave),dtype=bool)
    for a,b in zip(silence[:-1],silence[1:]):
        if b-a > RATE*.16:
            keep[a+3000:b-3000] = False
    return wave[keep]


def fit(wave, count, maximum):
    x = compact(wave)
    speed = max(1,len(x)/(count-240))
    if speed > maximum:
        return None,speed
    if speed>1:
        raw = subprocess.run(["ffmpeg","-v","error","-f","f32le","-ar","48000","-ac","1","-i","-",
                            "-af",f"atempo={speed:.7f}","-f","f32le","-"],
                            input=x.astype("<f4").tobytes(),stdout=subprocess.PIPE,check=True).stdout
        x=np.frombuffer(raw,"<f4").copy()
    if len(x)>count:
        # Interpolate only at most one frame of residual rounding after atempo.
        if len(x)-count > 1600:
            return None,speed
        x=np.interp(np.linspace(0,len(x)-1,count),np.arange(len(x)),x)
    rms=np.sqrt(np.mean(x[x*x>1e-5]**2))
    if not np.isfinite(rms) or rms<=0:
        raise ValueError("Empty speech after alignment")
    x *= min(.145/rms,.91/abs(x).max())
    fade=np.linspace(0,1,min(160,len(x)//2))
    x[:len(fade)] *= fade
    x[-len(fade):] *= fade[::-1]
    return x,speed


def mix(jobfile, linesfile, output, maximum):
    job=json.loads(jobfile.read_text("utf-8-sig"))
    lines=json.loads(linesfile.read_text("utf-8-sig"))
    if job["fps"]!=30 or lines["fps"]!=30 or job["sampleRate"]!=RATE:
        raise ValueError("30 fps / 48 kHz required")
    count=job["frames"]*1600
    roles=job["segments"]
    inputs=job["existingAudio"]
    dialogue=pcm(jobfile.parent/inputs["dialogue"],1).ravel()
    music=pcm(jobfile.parent/inputs["bed"],2)
    if len(dialogue)!=count or len(music)!=count:
        raise ValueError("Stems must match the exact sample count")
    voice=np.zeros(count,np.float32)
    rows=iter(lines["items"])
    report=[]
    cursor=0
    for slot in roles:
        a,b=slot["startFrame"],slot["endFrame"]
        if not cursor==a<b<=job["frames"]:
            raise ValueError("Invalid timeline order")
        cursor=b
        if slot["role"]=="source":
            voice[a*1600:b*1600]=dialogue[a*1600:b*1600]
            continue
        if slot["role"]!="narrator" or not slot["captions"]:
            raise ValueError("Missing narrator captions")
        last=a
        for lo,hi,text in slot["captions"]:
            row=next(rows,None)
            if not last<=lo<hi<=b or not row or [row["start"],row["end"],row["text"]]!=[lo,hi,text]:
                raise ValueError(f"Mismatch at frame {lo}")
            last=hi
            x,speed=fit(pcm(linesfile.parent/row["file"],1).ravel(),(hi-lo)*1600,maximum)
            report.append(dict(frame=lo,tempo=round(speed,4),ok=x is not None))
            if x is not None:
                voice[lo*1600:lo*1600+len(x)]=x
    if cursor!=job["frames"] or next(rows,None) is not None:
        raise ValueError("Incomplete timeline or excess lines")
    failed=[row for row in report if not row["ok"]]
    if failed:
        raise ValueError(f"Retake phrases before mixing: {failed}")
    level=np.sqrt((voice.reshape(-1,1600)**2).mean(axis=1))
    envelope=[]
    smooth=0
    for amplitude in level:
        target=min(1,amplitude/.065)
        smooth+=(target-smooth)*(.65 if target>smooth else .10)
        envelope.append(smooth)
    gain=np.interp(np.arange(count),(np.arange(len(level))+.5)*1600,envelope)
    pre=voice[:,None]+music*10**(-5*gain[:,None]/20)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        stage=Path(scratch)/"mix"
        stage.mkdir()
        subprocess.run(["ffmpeg","-v","error","-f","f32le","-ar","48000","-ac","2","-i","-",
                     "-af",f"loudnorm=I=-16:TP=-1.8:LRA=8,aresample=48000,apad,atrim=end_sample={count}",
                     "-c:a","pcm_s24le",str(stage/"master.wav")],input=pre.astype("<f4").tobytes(),check=True)
        if len(pcm(stage/"master.wav",2))!=count:
            raise ValueError("Master length mismatch")
        (stage/"alignment.json").write_text(json.dumps(report,indent=2),"utf8")
        stage.rename(output)
    print(json.dumps(dict(lines=len(report),samples=count,peakTempo=max(r["tempo"] for r in report))))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job",type=Path)
    parser.add_argument("lines",type=Path)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--max-speed",type=float,default=1.15)
    opts=parser.parse_args()
    mix(opts.job,opts.lines,opts.directory,opts.max_speed)
