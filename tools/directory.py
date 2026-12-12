"""Generate the repository home directory and machine-readable inventory."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
SKILLS=ROOT/"skills"
sys.path.insert(0,str(SKILLS/"skill-auditor/scripts"))
from audit import check, metadata
sys.path.insert(0,str(SKILLS/"shared-skill-index/scripts"))
from catalog import NAMES

BEGIN="<!-- SKILLS:BEGIN -->"
END="<!-- SKILLS:END -->"


def inventory(folder):
    records=[]
    for skill in sorted(folder.glob("*/SKILL.md")):
        if skill.is_symlink() or skill.resolve().parent.parent!=folder.resolve():
            raise ValueError(f"External skill path: {skill.name}")
        meta,body=metadata(skill)
        ident=meta["name"]
        first=re.search(r"^# (.+)$",body,re.MULTILINE)
        title,category,*aliases=NAMES.get(ident,[first.group(1) if first else ident,"其他"])
        files=[]
        for file in sorted(skill.parent.rglob("*")):
            relative=file.relative_to(skill.parent)
            if any(part.startswith(".") or part=="__pycache__" for part in relative.parts):
                continue
            if file.is_symlink() or file.resolve()!=skill.resolve().parent/relative:
                raise ValueError("Unexpected link inside skill")
            if file.is_file() and file.suffix.lower() in {".md",".py",".json",".sh",".ps1",".js",".ts",".yaml",".yml",".html"}:
                files.append(relative.as_posix())
        # Path ordering differs on Windows and Linux. Sort portable POSIX strings.
        records.append(dict(id=ident,title=title,category=category,description=meta["description"].strip(),
                            aliases=aliases,files=sorted(files)))
    return records


def clean(text):
    return html.escape(" ".join(text.split())).replace("|","&#124;")


def render(records):
    lines=[BEGIN,"",f"**{len(records)} 个可安装技能** · Codex · DeepSeek Harness · Claude Code",""]
    categories=list(dict.fromkeys(row["category"] for row in records))
    for category in sorted(categories,key=lambda c: {"视频":0,"知识":1,"学术":2,"管理":3}.get(c,4)):
        lines.extend([f"### {clean(category)}","","技能与调用名 | 什么时候用 | 包含内容","--- | --- | ---"])
        group=[r for r in records if r["category"]==category]
        for row in group:
            base="skills/"+row["id"]+"/"
            title=f"**[{clean(row['title'])}]({base}SKILL.md)**<br><code>{row['id']}</code>"
            contents=[]
            for subdir,label in [("scripts/","脚本"),("references/","参考"),("assets/","资源")]:
                count=sum(file.startswith(subdir) for file in row["files"])
                if count:
                    contents.append(f"[{count} 个{label}]({base}{subdir})")
            if not contents:
                contents=[f"[使用说明]({base}SKILL.md)"]
            lines.append(f"{title} | {clean(row['description'])} | "+ "<br>".join(contents))
        lines.append("")
    lines.extend(["### 展开查看关键词与文件","","通过关键词或英文调用名定位。点击文件名查看源码和示例。",""])
    for row in records:
        lines.extend(["<details>",f"<summary>{clean(row['title'])} · {clean(' / '.join(row['aliases'][:4])) or row['id']}</summary>",""])
        for file in row["files"]:
            lines.append(f"- [{clean(file)}](skills/{row['id']}/{quote(file)})")
        lines.extend(["","</details>",""])
    extras=sorted(set(NAMES)-{r["id"] for r in records})
    if extras:
        lines.extend(["<details>","<summary>其他可识别的工具与别名 · 安装后可检索</summary>","",
                      "名称 | 调用名 | 分类与关键词","--- | --- | ---"])
        for ident in extras:
            title,category,*tags=NAMES[ident]
            lines.append(f"{clean(title)} | <code>{clean(ident)}</code> | {clean(category)} · {clean(' / '.join(tags[:4]))}")
        lines.extend(["","</details>",""])
    lines.append(END)
    return "\n".join(lines)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    report=check(SKILLS)
    if report["errors"]:
        raise SystemExit(report["errors"])
    records=inventory(SKILLS)
    readme=ROOT/"README.md"
    original=readme.read_text("utf-8-sig")
    if original.count(BEGIN)!=1 or original.count(END)!=1:
        raise ValueError("README needs one pair of directory markers")
    output=original.split(BEGIN)[0]+render(records)+original.split(END)[1]
    generated={readme:output, ROOT/"catalog.json":json.dumps(records,ensure_ascii=False,indent=2)+"\n"}
    for file,body in generated.items():
        if not file.is_file() or file.read_text("utf-8-sig")!=body:
            if args.check:
                raise SystemExit(f"Directory out of date: {file.name}")
            file.write_text(body,encoding="utf8")
    print(len(records),"public skills")


if __name__=="__main__":
    main()
