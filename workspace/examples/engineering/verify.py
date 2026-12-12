"""Independent test oracle. Agent output is data only, never Python code."""
from pathlib import Path
import json
import sys

CASES = {
    'nominal': [(1000,200,0),(1000,200,3),(1012,200,3),(1011,200,3)],
    'edges': [(99,100,5),(100,100,5),(205,100,5),(204,100,5)]
}


def count(length, part, kerf):
    n = 0
    while length >= part:
        n += 1
        length -= part + kerf
    return n


def verify(values):
    if set(values) != set(CASES):
        raise ValueError("Both case groups are required")
    for name, cases in CASES.items():
        row = values[name]
        if not isinstance(row,list) or len(row)!=len(cases) or any(type(v)!=int for v in row):
            raise ValueError(f"{name} expected four integers")
        for case,actual in zip(cases,row):
            expected=count(*case)
            if expected!=actual:
                raise ValueError(f"{name} {case} expected {expected}, got {actual}")
    return dict(passed=sum(map(len,CASES.values())),counts=values)


if __name__ == '__main__':
    print(json.dumps(verify(json.loads(Path(sys.argv[1]).read_text('utf8')))))
