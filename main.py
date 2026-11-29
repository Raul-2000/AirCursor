"""Hand-gesture mouse control.

  python main.py                 trial mode: camera + sliders, starts in DRY RUN
  python main.py --profile desk  start with a saved profile
  python main.py --run           no settings window (daily use)
  python main.py --run --live    daily use, mouse control on immediately
  python main.py --list          show saved profiles
  python main.py --backend uinput   force the Linux/Wayland mouse backend
  python main.py --screen 2560x1440 set the screen size manually

Keys: C dry-run/live  P pause  S save  U undo  R defaults  [ ] switch profile  N new profile  Q/Esc quit
"""
import argparse
import sys
import time
import threading
import signal
from camera import open_camera

import cv2

from cursor_control import CursorController
from gestures import GestureDetector
from hand_tracker import HandTracker
from settings import RESOLUTIONS, Settings, list_profiles
from tuning_ui import TuningUI


def main():
    ap = argparse.ArgumentParser(description="Hand-gesture mouse control")
    ap.add_argument("--profile", help="profile name to load (default: the one used last)")
    ap.add_argument("--run", action="store_true", help="hide the settings window")
    ap.add_argument("--live", action="store_true", help="start with mouse control ON")
    ap.add_argument("--list", action="store_true", help="list saved profiles and exit")
    ap.add_argument("--backend", choices=["auto", "pyautogui", "uinput"], default="auto",
                    help="how to move the mouse (auto: uinput on Wayland, else pyautogui)")
    ap.add_argument("--screen", metavar="WxH", help="screen size, e.g. 2560x1440 (only if auto-detection is wrong)")
    ap.add_argument("--classic-ui", action="store_true", help="use original OpenCV windows")
    args = ap.parse_args()

    st = Settings.startup(args.profile)
    if args.list:
        print("Profiles:", ", ".join(list_profiles()) or "(none)", f"| last used: {st.name}")
        return 0

    screen = None
    if args.screen:
        try:
            screen = tuple(int(v) for v in args.screen.lower().split("x"))
            if len(screen) != 2 or min(screen) < 3:
                raise ValueError()
        except ValueError:
            print("--screen must look like 1920x1080")
            return 1

    try:
        tracker = HandTracker()
    except Exception as e:
        print(f"Could not start hand tracking:\n{e}")
        return 1

    try:
        cap = open_camera(st.camera_index, st.resolution)
    except Exception as exc:
        tracker.close()
        print(exc)
        return 1
    if cap is None:
        print("Could not open the camera. Check that:\n"
              " - no other app is using it\n"
              " - camera permission is granted (macOS: System Settings > Privacy > Camera)\n"
              " - try another camera index in the Settings window or the profile file")
        tracker.close()
        return 1

    gestures = GestureDetector(st)
    cursor = CursorController(args.backend, screen)
    if cursor.available:
        print(f"Mouse backend: {cursor.backend_name}  |  screen {cursor.screen_w}x{cursor.screen_h}")
    else:
        print("Mouse control is NOT available (dry run only):\n" + cursor.error)
    try:
        if args.classic_ui:
            ui = TuningUI(st, show_settings=not args.run)
        else:
            try:
                from qt_ui import QtUI
            except ImportError:
                print('PySide6 unavailable; using classic UI. Install requirements to enable Qt.')
                ui = TuningUI(st, show_settings=not args.run)
            else:
                ui = QtUI(st, show_settings=not args.run)
    except Exception:
        cursor.close()
        tracker.close()
        cap.close()
        raise
    emergency = threading.Event()
    listener = None
    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, lambda *_: emergency.set())
    try:
        from pynput import keyboard
        listener = keyboard.GlobalHotKeys({'<ctrl>+<alt>+<esc>': emergency.set})
        listener.start()
        print("Global stop: Ctrl+Alt+Esc (where supported)")
    except Exception:
        print("Global hotkey unavailable; use terminal Ctrl+C or SIGUSR1 on Linux.")
    print(f"Process ID: {__import__('os').getpid()}")

    live, paused = False, False
    gesture_paused = False
    flashes, message, message_until = [], "", 0.0
    left_down_at = 0.0
    opened = (int(st.camera_index), int(st.resolution))
    pending, pending_since, failed = None, 0.0, None
    prev, fps, read_failures = time.time(), 0.0, 0

    def flash(text, secs=1.0):
        flashes.insert(0, (text, time.time() + secs))
        del flashes[3:]

    def say(text, secs=2.5):
        nonlocal message, message_until
        message, message_until = text, time.time() + secs

    if not cursor.available:
        message, message_until = "Mouse control unavailable: see the terminal", float("inf")
    elif args.live:
        live = True
        say("LIVE: press C to stop, P to pause", 4)
    else:
        say(f"Profile '{st.name}' loaded", 3)

    last_stamp = None
    missing_since = None
    panel_at = 0.0
    exit_code = 0
    try:
        while True:
            if emergency.is_set():
                emergency.clear()
                live, paused = False, True
                gesture_paused = False
                cursor.release_all()
                gestures.reset()
                cursor.reset_filter()
                say("Emergency stop: press C to re-enable deliberately", 5)
            packet = cap.get()
            now_mono = time.monotonic()
            if packet is None or now_mono - packet[0] > .25:
                cursor.release_all()
                gestures.reset()
                cursor.reset_filter()
                missing_since = missing_since or now_mono
                if cap.error or now_mono - missing_since > 3:
                    print("Lost the camera feed.")
                    exit_code = 1
                    break
                if ui.wait_key(10) in (ord("q"), 27):
                    break
                continue
            missing_since = None
            stamp, frame = packet
            if stamp == last_stamp:
                time.sleep(.002)
                continue
            last_stamp = stamp
            frame = cv2.flip(frame, 1)                    # mirror view

            ui.read()                                     # slider values -> settings

            # camera index / resolution changed? (apply after the slider rests for 0.7 s)
            want = (int(st.camera_index), int(st.resolution))
            if want != opened and want != failed:
                if pending != want:
                    pending, pending_since = want, time.time()
                elif time.time() - pending_since > 0.7:
                    cursor.release_all()
                    gestures.reset()
                    cursor.reset_filter()
                    if not cap.close():
                        raise RuntimeError("Camera driver stalled; restart application")
                    new_cap = open_camera(*want)
                    if new_cap is not None:
                        cap, opened = new_cap, want
                        say("Camera changed")
                    else:
                        cap = open_camera(*opened)
                        if cap is None:
                            raise RuntimeError("Could not restore original camera")
                        failed = want
                        st.set("camera_index", opened[0])
                        st.set("resolution", opened[1])
                        ui.push()
                        say("That camera/resolution is unavailable", 3)
                    pending = None
                    last_stamp = None
                    continue
            else:
                pending = None
                if want == opened:
                    failed = None

            lm = tracker.process(frame)
            if emergency.is_set() or time.monotonic() - stamp > .25:
                cursor.release_all()
                gestures.reset()
                cursor.reset_filter()
                continue
            if lm:
                events = gestures.update(lm, frame.shape[1] / frame.shape[0])
                if not gestures.freeze_cursor:            # cursor stays put while scrolling
                    cursor.update(*lm[st.pointer_landmark], st,
                                  pinch=gestures.pinch_candidate,
                                  released=any(n == "left_up" for n, _ in events))
            else:
                events = gestures.reset()
                cursor.reset_filter()

            # Gesture resume cannot override a keyboard or emergency pause.
            if any(n == 'pause' for n,_ in events) and not paused:
                paused, gesture_paused = True, True
                cursor.release_all()
                say('Gesture paused: hold an open palm to resume')
            if any(n == 'resume' for n,_ in events) and gesture_paused:
                paused, gesture_paused = False, False
                gestures.reset()
                cursor.reset_filter()
                events = []
                say('Gesture resumed')
            # flashes work in dry run too
            for name, arg in events:
                if name == "left_down":
                    left_down_at = time.time()
                    flash("LEFT PRESS")
                elif name == "left_up":
                    flash("LEFT CLICK" if time.time() - left_down_at < 0.4 else "DRAG END")
                elif name == "right_click":
                    flash("RIGHT CLICK")
                elif name == "double_click":
                    flash("DOUBLE CLICK")
                elif name == "scroll":
                    flash(f"SCROLL {'UP' if arg > 0 else 'DOWN'} {abs(arg)}", 0.4)

            # real mouse output
            if live and not paused and cursor.available:
                if lm and not gestures.freeze_cursor:
                    cursor.move()
                for name, arg in events:
                    if name == "left_down":
                        cursor.mouse_down()
                    elif name == "left_up":
                        cursor.mouse_up()
                    elif name == "right_click":
                        cursor.right_click()
                    elif name == "double_click":
                        cursor.double_click()
                    elif name == "scroll":
                        cursor.scroll(arg)
                    elif name == "hscroll":
                        cursor.hscroll(arg)
                    elif name == "middle_click":
                        cursor.middle_click()
            else:
                cursor.release_all()

            now = time.time()
            fps = 0.9 * fps + 0.1 * (1 / max(now - prev, 1e-6)) if fps else 30.0
            prev = now

            tracker.draw(frame)
            ui.draw(frame, {
                "live": live, "paused": paused, "lm": lm, "gestures": gestures,
                "fps": fps, "stationary": cursor.stationary, "flashes": flashes, "cursor_norm": cursor.norm,
                "screen_w": cursor.screen_w, "screen_h": cursor.screen_h,
                "message": message if now < message_until else "",
            })
            if time.monotonic() - panel_at >= .15:
                ui.show_panel()
                panel_at = time.monotonic()

            key = ui.wait_key(1)
            if key in (ord("q"), 27) or not ui.window_open():
                break
            elif key == ord("c"):
                gestures.reset()
                cursor.reset_filter()
                if live:
                    live = False
                    cursor.release_all()
                    say("Back to DRY RUN")
                elif cursor.available:
                    live = True
                    paused = False
                    gesture_paused = False
                    say("LIVE: press C to stop, P to pause", 3)
                else:
                    say("Cannot go live: see the terminal for setup steps", 4)
            elif key == ord("p"):
                paused = not paused
                gesture_paused = False
                cursor.release_all()
                gestures.reset()
                cursor.reset_filter()
            elif key == ord("s"):
                st.save()
                say(f"Saved profile '{st.name}'")
            elif key == ord("u"):
                cursor.release_all()
                gestures.reset()
                cursor.reset_filter()
                st.revert()
                ui.push()
                say("Unsaved changes discarded")
            elif key == ord("r"):
                cursor.release_all()
                gestures.reset()
                cursor.reset_filter()
                st.reset()
                ui.push()
                say("Factory defaults loaded (U to undo; auto-saved on quit)")
            elif key in (ord("["), ord("]")):
                if len(list_profiles()) > 1:
                    cursor.release_all()
                    gestures.reset()
                    cursor.reset_filter()
                    saved = st.cycle(-1 if key == ord("[") else 1)
                    ui.push()
                    say(f"Profile '{st.name}'" + (" (previous one auto-saved)" if saved else ""), 3)
                else:
                    say("Only one profile: press N to create another")
            elif key == ord("n"):
                name = st.new_profile()
                say(f"New profile '{name}' created from current settings", 3)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        exit_code = 1
        # includes pyautogui.FailSafeException (mouse in a screen corner)
        print(f"Stopped: {type(e).__name__}: {e}")
    finally:
        actions = [cursor.close, tracker.close, ui.close]
        if cap is not None:
            actions.insert(1, cap.close)
        if listener is not None:
            actions.append(listener.stop)
        if st.is_modified():
            actions.append(st.save)
        for action in actions:
            try:
                action()
            except Exception as exc:
                print(f"Cleanup warning: {exc}")
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
