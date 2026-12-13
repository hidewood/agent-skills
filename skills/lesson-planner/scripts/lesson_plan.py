"""Choose complete evidence units under a runtime cap. No network or model."""
import argparse
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


def positive(x, limit=18000):
    if type(x) is not int or not 0 < x <= limit:
        raise ValueError('Positive bounded integer required')
    return x


def amount(x, allow_zero=False):
    s=str(x)
    if not s.isascii() or not s.replace('.','',1).isdigit() or len(s)>12:
        raise ValueError('Bad decimal quantity')
    q=Decimal(s)
    if q>100000 or (not allow_zero and not q):
        raise ValueError('Quantity out of range')
    return q


def portion(row):
    base,ate=row['label'],row['eaten']
    if base['unit'] not in ('g','mL','serving') or base['unit']!=ate['unit']:
        raise ValueError('Convert explicitly to the label unit')
    if base['state'] not in ('raw','cooked','as_sold') or base['state']!=ate['state']:
        raise ValueError('Match edible weight and preparation state')
    if not row['source'].strip() or not row['name'].strip():
        raise ValueError('Missing evidence')
    return amount(ate['quantity'],True),amount(base['quantity'])


def intake(rows):
    """Only protein, labelled grams. Round the sum once. Never infer missing data."""
    if not rows: raise ValueError('Missing food records')
    total=Decimal(0)
    results=[]
    fmt=lambda x: str(x.quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
    for row in rows:
        base=row['label']
        eaten,q=portion(row)
        p=amount(base['protein_g'],True)
        if base['unit']=='g' and p>q:
            raise ValueError('Protein mass exceeds serving mass')
        value=p*eaten/q
        total+=value
        results.append(dict(name=row['name'],source=row['source'],protein_g=fmt(value)))
    return dict(entries=results,protein_g=fmt(total))


def plan(doc,budget=None):
    """At most one variant per unique concept. Required qualifiers travel with it."""
    cap=positive(doc['budget_frames'] if budget is None else budget)
    groups=doc['concepts']
    if not 1<=len(groups)<=80: raise ValueError('Split the lesson into chapters')
    choices=[]
    ids=set()
    blocked=[]
    for g in groups:
        key=g['id']
        if not isinstance(key,str) or not key.strip() or key in ids:
            raise ValueError('Group repeated material under a single concept')
        ids.add(key)
        required=g.get('required',False)
        if type(required) is not bool: raise ValueError('Invalid required flag')
        valid=[]
        if not 1<=len(g['variants'])<=8: raise ValueError('Bad variant count')
        for option in g['variants']:
            n=positive(option['frames'])
            value=positive(option['value'],1000)
            line=option['text'].strip()
            if (option.get('reviewed') is not True or not line or not option['source'].strip()
                or any(not word or word not in line for word in g.get('protect',[]))):
                blocked.append([key,option.get('text','')])
                continue
            valid.append(dict(id=key,required=required,frames=n,value=value,text=line,
                              source=option['source']))
        if required and not valid:
            return dict(status='review',missing=key,blocked=blocked,shots=[])
        choices.append(valid if required else [None,*valid])
    minimum=sum(min(v['frames'] if v else 0 for v in opts) for opts in choices)
    if cap<minimum:
        return dict(status='split',minimum_frames=minimum,shots=[])
    states={0:(0,[])}
    for group in choices:
        nxt={}
        for used,(score,seq) in states.items():
            for v in group:
                cost=used+(v['frames'] if v else 0)
                gain=score+(v['value'] if v else 0)
                if cost<=cap and (cost not in nxt or nxt[cost][0]<gain):
                    nxt[cost]=(gain,seq+[v] if v else seq)
        states=nxt
    used=max(states,key=lambda k:(states[k][0],-k))
    seq=states[used][1]
    f=0
    for v in seq:
        v['start']=f
        f+=v['frames']
        v['end']=f
    return dict(status='planned' if seq else 'split',fps=30,frames=f,minimum_frames=minimum,
                budget_frames=cap,shots=seq,blocked=blocked,
                deferred=[g['id'] for g in groups if not any(v['id']==g['id'] for v in seq)])


def run(doc, seconds=None):
    out=plan(doc,None if seconds is None else positive(seconds,600)*30)
    if 'meals' in doc:
        out['meals']={key:intake(rows) for key,rows in doc['meals'].items()}
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--seconds',type=int)
    args=parser.parse_args()
    print(json.dumps(run(json.loads(args.input.read_text('utf-8-sig')),args.seconds),ensure_ascii=False))
