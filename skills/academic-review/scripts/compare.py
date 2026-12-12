"""Compare counted evidence markers in two UTF-8 documents."""
import argparse
from collections import defaultdict
import json
import re
from pathlib import Path

MARKER = re.compile(
    r"(?P<doi>10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)"
    r"|\\(?:[a-zA-Z]*cite[a-zA-Z]*)\*?(?:\[[^]]*\])*\{(?P<cite>[^}]+)\}"
    r"|(?<!\w)@(?P<key>[\w.:-]+)"
    r"|(?P<value>[-+−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?:[ \t]*(?:\\?%|‰|°C|℃|[mkMGµμn]?(?:Hz|W|V|A|m|s|g|Pa|L)\b))?)"
)


def markers(text):
    found = defaultdict(list)
    for line, raw in enumerate(text.splitlines(),1):
        for token in MARKER.finditer(raw):
            kind = token.lastgroup
            value = token[kind]
            if kind == "doi":
                value = value.rstrip(".,;").lower()
            if kind == "value":
                value = re.sub(r"\s+", "", value).replace("−","-").replace("\\%","%")
            for item in value.split(","):
                found[item.strip()].append(line)
    return found


def compare(before,after):
    old,new = markers(before),markers(after)
    return [{"marker":x,"beforeLines":old[x],"afterLines":new[x]}
            for x in sorted(old.keys() | new.keys()) if len(old[x])!=len(new[x])]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("revision",type=Path)
    args=parser.parse_args()
    changes=compare(args.original.read_text("utf-8-sig"),args.revision.read_text("utf-8-sig"))
    print(json.dumps(changes,ensure_ascii=False))
    raise SystemExit(2 if changes else 0)
