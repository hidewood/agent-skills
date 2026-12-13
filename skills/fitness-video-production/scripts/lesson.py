"""Build an offline, editable video player and optional matching H.264 exports."""
import argparse
import base64
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ASSETS=HERE/'lesson'


def check(doc):
    w,h,fps,n=(doc[k] for k in ('width','height','fps','frames'))
    if not all(type(x)==int and x>0 for x in (w,h,fps,n)) or fps!=30 or doc.get("version")!=1:
        raise ValueError("Expected a v1 30 fps source")
    if not doc['events'] or not isinstance(doc['title'],str):
        raise ValueError("Need a title and events")
    for key,ratio in [('wide',840/630),('tall',720/735)]:
        x,y,cw,ch=doc['crops'][key]
        if not (0<=x<x+cw<=w and 0<=y<y+ch<=h and abs(cw/ch-ratio)<.005):
            raise ValueError("Invalid crop "+key)
    def interval(a,b,lo,hi):
        if not (type(a)==type(b)==int and lo<=a<b<=hi):
            raise ValueError("Overlapping or invalid frame range")
    end=0
    for e in doc['events']:
        interval(e['start'],e['end'],end,n)
        end=e['end']
        if (e['kind'] not in ('ring','line') or not 0<e['radius']<=min(w,h)/2
                or not e['keys'] or not all(isinstance(e[k],str) for k in ['tip','label','note'])):
            raise ValueError("Invalid event")
        last=e['start']-1
        for t,*xy in e['keys']:
            interval(t,t+1,last+1,end)
            if len(xy)!=(2 if e['kind']=='ring' else 4) or any(
                not math.isfinite(u) or not 0<=u<(w,h)[i%2] for i,u in enumerate(xy)):
                raise ValueError("Invalid marker coordinates")
            last=t
        for a,b in e.get('hide',[]):
            interval(a,b,e['start'],end)
    end=0
    for a,b,text in doc['captions']:
        interval(a,b,end,n)
        if not isinstance(text,str):
            raise ValueError("Expected caption text")
        end=b


def pack(src,doc,target):
    check(doc)
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(src)]))
    v=next(s for s in meta['streams'] if s['codec_type']=='video')
    if not any(s['codec_name']=='aac' for s in meta['streams']) or v['codec_name']!='h264':
        raise ValueError('Use H.264 + AAC in a local MP4')
    if (any(doc[x]!=v[x] for x in ['width','height']) or doc['frames']!=int(v['nb_frames'])
            or Fraction(v['avg_frame_rate'])!=30 or Fraction(v['r_frame_rate'])!=30):
        raise ValueError("Video geometry, length or frame rate does not match markers")
    # Only package a prepared local lesson clip. No remote resources.
    js=(ASSETS/'scene.js').read_text('utf8')
    if doc.get('study'):
        js=js.split("function project(")[0]+(ASSETS/'study.js').read_text('utf8')
    body=(ASSETS/'player.html').read_text('utf8')
    body=body.replace('/*SCENE*/',js).replace('/*VIDEO*/',base64.b64encode(src.read_bytes()).decode())
    body=body.replace('/*SPEC*/',json.dumps(doc,allow_nan=False).replace('<',r'\u003c'))
    target.write_text(body,'utf8')


def browser_context(engine):
    channel=os.environ.get('LESSON_BROWSER','chrome')
    return engine.chromium.launch(channel=channel if channel!='chromium' else None,
                                   headless=True,chromium_sandbox=True,
                                   args=['--disable-background-networking','--disable-sync'])


def render(folder,src,doc):
    from playwright.sync_api import sync_playwright
    from fitness import verify
    report={}
    with sync_playwright() as engine:
        browser=browser_context(engine)
        page=browser.new_page()
        page.goto((folder/'index.html').resolve().as_uri())
        page.wait_for_function("window.lessonReady === true",timeout=18000)
        if doc.get('study'):
            page.evaluate("async()=>{await Promise.all(posters.map(p=>p.decode()));window.hq=true}")
        page.evaluate("""() => {
          window.exportFrame = async n => {
            const a = new Promise(ok=>v.addEventListener('seeked',ok,{once:true}));
            v.currentTime=(n+.32)/spec.fps;
            await a;
            return ['wide','tall'].map(mode=>{
              paint(cv,v,n,mode,true);
              return cv.toDataURL('image/jpeg',.97).split(',')[1]
            })
          }
        }""")
        # Export both layouts from the same sampled frame. Copy the original AAC.
        jobs={}
        try:
            for mode in ['wide','tall']:
                args=['ffmpeg','-nostdin','-v','error','-f','image2pipe','-framerate','30','-c:v','mjpeg',
                      '-i','pipe:0','-i',str(src),'-map','0:v:0','-map','1:a:0','-c:v','libx264',
                      '-threads','4','-pix_fmt','yuv420p','-preset','veryfast','-crf','17','-c:a','copy',
                      '-movflags','+faststart',str(folder/(mode+'.mp4'))]
                jobs[mode]=subprocess.Popen(args,stdin=subprocess.PIPE)
            for n in range(doc['frames']):
                data=page.evaluate("n=>window.exportFrame(n)",n)
                for proc,encoded in zip(jobs.values(),data):
                    proc.stdin.write(base64.b64decode(encoded))
        finally:
            for p in jobs.values():
                if p.stdin:
                    p.stdin.close()
            for p in jobs.values():
                p.wait(timeout=120)
            browser.close()
        for mode,p in jobs.items():
            if p.returncode:
                raise RuntimeError("Encoder failed")
            path=folder/(mode+'.mp4')
            report[mode]=verify(path,doc['frames'],None if doc.get('study') else mode)
            if doc.get('study'):
                dims=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                    'stream=width,height','-of','csv=s=x:p=0',str(path)],text=True).strip()
                if dims!=dict(wide='1920x1080',tall='1080x1920')[mode]:
                    raise ValueError('Unexpected delivery dimensions')
                report[mode]['resolution']=dims
        source_hash=subprocess.check_output(['ffmpeg','-v','error','-i',str(src),'-map','0:a:0','-c','copy',
            '-f','hash','-hash','sha256','-'],text=True).strip()
        if any(v['audio']!=source_hash for v in report.values()):
            raise RuntimeError("Audio stream changed")
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clip',type=Path)
    parser.add_argument('markers',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--mp4',action='store_true')
    args=parser.parse_args()
    if args.out.exists():
        raise FileExistsError("Choose a fresh output directory")
    doc=json.loads(args.markers.read_text('utf-8-sig'))
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        stage=Path(tmp)/'lesson'
        stage.mkdir()
        pack(args.clip,doc,stage/'index.html')
        data={'events':len(doc['events']),'frames':doc['frames'],'exports':{}}
        if args.mp4:
            data['exports']=render(stage,args.clip,doc)
        (stage/'qa.json').write_text(json.dumps(data,indent=2),'utf8')
        stage.rename(args.out)
    print(json.dumps(data))


if __name__=='__main__':
    main()
