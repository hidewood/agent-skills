"""Build or query a local catalogue without loading skill bodies into the agent context."""
import argparse
import json
import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[4] / "local" / "catalog.json"
SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules", ".cache", ".env", "备份"}

def scan(root, label):
    for folder, dirs, names in os.walk(root, followlinks=False):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (base/d).is_symlink()
                         and not getattr(base/d, "is_junction", lambda: False)())
        if "SKILL.md" in names:
            yield dict(name=base.name, group=label, path=str((base/"SKILL.md").resolve()))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("build")
    build.add_argument("--root", action="append", required=True, metavar="LABEL=DIRECTORY")
    build.add_argument("--output", type=Path, required=True)
    find = commands.add_parser("find")
    find.add_argument("query"); find.add_argument("--catalog", type=Path, default=DEFAULT)
    find.add_argument("--limit", type=int, default=15)
    args = parser.parse_args()
    if args.action == "build":
        rows = []
        for value in args.root:
            label, separator, directory = value.partition("=")
            root = Path(directory)
            if not separator or not root.is_dir():
                parser.error(f"Invalid root: {value}")
            rows.extend(scan(root, label))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), "utf-8")
        print(f"{len(rows)} entries")
    else:
        rows = json.loads(args.catalog.read_text("utf-8-sig"))
        key = args.query.casefold()
        hits = [r for r in rows if key in (r["name"]+" "+r["group"]+" "+r["path"]).casefold()]
        hits.sort(key=lambda r:(r["name"].casefold()!=key, r["group"],r["name"]))
        for r in hits[:max(0,args.limit)]:
            print(f"{r['name']}  [{r['group']}]  {r['path']}")
        print(f"{len(hits)} matches")

if __name__ == "__main__":
    main()
