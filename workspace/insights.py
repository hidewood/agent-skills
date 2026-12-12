"""Small project context, local skill discovery, intent routing and accounting."""
import json
import argparse
import math
import os
from pathlib import Path
import uuid

import dispatch as d
from host import ROOT
from plan import Plan, read, catalog, ENGINES


def registry():
    return read(ROOT/'routes.json')


def route(project,job,intent,goal,acceptance,options=None,instruction='',allow_model=False,execute=False):
    """Exact intents only. Never silently fall back from a script to a paid model."""
    entry=registry().get(project,{}).get(intent)
    if not entry:
        raise ValueError("Unknown intent; select a registered route")
    sequence=entry['actions']
    steps=[]
    for i,key in enumerate(sequence):
        s={'id':f'step{i+1}','action':key,'needs':[] if not i else [f'step{i}']}
        if key in ENGINES:
            s['instruction']=instruction
        elif i==0:
            s['options']=options or {}
        steps.append(s)
    if not any(k in ENGINES for k in sequence) and instruction:
        raise ValueError("A local-only intent cannot accept model instructions")
    if sequence[0] in ENGINES and options:
        raise ValueError("A text task does not accept arbitrary options")
    plan=Plan.model_validate(dict(id=job,project=project,goal=goal,acceptance=acceptance,
                                  steps=steps,allow_model=allow_model))
    return (d.submit(plan,background=True) if execute else
            dict(**d.preview(plan),actions=sequence,why=entry['why']))


def jobs():
    for p in (d.STATE/'jobs').glob('*/state.json'):
        yield read(p)


def project_memory(project,limit=5):
    if project not in catalog():
        raise ValueError('Unknown project')
    mem=d.STATE/'memory'/f'{project}.json'
    decisions=read(mem) if mem.exists() else []
    reviewed=sorted((dict(id=x['plan']['id'],status=x['status'],updated=x['updated'],
                          note=x['note'][:500]) for x in jobs()
                     if x['plan']['project']==project and x['status'] in ['approved','rejected']),
                    key=lambda row:row['updated'],reverse=True)
    return {'decisions':decisions[-limit:],'reviews':reviewed[:limit]}


def remember(project,note):
    if project not in catalog() or not note.strip() or len(note)>600:
        raise ValueError("Expected known project and 1-600 character decision")
    folder=d.STATE/'memory'
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{project}.json'
    with d.mutex('memory-'+project,5):
        rows=read(path) if path.exists() else []
        if not rows or rows[-1]['note']!=note.strip():
            rows.append(dict(time=d.timestamp(),note=note.strip()))
            tmp=folder/(uuid.uuid4().hex+'.tmp')
            tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
            os.replace(tmp,path)
    return project_memory(project)


def discover(query=''):
    """Index only top-level manifests. Never import code or trust a discovered command."""
    base=(ROOT / catalog()['skills']['root']).resolve()
    names=base/'skills/shared-skill-index/names.json'
    labels=read(names) if names.exists() else {}
    paths=[base/'skills']
    if base.name=='agent-skills' and base.parent.name=='SharedSkills':
        paths.append(base.parent/'library')
    for p in os.environ.get('DISPATCH_SKILL_ROOTS','').split(os.pathsep):
        if p:
            paths.append(Path(p))
    actions={}
    for key,p in catalog().items():
        for name,s in p['actions'].items():
            if s.get('skill'):
                actions.setdefault(s['skill'],[]).append(key+'.'+name)
    found={}
    for folder in paths:
        for p in sorted(folder.glob('*/SKILL.md')):
            if not p.is_file():
                continue
            name=p.parent.name
            title,category,*aliases=labels.get(name,[name,'其他'])
            with p.open('r',encoding='utf-8-sig',errors='replace') as f:
                lines=f.read(4096).splitlines()
            description=next((s[12:].strip() for s in lines if s.startswith('description:')),'')
            row=found.setdefault(name,dict(id=name,title=title,category=category,description=description[:150],
                                            actions=actions.get(name,[]),sources=set(),aliases=aliases))
            row['sources'].add(str(p.resolve()))
    out=[]
    for row in found.values():
        row['sources']=len(row['sources'])
        if query.casefold() in json.dumps(row,ensure_ascii=False).casefold():
            out.append(row)
    return sorted(out,key=lambda r:(r['category'],r['title']))


