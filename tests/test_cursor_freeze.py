import unittest
from settings import Settings
from gestures import GestureDetector
from test_core import hand

class CursorFreezeTests(unittest.TestCase):
    def test_unarmed_pinch_does_not_freeze_pointer(self):
        g=GestureDetector(Settings())
        for _ in range(5):
            self.assertEqual(g.update(hand(True)), [])
            self.assertFalse(g.armed)
            self.assertFalse(g.freeze_cursor)
    def test_disabled_ring_does_not_block_arming(self):
        g=GestureDetector(Settings()); h=hand(); h[16]=h[4]
        g.update(h)
        self.assertTrue(g.armed)
        self.assertFalse(g.freeze_cursor)
    def test_scroll_requires_confirmation(self):
        g=GestureDetector(Settings()); g.update(hand()); h=hand()
        for t,p in ((8,6),(12,10)):
            h[t]=(.6,.2); h[p]=(.6,.5)
        for t,p in ((16,14),(20,18)):
            h[t]=(.6,.75); h[p]=(.6,.4)
        g.update(h); self.assertFalse(g.freeze_cursor)
        for _ in range(3): g.update(h)
        self.assertTrue(g.freeze_cursor)
