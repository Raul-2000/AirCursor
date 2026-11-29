"""Tunable settings with named profiles (kept between runs).

Each profile is a small JSON file in ./profiles/. The profile you used last is
loaded automatically next time, and changes are saved when you quit or switch.
"""
import json
import math
import tempfile
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILES_DIR = os.path.join(BASE_DIR, "profiles")
LEGACY_FILE = os.path.join(BASE_DIR, "settings.json")   # from the earlier trial version

RESOLUTIONS = [(320, 240), (640, 480), (1280, 720)]

# key, label, min, max, step, default      (values are in real units)
SPECS = [
    ("smoothing",      "Smoothing",              1.0, 20.0, 0.5, 5.0),
    ("dead_zone",      "Dead zone (px)",         0.0, 30.0, 1.0, 4.0),
    ("precision_mode", "Precision mode", 0, 1, 1, 1),
    ("stability_radius", "Stability radius (px)", 2, 30, 1, 12),
    ("click_stabilize", "Click stabilisation", 0, 1, 1, 1),
    ("margin_x",       "Box margin X",           0.0, 0.40, 0.01, 0.20),
    ("margin_y",       "Box margin Y",           0.0, 0.40, 0.01, 0.20),
    ("pinch_press",    "Pinch press",            0.05, 0.60, 0.01, 0.25),
    ("pinch_release",  "Pinch release",          0.10, 0.80, 0.01, 0.40),
    ("confirm_frames", "Confirm frames",         1, 10, 1, 2),
    ("right_cooldown", "Right/dbl cooldown (s)", 0.0, 2.0, 0.1, 0.4),
    ("scroll_enabled", "Scroll 0=off 1=on",      0, 1, 1, 1),
    ("scroll_speed",   "Scroll speed",           1, 20, 1, 5),
    ("scroll_invert",  "Scroll invert",          0, 1, 1, 0),
    ("pointer",        "Pointer 0=knuckle 1=tip", 0, 1, 1, 0),
    ("camera_index",   "Camera index",           0, 5, 1, 0),
    ("gesture_mode", "Gestures 0=classic 1=modern", 0, 1, 1, 1),
    ("index_action", "Index action", 0, 4, 1, 1),
    ("middle_action", "Middle action", 0, 4, 1, 2),
    ("ring_action", "Ring action", 0, 4, 1, 0),
    ("horizontal_scroll", "Horizontal scroll", 0, 1, 1, 1),
    ("resolution",     "Resolution 0/1/2",       0, 2, 1, 1),
]
LIMITS = {k: (lo, hi) for k, _, lo, hi, _, _ in SPECS}
STEPS = {k: st for k, _, _, _, st, _ in SPECS}
DEFAULTS = {k: d for k, _, _, _, _, d in SPECS}


def _snap(key, v):
    """Clamp to the limits and round to the slider grid, so sliders and files always agree."""
    lo, hi = LIMITS[key]
    v = float(v)
    if not math.isfinite(v):
        return DEFAULTS[key]
    v = min(max(v, lo), hi)
    return round(lo + round((v - lo) / STEPS[key]) * STEPS[key], 4)


def atomic_write(path, content):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def clean_name(name):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(name).strip())[:32] or "default"


def _path(name):
    return os.path.join(PROFILES_DIR, clean_name(name) + ".json")


def _last_file():
    return os.path.join(PROFILES_DIR, "_last.txt")


def list_profiles():
    if not os.path.isdir(PROFILES_DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(PROFILES_DIR) if f.endswith(".json"))


class Settings:
    def __init__(self):
        self.name = "default"
        self.values = dict(DEFAULTS)
        self.saved = dict(DEFAULTS)     # what is on disk (to detect unsaved changes)

    def __getattr__(self, attr):
        if attr in ("values", "saved", "name"):
            raise AttributeError(attr)
        try:
            return self.values[attr]
        except KeyError:
            raise AttributeError(attr) from None

    # ---- values ----
    def set(self, key, value):
        self.values[key] = _snap(key, value)

    @property
    def pointer_landmark(self):
        return 8 if int(self.values["pointer"]) == 1 else 5

    @property
    def release_threshold(self):
        # Release must stay looser than press, otherwise a pinch could never end.
        return max(self.values["pinch_release"], self.values["pinch_press"] + 0.05)

    def is_modified(self):
        return any(abs(self.values[k] - self.saved[k]) > 1e-6 for k in DEFAULTS)

    def reset(self):
        """Back to factory defaults (not saved until you save)."""
        self.values = dict(DEFAULTS)

    def revert(self):
        """Throw away unsaved changes."""
        self.values = dict(self.saved)

    # ---- profiles ----
    def save(self):
        os.makedirs(PROFILES_DIR, exist_ok=True)
        atomic_write(_path(self.name), json.dumps(self.values, indent=2))
        self.saved = dict(self.values)
        atomic_write(_last_file(), self.name)

    def load_into(self, name):
        """Load a profile into this same object (so other modules keep their reference)."""
        name = clean_name(name)
        values = dict(DEFAULTS)
        exists = os.path.exists(_path(name))
        if exists:
            try:
                with open(_path(name)) as f:
                    data = json.load(f)
                    for k, v in (data.items() if isinstance(data, dict) else []):
                        if k in LIMITS and isinstance(v, (int, float)):
                            values[k] = _snap(k, v)
            except (OSError, ValueError):
                pass     # broken file: fall back to defaults
        self.name, self.values, self.saved = name, values, dict(values)
        if not exists:
            self.save()
        else:
            os.makedirs(PROFILES_DIR, exist_ok=True)
            atomic_write(_last_file(), self.name)

    def switch(self, name):
        """Save unsaved changes of the current profile, then load another."""
        autosaved = self.is_modified()
        if autosaved:
            self.save()
        self.load_into(name)
        return autosaved

    def cycle(self, step):
        names = list_profiles()
        if self.name not in names:
            names.append(self.name)
            names.sort()
        return self.switch(names[(names.index(self.name) + step) % len(names)])

    def new_profile(self):
        """Create a new profile holding the current values (profile2, profile3, ...).
        The profile you were on keeps its last saved state."""
        n = 2
        while os.path.exists(_path(f"profile{n}")):
            n += 1
        current = dict(self.values)
        self.name = f"profile{n}"
        self.values = current
        self.save()
        return self.name

    @classmethod
    def startup(cls, name=None):
        """Pick the profile at launch: --profile name, else the last used, else 'default'."""
        s = cls()
        os.makedirs(PROFILES_DIR, exist_ok=True)
        # bring over the single settings.json of the trial version
        if os.path.exists(LEGACY_FILE) and not os.path.exists(_path("default")):
            try:
                with open(LEGACY_FILE) as f, open(_path("default"), "w") as g:
                    g.write(f.read())
            except OSError:
                pass
        if not name:
            try:
                with open(_last_file()) as f:
                    name = f.read().strip()
            except OSError:
                name = "default"
        s.load_into(name or "default")
        return s
