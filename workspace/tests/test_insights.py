import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import insights as info
import dispatch as d
from isolate import run, source
from remote_status import counts


class Extensions(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)
        lock=patch.object(d,'STATE',self.root)
        lock.start()
        self.addCleanup(lock.stop)

    def test_isolation(self):
        manifest=d.ROOT/'examples/repair/repair.json'
        data=run(manifest,self.root)
        self.assertTrue(data['source_unchanged'])
        self.assertEqual(data['candidate_exit'],0)
        self.assertNotEqual(data['baseline_exit'],0)
        self.assertIn('+    return (length + gap)',(self.root/'change.patch').read_text())

    def test_escape(self):
        for v in ('../file','/etc/data','D:/escape','a/.env','a/../../f'):
            with self.assertRaises(ValueError):
                source(self.root,v)

    def test_route(self):
        call=dict(project='engineering',job='calc-1',intent='calculate',goal='calc',acceptance='ok')
        out=info.route(**call,options=dict(length_mm=100,piece_mm=100,gap_mm=5))
        self.assertEqual(out['actions'],['stock'])
        self.assertEqual(out['model_calls'],[])
        with self.assertRaises(ValueError):
            info.route(**(call|{'intent':'unknown'}))
        with self.assertRaises(ValueError):
            info.route(**(call|{'intent':'draft'}),instruction='not authorized')

    def test_cost(self):
        rec={'model':dict(requested='sample',usage=dict(inputTokens=20,outputTokens=30,cacheReadTokens=10))}
        self.assertIsNone(info.measure('test',rec,{})['estimated'])
        p={'test':{'sample':dict(input_includes_reads=True,input=1,output=3,read=.5,write=0)}}
        self.assertAlmostEqual(info.measure('test',rec,p)['estimated'],105/1e6)
        self.assertIsNone(info.measure('test',{},p)['estimated'])

    def test_discovery_does_not_grant_permissions(self):
        folder=self.root/'new-sample'
        folder.mkdir()
        (folder/'SKILL.md').write_text('---\nname: new-sample\ndescription: test-unique-string\n---\n')
        with patch('insights.os.environ',dict(os.environ,DISPATCH_SKILL_ROOTS=str(self.root))):
            matches=info.discover('test-unique-string')
            self.assertEqual(len(matches),1)
            self.assertEqual(matches[0]['actions'],[])

    def test_private_notes(self):
        for _ in range(2):
            info.remember('engineering','only local </script><script>bad()</script>')
        self.assertEqual(len(info.project_memory('engineering')['decisions']),1)
        self.assertNotIn('only local',str(counts()))
        out=Path(info.dashboard()['path']).read_text('utf8')
        self.assertNotIn('<script>bad()',out)

    def test_aggregate_bridge(self):
        p=d.Plan.model_validate(dict(id='secret-name',project='engineering',goal='private test',
            acceptance='positive',steps=[dict(id='calc',action='stock',
                options=dict(length_mm=100,piece_mm=100,gap_mm=5))]))
        d.submit(p)
        result=counts()
        self.assertEqual(result['counts']['needs_review'],1)
        self.assertNotIn('secret-name',str(result))
        self.assertNotIn('private test',str(result))


if __name__=='__main__':
    unittest.main()
