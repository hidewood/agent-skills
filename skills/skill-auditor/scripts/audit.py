"""Audit skill structure or compare matching benchmark observations."""
import argparse
import ast
import json
import math
from pathlib import Path
import re
from statistics import mean


def metadata(path):
    import yaml
    content=path.read_text("utf-8-sig")
    if not content.startswith("---\n") or "\n---\n" not in content[4:]:
        raise ValueError("missing YAML frontmatter")
    head,body=content[4:].split("\n---\n",1)
    meta=yaml.safe_load(head)
    if not isinstance(meta,dict) or not body.strip():
        raise ValueError("invalid frontmatter or empty instructions")
    return meta,body


def check(root):
    errors=[]
    names={}
    folders=sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".","__")))
    for folder in folders:
        path=folder/"SKILL.md"
        try:
            meta,body=metadata(path)
            name=meta["name"]
            desc=meta["description"]
            if not isinstance(name,str) or len(name)>64 or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*",name):
                raise ValueError("invalid ID")
            if name in names:
                errors.append(f"Duplicate {name} in {folder.name} and {names[name]}")
            names[name]=folder.name
            if name!=folder.name:
                errors.append(f"Folder {folder.name} declares {name}")
            if not isinstance(desc,str) or not desc.strip() or len(desc)>1024 or set("<>") & set(desc):
                errors.append(f"Invalid description for {name}")
            for ref in re.findall(r"\]\(((?:scripts|references|assets)/[^)#]+)",body):
                if not (folder/ref).is_file():
                    errors.append(f"{name}: missing {ref}")
            for script in (folder/"scripts").rglob("*.py"):
                ast.parse(script.read_text("utf-8-sig"),filename=script.name)
        except Exception as exc:
            errors.append(f"{folder.name}: {exc}")
    if not folders:
        errors.append("No skills")
    return {"count":len(folders),"errors":errors}


def summary(data):
    if not isinstance(data,list) or not data:
        raise ValueError("Expected observations")
    if len({row["task"] for row in data})!=len(data):
        raise ValueError("Duplicate task ID")
    for row in data:
        if type(row["passed"]) is not bool or not isinstance(row["task"],str):
            raise ValueError("Invalid pass status or task ID")
        for n in [row["seconds"],row.get("tokens")]:
            if n is not None and (not math.isfinite(n) or n<0):
                raise ValueError("Invalid timing or token count")
    tokens=[row.get("tokens") for row in data]
    return dict(passRate=mean(int(row["passed"]) for row in data),
                seconds=mean(row["seconds"] for row in data),
                tokens=None if None in tokens else mean(tokens))


def compare(old,new):
    result={"baseline":summary(old),"current":summary(new)}
    prev={x["task"]:x for x in old}
    if set(prev)!={x["task"] for x in new}:
        raise ValueError("Use the same evaluation cases")
    result["regressions"]=[x["task"] for x in new if prev[x["task"]]["passed"] and not x["passed"]]
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("check").add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    diff=sub.add_parser("compare")
    diff.add_argument("old",type=Path)
    diff.add_argument("new",type=Path)
    args=parser.parse_args()
    if args.action=="check":
        out=check(args.root)
    else:
        out=compare(json.loads(args.old.read_text("utf-8-sig")),json.loads(args.new.read_text("utf-8-sig")))
    print(json.dumps(out,ensure_ascii=False))
    raise SystemExit(1 if out.get("errors") or out.get("regressions") else 0)
