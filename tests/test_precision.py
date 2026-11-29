import unittest
from unittest.mock import patch, Mock
from cursor_control import CursorController
from settings import Settings
from gestures import GestureDetector
from test_core import hand

class PrecisionTests(unittest.TestCase):
    def setUp(self):
        self.backend = Mock(); self.backend.name='fake'; self.backend.size=(1920,1080)
        with patch('cursor_control._make_backend',return_value=(self.backend,'')):
            self.c=CursorController()
        self.s=Settings()
    def update(self,x,y=.5,t=0,**kwargs):
        return self.c.update(x,y,self.s,now=t,**kwargs)
    def settle(self):
        for i in range(12): self.update(.5,t=i/30)
        self.assertTrue(self.c.stationary)
    def test_hover_jitter(self):
        self.settle(); start=(self.c.x,self.c.y)
        for i in range(12,100):
            self.assertEqual(self.update(.5+(-1)**i*.003,t=i/30),start)
    def test_unlock_and_follow(self):
        self.settle()
        for i in range(12,25): self.update(.65,t=i/30)
        self.assertFalse(self.c.stationary)
        self.assertGreater(self.c.x,1300)
    def test_pinch_hold_then_drag(self):
        self.settle(); start=self.c.x
        for i in range(12,15): self.assertEqual(self.update(.6,t=i/30,pinch=True)[0],start)
        for i in range(15,25): self.update(.7,t=i/30,pinch=True)
        self.assertGreater(self.c.x,start+100)
    def test_release_hold_expires(self):
        self.settle(); start=self.c.x
        self.assertEqual(self.update(.6,t=.4,released=True)[0],start)
        self.assertEqual(self.update(.6,t=.45)[0],start)
        for i in range(15,30): self.update(.6,t=i/30)
        self.assertGreater(self.c.x,start+100)
    def test_no_duplicate_output(self):
        self.settle(); self.c.move(); self.c.move()
        self.backend.move.assert_called_once()
        self.c.reset_filter(); self.c.move()
        self.assertEqual(self.backend.move.call_count,2)
    def test_disabled_pinch_not_candidate(self):
        g=GestureDetector(self.s); h=hand(); h[16]=h[4]; g.update(h)
        self.assertTrue(g.armed); self.assertFalse(g.pinch_candidate)
    def test_unarmed_pinch_not_candidate(self):
        g=GestureDetector(self.s); g.update(hand(True)); self.assertFalse(g.pinch_candidate)
    def test_precision_toggle_unlocks(self):
        self.settle(); self.s.set('precision_mode',0); self.update(.5,t=.5)
        self.assertFalse(self.c.stationary)
    def test_reset_clears_lock(self):
        self.settle(); self.c.reset_filter(); self.assertFalse(self.c.stationary)
        self.assertGreater(self.update(.7,t=1)[0],960)
