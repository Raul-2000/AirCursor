# AirCursor v2.0.2 — complete user guide

This release retains v1.1's camera capture, profiles, adaptive filtering and mouse backends, and adds an optional Qt desktop dashboard. All tracking is local.

## Upgrade from v1.1

Stop the old application. Copy the new source files into the existing project (keep `venv/`, `models/`, `profiles/` and `.git/`). Activate your environment and run `python -m pip install -r requirements.txt`. Run `python -m unittest discover -s tests -v` and then `python main.py`. No need to repeat Fedora's permission setup if the previous build worked.

Qt is the default frontend; `python main.py --classic-ui` selects the original OpenCV UI. `--run` hides the settings tabs. `--live` is optional; start in dry run for testing.

## Modern gestures (default)

| Action | Gesture |
|---|---|
| Move | Index knuckle (or fingertip via settings) |
| Left click / drag | Thumb + index pinch, release / hold |
| Double click | Two quick index pinches at the same location; OS double-click timing applies |
| Right click | Thumb + middle pinch |
| Ring pinch | Disabled by default; remappable |
| Scroll | Index + middle extended, ring + pinky folded; move along the desired axis |
| Pause | Hold closed fist 0.8 seconds |
| Resume gesture pause | Hold open palm 0.8 seconds |

Select Classic in Gestures to restore old gestures, including ring-finger double-click. In Modern mode each of the three pinches can be assigned Disabled, Left click/drag, Right click, Double click or Middle click. Changes rearm the gesture engine. Horizontal scroll locks to the first detected axis until the pose ends; platform support varies. Open palm cannot override an emergency or keyboard pause. C deliberately enables live mode; P toggles manual pause.

## Calibration

In dry run, select Calibration and start the guided routine. Follow prompts to sample open hand and index pinch. The median-based thresholds apply to all pinch gestures; manually adjust if middle/ring pinches differ. Save the profile when satisfied. This does not automatically calibrate screen reach.

## Testing and limitations

23 core/synthetic tests passed during release preparation. PySide6, MediaPipe, physical webcam, actual input injection and native double-click timing were not runtime-tested in the build environment. Qt needs a supported desktop session. The existing emergency hotkey is best-effort on Wayland; keep a physical mouse and a terminal available. A separate watchdog, global tray controls, multi-monitor support, model checksum verification and OS installers are not included. Never run the app as root. 

---

## Installation and classic-mode reference

Control the mouse with your hand through a webcam. Starts in a safe Trial Mode (DRY RUN).

## Setup
```
python -m venv venv
venv\Scripts\activate          # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python main.py
```
First run with newer MediaPipe downloads a small hand model into `models/` (needs internet once).
macOS: allow Camera + Accessibility. Linux on Wayland (Fedora): see the Fedora section below.

## Fedora (Wayland) - read this first
Fedora uses Wayland, where PyAutoGUI cannot move the cursor. This project then uses a **virtual mouse
through /dev/uinput** (the `uinput` backend). It is intended for GNOME and KDE on Wayland and X11; compositor compatibility must be verified locally.

One-time setup (asks for your sudo password):
```
bash setup_fedora.sh
```
It installs the needed packages, allows your user to create the virtual mouse, and builds the `venv`.
Then **log out and log back in once**, and run:
```
./venv/bin/python main.py
```
The terminal prints `Mouse backend: uinput | screen WxH` when it is ready. If the screen size is wrong:
`./venv/bin/python main.py --screen 2560x1440`.

Notes:
- Security: this permission lets programs you run create virtual input devices. Remove it later by deleting
  `/etc/udev/rules.d/70-camera-cursor-uinput.rules` and `/etc/modules-load.d/uinput.conf`, and `sudo gpasswd -d $USER camera-cursor`.
- If the camera window fails with a Qt "xcb" plugin error, install: `sudo dnf install xcb-util-cursor libxkbcommon-x11`.
- Pointer position uses absolute coordinates; multi-monitor mapping has not been validated.
- No fail-safe corner on this backend. Use Ctrl+C in the launching terminal, or run `kill -USR1 PID` from another terminal (PID is printed at startup). P and C require preview focus.

## Ways to start
| Command | What it does |
|---|---|
| `python main.py` | Qt dashboard, DRY RUN, last used profile |
| `python main.py --profile desk` | Start with a saved profile |
| `python main.py --run` | Daily use: no Settings window |
| `python main.py --run --live` | Daily use with mouse control ON immediately |
| `python main.py --list` | Show saved profiles |
| `python main.py --backend uinput` | Force the Linux/Wayland virtual mouse (default `auto` picks it on Wayland) |
| `python main.py --screen 2560x1440` | Set the screen size manually |

Tip: make shortcuts for different needs, e.g. `python main.py --run --live --profile presentation`.

