"""Offline Qwen3-TTS Base prompt extraction and cached narration synthesis."""
import argparse
import hashlib
import json
import os
import tempfile
from importlib.metadata import version
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_voice(profile):
    import torch
    import soundfile as sf
    from dataclasses import asdict
    from qwen_tts import Qwen3TTSModel, VoiceClonePromptItem

    config = json.loads(profile.read_text("utf-8-sig"))
    base = profile.resolve().parent
    ref = (base / config["audio"]).resolve()
    weights = (base / config["model"]).resolve()
    if not weights.is_dir() or not config["transcript"].strip():
        raise ValueError("A local Base model and reference transcript are required")
    waveform, rate = sf.read(ref, dtype="float32")
    if waveform.ndim != 1 or not len(waveform) or max(abs(waveform)) < 0.005:
        raise ValueError("Use a non-silent mono reference")
    signature = [(str(p.relative_to(weights)), p.stat().st_size, p.stat().st_mtime_ns)
                 for p in sorted(weights.rglob("*")) if p.suffix in (".json", ".safetensors")]
    key = digest([version("qwen-tts"), str(weights), signature,
                  hashlib.sha256(ref.read_bytes()).hexdigest(), config["transcript"]])
    cache = base / "cache"
    cache.mkdir(exist_ok=True)
    target = cache / (key + ".pt")
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    model = Qwen3TTSModel.from_pretrained(str(weights), device_map=device,
        dtype=torch.bfloat16 if device != "cpu" and torch.cuda.is_bf16_supported() else torch.float32,
        attn_implementation="sdpa", local_files_only=True)
    if target.exists():
        saved = torch.load(target, weights_only=True, map_location="cpu")
        prompt = [VoiceClonePromptItem(**v) for v in saved]
    else:
        prompt = model.create_voice_clone_prompt(ref_audio=(waveform, rate), ref_text=config["transcript"])
        with tempfile.TemporaryDirectory(dir=cache) as d:
            tmp = Path(d) / "prompt.pt"
            torch.save([asdict(v) for v in prompt], tmp)
            os.replace(tmp, target)
    print(json.dumps({"voice":key, "device":device, "referenceSeconds":round(len(waveform)/rate,3)}), flush=True)
    return model, prompt, key, cache


def phrases(job):
    for segment in job["segments"]:
        if segment["role"] not in ("narrator","source"):
            raise ValueError("Unknown speaker role")
        if segment["role"] == "narrator":
            for a, b, text in segment["captions"]:
                if not segment["startFrame"] <= a < b <= segment["endFrame"]:
                    raise ValueError("Caption outside speaker slot")
                yield a,b,text


def synthesize(model, prompt, plan, key, cache, seed):
    import numpy as np
    import soundfile as sf
    import torch

    paths = {}
    for _, _, text in plan:
        words = text.strip()
        if not words:
            raise ValueError("Empty phrase")
        identity = digest([key, words, "Chinese", seed, "batch-v2"])
        paths[words] = cache / (identity + ".wav")
    pending = [text for text,path in paths.items() if not path.exists()]
    for attempt in range(3):
        if not pending:
            break
        retry = []
        size = 4 if attempt == 0 else 1
        for pos in range(0,len(pending),size):
            batch = pending[pos:pos+size]
            torch.manual_seed(seed+attempt)
            limit = max(54, max(map(len,batch))*6+10)
            spoken = [s.rstrip("，、,：:") + "。" if s[-1] in "，、,：:" else s for s in batch]
            waves, rate = model.generate_voice_clone(
                text=spoken, language="Chinese", voice_clone_prompt=prompt,
                non_streaming_mode=True, max_new_tokens=limit, temperature=0.8)
            if len(waves) != len(batch):
                raise ValueError("Missing synthesized phrases")
            for words,wave in zip(batch,waves):
                duration = len(wave)/rate
                if (not np.isfinite(wave).all() or duration < .12 or duration >= (limit-1)/12
                        or np.std(wave) < .003 or duration > len(words)*.57+1):
                    retry.append(words)
                    continue
                with tempfile.TemporaryDirectory(dir=cache) as temp:
                    audio = Path(temp)/"output.wav"
                    sf.write(audio, wave, rate, subtype="PCM_16")
                    os.replace(audio, paths[words])
            print(f"attempt {attempt+1}: {pos+len(batch)}/{len(pending)}, retry {len(retry)}",flush=True)
        pending = retry
    if pending:
        raise ValueError(f"Silent or overlong synthesis: {pending}")
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["prepare","speak","job"])
    parser.add_argument("profile",type=Path)
    parser.add_argument("--text")
    parser.add_argument("--job",type=Path)
    parser.add_argument("--out",type=Path,help="New manifest file for a job")
    parser.add_argument("--seed",type=int,default=42)
    args = parser.parse_args()
    if args.action == "job" and (not args.job or not args.out or args.out.exists()):
        parser.error("job requires --job and a new --out manifest")
    if args.action == "speak" and not (args.text or "").strip():
        parser.error("speak requires --text")
    model, prompt, key, cache = load_voice(args.profile)
    if args.action == "prepare":
        return
    import soundfile as sf
    if args.action == "job":
        job = json.loads(args.job.read_text("utf-8-sig"))
        plan = list(phrases(job))
    else:
        plan = [(None,None,args.text)]
    paths = synthesize(model,prompt,plan,key,cache,args.seed)
    results = []
    for start,end,text in plan:
        words = text.strip()
        path = paths[words]
        record = dict(start=start, end=end, text=words, file=str(path), seconds=round(sf.info(path).duration,3))
        results.append(record)
        if args.action == "speak":
            print(json.dumps(record,ensure_ascii=False),flush=True)
    if args.action == "job":
        if not results:
            raise ValueError("No narrator slots")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf8") as f:
            json.dump(dict(voice=key, fps=job["fps"], items=results), f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
