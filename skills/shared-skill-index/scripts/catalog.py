"""Search skill IDs, Chinese titles and aliases. Collapse physical copies for display."""
import argparse
import json
import os
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]
DEFAULT = REPO.parent / "local/catalog.json"
NAMES = json.loads((HERE.parents[1] / "names.json").read_text("utf-8-sig"))
SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules", ".cache", ".env", "备份", "backups"}
RANK = {"全局共享": 0, "公开工作流": 1, "Agent 专用版本": 2, "原安装位置": 3, "共享包内参考": 4}


def scan(root, label):
    for folder, dirs, files in os.walk(root, followlinks=False):
        base = Path(folder)
        follow = []
        for name in sorted(dirs):
            if name in SKIP:
                continue
            child = base / name
            if child.is_symlink() or child.resolve() != base.resolve() / name:
                if (child / "SKILL.md").is_file():
                    yield entry(child, label)
            else:
                follow.append(name)
        dirs[:] = follow
        if "SKILL.md" in files:
            yield entry(base, label)


def entry(folder, label):
    return dict(name=folder.name, group=label, path=str((folder / "SKILL.md").resolve()))


def public():
    result = []
    for folder in sorted((REPO / "skills").iterdir()):
        skill = folder / "SKILL.md"
        if skill.is_file():
            if folder.name not in NAMES:
                lines = skill.read_text("utf-8-sig").splitlines()
                title = next((line[2:] for line in lines if line.startswith("# ")),folder.name)
                NAMES[folder.name] = [title, "其他"]
            result.append(entry(folder, "公开工作流"))
    return result


def groups(rows):
    grouped = {}
    for row in sorted(rows, key=lambda x: (RANK.get(x["group"], 5), x["group"], x["path"].casefold())):
        key = row["name"].casefold()
        variants = grouped.setdefault(key, {})
        variants.setdefault(os.path.normcase(row["path"]), row)
    return [list(variants.values()) for variants in grouped.values()]


def search(rows, query):
    key = query.strip().casefold()
    results = []
    for copies in groups(rows):
        item = copies[0]
        name = item["name"]
        title, category, *tags = NAMES.get(name, [name, item["group"]])
        direct = [name.casefold(), title.casefold()]
        aliases = [s.casefold() for s in tags]
        fields = direct + aliases + [category.casefold()]
        if not key or key in direct:
            rank = 0
        elif key in aliases:
            rank = 1
        elif any(key in field for field in fields):
            rank = 2
        elif any(key in (r["group"] + " " + r["path"]).casefold() for r in copies):
            rank = 3
        else:
            continue
        results.append((rank, RANK.get(item["group"], 5), name, title, category, copies))
    return sorted(results, key=lambda row: row[:3])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("build")
    build.add_argument("--root", action="append", required=True, metavar="LABEL=DIRECTORY")
    build.add_argument("--output", type=Path, required=True)
    find = commands.add_parser("find")
    find.add_argument("query", nargs="?", default="")
    find.add_argument("--catalog", type=Path)
    find.add_argument("--limit", type=int, default=15)
    find.add_argument("--all", action="store_true", help="show each source and alternate installation")
    find.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.action == "build":
        rows = []
        for value in args.root:
            label, separator, directory = value.partition("=")
            if not separator or not label or not directory or not Path(directory).is_dir():
                parser.error(f"Invalid root: {value}")
            rows.extend(scan(Path(directory), label))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=args.output.parent, mode="w", encoding="utf-8", delete=False) as tmp:
            json.dump(rows, tmp, ensure_ascii=False, indent=2)
        os.replace(tmp.name, args.output)
        print(f"{len(rows)} locations")
        return
    source = args.catalog or DEFAULT
    rows = json.loads(source.read_text("utf-8-sig")) if args.catalog or source.exists() else []
    if not args.catalog:
        rows.extend(public())
    hits = search(rows, args.query)
    selection = []
    for _, _, name, title, category, copies in hits[:max(0, args.limit)]:
        found = copies if args.all else copies[:1]
        selection.append(dict(id=name, title=title, category=category, locations=len(copies), sources=found))
        if not args.json:
            print(f"{title}  {name}  [{category}]  {len(copies)} 处")
            for row in found:
                print(f"  {row['group']}  {row['path']}")
    if args.json:
        print(json.dumps(dict(total=len(hits), items=selection), ensure_ascii=False))
    else:
        print(f"{len(hits)} 个名称，显示 {len(selection)} 个")


if __name__ == "__main__":
    main()
