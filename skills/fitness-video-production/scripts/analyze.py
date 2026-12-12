"""Rank continuous fitness cues from the read-only video2agent index."""
import argparse
import json
import sqlite3
from pathlib import Path


def prepare(db, video, excluded):
    # An offline index has no WAL sidecar. Avoid creating a shared-memory file.
    uri = db.resolve().as_uri() + "?mode=ro"
    if not Path(str(db) + "-wal").exists():
        uri += "&immutable=1"
    with sqlite3.connect(uri, uri=True) as conn:
        rows = conn.execute(
            "SELECT id,start_ms,end_ms,text FROM segments WHERE video_id=? ORDER BY start_ms",
            (video,),
        ).fetchall()
    candidates = []
    for i, (sid, start, _, _) in enumerate(rows):
        for j in range(i+2, min(len(rows),i+16)):
            end = rows[j][2]
            dur = (end-start)/1000
            if dur > 43:
                break
            if dur < 31 or any(start-12000 < t < end+12000 for t in excluded):
                continue
            spans = rows[i:j+1]
            text = "".join(r[3] for r in spans)
            score = sum(min(3,text.count(w)) for w in
                        ("看","呼气","吸气","位置","动作","肋骨","抬","收","放","保持","卷","腹"))
            score -= 4*sum(text.count(w) for w in ("治疗","疼痛","受伤","治好"))
            score -= 0.12*abs(dur-36)
            candidates.append((score,spans))
    picks=[]
    for _, spans in sorted(candidates,key=lambda x:-x[0]):
        if any(not (spans[-1][2]+8000 < z[0][1] or spans[0][1] > z[-1][2]+8000) for z in picks):
            continue
        picks.append(spans)
        if len(picks)==4:
            break
    if not picks:
        raise ValueError("没有合格的连续候选段")
    return [[dict(id=r[0],start_ms=r[1],end_ms=r[2],text=r[3]) for r in p] for p in picks]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db",type=Path)
    parser.add_argument("video")
    parser.add_argument("directory",type=Path)
    parser.add_argument("--exclude-ms",type=int,nargs="*",default=[])
    args=parser.parse_args()
    candidates=prepare(args.db,args.video,args.exclude_ms)
    args.directory.mkdir(exist_ok=True,parents=True)
    with (args.directory/"candidates.json").open("x", encoding="utf8") as output:
        json.dump(candidates, output, ensure_ascii=False, indent=2)
    print(f"{len(candidates)} candidate windows")


if __name__ == "__main__":
    main()
