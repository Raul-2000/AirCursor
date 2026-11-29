# AirCursor

**Control your desktop with hand gestures and an ordinary webcam.** AirCursor is a Python desktop application with local MediaPipe hand tracking, adaptive cursor filtering, configurable gestures and a Qt interface. No cloud inference or API key is required.

Version: **2.0.2 (precision preview)**. Fedora has been used for local testing by the project owner; other desktops require verification.

## Features

- Move, click, double-click, drag and scroll using one hand.
- Stationary lock, median filtering and click stabilisation to reduce hover jitter.
- Modern and classic gestures, configurable pinch actions, calibration and persistent profiles.
- Dry-run preview, camera selection, live tracking diagnostics and emergency controls.
- Linux Wayland virtual mouse backend and PyAutoGUI backend for X11, Windows and macOS (platform support varies).

## Quick start

Download or clone this repository, then open a terminal in its project folder. Python 3.10–3.12 is recommended, subject to wheel availability on your platform.

**Fedora (including Wayland):**

```bash
bash setup_fedora.sh
```

Review the script before running it: it installs packages and configures virtual input permissions using sudo. Log out and back in, then run:

```bash
source venv/bin/activate
python main.py
```

**Other Linux distributions (X11) and macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

**Windows (Command Prompt):**

```bat
py -m venv venv
venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python main.py
```

On macOS grant Camera and Accessibility permissions. Linux distributions other than Fedora may require additional native packages or Wayland permission configuration. The newer MediaPipe API downloads its hand model on first use; internet is needed for that download.

## First session

1. Position the camera above your monitor with even lighting, approximately 40–70 cm from your hand.
2. Start in **DRY RUN** and check the hand landmarks and tracking status.
3. In Calibration, start guided calibration and follow the open-hand and pinch prompts.
4. In Tracking, start with Precision mode on, Stability radius 12, Smoothing 5, Dead zone 4, Click stabilisation on and Knuckle pointer.
5. Adjust Box margins until you can comfortably reach the entire screen. Save your profile.
6. Test emergency controls before enabling live control; keep a physical mouse and terminal available.
7. Enable control and test movement, clicks, dragging and scrolling in a harmless window.

## Default gestures

| Action | Gesture |
|---|---|
| Move | Index knuckle (or fingertip if selected) |
| Left click | Thumb/index pinch and release |
| Drag | Hold thumb/index pinch while moving |
| Double-click | Two quick index pinches at the same location (OS timing applies) |
| Right click | Thumb/middle pinch |
| Scroll | Index and middle extended, ring and pinky folded; move along desired axis |
| Pause | Closed fist held for 0.8 seconds |
| Resume gesture pause | Open palm held for 0.8 seconds |

Ring pinch is disabled by default in Modern mode. Classic mode uses ring pinch for double-click. The three pinch assignments are configurable in Modern mode.

## Safety

- Start in dry run; do not use `--live` until you have verified emergency controls.
- `Ctrl+Alt+Esc` is a best-effort global emergency shortcut, not guaranteed on Wayland.
- Use `Ctrl+C` in the launching terminal or `kill -USR1 PID` on Linux/macOS (PID is printed at startup). Native calls can delay handling.
- PyAutoGUI supports a physical mouse corner fail-safe; uinput does not.
- Never run the application as root. Keep physical input available.

## Documentation and testing

- [Complete setup, settings and troubleshooting guide](GUIDE.md)
- [Release notes](CHANGELOG.md)

```bash
python -m unittest discover -s tests -v
```

23 automated regression tests passed in the release preparation environment. These are synthetic/core tests, not webcam, Qt or OS injection tests. Multi-monitor support, independent safety watchdog, tray controls, model checksum verification and installers are not complete. Horizontal scroll and double-click behavior vary by platform.

## Project layout

| File | Purpose |
|---|---|
| `main.py` | App loop and safety handling |
| `camera.py`, `hand_tracker.py` | Camera capture and hand inference |
| `gestures.py`, `calibration.py` | Gesture recognition and calibration |
| `cursor_control.py` | Filtering, mapping and mouse output |
| `qt_ui.py`, `tuning_ui.py` | Qt and classic interfaces |
| `settings.py` | Settings and profiles |
| `setup_fedora.sh` | Fedora setup |
| `tests/` | Regression tests |

Camera processing is local. Profiles and downloaded models are excluded from Git. No license is asserted here; redistribution rights should be specified by the project owner before inviting reuse.
