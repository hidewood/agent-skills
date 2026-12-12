from capacity import capacity
import unittest


class Capacity(unittest.TestCase):
    def test_cuts(self):
        for args,want in [((100,100,3),1),((99,100,3),0),((203,100,3),2),
                          ((202,100,3),1),((6000,1180,3),5),((400,100,0),4)]:
            with self.subTest(args=args):
                self.assertEqual(capacity(*args),want)
