"""Check local Obsidian links and ambiguous names without writing to a vault."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


def inspect_note(vault, note):
    vault = vault.resolve()
    note = note.resolve()
    note.relative_to(vault)
    files = [p for p in vault.rglob("*") if p.is_file() and not any(
        part.startswith(".") for part in p.relative_to(vault).parts) and p.resolve().is_relative_to(vault)]
    indexed = {}
    for file in files:
        for key in {file.name, file.stem if file.suffix.lower()==".md" else file.name}:
            indexed.setdefault(key.casefold(),[]).append(file)
    raw = note.read_text("utf-8-sig")
    text = re.sub(r"(?ms)^" + chr(96)*3 + r".*?^" + chr(96)*3 + r"[ \t]*$", "",raw)
    links = re.findall(r"\[\[([^]|]+)(?:\|[^]]*)?\]\]|\[[^\]]*\]\(([^)]+)\)",text)
    issues, assets = [], set()
    for wiki,md in links:
        ref = (wiki or md).strip().strip("<>")
        target = urlsplit(ref)
        if target.scheme in {"https","http","mailto","obsidian"}:
            continue
        if target.scheme or target.netloc:
            issues.append(dict(link=ref, reason="external path"))
            continue
        name = unquote(target.path)
        if not name:
            continue
        direct = (note.parent/name).resolve()
        if not direct.is_relative_to(vault):
            issues.append(dict(link=ref, reason="outside vault"))
            continue
        matches = [direct] if direct.is_file() else []
        if not matches and wiki:
            candidates = indexed.get(Path(name).name.casefold(),[])
            matches = [p for p in candidates if "/" not in name or p.as_posix().casefold().endswith(
                ("/"+name.casefold(),"/"+name.casefold()+".md"))]
        if len(matches) != 1:
            issues.append(dict(link=ref,reason="missing" if not matches else "ambiguous"))
        else:
            assets.add(matches[0].relative_to(vault).as_posix())
    return dict(note=note.relative_to(vault).as_posix(), targets=sorted(assets), issues=issues)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vault",type=Path)
    parser.add_argument("note",type=Path)
    args=parser.parse_args()
    result=inspect_note(args.vault,args.note)
    print(json.dumps(result,ensure_ascii=False))
    raise SystemExit(2 if result["issues"] else 0)
