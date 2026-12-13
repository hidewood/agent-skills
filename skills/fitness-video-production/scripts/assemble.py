"""Compile a reviewed gesture and narration into an offline interactive motion study."""
from pathlib import Path
import argparse
import base64
import json
import os
import subprocess
import tempfile
import numpy as np
from studio import load,save,decision,digest

RATE=48000
SPF=1600
ROOT=Path(__file__).resolve().parent
def ff(argv,inp=None):
    return subprocess.run(['ffmpeg','-nostdin','-v','error',*map(str,argv)],input=inp,
                          stdout=subprocess.PIPE,check=True).stdout


def read_audio(p):
    return np.frombuffer(ff(['-i',p,'-ar',RATE,'-ac',1,'-f','f32le','-']),'<f4').copy()


def voice(wave):
    # Trim padding, keep plosive margins and shorten long internal digital pauses.
    on=np.flatnonzero(abs(wave)>.04*max(abs(wave)))
    if not len(on):
        raise ValueError('Empty recording')
    x=wave[max(0,on[0]-2600):on[-1]+3000].copy()
    voiced=np.flatnonzero(abs(x)>max(abs(x))*.018)
    gaps=np.flatnonzero(np.diff(voiced)>RATE*.39)
    keep=np.ones(len(x),dtype=bool)
    for i in gaps:
        a,b=voiced[i]+5760,voiced[i+1]-5760
        x[a-240:a]*=np.linspace(1,0,240)
        x[b:b+240]*=np.linspace(0,1,240)
        keep[a:b]=False
    return x[keep]


def trim(wave,frames):
    x=voice(wave)
    ratio=max(1,len(x)/(frames*SPF-240))
    if ratio>1.12:
        raise ValueError(f'Phrase needs a longer slot ({ratio:.3f})')
    if ratio>1:
        x=np.frombuffer(ff(['-f','f32le','-ar',RATE,'-ac',1,'-i','-','-af',f'atempo={ratio}',
                            '-f','f32le','-'],x.tobytes()),'<f4').copy()
    return x[:SPF*frames],ratio


