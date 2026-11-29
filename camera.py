"""Latest-frame capture; the worker owns and releases the camera."""
import threading
import time
import cv2
import sys
from settings import RESOLUTIONS

class Camera:
    def __init__(self, index, resolution):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.latest = None
        self.error = None
        self.thread = threading.Thread(target=self._run, args=(index, resolution), daemon=True)
        self.thread.start()

    def _run(self, index, resolution):
        cap = None
        try:
            cap = cv2.VideoCapture(int(index), cv2.CAP_DSHOW) if sys.platform == 'win32' else cv2.VideoCapture(int(index))
            if not cap.isOpened():
                raise RuntimeError('Cannot open camera')
            w, h = RESOLUTIONS[int(resolution)]
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            while not self.stop.is_set():
                ok, frame = cap.read()
                with self.lock:
                    self.latest = (time.monotonic(), frame) if ok else None
                if not ok:
                    self.stop.wait(.03)
        except Exception as exc:
            self.error = str(exc)
        finally:
            if cap is not None:
                cap.release()

    def get(self):
        with self.lock:
            return self.latest

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
        return not self.thread.is_alive()


def open_camera(index, resolution):
    camera = Camera(index, resolution)
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and not camera.error:
        if camera.get() is not None:
            return camera
        time.sleep(.02)
    if not camera.close():
        raise RuntimeError('Camera driver stalled; restart the application')
    return None
