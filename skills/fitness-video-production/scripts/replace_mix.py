"""Replace the complete mix in a single-video, single-audio MP4 without re-encoding video."""
import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

def execute(*args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout.strip()

def inspect(path):
    data = json.loads(execute("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)))
    return data["streams"]

def seconds(stream):
    return float(Fraction(stream["time_base"]) * int(stream["duration_ts"]))

def video_digest(path):
    return execute("ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map",
                   "0:v:0", "-c", "copy", "-f", "hash", "-hash", "sha256", "-")

def replace(video, mix, output):
    for path in (video, mix):
        if not path.is_file():
            raise ValueError(f"Input missing: {path}")
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("Choose a new .mp4 output path")
    streams = inspect(video)
    if sorted(s["codec_type"] for s in streams) != ["audio", "video"]:
        raise ValueError("Expected one video and one audio stream; explicit mapping is required for other layouts")
    picture = next(s for s in streams if s["codec_type"] == "video")
    audio = [s for s in inspect(mix) if s["codec_type"] == "audio"]
    if len(audio) != 1:
        raise ValueError("Expected one audio stream in the replacement mix")
    sound = audio[0]
    if abs(float(picture.get("start_time", 0))) > 0.001 or abs(float(sound.get("start_time", 0))) > 0.001:
        raise ValueError("Align input timestamps to zero before replacing audio")
    video_duration = seconds(picture)
    frame = 1 / float(Fraction(picture["avg_frame_rate"]))
    if not math.isfinite(frame) or abs(video_duration-seconds(sound)) >= frame:
        raise ValueError("New mix must match the picture duration to within one frame")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        target = Path(scratch) / "muxed.mp4"
        codec = ["-c:a", "copy"] if sound["codec_name"] == "aac" else ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
        execute("ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-i", str(mix),
                "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "0", "-map_chapters", "0",
                "-c:v", "copy", *codec, "-movflags", "+faststart", str(target))
        check = inspect(target)
        out_v = next(s for s in check if s["codec_type"] == "video")
        out_a = next(s for s in check if s["codec_type"] == "audio")
        if (video_digest(video) != video_digest(target) or picture.get("nb_frames") != out_v.get("nb_frames")
                or abs(seconds(out_v)-video_duration) > 0.001 or abs(seconds(out_a)-video_duration) >= frame):
            raise ValueError("Output failed picture identity or duration verification")
        # Create atomically; a simultaneous export to this name cannot overwrite the winner.
        if os.name == "nt":
            # Windows rename is atomic and fails if the destination exists.
            target.rename(output)
        else:
            os.link(target, output)
    print(f"{output} | {picture.get('nb_frames', '?')} frames | video SHA-256 verified")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("video", "mix", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        replace(args.video, args.mix, args.output)
    except subprocess.CalledProcessError as error:
        parser.exit(1, (error.stderr or str(error)) + "\n")
    except (ValueError, KeyError, OSError, ZeroDivisionError) as error:
        parser.exit(1, str(error) + "\n")

if __name__ == "__main__":
    main()