def music(size,events):
    """Original 100 bpm soft keys, bass and a quiet backbeat."""
    music=np.zeros(size,dtype='f')
    def pluck(start,hz,amp,duration,decay):
        a=int(start*RATE)
        if a>=size:return
        n=min(size-a,int(duration*RATE))
        t=np.arange(n)/RATE
        tail=np.minimum(1,(n-np.arange(n))/(RATE*.04))
        y=(np.sin(2*np.pi*hz*t)+.16*np.sin(4*np.pi*hz*t))*(1-np.exp(-t*120))*np.exp(-decay*t)
        music[a:a+n]+=amp*y*tail
    rng=np.random.default_rng(45)
    for beat in range(1+int(size/RATE/.6)):
        t=beat*.6
        notes=[(55,62,69,71),(52,59,66,67),(48,55,62,64),(50,57,60,66)][(beat//4)%4]
        if not beat%4:
            for j,note in enumerate(notes):
                pluck(t+j*.028,440*2**((note-69)/12),.022,2.4,1.65)
        if beat%2==0:
            pluck(t,440*2**((notes[0]-81)/12),.038,1.1,3)
            pluck(t,62,.047,.3,15)
        else:
            a=int((t+.005)*RATE)
            n=min(size-a,4500)
            if n>0:music[a:a+n]+=rng.normal(0,.013,n)*np.exp(-np.arange(n)/900)
        if beat%4 in (1,2):
            pluck(t+.30,440*2**((notes[2+beat%2]-57)/12),.009,.55,6)
    music[-RATE:]*=np.linspace(1,0,RATE)
    for ev in events:
        if ev['mode'] in ('turn','sync','locate','split','test','answer'):
            a=ev['start']/30
            pluck(a,720,.05,.25,18)
            if ev['mode'] in ('turn','answer'):pluck(a+.06,1080,.038,.38,10)
    return music


def levels(x):
    blocks=x[:len(x)//960*960].reshape(-1,960)
    rms=np.sqrt(np.mean(blocks*blocks,axis=1))
    if not len(rms) or max(rms)<.001:raise ValueError('Silent audio slot')
    return np.sqrt(np.mean(rms[rms>max(rms)*.09]**2))


def write_audio(folder,speech,events):
    bed=music(len(speech),events)
    env=np.max(abs(speech).reshape(-1,SPF),axis=1)>.012
    duck=np.convolve(np.maximum.reduce([np.roll(env,i) for i in range(-3,7)]),np.ones(9)/9,mode='same')
    bed*=np.repeat(1-.46*duck,SPF)
    for filename,arr in [('voice.wav',speech),('music.wav',bed)]:
        ff(['-f','f32le','-ar',RATE,'-ac',1,'-i','-','-c:a','pcm_f32le',folder/filename],arr.astype('<f4').tobytes())
    ff(['-i',folder/'voice.wav','-i',folder/'music.wav','-filter_complex',
        '[0:a][1:a]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.8:LRA=9,aresample=48000,apad',
        '-t',f'{len(speech)/RATE:.8f}','-ac','2','-ar',RATE,'-c:a','aac','-b:a','192k',folder/'master.m4a'])


def moment(points,turn):
    lo=hi=turn
    while lo and points[lo-1] and points[lo-1][1]>=points[turn][1]-4:lo-=1
    while hi+1<len(points) and points[hi+1] and points[hi+1][1]>=points[turn][1]-4:hi+=1
    return lo,hi


def compile_doc(plan,base,folder):
    def asset(k):return (base/plan[k]).resolve()
    take=asset('take')
    trace,ev=load(asset('track')),load(asset('evidence'))
    if trace['source_sha256']!=digest(take) or (trace['width'],trace['height'])!=(480,852) or trace['start']!=0:
        raise ValueError('Use a matching 480x852 take starting at frame 0')
    selected=decision(trace,ev['windows'],ev['quotes'],ev['anchor'],load(asset('choice')) if plan.get('choice') else None)
    if trace.get('indices')!=[11,12]:
        raise ValueError("This review template requires both shoulder points")
    expected=['open','watch','intro','sync','slow','locate','down','turn','split','pair','limit','hide','prompt','test','answer']
    if [s['mode'] for s in plan['chapters']]!=expected:
        raise ValueError("Check review chapter order")
    if plan.get('title')!='转体卷腹' and any(not s.get('heading') for s in plan['chapters']):
        raise ValueError("A new topic needs reviewed headings instead of the sample copy")
    chosen=selected['motion']['windows'][selected['selected'][0]]
    turn=chosen['turn']
    lo,hi=moment(trace['points'],turn)
    items=load(asset('speech'))['items']
    frames=sum(c['duration'] for c in plan['chapters'])
    speech=np.zeros(frames*SPF,dtype='f')
    captions=[]
    events=[]
    frame_map=[]
    audit=[]
    original=read_audio(take)
    for scene in plan['chapters']:
        mode=scene['mode']
        n=scene['duration']
        start=len(frame_map)
        begin=turn if mode in ('turn','answer','pair') else scene['start']
        if mode=='test' and (begin!=chosen['start'] or begin+n!=chosen['end']):
            raise ValueError('Test range must match verified motion')
        timing=[begin+int(max(0,k-scene['hold'])*scene['speed']) for k in range(n)]
        if min(timing)<0 or max(timing)>=len(trace['points']):
            raise ValueError('Source cut outside analysis')
        frame_map.extend(timing)
        positions=[]
        for k,f in enumerate(timing):
            p=trace['points'][f]
            if not p or not 0<=p[1]<624:raise ValueError('Occlusion or crop issue; inspect before export')
            positions.append([start+k,*p[:2]])
        feature=dict(start=start,end=start+n,kind='ring',radius=24,keys=positions,
                     **{k:scene[k] for k in ['label','note','tip','mode']})
        if 'heading' in scene:
            heading=scene['heading']
            if len(heading)!=3 or heading[0] not in range(5) or not all(isinstance(t,str) and t for t in heading[1:]):
                raise ValueError('Heading expects a chapter number and two lines')
            feature['heading']=heading
        if mode not in ('locate','down','turn','limit','answer','open'):
            feature['hide']=[[start,start+n]]
        if mode=='test':
            feature['window']=[start+lo-begin,start+hi-begin]
            feature['target']=start+turn-begin
        events.append(feature)
        line=scene['line']
        if line==-2:continue
        if line==-1:
            if scene['speed']!=1 or scene['hold']!=0:raise ValueError('Source speech must be synchronous')
            if ev.get('quote_frames',{}).get(str(selected['selected'][1]))!=[begin,begin+n]:
                raise ValueError('Source speech does not match the reviewed clip bounds')
            x=original[begin*SPF:(begin+n)*SPF].copy()
            at=start
            text=ev['quotes'][str(selected['selected'][1])]
            ratio=1
        else:
            data=items[line]
            text=data['text'].rstrip('。')
            at=start+scene['delay']
            x,ratio=trim(read_audio(asset('speech').parent/data['file']),n-scene['delay']-2)
        fade=min(450,len(x)//4)
        x[:fade]*=np.linspace(0,1,fade)
        x[-fade:]*=np.linspace(1,0,fade)
        x*=.132/levels(x)
        speech[at*SPF:at*SPF+len(x)]=x
        end=min(start+n,at+int(np.ceil(len(x)/SPF))+2)
        parts=scene.get('parts')
        if parts:
            if ''.join(parts).replace('，','').replace('。','')!=text.replace('，','').replace('。',''):
                raise ValueError("Subtitle change")
            offset=at
            for j,part in enumerate(parts):
                t=end if j==len(parts)-1 else at+int((end-at)*sum(map(len,parts[:j+1]))/sum(map(len,parts)))
                captions.append([offset,t,part.strip('，。')])
                offset=t
        else: captions.append([at,end,text])
        audit.append(dict(mode=mode,role='source' if line==-1 else 'narrator',start=at,end=end,
                          speed=round(ratio,3),text=text))
    save(folder/'evidence.json',dict(selected=selected,turn_window=[lo,hi],audio=audit,
                                      frame_map=frame_map,source_sha256=trace['source_sha256']))
    write_audio(folder,speech,events)
    # Decode only source windows actually referenced. No frame synthesis.
    buf=ff(['-i',take,'-an','-vf','crop=480:624:0:0','-frames:v',max(frame_map)+1,
            '-pix_fmt','yuv420p','-f','rawvideo','-'])
    block=480*624*3//2
    if len(buf)!=block*(max(frame_map)+1):raise ValueError('Frame count mismatch')
    cmd=['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s','480x624','-r','30',
         '-i','-','-i',str(folder/'master.m4a'),'-c:v','libx264','-preset','veryfast','-crf','14',
         '-c:a','copy','-movflags','+faststart',str(folder/'base.mp4')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for f in frame_map:
            proc.stdin.write(buf[f*block:(f+1)*block])
        proc.stdin.close()
        if proc.wait():raise RuntimeError('Video encoding failed')
    def still(f):
        b=ff(['-ss',f'{f/30:.8f}','-i',take,'-vf','crop=480:624:0:0','-frames:v',1,'-q:v','2','-f','mjpeg','-'])
        return dict(url='data:image/jpeg;base64,'+base64.b64encode(b).decode(),point=trace['points'][f][:2])
    energy=np.sqrt(np.mean(speech.reshape(-1,SPF)**2,axis=1))
    envelope=np.rint(100*np.minimum(1,energy/max(1e-6,np.percentile(energy,96)))).astype(int).tolist()
    return dict(version=1,title=plan['title'],width=480,height=624,fps=30,frames=frames,
          crops=dict(wide=[0,235,480,360],tall=[0,130,480,490]),events=events,captions=captions,
          study=dict(series=plan['series'],episode=plan['episode'],credit=plan['credit'],envelope=envelope,
                     stills=[still(chosen['start']),still(turn)],trace=[p[:2] for p in
                       trace['points'][chosen['start']:chosen['end']]],turn=turn-chosen['start'],
                       window=[lo-chosen['start'],hi-chosen['start']]))


def main():
    from lesson import check
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    if args.out.exists():raise FileExistsError('Choose a new output folder')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as stage:
        folder=Path(stage)/'build'
        folder.mkdir()
        doc=compile_doc(load(args.plan),args.plan.resolve().parent,folder)
        check(doc)
        save(folder/'marks.json',doc)
        folder.rename(args.out)
    print(json.dumps(dict(frames=doc['frames'],events=len(doc['events']),api_calls=0)))


if __name__=='__main__':
    main()
