import unittest
from unittest.mock import patch
from settings import Settings
from gestures import GestureDetector
from calibration import thresholds
from test_core import hand

class ModernTests(unittest.TestCase):
    def test_remap_and_release(self):
        s=Settings(); s.set('index_action',4); g=GestureDetector(s)
        g.update(hand()); g.update(hand(True))
        self.assertEqual(g.update(hand(True)), [('middle_click',None)])
        g.update(hand()); s.set('index_action',1); g.update(hand()); g.update(hand(True))
        self.assertEqual(g.update(hand(True)), [('left_down',None)])
        s.set('index_action',0)
        self.assertEqual(g.update(hand(True)), [('left_up',None)])
    def test_classic_ring(self):
        s=Settings(); s.set('gesture_mode',0); g=GestureDetector(s); g.update(hand())
        h=hand(); h[16]=h[4]; g.update(h)
        self.assertEqual(g.update(h), [('double_click',None)])
    def test_fist_and_palm(self):
        g=GestureDetector(Settings()); fist=hand(); palm=hand()
        for t,p in ((8,6),(12,10),(16,14),(20,18)):
            fist[t]=(.5,.75); fist[p]=(.5,.4)
            palm[t]=(.5,.2); palm[p]=(.5,.5)
        with patch('gestures.time.monotonic', return_value=1): g.update(fist)
        with patch('gestures.time.monotonic', return_value=2): self.assertEqual(g.update(fist), [('pause',None)])
        with patch('gestures.time.monotonic', return_value=3): self.assertEqual(g.update(fist), [])
        with patch('gestures.time.monotonic', return_value=4): g.update(palm)
        with patch('gestures.time.monotonic', return_value=5): self.assertEqual(g.update(palm), [('resume',None)])
    def test_calibration(self):
        p,r=thresholds([.8]*20,[.1]*20)
        self.assertLess(p,r); self.assertGreater(p,.1)
        with self.assertRaises(ValueError): thresholds([.2]*20,[.19]*20)
    def test_horizontal_scroll(self):
        g=GestureDetector(Settings()); h=hand()
        for t,p in ((8,6),(12,10)):
            h[t]=(.6,.2); h[p]=(.6,.5)
        for t,p in ((16,14),(20,18)):
            h[t]=(.6,.75); h[p]=(.6,.4)
        for _ in range(6): g.update(h)
        moved=[(x+.15,y) for x,y in h]
        self.assertTrue(any(n=='hscroll' for n,_ in g.update(moved)))
