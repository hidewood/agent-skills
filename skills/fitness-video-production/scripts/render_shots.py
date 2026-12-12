"""Render a local 30 fps shotlist. Requires Pillow and FFmpeg."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run(args, cwd, capture=False):
    result = subprocess.run(args, cwd=cwd, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-3000:])
    return (result.stderr if capture else result.stdout).decode("utf-8", "replace")


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", str(path)], path.parent))


def validate(doc, assets):
    check(doc["fps"] == 30 and doc["sampleRate"] == 48000, "示例后端固定 30 fps、48 kHz")
    info = {k: probe(p) for k, p in assets.items()}
    clock = 0
    for s in doc["shots"]:
        n = s["durationFrames"]
        check(type(n) is int and n > 0 and s["startFrame"] == clock, "主轨空洞、重叠或时长错误")
        check(s["transition"] == "cut", "示例后端只实现 cut")
        v = s["voice"]
        check(v["mode"] in ("sync", "offscreen"), "未知音画关系")
        if v["mode"] == "sync":
            check((s["source"], s["inOffsetUs"]) == (v["source"], v["inOffsetUs"]), "同期声错位")
        for item, kind in ((s, "video"), (v, "audio")):
            streams = [a for a in info[item["source"]]["streams"] if a["codec_type"] == kind]
            check(streams and abs(float(streams[0].get("start_time", 0))) < .001,
                  "请先转成共用零点的音画母版")
            offset = item["inOffsetUs"]
            check(type(offset) is int and offset >= 0 and offset/1e6+n/30 <=
                  float(streams[0]["duration"])+.00001, "源片段越界")
        band = s["burnedCaptionBand"]
        if "guide" in s:
            g=s["guide"]
            check(1<=len(g["steps"])<=4 and all(isinstance(t,str) and t for t in g["steps"])
                  and type(g["active"]) is int and 0<=g["active"]<len(g["steps"]),"面板行数或高亮下标错误")
        if "primaryCropXYWH" in s:
            x,y,w,h=s["primaryCropXYWH"]
            check(min(x,y)>=0 and min(w,h)>0 and x+w<=1 and y+h<=1 and
                  s.get("captionMode")=="source","主窗裁切要求原字幕模式和有效裁区")
        check(0 <= band[0] < band[1] <= 1, "字幕替换区越界")
        check(s.get("captionMode","replace") in ("source","replace"),"未知字幕模式")
        check(s.get("captionMode") != "source" or not s["captions"],"保留原字幕时不能再加第二套")
        for eid in s["evidenceIds"]:
            check(eid in doc["evidence"], "镜头缺证据")
        ends = {}
        for e in s["captions"] + s["overlays"]:
            kind = e.get("kind", "caption")
            a,b = e["from"],e["to"]
            check(kind in ("point", "caption", "detail") and type(a) is int and type(b) is int
                  and 0 <= a < b <= n and a >= ends.get(kind, 0), "图层类型、排序或区间错误")
            ends[kind] = b
            check(e["evidenceId"] in doc["evidence"], "图层缺证据")
            if kind == "detail":
                x,y,w,h = e["cropXYWH"]
                check(min(x,y) >= 0 and min(w,h)>0 and x+w <= 1 and y+h <= 1,"局部框越界")
        check(sum(e["kind"] == "detail" for e in s["overlays"]) <= 1, "每镜最多一个局部视频框")
        for e in s["sfx"]:
            check(type(e["atFrame"]) is int and 0 <= e["atFrame"] < n and
                  e["evidenceId"] in doc["evidence"] and e["asset"] in assets, "无效音效事件")
        clock += n
    check(clock > 0, "空时间线")
    return info, clock


def font(size):
    chosen = os.environ.get("FITNESS_CJK_FONT")
    if not chosen and "WINDIR" in os.environ:
        chosen = str(Path(os.environ["WINDIR"]) / "Fonts" / "msyh.ttc")
    if not chosen:
        raise ValueError("Set FITNESS_CJK_FONT to a local CJK font file")
    return ImageFont.truetype(chosen, size)


def label(draw, xy, text, size, color, max_width, anchor="lm"):
    face = font(size)
    while draw.textlength(text, font=face) > max_width and size > 12:
        size -= 1
        face = font(size)
    draw.text(xy, text, fill=color, font=face, anchor=anchor)


def fit(sw, sh, box):
    x,y,w,h = box
    factor = min(w/sw,h/sh)
    a,b = [max(2,2*int(v*factor/2)) for v in (sw,sh)]
    return x+(w-a)//2,y+(h-b)//2,a,b


def render_shot(doc, s, dims, info, assets, folder, number):
    w,h = dims
    wide = w > h
    main_box = (28,76,616,620) if wide else (16,72,688,808)
    inset = (676,166,572,360) if wide else (22,939,386,268)
    point = (676,567,572,92) if wide else (420,967,284,140)
    panel_label = (676,124) if wide else (22,915)
    guide = s.get("guide")
    if guide:
        inset = (665,89,593,310) if wide else (20,951,317,245)
        main_box = (12,76,640,624) if wide else (0,73,720,827)
        panel_label = (668,432) if wide else (357,936)
    base = Image.new("RGB", (w,h), "#10171b")
    d = ImageDraw.Draw(base)
    d.rectangle((0,0,w,60), fill="#202a2e")
    d.rectangle((23,16,29,46), fill="#ffca50")
    label(d,(42,30),doc["title"],30,"white",w-64)
    has_detail = any(e["kind"]=="detail" for e in s["overlays"])
    if guide:
        if guide.get("title") and not has_detail:
            panel_label = (658,177) if wide else (42,932)
        label(d,panel_label,guide.get("title","示范顺序"),23,"#ffca50",280)
        gx,gy = (668,460) if wide else (357,963)
        gw = (w-gx-22)
        row_h = 59 if wide else 64
        if guide.get("title") and not has_detail:
            gx,gy = panel_label[0],panel_label[1]+32
            gw = w-gx-42
            row_h = 86 if wide else 68
        for index,line in enumerate(guide["steps"]):
            active=index==guide["active"]
            y=gy+row_h*index
            d.rounded_rectangle((gx,y,gx+gw,y+row_h-6), radius=6,
                                fill="#f5c44f" if active else "#263238")
            label(d,(gx+15,y+(row_h-6)//2),line,29 if wide else 26,
                  "#14222a" if active else "#d6dcdf", gw-30)
        if has_detail and not wide:
            label(d,(22,936),"动作局部",22,"#b9c5c8",280)
    elif has_detail:
        label(d,panel_label,"动作局部",23,"#ffca50",260)
    file = folder/"base.png"
    base.save(file)

    args = ["ffmpeg","-hide_banner","-loglevel","error","-y"]
    def input_at(item):
        return ["-ss", f'{item["inOffsetUs"]/1e6:.6f}', "-i",str(assets[item["source"]])]
    args += input_at(s)
    same = (s["source"],s["inOffsetUs"]) == (s["voice"]["source"],s["voice"]["inOffsetUs"])
    if not same:
        args += input_at(s["voice"])
    bg_index = 1 if same else 2
    args += ["-loop","1","-framerate","30","-i",str(file)]
    stream = next(v for v in info[s["source"]]["streams"] if v["codec_type"] == "video")
    vx,vy,vw,vh=s.get("primaryCropXYWH",[0,0,1,1])
    mx,my,mw,mh = fit(stream["width"]*vw,stream["height"]*vh,main_box)
    n = s["durationFrames"]
    detail = next((e for e in s["overlays"] if e["kind"] == "detail"),None)
    graph = ["[0:v:0]fps=30:start_time=0,setsar=1" + (",split[main][roi]" if detail else "[main]")]
    graph += [f"[main]crop=iw*{vw}:ih*{vh}:iw*{vx}:ih*{vy},scale={mw}:{mh},setsar=1[m]",
              f"[{bg_index}:v][m]overlay={mx}:{my}[v0]"]
    top,bottom = [round(a*mh) for a in s["burnedCaptionBand"]]
    prev = "v0"
    if s.get("captionMode","replace") == "replace":
        graph.append(f"[v0]drawbox=x={mx}:y={my+top}:w={mw}:h={bottom-top}:color=0x10171b:t=fill[v1]")
        prev = "v1"
    def enabled(e):
        return f"enable='between(n,{e['from']},{e['to']-1})'"
    if detail:
        x,y,cw,ch = detail["cropXYWH"]
        dx,dy,dw,dh = fit(stream["width"]*cw,stream["height"]*ch,inset)
        graph += [f"[roi]crop=iw*{cw}:ih*{ch}:iw*{x}:ih*{y},scale={dw}:{dh},setsar=1[z]",
                  f"[{prev}][z]overlay={dx}:{dy}:{enabled(detail)}[v2]"]
        prev = "v2"
    captions = [(e,(mx,my+top,mw,bottom-top),True) for e in s["captions"]]
    points = [(e,point,False) for e in s["overlays"] if e["kind"]=="point"]
    for i,(e,(x,y,a,b),is_caption) in enumerate(captions+points):
        tile = Image.new("RGB",(a,b),"#10171b" if is_caption else "#f5c44f")
        label(ImageDraw.Draw(tile),(a//2,b//2),e["text"], min(35,b//2),
              "white" if is_caption else "#14222a", a-20, "mm")
        tile_file = folder/f"text{i}.png"
        tile.save(tile_file)
        args += ["-i",str(tile_file)]
        graph.append(f"[{prev}][{bg_index+1+i}:v]overlay={x}:{y}:{enabled(e)}[t{i}]")
        prev=f"t{i}"
    graph += [f"[{prev}]trim=end_frame={n},format=yuv420p[outv]",
              f"[{0 if same else 1}:a:0]aresample=48000:first_pts=0,aformat=channel_layouts=stereo,"
              f"atrim=end_sample={n*1600}[voice]"]
    dest=folder/f"{number}.mov"
    run(args+["-filter_complex",";".join(graph),"-map","[outv]","-map","[voice]",
              "-c:v","libx264","-preset","veryfast","-crf","19","-c:a","pcm_s24le",str(dest)],folder)
    streams = probe(dest)["streams"]
    check(next(st for st in streams if st["codec_type"]=="video")["nb_frames"]==str(n),
          "片段输出帧数错误")
    check(int(next(st for st in streams if st["codec_type"]=="audio")["duration_ts"])==n*1600,
          "同期声样本数错误")


def mix(doc, assets, frames, folder, target, master=None):
    clips=folder/"clips.txt"
    clips.write_text("".join(f"file '{i}.mov'\nduration {s['durationFrames']/30:.9f}\n"
                             for i,s in enumerate(doc["shots"])),"ascii")
    if master:
        run(["ffmpeg", "-v", "error", "-nostdin", "-f", "concat", "-safe", "1",
             "-i", str(clips), "-i", str(master.resolve()), "-map", "0:v:0", "-map", "1:a:0",
             "-c", "copy", "-movflags", "+faststart", str(target)], folder)
        return
    music=doc["bgm"]
    args=["ffmpeg","-hide_banner","-nostats","-f","concat","-safe","1","-i",str(clips),
          "-stream_loop","-1","-ss",str(music["inOffsetUs"]/1e6),"-i",str(assets[music["asset"]])]
    samples=frames*1600
    graph=["[0:a]asplit[voice][key]",
           f"[1:a]aresample=48000,atrim=end_sample={samples},volume={music['gainDb']}dB,"
           f"afade=t=out:st={max(0,frames/30-.22)}:d=0.22[b]",
           "[b][key]sidechaincompress=threshold=0.03:ratio=4:attack=15:release=180[bed]"]
    layers=["[voice]","[bed]"]
    for s in doc["shots"]:
        for e in s["sfx"]:
            idx=len(layers)
            args += ["-i",str(assets[e["asset"]])]
            delay=(s["startFrame"]+e["atFrame"])*1600
            graph.append(f"[{idx}:a]aresample=48000,volume={e['gainDb']}dB,adelay={delay}S:all=1[fx{idx}]")
            layers.append(f"[fx{idx}]")
    graph.append("".join(layers)+f"amix=inputs={len(layers)}:normalize=0:duration=first,"
                 f"aresample=48000,atrim=end_sample={samples},"
                 "acompressor=threshold=0.16:ratio=2:attack=5:release=90")
    norm="loudnorm=I=-16:TP=-1.5:LRA=8"
    pre=";".join(graph)+","+norm
    log=run(args+["-filter_complex",pre+":print_format=json[a]","-map","[a]","-f","null","-"],folder,True)
    stats=json.loads(log[log.rindex("{"):log.rindex("}")+1])
    fields={"measured_I":"input_i","measured_TP":"input_tp","measured_LRA":"input_lra",
            "measured_thresh":"input_thresh","offset":"target_offset"}
    check(all(math.isfinite(float(stats[k])) for k in fields.values()),"混音无可测响度")
    params="".join(f":{dst}={stats[src]}" for dst,src in fields.items())
    final_audio=pre+params+f":linear=true,aresample=48000,atrim=end_sample={samples},asetpts=N/SR/TB[a]"
    run(args+["-n","-filter_complex",final_audio,"-map","0:v:0",
              "-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart",str(target)],folder)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shotlist",type=Path)
    parser.add_argument("profile",choices=["wide","tall"])
    parser.add_argument("output",type=Path)
    parser.add_argument("--master", type=Path, help="Reuse an aligned AAC master from another layout")
    opt=parser.parse_args()
    doc=json.loads(opt.shotlist.read_text("utf-8-sig"))
    root=opt.shotlist.resolve().parent
    assets={key:(root/path).resolve() for key,path in doc["assets"].items()}
    info,n=validate(doc,assets)
    out=opt.output.resolve()
    check(not out.exists(),f"输出已存在，请换文件名：{out}")
    with TemporaryDirectory(dir=out.parent) as temp:
        folder=Path(temp)
        for i,s in enumerate(doc["shots"]):
            render_shot(doc,s,doc["profiles"][opt.profile],info,assets,folder,i)
        dest=folder/"result.mp4"
        mix(doc,assets,n,folder,dest,opt.master)
        streams=probe(dest)["streams"]
        check(next(x for x in streams if x["codec_type"]=="video")["nb_frames"]==str(n),"成片帧数错误")
        check(abs(float(next(x for x in streams if x["codec_type"]=="audio")["duration"])-n/30)<.002,
              "成片音轨时长偏离")
        if os.name == "nt":
            dest.rename(out)
        else:
            os.link(dest, out)
    print(out)


if __name__=="__main__":
    main()
