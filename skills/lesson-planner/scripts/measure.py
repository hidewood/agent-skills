"""Summarize a local JSONL ledger. Keep probe, selection and final review separate."""
from collections import defaultdict
import math
import statistics
import json
import sys
from pathlib import Path


def summary(rows):
    groups=defaultdict(list)
    seen=set()
    for row in rows:
        k=(row['stage'],row['engine'],row['version'])
        identity=(*k,row['run'],row['case'])
        if identity in seen: raise ValueError('Duplicate measurement')
        seen.add(identity)
        if type(row['passed']) is not bool: raise ValueError('Unknown verdict')
        for field in ['seconds','tokens','rework']:
            v=row.get(field)
            if v is None and field!='seconds':continue
            if type(v) not in (float,int) or not math.isfinite(v) or v<0:
                raise ValueError('Bad measurement')
        groups[k].append(row)
    def stats(items):
        values=sorted(x['seconds'] for x in items)
        tokens=[x.get('tokens') for x in items]
        rework=[x.get('rework') for x in items]
        return dict(n=len(items),passed=sum(x['passed'] for x in items),
                    unique_cases=len({x['case'] for x in items}),
                    seconds_median=round(statistics.median(values),3),
                    seconds_p95=values[math.ceil(.95*len(values))-1],
                    tokens=None if None in tokens else sum(tokens),
                    rework=None if None in rework else sum(rework))
    return [dict(stage=k[0],engine=k[1],version=k[2],**stats(v)) for k,v in groups.items()]


if __name__=='__main__':
    print(json.dumps(summary(json.loads(line) for line in
        Path(sys.argv[1]).read_text('utf-8-sig').splitlines() if line.strip()),ensure_ascii=False))
