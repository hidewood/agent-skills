"""List tracked and untracked changes outside a proposed publish set. Read only."""
import argparse
import json
from pathlib import Path
import subprocess


def changes(repo, paths):
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args]).decode("utf8")
    if Path(git("rev-parse","--show-toplevel").strip()).resolve() != repo.resolve():
        raise ValueError("Specify the repository root")
    allowed = { (repo/name).resolve().relative_to(repo.resolve()).as_posix() for name in paths }
    status = git("status","--porcelain=v1","-z","--untracked-files=all","--no-renames")
    rows = [s for s in status.split("\0") if s]
    staged = sorted(s[3:] for s in rows if s[0] not in (" ","?"))
    edited = {s[3:] for s in rows}
    return dict(selected=sorted(allowed & edited), unchangedOrMissing=sorted(allowed-edited),
                unrelated=sorted(edited-allowed), stagedOutside=sorted(set(staged)-allowed),
                conflicts=[s[3:] for s in rows if "U" in s[:2] or s[:2] in ("AA","DD")])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository",type=Path)
    parser.add_argument("files",nargs="+")
    args=parser.parse_args()
    result=changes(args.repository,args.files)
    print(json.dumps(result,ensure_ascii=False))
    raise SystemExit(2 if result["stagedOutside"] or result["conflicts"] or result["unchangedOrMissing"] else 0)
