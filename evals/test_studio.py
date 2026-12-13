"""No assets or external service required for motion/selection regressions."""
from pathlib import Path
import hashlib
import sys
import unittest
import tempfile
from unittest.mock import patch

HERE=Path(__file__).resolve().parents[1]/'skills/fitness-video-production/scripts'
sys.path.insert(0,str(HERE))
from studio import analyse, choose, decision, smooth, save, load
from flash_pick import resolve,request
from episode import verify_choice, build


class MotionStudy(unittest.TestCase):
    def setUp(self):
        ys=[5,5,6,5,6,5,5,5,6,5]+[1,2,3,5,7,9,7,4,3,1]
        self.trace={'height':100,'points':[[10,v,.95] for v in ys]}
        self.ev={'windows':{'A':[0,10],'B':[10,20]},'quotes':{'1':'观察方向','2':'不需要下到底'},
                 'anchor':'不需要下到底'}
        self.mapping={'take':['A','B'],'quote':[1,2],'visual':['X','Y'],'word':['下到底','不需要下到底']}
        self.receipt={'answer':[2,2,1,2],'card_sha256':hashlib.sha256(b'question').hexdigest()}

    def test_turn(self):
        sel=choose(self.trace,self.ev['windows'])
        self.assertEqual(sel['choice'],'B')
        self.assertEqual(sel['windows']['B']['turn'],15)

    def test_coverage(self):
        self.trace['points'][15]=None
        self.assertIsNone(smooth(self.trace['points'])[15])
        with self.assertRaises(ValueError):
            choose(self.trace,self.ev['windows'])

    def test_monotonic_is_not_return(self):
        self.trace['points']=[[0,i,.94] for i in range(20)]
        self.assertEqual(analyse(self.trace,0,20)['state'],'partial')

    def test_resolve(self):
        self.assertEqual(verify_choice(self.trace,self.ev,'question',self.mapping,self.receipt),
                         ['B','2','X','不需要下到底'])

    def test_reject_restated_options_or_wrong_choice(self):
        for bad in (['完整示范',2,1,2],[2,2,1,1],[1,2,1,2],[2,2,2,2],[2,True,1,2],[2,2,1,3]):
            with self.assertRaises(ValueError):
                verify_choice(self.trace,self.ev,'question',self.mapping,self.receipt|{'answer':bad})

    def test_reject_stale_answer(self):
        with self.assertRaises(ValueError):
            resolve('changed',self.mapping,self.receipt)

    def test_no_key_no_call(self):
        with self.assertRaises(ValueError):
            request('ignored',None)
        with self.assertRaises(ValueError):
            request('x'*1801,'dummy')

    def test_reject_ambiguous_quote(self):
        with self.assertRaises(ValueError):
            decision(self.trace,self.ev['windows'],{'1':'不要动','2':'不要转'},'不要')

    def test_changed_cache(self):
        with tempfile.TemporaryDirectory() as folder, patch('episode.inputs',return_value='id'):
            root=Path(folder)
            (root/'file.txt').write_text('changed')
            save(root/'manifest.json',dict(input='id',video=False,artifacts={'file.txt':'invalid'}))
            with self.assertRaises(ValueError):
                build(Path('unused'),root,False)
