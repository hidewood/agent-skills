"""Conform captions, scene offsets and frame references to a reviewed subset at 30 fps."""
import json
from pathlib import Path
import sys


def conform(master, plan):
    if plan.get('status')!='planned' or master['fps']!=30 or plan['fps']!=30:
        raise ValueError('Expected reviewed 30 fps inputs')
    original=master['events']
    by_id={e['id']:e for e in original}
    if len(by_id)!=len(original):
        raise ValueError('Duplicate event')
    chosen=[v['id'] for v in plan['shots']]
    if not chosen or chosen!=[e['id'] for e in original if e['id'] in chosen]:
        raise ValueError('Reordering needs new narration review')
    events=[]
    caps=[]
    mapping=[]
    cursor=0
    for e in original:
        a,b=e['start'],e['end']
        if a!=cursor or not a<b<=master['frames'] or b-a!=e['frames']:
            raise ValueError('Bad source span')
        cursor=b
        if e['id'] not in chosen:
            if e['required']:raise ValueError('Missing required scene')
            continue
        v=plan['shots'][len(events)]
        if v['start']!=len(mapping) or v['end']!=len(mapping)+b-a:
            raise ValueError('Inconsistent destination time')
        if (e['text'],e['source'],b-a)!=(v['text'],v['source'],v['frames']):
            raise ValueError('Variant needs a new recording or render')
        shift=len(mapping)-a
        events.append(dict(e,start=a+shift,end=b+shift))
        mapping.extend(range(a,b))
        for c in master['caps']:
            if c['end']<=a or c['start']>=b: continue
            if not a<=c['start']<c['end']<=b: raise ValueError('Split caption')
            new=dict(c,start=c['start']+shift,end=c['end']+shift)
            if 'chars' in c:
                if any(not c['start']<=x[1]<c['end'] for x in c['chars']):
                    raise ValueError('Timestamp outside caption')
                new['chars']=[[ch,frame+shift,exact] for ch,frame,exact in c['chars']]
            caps.append(new)
    if cursor!=master['frames'] or len(mapping)!=plan['frames'] or len(mapping)>plan['budget_frames']:
        raise ValueError('Invalid total')
    return dict(fps=30,events=events,caps=caps,frames=len(mapping),map=mapping)


if __name__=='__main__':
    read=lambda path:json.loads(Path(path).read_text('utf-8-sig'))
    print(json.dumps(conform(read(sys.argv[1]),read(sys.argv[2])),ensure_ascii=False))
