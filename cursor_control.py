"""Maps the hand position to the screen, smooths it, and (optionally) drives the real mouse.

Mouse backends:
  pyautogui  Windows, macOS, Linux on X11
  uinput     Linux on Wayland (Fedora GNOME/KDE default) - a virtual mouse via /dev/uinput
"""
import math
import os
import sys
import time

UINPUT_RANGE = 32767     # the virtual mouse reports 0..32767 on both axes; the desktop scales it to the screen

UINPUT_HELP = "Cannot create virtual mouse. Run bash setup_fedora.sh and log in again. Do not run as root."


def _is_wayland():
    return os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def _detect_screen():
    """Best-effort screen size in pixels (only used for the preview and the dead zone)."""
    try:
        import tkinter
        r = tkinter.Tk()
        r.withdraw()
        size = r.winfo_screenwidth(), r.winfo_screenheight()
        r.destroy()
        if size[0] > 0 and size[1] > 0:
            return size
    except Exception:
        pass
    return 1920, 1080


class _PyAutoGuiBackend:
    name = "pyautogui"

    def __init__(self):
        import pyautogui
        pyautogui.PAUSE = 0          # no built-in delay between actions
        pyautogui.FAILSAFE = True    # slam the mouse into a screen corner to abort
        self.pg = pyautogui
        self.size = pyautogui.size()

    def move(self, x, y, sw, sh):
        self.pg.moveTo(max(1, min(sw-2, int(x))), max(1, min(sh-2, int(y))))

    def button(self, which, down):
        (self.pg.mouseDown if down else self.pg.mouseUp)(button=which)

    def safe_release(self, which):
        old = self.pg.FAILSAFE
        try:
            self.pg.FAILSAFE = False
            self.pg.mouseUp(button=which)
        finally:
            self.pg.FAILSAFE = old

    def click(self, which):
        try:
            self.pg.click(button=which)
        finally:
            self.safe_release(which)

    def double_click(self):
        try:
            self.pg.doubleClick()
        finally:
            self.safe_release("left")

    def hscroll(self, n):
        self.pg.hscroll(int(n))

    def scroll(self, n):
        self.pg.scroll(int(n))


class _UinputBackend:
    name = "uinput"

    def __init__(self):
        from evdev import AbsInfo, UInput, ecodes as e
        self.e = e
        caps = {
            e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
            e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, UINPUT_RANGE, 0, 0, 0)),
                       (e.ABS_Y, AbsInfo(0, 0, UINPUT_RANGE, 0, 0, 0))],
            e.EV_REL: [e.REL_WHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL],
        }
        self.ui = UInput(caps, name="camera-cursor virtual mouse")
        self.size = _detect_screen()
        self._btn = {"left": e.BTN_LEFT, "right": e.BTN_RIGHT, "middle": e.BTN_MIDDLE}

    def move(self, x, y, sw, sh):
        e = self.e
        self.ui.write(e.EV_ABS, e.ABS_X, int(min(max(x / max(sw - 1, 1), 0), 1) * UINPUT_RANGE))
        self.ui.write(e.EV_ABS, e.ABS_Y, int(min(max(y / max(sh - 1, 1), 0), 1) * UINPUT_RANGE))
        self.ui.syn()

    def button(self, which, down):
        self.ui.write(self.e.EV_KEY, self._btn[which], 1 if down else 0)
        self.ui.syn()

    def click(self, which):
        try:
            self.button(which, True)
        finally:
            self.button(which, False)

    def double_click(self):
        self.click("left")
        time.sleep(0.05)
        self.click("left")

    def scroll(self, n):
        n = int(n)
        self.ui.write(self.e.EV_REL, self.e.REL_WHEEL_HI_RES, n * 120)
        self.ui.write(self.e.EV_REL, self.e.REL_WHEEL, n)
        self.ui.syn()

    def hscroll(self, n):
        self.ui.write(self.e.EV_REL, self.e.REL_HWHEEL, int(n))
        self.ui.syn()

    def close(self):
        self.ui.close()


def _make_backend(choice):
    """Returns (backend or None, error text)."""
    linux = sys.platform.startswith("linux")
    if choice == "auto":
        # On Wayland, PyAutoGUI cannot move the real cursor, so never fall back to it there.
        order = ["uinput"] if (linux and _is_wayland()) else ["pyautogui"] + (["uinput"] if linux else [])
    else:
        order = [choice]
    errors = []
    for name in order:
        try:
            return (_UinputBackend() if name == "uinput" else _PyAutoGuiBackend()), ""
        except ImportError as ex:
            errors.append(f"{name}: missing Python package ({ex}). Run: pip install -r requirements.txt")
        except Exception as ex:
            # evdev reports a missing or locked /dev/uinput as its own UInputError
            msg = f"{name}: {type(ex).__name__}: {ex}"
            errors.append(msg + ("\n" + UINPUT_HELP if name == "uinput" else ""))
    return None, "\n".join(errors)


