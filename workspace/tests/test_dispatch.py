import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import dispatch as d
from plan import Plan,validate
from host import decode
from runner import run_process,Cancelled,parse_json


class Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        def action(script,**options):
            return dict(argv=['{python}','-c',script],timeout=4,**options)
        self.config={'demo':{'root':str(self.root),'models':['claude','harness'],'actions':{
            'ok':action("print('[3, 5]')",json=True),
            'conditional':action("from pathlib import Path;import sys;sys.exit(int(not Path('go').exists()))"),
            'missing':action("pass",artifacts=['no.bin']),
            'preset':dict(argv=['{python}','-c','import sys;print(sys.argv[1])','{mode}'],
                          options={'mode':['quick','full']},timeout=5),
            'watch':action('pass',watch=['flag.txt'])
        }}}
        for p in (patch.object(d,'STATE',self.root/'.state'),patch('plan.catalog',return_value=self.config)):
            p.start()
            self.addCleanup(p.stop)

    def plan(self,*steps,**fields):
        return Plan.model_validate(dict(id='test',project='demo',goal='test',acceptance='ok',
            steps=list(steps or [dict(id='x',action='ok')])) | fields)

    def test_invalid_ids(self):
        for v in ('../x','a:b','con','prn','nul','hello.', 'UP','x/y','x\njunk','com1'):
            with self.subTest(v=v), self.assertRaises(ValueError):
                self.plan(id=v)

    def test_graph(self):
        for needs in (['x'],['z'],['x','x']):
            with self.assertRaises(ValueError):
                self.plan(dict(id='x',action='ok',needs=needs))
        with self.assertRaises(ValueError):
            self.plan(dict(id='x',action='ok'),dict(id='x',action='ok'))
        with self.assertRaises(ValueError):
            self.plan(dict(id='a',action='ok',needs=['b']),dict(id='b',action='ok',needs=['a']))
        plan=self.plan(dict(id='a',action='ok',needs=['b']),dict(id='b',action='ok'))
        self.assertEqual(d.preview(plan)['ordered'],['b','a'])

    def test_arbitrary_commands_and_options_denied(self):
        with self.assertRaises(ValueError):
            self.plan(command='invoke')
        with self.assertRaises(ValueError):
            validate(self.plan(dict(id='x',action='powershell')))
        for v in ('bad','test ; exit','/tmp','quick|next'):
            with self.assertRaises(ValueError):
                validate(self.plan(dict(id='x',action='preset',options=dict(mode=v))))
        validate(self.plan(dict(id='x',action='preset',options=dict(mode='quick'))))

    def test_models_must_be_explicit(self):
        steps=[dict(id='m'+str(i),action='harness',instruction='answer') for i in range(4)]
        with self.assertRaises(ValueError):
            self.plan(steps[0])
        with self.assertRaises(ValueError):
            self.plan(*steps,allow_model=True)
        self.config['demo']['models']=[]
        with self.assertRaises(ValueError):
            validate(self.plan(steps[0],allow_model=True))

    def test_numeric_input_limits(self):
        self.config['demo']['actions']['preset']['options']={'mode':dict(type='integer',min=1,max=20)}
        for val in (0,21,False,'5','2.4',2.7):
            with self.subTest(val=val),self.assertRaises(ValueError):
                validate(self.plan(dict(id='x',action='preset',options={'mode':val})))
        for val in (1,20):
            validate(self.plan(dict(id='x',action='preset',options={'mode':val})))

    def test_cannot_override_interpreter(self):
        self.config['demo']['actions']['preset']['options']={'python':['malicious']}
        with self.assertRaises(ValueError):
            validate(self.plan(dict(id='x',action='preset',options={'python':'malicious'})))

    def test_fail_closed_and_resume(self):
        p=self.plan(dict(id='first',action='ok'),dict(id='next',action='conditional',needs=['first']),
                    dict(id='last',action='ok',needs=['next']))
        r=d.submit(p)
        self.assertEqual(r['status'],'failed')
        self.assertEqual(r['steps']['last']['status'],'pending')
        (self.root/'go').touch()
        r=d.resume('test')
        self.assertEqual(r['status'],'needs_review')
        self.assertEqual([v['attempts'] for v in r['steps'].values()],[1,2,1])
        self.assertEqual(json.loads((d.directory('test')/'next/attempt-2/inputs.json').read_text()),dict(first=[3,5]))

    def test_dedup_and_review(self):
        r=d.submit(self.plan())
        self.assertEqual(r,d.submit(self.plan()))
        with self.assertRaises(ValueError):
            d.submit(self.plan(goal='different'))
        with self.assertRaises(ValueError):
            d.review('test','approved',' ')
        self.assertEqual(d.review('test','approved','checked')['status'],'approved')
        with self.assertRaises(ValueError):
            d.resume('test')

    def test_tamper(self):
        d.submit(self.plan())
        (d.directory('test')/'x/attempt-1/result.json').write_text('null')
        for fn in (lambda:d.result('test','x'),lambda:d.submit(self.plan()),lambda:d.review('test','approved','reviewed')):
            with self.assertRaisesRegex(ValueError,'changed'):
                fn()

    def test_missing_artifact(self):
        self.assertEqual(d.submit(self.plan(dict(id='x',action='missing')))['status'],'failed')

    def test_changed_watch(self):
        f=self.root/'flag.txt'
        p=self.plan(dict(id='x',action='watch'))
        f.write_text('A')
        d.submit(p)
        f.write_text('B')
        with self.assertRaises(ValueError):
            d.submit(p)

    def test_failed_model_no_blind_retry(self):
        p=self.plan(dict(id='x',action='claude',instruction='synthetic'),allow_model=True)
        with patch('runner.run_process',return_value=(1,'hidden','private')) as run:
            self.assertEqual(d.submit(p)['status'],'failed')
            d.submit(p)
            with self.assertRaisesRegex(ValueError,'retry_models'):
                d.resume('test')
            self.assertEqual(run.call_count,1)
            d.resume('test',retry_models=True)
            self.assertEqual(run.call_count,2)
        saved=(d.directory('test')/'state.json').read_text()
        self.assertNotIn('private',saved)
        self.assertNotIn('hidden',saved)

    def test_no_automatic_model_context(self):
        p=self.plan(dict(id='x',action='ok'),dict(id='m',action='claude',needs=['x'],
            instruction='only packet',output='json'),allow_model=True,goal='PRIVATE_EXAMPLE')
        msg = json.dumps(dict(type='result',subtype='success',is_error=False,result='[1, 2]'))
        local=run_process
        def fake(argv,*args):
            if '--model' in argv:
                self.assertNotIn('PRIVATE_EXAMPLE',args[-1])
                self.assertNotIn('[3, 5]',args[-1])
                self.assertIn('only packet',args[-1])
                return 0,msg,''
            return local(argv,*args)
        with patch('runner.run_process',side_effect=fake):
            self.assertEqual(d.submit(p)['status'],'needs_review')
        self.assertEqual(d.result('test','m')['untrusted_result'],[1,2])

    def test_status_protocol(self):
        msg='{"type":"thinking","text":"ignore"}\n{"type":"final","text":"answer","reason":{"kind":"completed"}}'
        value,stats=decode('harness',msg)
        self.assertEqual(value,'answer')
        self.assertIsNone(stats['reported'])
        for kind,bad in [('claude','{"is_error":true}'),('harness','{"type":"status"}'),
                         ('harness',msg.replace('completed','error')),('harness',msg+'\n{"type":"error"}')]:
            with self.assertRaises(ValueError):
                decode(kind,bad)
        self.assertEqual(parse_json('```json\n[1]\n```'),[1])
        with self.assertRaises(ValueError):
            parse_json('[NaN]')

    def test_cancel_and_resume(self):
        with patch.object(d,'launch',return_value=None):
            d.submit(self.plan())
        self.assertTrue(d.cancel('test')['cancel_requested'])
        self.assertEqual(d.worker('test')['status'],'cancelled')
        self.assertEqual(d.resume('test')['status'],'needs_review')

    def test_terminate_process(self):
        for exc in [TimeoutError,Cancelled]:
            start=time.monotonic()
            with self.assertRaises(exc):
                run_process([sys.executable,'-c','import time;time.sleep(8)'],self.root,
                    0.45 if exc is TimeoutError else 6,
                    lambda: exc is Cancelled and time.monotonic()-start>.2)
            self.assertLess(time.monotonic()-start,5)

    def test_lock_blocks_reentry(self):
        with patch.object(d,'launch',return_value=None):
            d.submit(self.plan())
        with d.mutex('job-test'):
            with self.assertRaises(d.Timeout):
                d.resume('test')
        self.assertEqual(d.worker('test')['status'],'needs_review')


if __name__=='__main__':
    unittest.main()
