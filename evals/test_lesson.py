"""Exercise the marker schema using the documented synthetic example."""
import copy
import json
from pathlib import Path
import re
import sys
import unittest

DIR=Path(__file__).resolve().parents[1]/'skills/fitness-video-production'
sys.path.insert(0,str(DIR/'scripts'))
from lesson import check


class TestLesson(unittest.TestCase):
    def setUp(self):
        body=(DIR/'references/lesson.md').read_text('utf8')
        self.doc=json.loads(re.search(r'```json\n(.*?)\n```',body,re.S)[1])

    def test_documented_schema(self):
        check(self.doc)

    def test_bad_boundaries(self):
        for key,value in [('end',46),('hide',[[30,46]]),('keys',[[0,480,33]]),
                          ('keys',[[0,30,30],[0,50,40]]),('radius',-4)]:
            d=copy.deepcopy(self.doc)
            d['events'][0][key]=value
            with self.assertRaises(ValueError):
                check(d)

    def test_crop_and_rate(self):
        for key in ('wide','tall'):
            d=copy.deepcopy(self.doc)
            d['crops'][key][0]=2
            with self.assertRaises(ValueError):
                check(d)
        self.doc['fps']=25
        with self.assertRaises(ValueError):
            check(self.doc)
