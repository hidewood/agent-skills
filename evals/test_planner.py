import copy
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'skills'/'lesson-planner'
sys.path.insert(0,str(ROOT/'scripts'))
import index_transcript as idx
import lesson_plan as lp
import measure
import recut
import visibility
import day_log


class Planner(unittest.TestCase):
    def setUp(self):
        self.d=json.loads((ROOT/'examples'/'labels.json').read_text('utf8'))

    def test_preserve_and_split(self):
        self.assertEqual(lp.run(self.d,10)['status'],'split')
        self.d['concepts'][1]['variants'][0]['reviewed']=False
        self.assertEqual(lp.run(self.d,30)['status'],'review')
        self.d['concepts'][1]['variants'][0].update(reviewed=True,text='甲3.2克')
        self.assertEqual(lp.run(self.d,30)['status'],'review')

    def test_budget(self):
        for n in range(1,61):
            p=lp.run(self.d,n)
            if p['status']=='planned':
                self.assertLessEqual(p['frames'],n*30)
                self.assertEqual(sum(e['frames'] for e in p['shots']),p['frames'])
                ids=[e['id'] for e in p['shots']]
                self.assertEqual(len(ids),len(set(ids)))
                self.assertTrue(all(g['id'] in ids for g in self.d['concepts'] if g['required']))
        self.assertEqual(lp.run(self.d,25)['status'],'planned')

    def test_decimal(self):
        self.assertEqual([m['protein_g'] for m in lp.run(self.d)['meals'].values()],
                         ['8.00','6.00','4.00'])
        row=next(iter(self.d['meals'].values()))[0]
        row['label'].update(protein_g='0.4')
        row['eaten']['quantity']=1
        self.assertEqual(lp.intake([row]*3)['protein_g'],'0.01')

    def test_unknown_and_mismatched(self):
        row=next(iter(self.d['meals'].values()))[0]
        for k,v in [('quantity',-1),('quantity','NaN'),('quantity',None),('state','raw'),('unit','mL')]:
            test=copy.deepcopy(row)
            test['eaten'][k]=v
            with self.assertRaises(ValueError):lp.intake([test])

    def test_duplicate(self):
        self.d['concepts'].append(self.d['concepts'][0])
        with self.assertRaises(ValueError):lp.run(self.d)

    def test_partial_day(self):
        row=next(iter(self.d['meals'].values()))[0]
        copied=copy.deepcopy(row)
        copied['label'].update(carb_g=8,energy_kJ='210')
        data=day_log.report({'one':[copied],'two':[row],'three':[]})
        self.assertEqual(data['meals']['one']['totals']['carb_g'],'20.00')
        self.assertIsNone(data['recorded_only']['totals']['carb_g'])
        self.assertIsNone(data['meals']['one']['totals']['energy_kcal'])
        self.assertEqual(data['unrecorded'],['three'])

    def test_window(self):
        rows=[dict(start_ms=i*100,end_ms=i*100+91,text=s) for i,s in
              enumerate(['如果选乙','按100克标','别漏掉克数'])]
        hits=idx.candidates(rows,['克'])
        self.assertEqual(len(hits),1)
        self.assertFalse(hits[0]['reviewed'])
        self.assertEqual(hits[0]['flags'],['condition','number'])
        self.assertIn('如果选乙',hits[0]['excerpt'])

    def test_probe(self):
        self.assertEqual(visibility.targets('手肘和腕，肘'),['elbow','wrist'])
        self.assertFalse(visibility.targets('呼吸'))

    def test_recut(self):
        self.d['concepts']=self.d['concepts'][:3]
        self.d['concepts'][0]['required']=False
        self.d['concepts'][2]['required']=True
        a=lp.run(self.d,20)
        b=lp.run(self.d,8)
        master=dict(fps=30,frames=a['frames'],events=a['shots'],caps=[
            dict(start=108,end=120,text='字',chars=[['字',109,True]])])
        result=recut.conform(master,b)
        self.assertEqual(result['map'][0],100)
        self.assertEqual(result['caps'][0]['chars'][0][1],9)
        bad=copy.deepcopy(b)
        bad['shots'][0]['start']+=1
        with self.assertRaises(ValueError):recut.conform(master,bad)
        bad=copy.deepcopy(master)
        bad['events'][0]['end']+=1
        with self.assertRaises(ValueError):recut.conform(bad,b)
        master['caps'][0]['start']=90
        with self.assertRaises(ValueError):recut.conform(master,b)

    def test_missing_usage(self):
        rows=[{'stage':'test','version':'1','run':'a','engine':'local','case':i,
               'seconds':i,'passed':True,'tokens':i or None} for i in range(20)]
        r=measure.summary(rows)[0]
        self.assertEqual(r['seconds_p95'],18)
        self.assertIsNone(r['tokens'])
        with self.assertRaises(ValueError):measure.summary(rows+rows)
