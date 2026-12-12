"""Reproduce a trusted, pre-reviewed change on an explicit source snapshot.

This is file isolation, not an execution sandbox. Never feed untrusted tests or
arbitrary model edits directly into this program.
"""
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def source(root, value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./-]*',value):
        raise ValueError("Invalid relative file name")
    p=root / value
    if any(i in ('','..','.') or i.startswith('.') for i in value.split('/')):
        raise ValueError("Invalid relative file path")
    if p.resolve()!=p or not p.is_file():
        raise ValueError("Missing file or link")
    return p


def test(stage,pattern,target):
    if not re.fullmatch(r'test_[A-Za-z0-9_]+\.py',pattern):
        raise ValueError('Use a registered unittest file')
    p=subprocess.run([sys.executable,'-I','-B','-X','utf8','-m','unittest','discover',
                      '-s','.', '-p',pattern,'-v'],cwd=stage,timeout=45,
                     capture_output=True,encoding='utf8',errors='replace')
    text=p.stdout+p.stderr
    target.write_text(text,'utf8')
    ran=re.search(r'Ran (\d+) tests?',text)
    if not ran or int(ran[1])==0 or 'ERROR:' in text or 'skipped=' in text:
        raise ValueError("No reliable regression results")
    return p.returncode,int(ran[1])


def run(manifest,output):
    root=manifest.resolve().parent
    data=json.loads(manifest.read_text('utf-8-sig'))
    if not data['files'] or len(data['files'])>100 or not data['edits']:
        raise ValueError('Invalid source selection')
    selected={k:source(root,k) for k in data['files']}
    if data['suite'] not in selected:
        raise ValueError('Unregistered tests')
    original={k:p.read_bytes() for k,p in selected.items()}
    candidate={k:raw.decode('utf8').replace('\r\n','\n') for k,raw in original.items()}
    initial=candidate.copy()
    for edit in data['edits']:
        k=edit["file"]
        if k not in candidate or k==data['suite'] or not edit['before'] or candidate[k].count(edit['before'])!=1:
            raise ValueError("Changes require a unique registered context; tests stay fixed")
        candidate[k]=candidate[k].replace(edit['before'],edit['after'])
    target=output/'snapshot'
    target.mkdir()
    diff=[]
    for k,body in initial.items():
        (target/k).parent.mkdir(exist_ok=True,parents=True)
        (target/k).write_text(body,'utf8',newline='\n')
        diff.extend(difflib.unified_diff(body.splitlines(True),candidate[k].splitlines(True),
                                        fromfile='a/'+k,tofile='b/'+k))
    if not diff:
        raise ValueError("Empty change")
    patch=output/'change.patch'
    patch.write_text(''.join(diff),'utf8',newline='\n')
    before,n=test(target,data['suite'],output/'baseline.log')
    if data.get('require_red') and before==0:
        raise RuntimeError('Regression not reproduced')
    for opt in [['--check'],[]]:
        subprocess.run(['git','-c','core.autocrlf=false','apply','--no-index','--whitespace=error-all',*opt,str(patch)],
                        cwd=target,check=True,timeout=15,
                        env=dict(os.environ,GIT_CEILING_DIRECTORIES=str(target.parent)))
    after,n2=test(target,data['suite'],output/'candidate.log')
    if any(p.read_bytes()!=original[k] for k,p in selected.items()):
        raise RuntimeError("Original files changed")
    if after or n!=n2 or any((target/k).read_bytes()!=body.encode('utf8') for k,body in candidate.items()):
        raise RuntimeError('Regression or snapshot mismatch')
    return dict(baseline_exit=before,candidate_exit=after,suites=n,source_unchanged=True,
                files={k:hashlib.sha256(b).hexdigest() for k,b in original.items()})


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]),Path(sys.argv[2]).resolve())))
