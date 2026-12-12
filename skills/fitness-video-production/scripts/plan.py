"""Compile a blind test from a video, ASR candidates, PP-OCR and Pose Landmarker."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import cv2
import mediapipe as mp
import numpy as np
import onnxruntime as ort


# Display prompts describe where to look. A term must occur both on screen
# and in the nearby transcript before it may trigger a prompt.
TERMS = {
    "骨盆": ("看骨盆的位置", "trunk"), "肋骨": ("看肋骨的位置", "trunk"),
    "卷腹": ("看躯干怎样卷起", "trunk"), "腹直肌": ("观察腹部", "trunk"),
    "腹肌": ("观察腹部", "trunk"), "腰椎": ("看腰部位置", "trunk"),
    "呼气": ("听呼气的时机", "trunk"), "吐气": ("听吐气的时机", "trunk"),
    "吸气": ("听吸气的时机", "trunk"), "呼吸": ("留意呼吸节奏", "trunk"),
    "膝盖": ("看膝的位置", "leg"), "大腿": ("观察大腿", "leg"),
    "小腿": ("观察小腿", "leg"), "抬腿": ("看腿抬起的过程", "leg"),
    "下肢": ("观察下肢位置", "leg"), "手臂": ("看手臂位置", "arm"),
    "手肘": ("看手肘位置", "arm"), "收缩": ("观察收缩过程", "trunk"),
    "收紧": ("留意收紧的位置", "trunk"), "抬起": ("观察抬起的过程", "body"),
    "上半身": ("看上半身的位置", "trunk"), "躯干": ("看躯干的位置", "trunk"),
    "胸椎": ("观察上背部", "trunk"), "胸腔": ("观察胸廓", "trunk"),
}
GROUPS = {"trunk":[11,12,23,24],"leg":[23,24,25,26,27,28],
          "arm":[11,12,13,14,15,16],"body":[11,12,23,24,25,26]}


def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf-8")


def select(candidates):
    # Prefer complete grammatical boundaries. Candidate ranking breaks ties.
    ranked=[]
    for index,p in enumerate(candidates):
        for i in range(min(3,len(p))):
            for j in range(max(i,len(p)-3),len(p)):
                spans=p[i:j+1]
                dur=(spans[-1]["end_ms"]-spans[0]["start_ms"])/1000
                if not 30<=dur<=43:
                    continue
                start,end=spans[0]["text"],spans[-1]["text"].rstrip("。?!！，,？")
                text="".join(s["text"] for s in spans)
                score = sum(min(text.count(k),2) for k in TERMS)
                score -= 3*bool(re.search(r"(这个|就是|然后|因为|所以|一个|如果|我们|我的|它的|呢是|和|去)$",end))
                score -= 2*bool(re.match(r"^(然而|还有就是|对不对|或者说|所以说)",start))
                ranked.append((score-.06*abs(dur-36)-index*.01,spans))
    if not ranked:
        raise ValueError("没有满足时长的连续段")
    return max(ranked,key=lambda pair:pair[0])[1]


def decode(path,start,n,w,h):
    cmd=["ffmpeg","-v","error","-ss",f"{start/30:.9f}","-i",str(path),"-an",
         "-vf","fps=30:start_time=0","-frames:v",str(n),"-pix_fmt","bgr24","-f","rawvideo","-"]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as p:
        for i in range(n):
            data=p.stdout.read(w*h*3)
            if len(data)!=w*h*3:
                raise ValueError(f"源片在第 {i} 帧提前结束")
            yield np.frombuffer(data,np.uint8).reshape(h,w,3)
        if p.wait():
            raise RuntimeError("解码失败")


def sample(path,start,n,w,h,model):
    opts=mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model.resolve())),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1)
    strips=[]
    poses=[]
    y0,y1=round(h*.56),round(h*.93)
    with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as pose:
        for i,im in enumerate(decode(path,start,n,w,h)):
            strips.append(im[y0:y1].copy())
            if i%6:
                continue
            rgb=cv2.cvtColor(im,cv2.COLOR_BGR2RGB)
            res=pose.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),round(i*1000/30))
            pts=[[round(v.x,4),round(v.y,4),round(min(v.visibility,v.presence),3)]
                 for v in res.pose_landmarks[0]] if res.pose_landmarks else []
            poses.append(dict(frame=i,landmarks=pts))
    return strips,poses,y0


def yellow(im):
    hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv,(12,125,125),(43,255,255))


def read_text(rec,alphabet,image):
    h,w=image.shape[:2]
    rw=max(12,round(w*48/h))
    im=cv2.resize(image,(rw,48)).astype("float32")/127.5-1
    x=np.zeros((1,3,48,max(320,rw)),np.float32)
    x[0,:,:,:rw]=im.transpose(2,0,1)
    logits=rec.run(None,{rec.get_inputs()[0].name:x})[0][0]
    chars=[]; probs=[]; prev=-1
    for row in logits:
        idx=int(row.argmax())
        if idx and idx!=prev:
            chars.append(alphabet[idx]); probs.append(float(row[idx]))
        prev=idx
    return "".join(chars), round(float(np.mean(probs)),3) if probs else 0


def scan_captions(strips,y0,height,rec_model):
    opts=ort.SessionOptions(); opts.intra_op_num_threads=2
    rec=ort.InferenceSession(str(rec_model),sess_options=opts,providers=["CPUExecutionProvider"])
    chars=[""]+rec.get_modelmeta().custom_metadata_map["character"].splitlines()+[" "]
    # Burned yellow text in this source family. Aggregate row density using
    # many frames so short glimpses of clothing or gym equipment carry less weight.
    densities=[np.count_nonzero(yellow(s),axis=1) for s in strips[::9]]
    center=int(np.argmax(np.convolve(np.median(densities,axis=0),np.ones(7),mode="same")))
    half=max(12,int(height*.023))
    top=max(0,center-half); bot=min(strips[0].shape[0],center+half+1)
    regions=[s[top:bot] for s in strips]
    masks=[yellow(s)>0 for s in regions]
    edges=[0]
    for i in range(1,len(masks)):
        a,b=masks[i-1:i+1]
        if np.count_nonzero(a^b)>max(90,.38*np.count_nonzero(a|b)):
            edges.append(i)
    edges.append(len(masks))
    cues=[]
    for a,b in zip(edges,edges[1:]):
        if b-a<4:
            continue
        mid=(a+b)//2
        ys,xs=np.where(masks[mid])
        if len(xs)<110:
            continue
        # Discard isolated yellow specks outside the central subtitle line.
        xx=np.where(masks[mid].sum(axis=0)>=2)[0]
        if not len(xx):
            continue
        blocks=np.split(xx,np.where(np.diff(xx)>18)[0]+1)
        block=max(blocks,key=len)
        l,r=int(block[0]),int(block[-1])
        ys,_=np.where(masks[mid][:,l:r+1])
        crop=regions[mid][max(0,int(ys.min())-3):int(ys.max())+4,max(0,l-4):r+5]
        text,conf=read_text(rec,chars,crop)
        if text:
            cues.append(dict(start=a,end=b,text=text,confidence=conf))
    return cues,[(y0+top)/height,(y0+bot)/height]


def observation(caption,near):
    # Pick a complete directional or negative phrase before a generic body
    # part. Preserve negation by copying its wording from the visible caption.
    for pattern in (r"(?:不需要|不要|不用|别)(?:下到|放到|抬到|降到|伸到)(?:最)?[底顶头]",
                    r"(?:往|向)[左右](?:侧|边)?(?:旋转|转动|转)",
                    r"[左右]侧的腹(?:外|内)(?:斜肌?)?"):
        m=re.search(pattern,caption)
        if not m:
            continue
        if re.search(r"(?:不|别|避免|不能|不要|不用|不需要).{0,3}$",caption[:m.start()]):
            continue
        phrase=m[0]
        for row in near:
            if phrase not in row["text"]:
                continue
            if not phrase.startswith(("不","别")) and re.search(
                    r"(?:不|别|避免|不能|不要|不用|不需要).{0,3}$",row["text"].split(phrase,1)[0]):
                continue
            label=phrase if "的腹" not in phrase else f"观察{phrase[:2]}腹部"
            return phrase,row,label,"trunk",True
    if re.search(r"好像|不是说|不要|不需要|不用|避免|不能",caption):
        return None
    for term,(label,group) in TERMS.items():
        for row in near:
            if term in caption and term in row["text"]:
                return term,row,label,group,False
    return None


def events(cues,spans,start):
    found=[]; last=-400; last_term=""
    for c in cues:
        if c["confidence"]<.80:
            continue
        ms=(start+c["start"])*1000/30
        near=[r for r in spans if r["start_ms"]-1000<=ms<=r["end_ms"]+1000]
        choice=observation(c["text"],near)
        if not choice:
            continue
        term,row,label,group,priority=choice
        if c["start"]-last<(24 if priority else 66) or (term==last_term and c["start"]-last<180):
            continue
        found.append(dict(frame=c["start"],end=c["end"],word=term,asr=row["id"],
                          ocr=c["text"],confidence=c["confidence"],label=label,group=group))
        last=c["start"]; last_term=term
    return found


def pose_box(poses,a,b,group,subtitle_y,aspect):
    frames=[p for p in poses if a<=p["frame"]<b]
    boxes=[]
    for p in frames:
        if not p["landmarks"]: continue
        # Both sides or one complete shoulder-to-hip / hip-to-ankle chain.
        g=GROUPS[group]
        sides=[[p["landmarks"][i] for i in g[side::2]] for side in (0,1)]
        points=[v for side in sides if all(v[2]>=.55 for v in side) for v in side]
        if not points:continue
        coords=np.array(points)[:,:2]
        boxes.append([*coords.min(axis=0),*coords.max(axis=0)])
    if not frames or len(boxes)<len(frames)*.8:
        return None
    arr=np.array(boxes)
    l,t=arr[:,:2].min(0);r,bottom=arr[:,2:].max(0)
    if l<0 or t<0 or r>1 or bottom>subtitle_y-.01:
        return None
    cx=(l+r)/2;cy=(t+bottom)/2
    width=min(1,max(.46,(r-l)+.21))
    height=min(subtitle_y,max(.22,(bottom-t)+.12))
    width=min(1,max(width,height*1.45/aspect))
    x=np.clip(cx-width/2,0,1-width);y=np.clip(cy-height/2,0,subtitle_y-height)
    return [round(float(v),5) for v in (x,y,width,height)]


def compile_doc(args,start,n,spans,poses,cues,band,w,h):
    ev=events(cues,spans,start)
    if not ev:
        raise ValueError("没有ASR与源字幕共同支持的动作词，请复核")
    trig=next((p["frame"] for p in ev if p["frame"]>=45),None)
    # 100 BPM at 30 fps = 18 frames per beat. Slip the music so an actual
    # semantic cue meets a beat, without moving the speaker or changing speed.
    offset=round(((-trig)%18)*1e6/30) if trig is not None else 0
    base=args.audio.resolve()
    doc=dict(fps=30,sampleRate=48000,title=args.title,profiles={"wide":[1280,720],"tall":[720,1280]},
             assets={"source":str(args.source.resolve()),"bed":str(base/"bed.wav"),
                     "tap":str(base/"tap.wav")},
             bgm={"asset":"bed","inOffsetUs":offset,"gainDb":-14,"bpm":100}, evidence={},shots=[])
    evidence=doc["evidence"]
    cuts=sorted({0,n,*[v["frame"] for v in ev]})
    for i,(a,b) in enumerate(zip(cuts,cuts[1:])):
        p=next((v for v in ev if v["frame"]==a),None)
        sid=f"source-{i}"
        evidence[sid]={"firstSourceFrame":start+a,"endSourceFrame":start+b,"fps":30,
                       "asrIds":[r["id"] for r in spans if r["start_ms"]<(start+b)*1000/30 and r["end_ms"]>(start+a)*1000/30]}
        source_us=round((start+a)*1e6/30)
        shot=dict(id=f"s{i+1}",source="source",inOffsetUs=source_us,startFrame=a,durationFrames=b-a,
                  voice={"source":"source","inOffsetUs":source_us,"mode":"sync"},transition="cut",
                  evidenceIds=[sid],burnedCaptionBand=band,captionMode="source",overlays=[],captions=[],sfx=[])
        if p:
            eid=f"cue-{a}"; evidence[eid]=p;shot["evidenceIds"].append(eid)
            active=min(b-a,max(60,p["end"]-a+24),150)
            shot["overlays"].append(dict(kind="point",**{"from":0,"to":active},text=p["label"],evidenceId=eid))
            box=pose_box(poses,a,a+active,p["group"],band[0],w/h)
            if box:
                pid=f"pose-{a}"
                evidence[pid]={"target":p["group"],"sampleFrames":[q["frame"] for q in poses if a<=q["frame"]<a+active],
                               "cropXYWH":box}
                shot["overlays"].append(dict(kind="detail",**{"from":0,"to":active},cropXYWH=box,evidenceId=pid))
            if a==trig:
                evidence["beat"]={"semanticCue":eid,"outputFrame":a,"bedOffsetUs":offset,"bpm":100}
                shot["sfx"].append(dict(atFrame=0,asset="tap",gainDb=-15,evidenceId="beat"))
        doc["shots"].append(shot)
    # Keep a readable panel between short action cues. Repeated cues highlight the
    # same observation, even when they refer to different source timestamps.
    labels = list(dict.fromkeys(item["label"] for item in ev))
    for shot in doc["shots"]:
        points = [x for x in shot["overlays"] if x["kind"] == "point"]
        if not points:
            continue
        active = labels.index(points[0]["text"])
        offset = max(0,active-3)
        shot["guide"] = dict(title="观察要点", steps=labels[offset:offset+4],active=active-offset)
        shot["overlays"].remove(points[0])
    return doc,ev


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("candidates","source","rec_model","pose_model","audio","out"):
        p.add_argument(key,type=Path)
    p.add_argument("--title",default="动作示范")
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if (args.out/"shotlist.json").exists():
        raise FileExistsError("计划已锁定。复跑请使用新目录。")
    spans=select(json.loads(args.candidates.read_text("utf-8")))
    start=max(0,int(spans[0]["start_ms"]*30/1000)-3)
    n=int(np.ceil(spans[-1]["end_ms"]*30/1000))+3-start
    cap=cv2.VideoCapture(str(args.source))
    w,h=(int(cap.get(prop)) for prop in (cv2.CAP_PROP_FRAME_WIDTH,cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    strips,poses,y0=sample(args.source,start,n,w,h,args.pose_model)
    cues,band=scan_captions(strips,y0,h,args.rec_model)
    save(args.out/"observations.json",dict(startFrame=start,frames=n,asr=spans,ocr=cues,poses=poses))
    doc,ev=compile_doc(args,start,n,spans,poses,cues,band,w,h)
    save(args.out/"shotlist.json",doc)
    print(json.dumps(dict(source_start=start/30,frames=n,events=len(ev),ocr=len(cues),
                          detail=sum(e["kind"]=="detail" for s in doc["shots"] for e in s["overlays"]))))


if __name__=="__main__":
    main()