class CursorController:
    def __init__(self, backend="auto", screen=None):
        self._b, self.error = _make_backend(backend)
        self.available = self._b is not None
        self.backend_name = self._b.name if self._b else "none"
        if screen:
            self.screen_w, self.screen_h = screen
        elif self._b:
            self.screen_w, self.screen_h = self._b.size
        else:
            self.screen_w, self.screen_h = _detect_screen()
        self.x, self.y = self.screen_w / 2, self.screen_h / 2
        if self._b and self._b.name == "pyautogui":
            try:
                self.x, self.y = self._b.pg.position()
            except Exception:
                pass
        self.mouse_is_down = False
        self.reset_filter()
        self._sent = None

    def reset_filter(self):
        self._last_update = None
        self._target = None
        self._velocity = 0.0
        self._samples = []
        self._anchor = None
        self._quiet_since = None
        self.stationary = False
        self._pinch_started = None
        self._pinch_previous = False
        self._pinch_block = False
        self._release_until = 0.0
        self._sent = None

    @staticmethod
    def _remap(v, margin):
        """Map v from [margin, 1-margin] to [0, 1], clamped."""
        span = max(1 - 2 * margin, 1e-3)
        return min(max((v - margin) / span, 0.0), 1.0)

    def update(self, nx, ny, s, *, pinch=False, released=False, now=None):
        """Adaptive filter with bounded click hold and hysteretic stationary lock."""
        from statistics import median
        now = time.monotonic() if now is None else now
        tx = self._remap(nx, s.margin_x) * (self.screen_w - 1)
        ty = self._remap(ny, s.margin_y) * (self.screen_h - 1)
        dt = min(.1, max(.001, now - self._last_update)) if self._last_update is not None else 1/30
        self._last_update = now
        scale = max(self.screen_w, self.screen_h) / 1920
        radius = max(s.dead_zone, s.stability_radius * scale)
        if not s.precision_mode:
            radius = s.dead_zone
        if pinch and not self._pinch_previous:
            self._pinch_started = now
            self._pinch_block = True
        if not pinch:
            self._pinch_block = False
        self._pinch_previous = pinch
        if released and s.click_stabilize:
            self._release_until = now + .08
        # Hold only at the start of a pinch; a sustained drag always regains motion.
        if s.click_stabilize and ((pinch and self._pinch_block and now-self._pinch_started < .12) or now < self._release_until):
            self._samples.clear()
            self._target = None
            self._velocity = 0.0
            return self.x, self.y
        self._samples.append((tx, ty))
        self._samples = self._samples[-3:]
        if s.precision_mode:
            tx, ty = (median([p[i] for p in self._samples]) for i in (0,1))
        if self._target is not None:
            speed = math.hypot(tx-self._target[0], ty-self._target[1]) / dt / max(self.screen_w, self.screen_h)
            self._velocity += (1-math.exp(-dt*10)) * (speed-self._velocity)
        self._target = (tx, ty)
        distance = math.hypot(tx-self.x, ty-self.y)
        if s.precision_mode and radius > 0:
            if self.stationary:
                if math.hypot(tx-self._anchor[0], ty-self._anchor[1]) <= radius*1.6:
                    return self.x, self.y
                self.stationary = False
                self._quiet_since = None
            if distance <= radius and self._velocity < .08:
                if self._quiet_since is None:
                    self._quiet_since = now
                if now-self._quiet_since >= .10:
                    self.stationary = True
                    self._anchor = (tx, ty)
                    return self.x, self.y
            else:
                self._quiet_since = None
        else:
            self.stationary = False
            self._quiet_since = None
        cutoff = 10 / max(s.smoothing, 1) + 4 * self._velocity
        alpha = 1 - math.exp(-2*math.pi*cutoff*dt)
        # Slow movement needs more noise rejection; fast motion keeps the smaller dead zone.
        dead = max(s.dead_zone, radius * .65 / (1 + 12*self._velocity))
        if distance > dead:
            self.x += alpha*(tx-self.x)
            self.y += alpha*(ty-self.y)
        return self.x, self.y

    @property
    def norm(self):
        return self.x / self.screen_w, self.y / self.screen_h

    # ---- real mouse output (live mode only) ----
    def move(self):
        pos = (round(self.x), round(self.y))
        if pos != self._sent:
            self._b.move(*pos, self.screen_w, self.screen_h)
            self._sent = pos

    def mouse_down(self):
        self.mouse_is_down = True
        self._b.button("left", True)

    def mouse_up(self):
        self._b.button("left", False)
        self.mouse_is_down = False

    def right_click(self):
        self._b.click("right")

    def double_click(self):
        self._b.double_click()

    def middle_click(self):
        self._b.click("middle")

    def hscroll(self, clicks):
        self._b.hscroll(clicks)

    def scroll(self, clicks):
        self._b.scroll(clicks)

    def release_all(self):
        if self.mouse_is_down and self._b:
            if hasattr(self._b, "safe_release"):
                self._b.safe_release("left")
            else:
                self._b.button("left", False)
            self.mouse_is_down = False

    def close(self):
        try:
            self.release_all()
        finally:
            if self._b and hasattr(self._b, "close"):
                self._b.close()