def measure(action,entry,prices):
    model=entry.get('model') or {}
    u=model.get('usage') or {}
    a=u.get('input_tokens',u.get('inputTokens'))
    b=u.get('output_tokens',u.get('outputTokens'))
    cached=u.get('cache_read_input_tokens',u.get('cacheReadTokens',0))
    written=u.get('cache_creation_input_tokens',0)
    price=prices.get(action,{}).get(model.get('requested',''))
    fee=None
    if price and a is not None and b is not None:
        # Use the configured provider's own input accounting convention.
        fresh=a-cached if price['input_includes_reads'] else a
        rates=[price[k] for k in ['input','output','read','write']]
        if min(fresh,b,cached,written)>=0 and all(math.isfinite(r) and r>=0 for r in rates):
            fee=sum(x*y for x,y in zip([fresh,b,cached,written],rates))/1e6
    return dict(client=action,requested=model.get('requested'),input=a,output=b,cache_read=cached,
                cache_write=written,estimated=fee)


def report():
    config=ROOT/'pricing.local.json'
    pricing=read(config) if config.exists() else {}
    rows=[]
    for doc in jobs():
        calls=[]
        retries=0
        seconds=0
        for s in doc['plan']['steps']:
            records=doc['history'][s['id']]
            retries+=max(0,len(records)-1)
            for rec in records:
                seconds+=rec.get('seconds',0)
                if s['action'] in ENGINES:
                    calls.append(measure(s['action'],rec,pricing.get('clients',{})))
        rows.append(dict(job=doc['plan']['id'],goal=doc['plan']['goal'],project=doc['plan']['project'],
                         status=doc['status'],updated=doc['updated'],seconds=round(seconds,2),
                         retries=retries,calls=calls))
    rows.sort(key=lambda x:x['updated'],reverse=True)
    calls=[c for r in rows for c in r['calls']]
    total=len(rows)
    prices=[c['estimated'] for c in calls]
    return dict(jobs=rows,stats=dict(total=total,approved=sum(r['status']=='approved' for r in rows),
        failed=sum(r['status']=='failed' for r in rows),review=sum(r['status']=='needs_review' for r in rows),
        retried=sum(r['retries']>0 for r in rows),
        rejected=sum(r['status']=='rejected' for r in rows),
        retry_rate=round(sum(r['retries']>0 for r in rows)/total,4) if total else 0,
        calls=len(calls),missing_usage=sum(c['input'] is None or c['output'] is None for c in calls),
        input=sum(c['input'] or 0 for c in calls),output=sum(c['output'] or 0 for c in calls),
        seconds=round(sum(r['seconds'] for r in rows),2),
        fee=round(sum(prices),6) if prices and None not in prices else None,
        currency=pricing.get('currency')))


def dashboard():
    data=report()
    data.update(skills=discover(),routes=registry(),memory={k:project_memory(k) for k in catalog()})
    template=(ROOT/'dashboard.html').read_text('utf8')
    html=template.replace('/*PAYLOAD*/',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c'))
    d.STATE.mkdir(parents=True,exist_ok=True)
    path=d.STATE/'index.html'
    tmp=path.with_name(uuid.uuid4().hex+'.tmp')
    tmp.write_text(html,'utf8')
    os.replace(tmp,path)
    return dict(path=str(path),skills=len(data['skills']),stats=data['stats'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['dashboard','summary','memory','remember','find','routes'])
    parser.add_argument('arg',nargs='?',default='')
    parser.add_argument('note',nargs='?',default='')
    a=parser.parse_args()
    output={'dashboard':dashboard,'summary':lambda:report()['stats'],'memory':lambda:project_memory(a.arg),
            'remember':lambda:remember(a.arg,a.note),'find':lambda:discover(a.arg),'routes':registry}
    print(json.dumps(output[a.command](),ensure_ascii=False,indent=2))
