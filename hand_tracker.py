"""Hand tracking with MediaPipe.

Works with both MediaPipe generations:
  - older versions (mp.solutions.hands)         -> used if available
  - newer versions (Tasks API, HandLandmarker)  -> needs a small model file,
    downloaded automatically on first run into ./models/
"""
import os
import time
import urllib.request

import cv2
import mediapipe as mp

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "hand_landmarker.task")

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
    (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]


def _ensure_model():
    if os.path.exists(MODEL_PATH) and os.path.getsize(MODEL_PATH) > 100_000:
        return MODEL_PATH
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    print("Downloading the hand model (one time, ~8 MB)...")
    tmp = MODEL_PATH + ".part"
    try:
        with urllib.request.urlopen(MODEL_URL, timeout=30) as r, open(tmp, "wb") as f:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(tmp, MODEL_PATH)
    except Exception as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise RuntimeError(
            f"Could not download the hand model ({e}).\n"
            f"Download this file manually:\n  {MODEL_URL}\n"
            f"and save it as:\n  {MODEL_PATH}") from e
    return MODEL_PATH


class HandTracker:
    """Tracks one hand. process() returns 21 (x, y) normalized landmarks or None."""

    def __init__(self):
        self._lm = None
        self._legacy = hasattr(mp, "solutions") and hasattr(mp.solutions, "hands")
        if self._legacy:
            self._hands = mp.solutions.hands.Hands(
                static_image_mode=False, max_num_hands=1, model_complexity=0,
                min_detection_confidence=0.7, min_tracking_confidence=0.6)
        else:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
            options = vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=_ensure_model()),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=1,
                min_hand_detection_confidence=0.7,
                min_hand_presence_confidence=0.6,
                min_tracking_confidence=0.6)
            self._landmarker = vision.HandLandmarker.create_from_options(options)
            self._last_ts = 0

    def process(self, frame_bgr):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        if self._legacy:
            res = self._hands.process(rgb)
            pts = res.multi_hand_landmarks[0].landmark if res.multi_hand_landmarks else None
        else:
            ts = max(int(time.monotonic() * 1000), self._last_ts + 1)   # must strictly increase
            self._last_ts = ts
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = self._landmarker.detect_for_video(image, ts)
            pts = res.hand_landmarks[0] if res.hand_landmarks else None
        self._lm = [(p.x, p.y) for p in pts] if pts else None
        return self._lm

    def draw(self, frame_bgr):
        if not self._lm:
            return
        h, w = frame_bgr.shape[:2]
        pix = [(int(x * w), int(y * h)) for x, y in self._lm]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame_bgr, pix[a], pix[b], (255, 255, 255), 2)
        for p in pix:
            cv2.circle(frame_bgr, p, 4, (0, 0, 255), -1)

    def close(self):
        if self._legacy:
            self._hands.close()
        else:
            self._landmarker.close()
