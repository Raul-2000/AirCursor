"""Hand gestures -> events (name, argument).

  left_down / left_up   thumb + index pinch   (hold = drag)
  right_click           thumb + middle pinch
  double_click          thumb + ring pinch
  scroll (n)            index + middle up, ring + pinky folded: move the hand up/down
"""
import math
import time

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_TIP, RING_TIP, MIDDLE_MCP = 0, 4, 8, 12, 16, 9
FAR = 99.0
SCROLL_ON_FRAMES, SCROLL_OFF_FRAMES = 4, 2
SCROLL_GAIN = 8.0


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class _Pinch:
    """Pinch state with hysteresis (press/release thresholds) and frame debounce."""

    def __init__(self):
        self.active = False
        self._count = 0

    def update(self, d, press, release, confirm):
        if not self.active:
            if d < press:
                self._count += 1
                if self._count >= confirm:
                    self.active = True
                    return "pressed"
            else:
                self._count = 0
        elif d > release:
            self.active = False
            self._count = 0
            return "released"
        return None

    def reset(self):
        self.active = False
        self._count = 0


class GestureDetector:
    def __init__(self, settings):
        self.s = settings
        self.left, self.right, self.double = _Pinch(), _Pinch(), _Pinch()
        self.dist = {"left": 1.0, "right": 1.0, "double": 1.0}    # shown in the overlay
        self._last_click = float("-inf")
        self.armed = False
        self._held_left = None
        self._pose_since = None
        self._pose = None
        self._pose_fired = False
        self._config = None
        # scroll state
        self.scroll_active = False
        self.freeze_cursor = False
        self._on = self._off = 0
        self._prev_y = 0.0
        self._acc = 0.0

    @property
    def left_dist(self):
        return self.dist["left"]

    @property
    def right_dist(self):
        return self.dist["right"]

    @property
    def double_dist(self):
        return self.dist["double"]

    def update(self, lm, aspect=1.0):
        s = self.s
        lm = [(x * aspect, y) for x, y in lm]
        size = _dist(lm[WRIST], lm[MIDDLE_MCP]) or 1e-6
        d = {
            "left": _dist(lm[THUMB_TIP], lm[INDEX_TIP]) / size,
            "right": _dist(lm[THUMB_TIP], lm[MIDDLE_TIP]) / size,
            "double": _dist(lm[THUMB_TIP], lm[RING_TIP]) / size,
        }
        self.dist = d
        config = (s.gesture_mode, s.index_action, s.middle_action, s.ring_action, s.pinch_press, s.release_threshold, s.confirm_frames, s.scroll_enabled, s.horizontal_scroll, s.scroll_invert)
        if self._config != config:
            events = self.reset()
            self._config = config
            if events:
                return events
        modern = bool(s.gesture_mode)
        actions = dict(zip(("left", "right", "double"), (int(s.index_action), int(s.middle_action), int(s.ring_action)))) if modern else {"left":1,"right":2,"double":3}
        enabled = [k for k in actions if actions[k]]
        active_min = min((d[k] for k in enabled), default=FAR)
        if modern:
            w = lm[WRIST]
            extended = [_dist(w, lm[t]) > 1.12 * _dist(w, lm[p]) for t,p in ((8,6),(12,10),(16,14),(20,18))]
            folded = [_dist(w, lm[t]) < .98 * _dist(w, lm[p]) for t,p in ((8,6),(12,10),(16,14),(20,18))]
            pose = 'pause' if all(folded) else 'resume' if all(extended) and min(d.values()) > s.release_threshold else None
            now = time.monotonic()
            if pose != self._pose:
                self._pose, self._pose_since, self._pose_fired = pose, now, False
            if pose == 'pause':
                self.freeze_cursor = now - self._pose_since >= .8
                events = self._release_pinches()
                self.armed = False
                self.scroll_active = False
                self._on = self._off = 0
                if not self._pose_fired and now - self._pose_since >= .8:
                    self._pose_fired = True
                    events.append(('pause', None))
                return events
            if pose == 'resume' and not self._pose_fired and now - self._pose_since >= .8:
                self._pose_fired = True
                return [('resume', None)]
        self.freeze_cursor = False
        if not self.armed:
            self.armed = active_min > s.release_threshold
            return []
        pinches = {"left": self.left, "right": self.right, "double": self.double}

        # The thumb can be near several fingers: only one pinch may own the thumb.
        owner = next((k for k, p in pinches.items() if p.active), None) or (min(enabled, key=d.get) if enabled else None)
        press, release, confirm = s.pinch_press, s.release_threshold, int(s.confirm_frames)
        res = {k: pinches[k].update(d[k] if k == owner else FAR, press, release, confirm) for k in pinches}

        events = []
        now = time.monotonic()
        for key, change in res.items():
            action = actions[key]
            if change == 'released' and self._held_left == key:
                self._held_left = None
                events.append(('left_up', None))
            elif change == 'pressed':
                if action == 1:
                    self._held_left = key
                    events.append(('left_down', None))
                elif action in (2,3,4) and now - self._last_click >= s.right_cooldown:
                    self._last_click = now
                    events.append(({2:'right_click',3:'double_click',4:'middle_click'}[action], None))

        events += self._scroll(lm, pinches, active_min)
        return events

    @property
    def pinch_candidate(self):
        """Only armed, enabled gestures can request a short pointer hold."""
        if not self.armed:
            return False
        s = self.s
        enabled = (s.index_action, s.middle_action, s.ring_action) if s.gesture_mode else (1,2,3)
        return any(action and (p.active or self.dist[k] < s.pinch_press)
                   for k,p,action in zip(("left","right","double"),(self.left,self.right,self.double),enabled))

    def _scroll(self, lm, pinches, d_min):
        s = self.s
        pose = False
        if s.scroll_enabled >= 1 and not any(p.active for p in pinches.values()) and d_min > s.release_threshold:
            w = lm[WRIST]
            ext = lambda tip, pip: _dist(w, lm[tip]) > 1.1 * _dist(w, lm[pip])
            cur = lambda tip, pip: _dist(w, lm[tip]) < 1.0 * _dist(w, lm[pip])
            pose = ext(8, 6) and ext(12, 10) and cur(16, 14) and cur(20, 18)

        if pose:
            self._on, self._off = self._on + 1, 0
        else:
            self._on, self._off = 0, self._off + 1
        x, y = lm[MIDDLE_MCP]
        if not self.scroll_active and self._on >= SCROLL_ON_FRAMES:
            self.scroll_active, self._prev_y, self._acc = True, y, 0.0
            self._prev_x, self._acc_x = x, 0.0
            self._axis = None
        elif self.scroll_active and self._off >= SCROLL_OFF_FRAMES:
            self.scroll_active = False
        if not pose and self.scroll_active:
            self._prev_x, self._prev_y = x, y
        self.freeze_cursor = self.scroll_active

        events = []
        if self.scroll_active and pose:
            dy = self._prev_y - y                    # hand moving up -> positive
            self._prev_y = y
            dx = x - self._prev_x
            self._prev_x = x
            if s.gesture_mode and s.horizontal_scroll:
                if self._axis is None and max(abs(dx), abs(dy)) > .004:
                    self._axis = 'x' if abs(dx) > abs(dy)*1.2 else 'y'
                if self._axis == 'x':
                    self._acc_x += dx * s.scroll_speed * SCROLL_GAIN * (-1 if s.scroll_invert else 1)
                    n = int(self._acc_x)
                    if n:
                        self._acc_x -= n
                        events.append(('hscroll', n))
                    return events
                if self._axis is None:
                    return events
            if abs(dy) < 0.002:
                dy = 0.0
            self._acc += dy * s.scroll_speed * SCROLL_GAIN * (-1 if s.scroll_invert >= 1 else 1)
            n = int(self._acc)
            if n:
                self._acc -= n
                events.append(("scroll", n))
        return events

    def _release_pinches(self):
        was_down = self._held_left is not None
        self._held_left = None
        for p in (self.left, self.right, self.double):
            p.reset()
        return [('left_up', None)] if was_down else []

    def reset(self):
        """Hand lost or output stopped. Returns a left_up event if a drag was in progress."""
        events = self._release_pinches()
        self._pose = self._pose_since = None
        self._pose_fired = False
        self.scroll_active = self.freeze_cursor = False
        self._on = self._off = 0
        self.armed = False
        self._acc = 0.0
        return events
