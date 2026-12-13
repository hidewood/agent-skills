import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import bridge
import dispatch as d
from packet import receive
import plan
import project as p
import job_queue as queue
import runner


class Projects(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name).resolve()
        for m in (patch.object(d,'STATE',self.path/'.state'),patch.object(p,'PROJECTS',self.path/'projects')):
            m.start()
            self.addCleanup(m.stop)
        self.cfg={'demo':dict(root=str(self.path),models=['claude','harness'],parallel_clients=True,
            actions={'sync':dict(argv=['{python}','-c','print(123)'],json=True,parallel_safe=True,timeout=10),
            'fail':dict(argv=['{python}','-c','raise SystemExit(1)'],timeout=5),
            'packet':dict(argv=['{python}','-I',str(d.ROOT/'packet.py'),'{inputs}'],
                          json=True,timeout=10,parallel_safe=True)})}
        mock=patch('plan.catalog',return_value=self.cfg)
        mock.start()
        self.addCleanup(mock.stop)

    def plan(self,steps=None):
        return plan.Plan.model_validate(dict(id='offline-01',project='demo',goal='check',acceptance='all',
            parallelism=2,steps=steps or [dict(id='a',action='sync'),dict(id='b',action='sync'),
                                        dict(id='c',action='sync',needs=['a','b'])]))

    def test_parallel_dag(self):
        gate=threading.Barrier(2,timeout=4)
        seen=[]
        def run(proj,step,folder,inputs,*args):
            if step.id in ('a','b'):gate.wait()
            else:self.assertEqual(inputs,dict(a=123,b=123))
            seen.append(step.id)
            runner.execute(proj,step,folder,inputs,*args)
        with patch('dispatch.execute',side_effect=run):
            res=d.submit(self.plan())
        self.assertEqual(res['status'],'needs_review',res)
        self.assertEqual(seen[-1],'c')

    def test_exclusive(self):
        self.cfg['demo']['actions']['sync']['resource']='gpu'
        active=[]
        def run(proj,step,*args):
            active.append(step.id)
            time.sleep(.025)
            self.assertEqual(len(active),1)
            runner.execute(proj,step,*args)
            active.pop()
        with patch('dispatch.execute',side_effect=run):
            self.assertEqual(d.submit(self.plan())['status'],'needs_review')

    def test_failure_blocks_children(self):
        r=d.submit(self.plan([dict(id='a',action='fail'),dict(id='b',action='sync'),
                             dict(id='c',action='sync',needs=['a'])]))
        self.assertEqual(r['status'],'failed')
        self.assertEqual(r['steps']['c']['status'],'pending')
        self.assertEqual(r['steps']['b']['status'],'passed')

    def test_spool_cancel(self):
        d.submit(self.plan(),enqueue=True)
        d.cancel('offline-01')
        queue.serve(once=True)
        self.assertEqual(d.get('offline-01')['status'],'cancelled')
        self.assertEqual(d.resume('offline-01')['status'],'needs_review')

    def test_pinned_bridge(self):
        self.assertEqual(bridge.enqueue('../bad'),{'status':'unavailable'})
        path=self.path/'job.json'
        path.write_text(self.plan().model_dump_json())
        key=bridge.pin(path)
        self.assertEqual(bridge.progress(key)['status'],'ready')
        for _ in range(2):self.assertEqual(bridge.enqueue(key)['status'],'queued')
        self.assertEqual(len(queue.waiting()),1)
        queue.serve(once=True)
        view=bridge.progress(key)
        self.assertEqual(view['passed'],3)
        self.assertEqual(set(view),{'status','total','passed','consumer'})
        self.assertEqual(bridge.enqueue(key)['status'],'needs_review')

    def test_no_paid_pins(self):
        doc=self.plan().model_dump()
        doc.update(allow_model=True,steps=[dict(id='m',action='claude',instruction='x')])
        path=self.path/'p.json'
        p.save(path,doc)
        with self.assertRaises(ValueError):bridge.pin(path)

    def test_target(self):
        for k in ['C:/file','../../escaped','folder/.env','file.','a/.git/config','aux.js',
                  '/tmp/b','src/a:stream','src\\test.py','a//b','a/../b','cert.pem']:
            with self.assertRaises(ValueError):p.target(k)
        self.assertEqual(p.target('src/文件 1.py'),'src/文件 1.py')

    def test_ticket(self):
        data=plan.read(d.ROOT/'examples/doc-lens/tasks/first.json')
        t=p.Ticket.model_validate(data)
        lanes,off=p.make_plan(t,False,[])
        self.assertFalse(off.allow_model)
        self.assertEqual(set(lanes.values()),{'codex'})
        lanes,on=p.make_plan(t,True,['claude','harness'])
        self.assertEqual(lanes,{'search':'claude','citation':'harness'})
        self.assertTrue(on.allow_model)
        data['tasks'][1]['file']=data['tasks'][0]['file'].upper()
        with self.assertRaises(ValueError):p.Ticket.model_validate(data)

    def test_client_handoff_offline(self):
        doc=plan.read(d.ROOT/'examples/doc-lens/tasks/first.json')
        doc['project']='demo'
        ticket=p.Ticket.model_validate(doc)
        lanes,run=p.make_plan(ticket,True,['claude','harness'])
        gate=threading.Barrier(2,timeout=6)
        real=runner.run_process
        def mock(argv,*args):
            if argv[0]==sys.executable:return real(argv,*args)
            gate.wait()
            if '--model' in argv:
                return 0,json.dumps(dict(type='result',subtype='success',is_error=False,
                                       result='{"content":"alpha"}')),''
            return 0,json.dumps(dict(type='final',text='{"content":"beta"}',reason={'kind':'completed'})),''
        (self.path/'harness.yml').write_text('fake: offline')
        with patch('runner.run_process',side_effect=mock),patch.object(plan,'ROOT',self.path):
            result=d.submit(run)
        self.assertEqual(result['status'],'needs_review',result)
        self.assertEqual(d.item(d.get(ticket.id),'collect-search')['content'],'alpha')
        self.assertEqual(d.item(d.get(ticket.id),'collect-citation')['content'],'beta')
        self.assertEqual(receive({'q':{'content':'bad','path':'outside'}})['route'],'manual')

    def test_bootstrap_and_changed_snapshot(self):
        with patch('project.catalog',return_value={}), patch('project.os.environ',dict(
                os.environ,GIT_AUTHOR_NAME='Test',GIT_AUTHOR_EMAIL='test@example.org',
                GIT_COMMITTER_NAME='Test',GIT_COMMITTER_EMAIL='test@example.org')):
            repo=Path(p.new('local','sample')['directory'])
            with self.assertRaises(ValueError):p.new('local','duplicate')
        p.clean(repo)
        before=p.git(repo,'write-tree')
        p.assert_snapshot({'tree':before},repo)
        (repo/'src/demo.py').write_text('print(123)')
        with self.assertRaises(ValueError):p.assert_snapshot({'tree':before},repo)
        p.git(repo,'add','src/demo.py')
        with self.assertRaises(ValueError):p.assert_snapshot({'tree':before},repo)

    def test_changed_ownership(self):
        repo=self.path/'r'
        repo.mkdir()
        p.git(repo,'init','-b','main')
        (repo/'a').write_text('x')
        p.git(repo,'add','a')
        p.git(repo,'-c','user.name=Test','-c','user.email=test@example.org','commit','-m','base')
        task=p.Task(id='one',file='a',instruction='x')
        with patch('project.checkout',return_value=repo),patch('project.branch',return_value='main'):
            (repo/'b').write_text('outside')
            with self.assertRaisesRegex(ValueError,'outside task'):p.check_lane({'start':p.head(repo)},task)

    def test_failed_qa_requires_retest_and_records_handoff(self):
        job='fix-01'
        b=dict(ticket=dict(id=job,suite='python',acceptance='approved',tasks=[dict(id='case',file='a')]),
               tree='abc',actors={'case':'claude'},paths={'case':'temp'},status='review_diff')
        p.record(b)
        with patch('project.candidate',return_value=self.path),patch('project.git'),patch('project.assert_snapshot'):
            with patch('project.run_process',return_value=(0,'Ran 0 tests in 1s','')):
                out=p.test(job,'abc')
                self.assertEqual(out['status'],'test_failed')
                self.assertEqual(plan.read(out['handoff'])['tasks'][0]['owner'],'codex')
            with self.assertRaises(ValueError):p.deliver(job,'abc','ok')
            with self.assertRaises(ValueError):p.test(job,'xyz')
            with patch('project.run_process',return_value=(0,'Ran 5 tests in 1s','')):
                out=p.test(job,'abc')
                self.assertEqual(out['status'],'tested')
                self.assertIsNone(out['handoff'])
            with self.assertRaises(ValueError):p.deliver(job,'old','ok')
