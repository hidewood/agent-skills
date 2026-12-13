"""Build wide/tall edits, validate streams and reuse verified renders."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from fractions import Fraction

from replace_mix import execute, inspect, seconds

HERE = Path(__file__).resolve().parent
SIZES = {"wide":(1280,720), "tall":(720,1280)}
TOOLS = {"studio": HERE / "studio.py", "episode": HERE / "episode.py",
         "lesson": HERE / "lesson.py", "analyze": HERE / "analyze.py", "plan": HERE / "plan.py",
         "voice": HERE.parents[1] / "voice-production/scripts/voice.py",
         "mix": HERE / "mix_slots.py", "replace": HERE / "replace_mix.py"}


def fingerprint(file):
    result = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda:stream.read(2**20), b""):
            result.update(block)
    return result.hexdigest()


def key(source, doc):
    inputs = [source, HERE / "render_shots.py"]
    inputs.extend((source.parent / v).resolve() for v in doc["assets"].values())
    font = os.environ.get("FITNESS_CJK_FONT")
    if font:
        inputs.append(Path(font))
    checksums = [(str(p),fingerprint(p)) for p in inputs]
    return hashlib.sha256(json.dumps(checksums).encode()).hexdigest()


def verify(path, expected=None, layout=None):
    streams = inspect(path)
    if sorted(s["codec_type"] for s in streams) != ["audio","video"]:
        raise ValueError("Expected one audio and one video track")
    picture = next(s for s in streams if s["codec_type"] == "video")
    audio = next(s for s in streams if s["codec_type"] == "audio")
    frames = int(picture["nb_frames"])
    if expected is not None and frames != expected:
        raise ValueError("Unexpected frame count")
    if layout and (picture["width"], picture["height"]) != SIZES[layout]:
        raise ValueError("Unexpected dimensions")
    delta = abs(seconds(picture) - seconds(audio))
    if Fraction(picture["avg_frame_rate"]) != 30 or delta >= 1/30 or int(audio["sample_rate"]) != 48000:
        raise ValueError("Expected synchronized 30 fps video and 48 kHz audio")
    log = subprocess.run(["ffmpeg","-v","info","-nostdin","-xerror","-i",str(path),
        "-vf","blackdetect=d=0.4:pic_th=0.98","-af","loudnorm=I=-16:TP=-1.5:print_format=json",
        "-f","null","-"],stderr=subprocess.PIPE,check=True).stderr.decode("utf-8","replace")
    stats = json.loads(log[log.rindex("{"):log.rindex("}")+1])
    loudness, peak = float(stats["input_i"]),float(stats["input_tp"])
    if not -20 <= loudness <= -12 or peak > -0.1 or "black_start:" in log:
        raise ValueError(f"Review loudness ({loudness}), peak ({peak}) or black frames")
    checksum = execute("ffmpeg","-v","error","-i",str(path),"-map","0:a","-c","copy","-f","hash","-hash","sha256","-")
    return dict(frames=frames, deltaMs=round(delta*1000,2), lufs=loudness, peakDbtp=peak,
                audio=checksum, sha256=fingerprint(path))


def produce(source, directory, layout):
    doc = json.loads(source.read_text("utf-8-sig"))
    expected = sum(s["durationFrames"] for s in doc["shots"])
    layouts = list(SIZES) if layout == "both" else [layout]
    signature = key(source,doc)
    if directory.exists():
        report = json.loads((directory/"qa.json").read_text("utf8"))
        if report["input"] != signature or sorted(layouts) != sorted(report["outputs"]):
            raise ValueError("Changed plan or inputs. Choose a new output directory")
        for name in layouts:
            if report["outputs"][name]["sha256"] != fingerprint(directory/(name+".mp4")):
                raise ValueError("Output changed. Choose a new directory")
        print(json.dumps({"cache":"hit", "directory":str(directory)}))
        return
    directory.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        stage = Path(temp)/"export"
        stage.mkdir()
        outputs = {}
        for name in layouts:
            video = stage/(name+".mp4")
            command = [sys.executable,str(HERE/"render_shots.py"),str(source),name,str(video)]
            if outputs:
                command.extend(["--master", str(stage/(layouts[0]+".mp4"))])
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
            outputs[name] = verify(video,expected,name)
        if len({row["audio"] for row in outputs.values()}) != 1:
            raise ValueError("The two layouts have different soundtracks")
        report = dict(input=signature, outputs=outputs)
        (stage/"qa.json").write_text(json.dumps(report,indent=2),"utf8")
        stage.rename(directory)
        print(json.dumps(report))


def main():
    if len(sys.argv)>1 and sys.argv[1] in TOOLS:
        raise SystemExit(subprocess.call([sys.executable,str(TOOLS[sys.argv[1]]),*sys.argv[2:]]))
    parser = argparse.ArgumentParser(description=__doc__, epilog="Additional commands: analyze, plan, voice, mix, replace, lesson, studio, episode. Use COMMAND --help for their inputs.")
    commands = parser.add_subparsers(dest="action",required=True)
    qa = commands.add_parser("qa")
    qa.add_argument("video",type=Path)
    render = commands.add_parser("produce",aliases=["render"])
    render.add_argument("shotlist",type=Path)
    render.add_argument("directory",type=Path)
    render.add_argument("--layout",choices=["wide","tall","both"],default="both")
    commands.add_parser("schema")
    args = parser.parse_args()
    if args.action == "qa":
        print(json.dumps(verify(args.video)))
    elif args.action == "schema":
        print(json.dumps(dict(commands=[*TOOLS,"produce","render","qa"],layouts=SIZES,
                              input="shotlist.json",outputs=["wide.mp4","tall.mp4","qa.json"],fps=30,sampleRate=48000)))
    else:
        produce(args.shotlist.resolve(),args.directory.resolve(),args.layout)


if __name__ == "__main__":
    main()
