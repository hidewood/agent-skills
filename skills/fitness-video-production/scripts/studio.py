"""Offline motion review. Only pass a small choice card to a text model when needed."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

FPS=30


def load(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def save(path,obj):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2)


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def track(video,model,start,count,indices=(11,12),threshold=.72):
    """Detect one subject in a preselected, single-take 30 fps recording."""
    import cv2
    import mediapipe as mp
    cap=cv2.VideoCapture(str(video))
    if not cap.isOpened() or abs(cap.get(cv2.CAP_PROP_FPS)-FPS)>.001:
        raise ValueError('Prepare a constant 30 fps input')
    if start<0 or count<1 or count>5400:
        raise ValueError('Invalid analysis window')
    cap.set(cv2.CAP_PROP_POS_FRAMES,start)
    w,h=map(int,[cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)])
    raw=[]
    options=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(
        model_asset_path=str(model.resolve())),running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=1)
    try:
        with mp.tasks.vision.PoseLandmarker.create_from_options(options) as pose:
            for f in range(count):
                ok,img=cap.read()
                if not ok:
                    raise ValueError('Truncated clip')
                image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(img,cv2.COLOR_BGR2RGB))
                res=pose.detect_for_video(image,round(f*1000/FPS))
                if not res.pose_landmarks:
                    raw.append(None)
                    continue
                points=[res.pose_landmarks[0][i] for i in indices]
                score=min(min(pt.visibility,pt.presence) for pt in points)
                if score<threshold or any(not (0<=p.x<1 and 0<=p.y<1) for p in points):
                    raw.append(None)
                    continue
                raw.append([sum(p.x*w for p in points)/len(points),
                            sum(p.y*h for p in points)/len(points),score])
    finally:
        cap.release()
    filtered=smooth(raw)
    return dict(version=1,start=start,count=count,fps=FPS,width=w,height=h,indices=indices,
                visible=sum(x is not None for x in raw),threshold=threshold,
                model_sha256=digest(model),source_sha256=digest(video),points=filtered)


def smooth(track):
    result=[]
    for i,p in enumerate(track):
        if not p:
            result.append(None)
            continue
        near=[s for s in track[max(0,i-2):i+3] if s]
        result.append([round(.7*median(a[j] for a in near)+.3*p[j],2) for j in (0,1)]+[round(p[2],4)])
    return result


def analyse(trace,a,b):
    if not 0<=a<b<=len(trace['points']):
        raise ValueError("Invalid frame range")
    points=trace['points'][a:b]
    if any(p is None for p in points):
        return {'start':a,'end':b,'state':'occluded'}
    ys=[p[1] for p in points]
    peak=max(ys)
    turn=ys.index(peak)
    amplitude=min(peak-ys[0],peak-ys[-1])
    complete=(3<=turn<len(ys)-3 and amplitude>=trace['height']*.035)
    return dict(start=a,end=b,state='return' if complete else 'partial',turn=a+turn,
                amplitude=round(amplitude,2),confidence=min(p[2] for p in points))


def choose(trace,windows):
    results={k:analyse(trace,*span) for k,span in windows.items()}
    valid=[key for key,data in results.items() if data['state']=='return']
    if not valid:
        raise ValueError('No complete visible motion; review the cut manually')
    return {'choice':max(valid,key=lambda k:results[k]['amplitude']),'windows':results}


def decision(trace,windows,quotes,anchor,candidate=None):
    """Never allow arbitrary model text, timing, or unsupported claims into a caption."""
    motion=choose(trace,windows)
    matches=[k for k,s in quotes.items() if anchor and anchor in s]
    if len(matches)!=1:
        raise ValueError('Need a unique exact quote with its qualifier')
    result=[motion['choice'],str(matches[0]),'X',anchor]
    if candidate is not None:
        if not isinstance(candidate,list) or list(map(str,candidate))!=result:
            raise ValueError('Selection differs from visible evidence or changes quotation')
    return dict(selected=result,motion=motion,checked=candidate is not None)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    cmd=sub.add_parser('track')
    cmd.add_argument('video',type=Path)
    cmd.add_argument('model',type=Path)
    cmd.add_argument('out',type=Path)
    cmd.add_argument('--start',type=int,required=True)
    cmd.add_argument('--frames',type=int,required=True)
    cmd.add_argument('--point',choices=('shoulders','elbows','hips','wrists'),default='shoulders')
    cmd=sub.add_parser('check')
    cmd.add_argument('track')
    cmd.add_argument('evidence')
    cmd.add_argument('--answer')
    args=parser.parse_args()
    if args.command=='track':
        ids={'shoulders':(11,12),'elbows':(13,14),'hips':(23,24),'wrists':(15,16)}
        data=track(args.video,args.model,args.start,args.frames,ids[args.point])
        save(args.out,data)
        print(json.dumps({k:v for k,v in data.items() if k!='points'}))
    else:
        data=load(args.evidence)
        print(json.dumps(decision(load(args.track),data['windows'],data['quotes'],data['anchor'],
                                  load(args.answer) if args.answer else None),ensure_ascii=False))


if __name__=='__main__':
    main()
