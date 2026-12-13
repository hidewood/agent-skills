"""Offline search over sentence timestamps. A hit is a lead for review, never a cut."""
import argparse
import json
import re
from pathlib import Path


def candidates(rows, queries, limit=4):
    if not queries or not all(isinstance(q,str) and q.strip() for q in queries):
        raise ValueError('Supply one or more concrete cue words')
    if not 1<=limit<=16: raise ValueError('Invalid result cap')
    rows=sorted(rows,key=lambda row:row['start_ms'])
    sources={row.get('video_id') for row in rows}
    if len(sources)>1: raise ValueError('Index one recording at a time')
    for row in rows:
        if not 0<=row['start_ms']<row['end_ms'] or not isinstance(row['text'],str):
            raise ValueError('Invalid transcript')
    scored=[]
    for i,row in enumerate(rows):
        text=row['text']
        terms={q for q in queries if q in text}
        if not terms: continue
        a=max(0,i-1)
        b=min(len(rows),i+2)
        context=''.join(x['text'] for x in rows[a:b])
        score=5*len(terms)+sum(q in context for q in queries)
        scored.append((score,i,a,b,context))
    out=[]
    for score,i,a,b,context in sorted(scored,key=lambda r:(-r[0],r[1])):
        start=rows[a]['start_ms']
        end=max(x['end_ms'] for x in rows[a:b])
        if any(start<s['end_ms'] and end>s['start_ms'] for s in out): continue
        flags=[]
        if re.search('不能|不要|别|不建议|除非|如果|只有|不一定|注意|疼|痛',context):
            flags.append('condition')
        if re.search(r'\d|[一二三四五六七八九十两]+[组个克次秒]',context):
            flags.append('number')
        out.append(dict(start_ms=start,end_ms=end,hit_ms=rows[i]['start_ms'],flags=flags,
                        excerpt=context,score=score,reviewed=False))
        if len(out)>=limit:break
    return sorted(out,key=lambda item:item['start_ms'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('transcript',type=Path)
    p.add_argument('terms',nargs='+')
    p.add_argument('--limit',type=int,default=4)
    opt=p.parse_args()
    print(json.dumps(candidates(json.loads(opt.transcript.read_text('utf-8-sig')),
                                opt.terms,opt.limit),ensure_ascii=False))