## Settings are kept (profiles)
- Every profile is a small file in `profiles/` (e.g. `profiles/desk.json`).
- The profile you used last loads automatically next time.
- Changes are **saved automatically when you quit or switch profile**. A `*` next to the profile name means unsaved changes.
- Make one profile per use: for example `desk` (precise, more smoothing), `presentation` (large reach box, scroll on), `couch` (far from camera, low pinch threshold).
- To rename a profile, rename its file in `profiles/` (letters, numbers, `-`, `_`).
- Settings from the earlier trial version (`settings.json`) are imported as the `default` profile.

## Keys
| Key | Action |
|---|---|
| C | Toggle DRY RUN / LIVE control |
| P | Pause / resume |
| S | Save the current profile now |
| U | Undo (discard unsaved changes) |
| R | Load factory defaults (U to undo before quitting) |
| [ and ] | Previous / next profile (current one is auto-saved) |
| N | New profile from the current settings (profile2, profile3, ...) |
| Q / Esc | Quit (auto-saves) |

Emergency stop: Ctrl+Alt+Esc where global shortcuts are supported; otherwise Ctrl+C in the launching terminal or `kill -USR1 PID` on Linux/macOS. P/C require window focus. PyAutoGUI also supports a physical mouse corner fail-safe. Emergency requests are processed by the main loop; a blocked native call can delay them. After stop, C deliberately enables live control again; check the displayed pause state. Open your fingers before pinching again.

## Gestures
| Action | Gesture |
|---|---|
| Move | Index knuckle (yellow circle) inside the blue box |
| Left click | Pinch thumb + index, release |
| Drag | Keep the thumb + index pinch held while moving |
| Right click | Pinch thumb + middle finger |
| Double-click | Pinch thumb + ring finger |
| Scroll | Index + middle fingers up, ring + pinky folded ("peace sign"); move the hand up/down. The cursor stays still while scrolling |

Only one pinch can be active at a time. After startup, tracking loss or a mode change, release all pinches before clicking again.

## Settings sliders
| Setting | Effect |
|---|---|
| Smoothing | Higher = steadier but laggier |
| Dead zone | Ignores tiny movements |
| Box margin X / Y | Size of the reach area (bigger margin = smaller hand movement needed) |
| Pinch press / release | How close fingers must be to click / how far to let go |
| Confirm frames | Frames a pinch must be held (filters accidental clicks) |
| Right/dbl cooldown | Minimum time between right/double clicks |
| Scroll on/off, speed, invert | Scroll gesture options (scroll direction can differ per OS) |
| Pointer | Knuckle (stable) or fingertip (natural) |
| Camera index / Resolution | Pick another camera, or 0=320x240, 1=640x480, 2=1280x720 |

## Problem -> fix
| Problem | Fix |
|---|---|
| Jittery cursor | Raise Smoothing / Dead zone |
| Laggy cursor | Lower Smoothing |
| Cannot reach corners | Lower Box margins |
| Accidental clicks | Lower Pinch press, raise Confirm frames |
| Clicks missed | Raise Pinch press (watch the L / R / D numbers while pinching) |
| Scroll starts by accident | Set Scroll to 0, or keep ring/pinky open while pointing |
| Scroll too fast/slow or wrong way | Scroll speed / Scroll invert |
| Low FPS | Resolution 0 or 1, better lighting |

## Update notes (1.1 test build)
- Latest-frame camera worker, stale-frame rejection and camera-switch rollback.
- Adaptive time-based smoothing and aspect-corrected pinch distances; old profiles may need retuning.
- Atomic profile writes and safe release at screen corners.
- Fedora uses a dedicated virtual-input group. If you joined `input` using the old installer, review whether you still need it before removing that membership (`sudo gpasswd -d "$USER" input`). Log out and back in after group changes.
- Run automated checks: `python -m unittest discover -s tests -v`.
- This build has not been tested with a real webcam or desktop compositor. Global shortcuts on Wayland are not guaranteed; use a compositor shortcut that runs `kill -USR1 PID`, or the terminal.
- Independent watchdog, time-based pinch debounce and full multi-monitor validation remain future work.

## Precision and hover stability (v2.0.2)

In Tracking, enable Precision mode and Click stabilisation. Start with Stability radius 12 px, Smoothing 5, Dead zone 4 and Knuckle pointer. The radius scales with screen size (relative to 1920 pixels). Raise it to 16–20 if hover still shakes; lower it to 6–8 if small intentional movements feel sticky. A three-sample median rejects isolated spikes; stationary lock engages after 100 ms near the target and unlocks beyond 1.6 times the radius. Pinch onset holds the pointer for at most 120 ms from initial detection; left release holds for 80 ms. Sustained pinches can move again for dragging. The Qt status shows steady lock. Disable Precision mode or Click stabilisation separately to compare behaviour. Existing profiles receive defaults for new fields.

Run `python -m unittest discover -s tests -v` (23 tests). Physical webcam, Qt GUI and native mouse behaviour require local testing.
