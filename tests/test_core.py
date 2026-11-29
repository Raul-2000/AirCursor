import unittest
from unittest.mock import patch, Mock
import tempfile
from pathlib import Path
import settings
from settings import Settings
from gestures import GestureDetector
from cursor_control import CursorController, _PyAutoGuiBackend


def hand(pinch=False):
    lm = [(0.5, 0.5)] * 21
    lm[0] = (.5,.8)
    lm[9] = (.5,.5)
    lm[4] = (.2,.5)
    lm[8] = (.2,.5) if pinch else (.5,.3)
    lm[12] = (.6,.3)
    lm[16] = (.7,.3)
    return lm

class CoreTests(unittest.TestCase):
    def test_rearm(self):
        g = GestureDetector(Settings())
        for _ in range(5): self.assertEqual(g.update(hand(True)), [])
        g.update(hand())
        self.assertEqual(g.update(hand(True)), [])
        self.assertEqual(g.update(hand(True)), [('left_down', None)])
        self.assertEqual(g.reset(), [('left_up', None)])
        for _ in range(5): self.assertEqual(g.update(hand(True)), [])
        g.update(hand())
        g.update(hand(True))
        self.assertEqual(g.update(hand(True)), [('left_down', None)])
        self.assertEqual(g.update(hand()), [('left_up', None)])

    def test_mapping(self):
        self.assertEqual(CursorController._remap(.2,.2),0)
        self.assertAlmostEqual(CursorController._remap(.8,.2),1)
        self.assertEqual(CursorController._remap(-1,.2),0)

    def test_release_at_corner(self):
        b = _PyAutoGuiBackend.__new__(_PyAutoGuiBackend)
        b.pg = Mock(FAILSAFE=True)
        b.pg.mouseUp.side_effect = lambda **kw: self.assertFalse(b.pg.FAILSAFE)
        b.safe_release('left')
        self.assertTrue(b.pg.FAILSAFE)

    def test_release_failure_closes_backend(self):
        b = Mock(name='backend'); b.name='fake'; b.size=(100,100)
        with patch('cursor_control._make_backend', return_value=(b,'')):
            c=CursorController()
        c.mouse_down()
        b.safe_release.side_effect=RuntimeError('failure')
        with self.assertRaises(RuntimeError): c.close()
        b.close.assert_called_once()

    def test_profiles(self):
        with tempfile.TemporaryDirectory() as d, patch.object(settings,'PROFILES_DIR',d):
            s=Settings(); s.set('smoothing',8); s.save()
            t=Settings(); t.load_into('default'); self.assertEqual(t.smoothing,8)
            Path(d,'default.json').write_text('[]'); t.load_into('default'); self.assertEqual(t.smoothing,5)
            Path(d,'default.json').write_text('{"smoothing": NaN}'); t.load_into('default'); self.assertEqual(t.smoothing,5)

    def test_adaptive_filter(self):
        with patch('cursor_control._make_backend',return_value=(None,'')):
            c=CursorController(screen=(1000,1000))
        x,_=c.update(.8,.5,Settings())
        self.assertGreater(x,500); self.assertLess(x,1000)
        c.reset_filter(); self.assertIsNone(c._last_update)

if __name__=='__main__': unittest.main()
