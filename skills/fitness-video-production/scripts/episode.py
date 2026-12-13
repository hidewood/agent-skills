"""Reproducible offline episode build, edit and audit. No model client in this path."""
import argparse
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
from studio import load,save,digest,decision
from flash_pick import resolve

ROOT=Path(__file__).resolve().parent


def verify_choice(track,evidence,card,mapping,receipt):
    selected=resolve(card,mapping,receipt)
    ok=decision(track,evidence['windows'],evidence['quotes'],evidence['anchor'],selected)
    return ok['selected']


def inputs(path):
    plan=load(path)
    base=path.parent
    items=[path,*[base/plan[k] for k in ('take','track','evidence','speech')]]
    if plan.get('choice'):items.append(base/plan['choice'])
    speech=base/plan['speech']
    items.extend(speech.parent/i['file'] for i in load(speech)['items'])
    items.extend(ROOT/n for n in ('episode.py','assemble.py','studio.py','lesson.py','fitness.py',
                                  'lesson/scene.js','lesson/study.js','lesson/player.html'))
    return hashlib.sha256(json.dumps([digest(p) for p in items]).encode()).hexdigest()


def audit(master,target):
    from lesson import check
    doc=load(master/'marks.json')
    trace=load(master/'evidence.json')
    qa=load(target/'qa.json')
    check(doc)
    frames=doc['frames']
    if len(trace['frame_map'])!=frames or qa['frames']!=frames or len(doc['events'])!=qa['events']:
        raise ValueError('Frame count mismatch')
    actual={}
    for layout,expected in [('wide','1920x1080'),('tall','1080x1920')]:
        vid=target/(layout+'.mp4')
        row=qa['exports'][layout]
        if (digest(vid)!=row['sha256'] or row['frames']!=frames or row['resolution']!=expected or
                row['deltaMs']>=1000/30 or not -20<=row['lufs']<=-12 or row['peakDbtp']>-.1):
            raise ValueError('Delivery verification failed')
        actual[layout]=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(vid),
                     '-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-'],text=True).strip()
        if actual[layout]!=row['audio']:
            raise ValueError('Audio metadata mismatch')
    base_hash=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(master/'base.mp4'),
        '-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-'],text=True).strip()
    if set(actual.values())!={base_hash}:
        raise ValueError('Audio differs between edits')
    anchor=trace['selected']['selected'][-1]
    quote=next(e for e in trace['audio'] if e['role']=='source')
    if anchor not in quote['text'] or anchor not in ''.join(t for a,b,t in doc['captions'] if quote['start']<=a<quote['end']):
        raise ValueError('Quoted words changed')
    quiz=next(e for e in doc['events'] if e['mode']=='test')
    if [trace['frame_map'][n] for n in quiz['window']]!=trace['turn_window']:
        raise ValueError('Quiz references the wrong motion')
    if any(not 1<=e['speed']<=1.12 for e in trace['audio']):
        raise ValueError('Narrator rate limit')
    if not (target/'index.html').is_file():
        raise ValueError('Missing web lesson')
    return dict(frames=frames,duration=frames/30,markers=len(doc['events']),audio_identical=True,
                quote_verified=anchor,quiz_interval=quiz['window'],external_calls=0)


def build(plan,folder,video):
    sig=inputs(plan)
    if folder.exists():
        prior=load(folder/'manifest.json')
        if (sig!=prior['input'] or video!=prior['video'] or not prior['artifacts'] or
            any(not (folder/k).resolve().is_relative_to(folder.resolve()) or
                digest(folder/k)!=v for k,v in prior['artifacts'].items())):
            raise ValueError('Inputs, code, mode or output changed. Choose a fresh folder')
        return dict(cache='hit',external_calls=0,checks=prior['checks'])
    folder.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage=Path(tmp)/'result'
        stage.mkdir()
        master=stage/'master'
        target=stage/'lesson'
        for command in [[ROOT/'assemble.py',plan,master],
                        [ROOT/'lesson.py',master/'base.mp4',master/'marks.json',target]+(['--mp4'] if video else [])]:
            subprocess.run([sys.executable,'-X','utf8',*map(str,command)],check=True,stdout=subprocess.DEVNULL)
        checks=audit(master,target) if video else load(target/'qa.json')
        if inputs(plan)!=sig:raise RuntimeError('Inputs changed during rendering')
        paths={p.relative_to(stage).as_posix():digest(p) for p in stage.rglob('*') if p.is_file()}
        save(stage/'manifest.json',dict(input=sig,video=video,artifacts=paths,checks=checks))
        stage.rename(folder)
    return dict(cache='miss',external_calls=0,checks=checks)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    p=sub.add_parser('build')
    p.add_argument('plan',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--mp4',action='store_true')
    p=sub.add_parser('audit')
    p.add_argument('master',type=Path)
    p.add_argument('lesson',type=Path)
    p=sub.add_parser('pick')
    for name in ('track','evidence','card','mapping','receipt','out'):
        p.add_argument(name,type=Path)
    a=parser.parse_args()
    if a.action=='build':
        result=build(a.plan.resolve(),a.folder.resolve(),a.mp4)
    elif a.action=='audit':
        result=audit(a.master,a.lesson)
    else:
        selected=verify_choice(load(a.track),load(a.evidence),a.card.read_text('utf-8-sig'),
                               load(a.mapping),load(a.receipt))
        save(a.out,selected)
        result=dict(selected=selected,external_calls=0)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
