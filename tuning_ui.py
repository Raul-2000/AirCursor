"""Camera overlay + settings window with sliders (OpenCV trackbars)."""
import time

import cv2
import numpy as np

from settings import SPECS, list_profiles

CAM_WIN = "Camera Cursor"
SET_WIN = "Settings"

GREEN, RED, ORANGE, YELLOW, BLUE, WHITE = (0, 220, 0), (0, 0, 255), (0, 165, 255), (0, 255, 255), (255, 200, 0), (255, 255, 255)


def _text(img, s, org, color=WHITE, scale=0.6, thick=2):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thick + 2)
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick)


def _fmt(v):
    return f"{int(v)}" if float(v) == int(v) else f"{v:g}"


class TuningUI:
    def __init__(self, settings, show_settings=True):
        self.s = settings
        self.show_settings = show_settings
        cv2.namedWindow(CAM_WIN)
        if show_settings:
            cv2.namedWindow(SET_WIN)
            for key, label, lo, hi, step, _ in SPECS:
                cv2.createTrackbar(label, SET_WIN, 0, int(round((hi - lo) / step)), lambda _v: None)
            self.push()

    # ---- sliders <-> settings ----
    def push(self):
        """Move the sliders to match the current settings."""
        if not self.show_settings:
            return
        for key, label, lo, hi, step, _ in SPECS:
            cv2.setTrackbarPos(label, SET_WIN, int(round((self.s.values[key] - lo) / step)))

    def read(self):
        """Copy slider positions into the settings."""
        if not self.show_settings:
            return
        for key, label, lo, hi, step, _ in SPECS:
            self.s.set(key, lo + cv2.getTrackbarPos(label, SET_WIN) * step)

    def window_open(self):
        try:
            return cv2.getWindowProperty(CAM_WIN, cv2.WND_PROP_VISIBLE) >= 1
        except cv2.error:
            return False

    # ---- settings panel ----
    def show_panel(self):
        if not self.show_settings:
            return
        rows = (len(SPECS) + 1) // 2
        h = 80 + 20 * rows + 130
        img = np.full((h, 560, 3), 35, np.uint8)
        mod = "*" if self.s.is_modified() else ""
        _text(img, f"Profile: {self.s.name}{mod}", (10, 24), YELLOW, 0.6, 1)
        names = list_profiles() or [self.s.name]
        line = "  ".join(f"[{n}]" if n == self.s.name else n for n in names)
        _text(img, line[:70], (10, 46), (200, 200, 200), 0.45, 1)
        for i, (key, label, *_rest) in enumerate(SPECS):
            col, row = divmod(i, rows)
            _text(img, f"{label}: {_fmt(self.s.values[key])}", (10 + col * 280, 78 + row * 20), WHITE, 0.45, 1)
        y = 78 + rows * 20 + 22
        for line in ("C: dry run / LIVE      P: pause      Q / Esc: quit",
                     "S: save   U: undo changes   R: factory defaults",
                     "[ and ]: previous / next profile    N: new profile",
                     "* = unsaved changes (saved automatically on quit/switch)"):
            _text(img, line, (10, y), (180, 180, 180), 0.45, 1)
            y += 22
        cv2.imshow(SET_WIN, img)

    # ---- camera overlay ----
    def wait_key(self, delay=1):
        return cv2.waitKey(delay) & 0xFF

    def close(self):
        cv2.destroyAllWindows()

    def render(self, frame, info):
        h, w = frame.shape[:2]
        s = self.s

        # active box
        x1, y1 = int(s.margin_x * w), int(s.margin_y * h)
        x2, y2 = int((1 - s.margin_x) * w), int((1 - s.margin_y) * h)
        cv2.rectangle(frame, (x1, y1), (x2, y2), BLUE, 2)

        if info["paused"]:
            mode, col = "PAUSED", ORANGE
        elif info["live"]:
            mode, col = "LIVE CONTROL", RED
        else:
            mode, col = "DRY RUN (mouse not controlled)", GREEN
        _text(frame, mode, (10, 24), col, 0.65)
        track = "hand: OK" if info["lm"] else "hand: NOT FOUND"
        _text(frame, f"{track}   FPS {info['fps']:.0f}", (10, 50), WHITE if info["lm"] else ORANGE, 0.55)
        _text(frame, f"Profile: {s.name}{'*' if s.is_modified() else ''}", (10, 72), (200, 200, 200), 0.5, 1)

        lm, g = info["lm"], info["gestures"]
        if lm:
            def pt(i): return int(lm[i][0] * w), int(lm[i][1] * h)
            cv2.line(frame, pt(4), pt(8), GREEN if g.left.active else WHITE, 3 if g.left.active else 1)
            cv2.line(frame, pt(4), pt(12), RED if g.right.active else (150, 150, 150), 3 if g.right.active else 1)
            cv2.line(frame, pt(4), pt(16), ORANGE if g.double.active else (110, 110, 110), 3 if g.double.active else 1)
            cv2.circle(frame, pt(s.pointer_landmark), 9, YELLOW, 2)
            _text(frame, f"L {g.left_dist:.2f}  R {g.right_dist:.2f}  D {g.double_dist:.2f}  (press<{s.pinch_press:.2f})",
                  (10, 96), YELLOW, 0.45, 1)
            if g.scroll_active:
                _text(frame, "SCROLL MODE: move hand vertically/horizontally", (10, 120), YELLOW, 0.6)

        now = time.time()
        y = h - 40
        for text, until in info["flashes"]:
            if until > now:
                _text(frame, text, (10, y), GREEN, 0.8)
                y -= 30
        if info.get("message"):
            _text(frame, info["message"], (10, h - 12), ORANGE, 0.5, 1)

        # mini screen preview
        mw = 160
        mh = int(mw * info["screen_h"] / info["screen_w"])
        ox, oy = w - mw - 10, 10
        cv2.rectangle(frame, (ox, oy), (ox + mw, oy + mh), (60, 60, 60), -1)
        cv2.rectangle(frame, (ox, oy), (ox + mw, oy + mh), WHITE, 1)
        cx, cy = info["cursor_norm"]
        dot = GREEN if g.left.active else (RED if info["live"] else YELLOW)
        cv2.circle(frame, (ox + int(cx * mw), oy + int(cy * mh)), 5, dot, -1)
        _text(frame, "screen", (ox + 4, oy + mh + 16), WHITE, 0.4, 1)

        return frame

    def draw(self, frame, info):
        cv2.imshow(CAM_WIN, self.render(frame, info))
