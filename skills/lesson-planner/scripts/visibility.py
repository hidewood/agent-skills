"""Probe an explicitly selected take. Visibility is not evidence of good technique."""
import argparse
import json
from pathlib import Path

JOINTS = dict(shoulder=(11,12), elbow=(13,14), wrist=(15,16),
              hip=(23,24), knee=(25,26), ankle=(27,28))
CUES = {'肘':'elbow','腕':'wrist','膝':'knee','踝':'ankle','髋':'hip','肩':'shoulder'}


def targets(text):
    return list(dict.fromkeys(v for k,v in CUES.items() if k in text))


def probe(path, model, start_ms, length_ms, cue, roi=(0,0,1,1), hz=6):
    import cv2
    import mediapipe as mp
    joints = targets(cue)
    if not joints or not (0 <= start_ms and 0 < length_ms <= 60000 and 1 <= hz <= 30):
        raise ValueError('Review the time range and identify the visible joint in the cue.')
    l,t,r,b = roi
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1):
        raise ValueError('Bad panel bounds')
    cap=cv2.VideoCapture(str(path))
    samples=[]
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC,start_ms)
        opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(
            model_asset_path=str(Path(model).resolve())),num_poses=2,
            running_mode=mp.tasks.vision.RunningMode.VIDEO)
        with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as pose:
            prev=-1
            while len(samples)*1000 < length_ms*hz:
                ok,img=cap.read()
                if not ok: break
                ms=round(cap.get(cv2.CAP_PROP_POS_MSEC))
                if ms <= prev: raise ValueError('Cannot read monotonic timestamps')
                prev=ms
                if ms < start_ms+round(len(samples)*1000/hz)-20: continue
                if ms >= start_ms+length_ms: break
                h,w=img.shape[:2]
                img=img[int(t*h):int(b*h),int(l*w):int(r*w)]
                img=cv2.resize(img,None,fx=640/max(img.shape),fy=640/max(img.shape))
                res=pose.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                    data=cv2.cvtColor(img,cv2.COLOR_BGR2RGB)),ms)
                xy,world={},{}
                if len(res.pose_landmarks)==1:
                    for pair in JOINTS.values():
                        for j in pair:
                            q=res.pose_landmarks[0][j]
                            if min(q.visibility,q.presence)<.72 or not (0<=q.x<=1 and 0<=q.y<=1): continue
                            xy[str(j)]=[round(l+q.x*(r-l),4),round(t+q.y*(b-t),4)]
                            a=res.pose_world_landmarks[0][j]
                            world[str(j)]=[round(n,4) for n in [a.x,a.y,a.z]]
                samples.append(dict(ms=ms,xy=xy,world=world,people=len(res.pose_landmarks)))
    finally:
        cap.release()
    n=(length_ms*hz+999)//1000
    scores=[sum(all(str(JOINTS[j][side]) in a['xy'] for j in joints) for a in samples)
            for side in (0,1)]
    side=int(scores[1]>scores[0])
    return dict(joints=joints,indices=[JOINTS[j][side] for j in joints],roi=roi,
                expected=n,visible=max(scores),coverage=round(max(scores)/n,3),
                status='review' if max(scores)==n else 'hold',samples=samples)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video')
    p.add_argument('model')
    p.add_argument('start_ms',type=int)
    p.add_argument('length_ms',type=int)
    p.add_argument('cue')
    p.add_argument('--roi',nargs=4,type=float,default=(0,0,1,1))
    a=p.parse_args()
    print(json.dumps(probe(a.video,a.model,a.start_ms,a.length_ms,a.cue,a.roi)))
