"""Qt dashboard adapter; the original tracking loop owns all mouse output."""
import os
import time
from collections import deque
# OpenCV wheels can set a plugin path pointing at their incompatible Qt build.
for k in ('QT_QPA_PLATFORM_PLUGIN_PATH', 'QT_QPA_FONTDIR'):
    if 'cv2' in os.environ.get(k, ''):
        os.environ.pop(k, None)
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QFormLayout,QTabWidget,QScrollArea,QDoubleSpinBox,QComboBox,QGroupBox,QSizePolicy)
from settings import SPECS
from tuning_ui import TuningUI
from calibration import thresholds

class QtUI(TuningUI):
    def __init__(self, settings, show_settings=True):
        self.s=settings; self.show_settings=show_settings; self.keys=deque(); self.widgets={}; self.cal=None
        self.app=QApplication.instance() or QApplication([])
        self.window=QWidget(); self.window.setWindowTitle('AirCursor | Desktop control'); self.window.resize(1000,680)
        self.window.setStyleSheet('''QWidget {background:#171b22;color:#e4e8ef;font-size:14px;} QPushButton {background:#303b4a;padding:10px;border:1px solid #4a586b;border-radius:6px;} QPushButton:hover {background:#41536a;} QTabBar::tab {padding:12px;background:#252d38;} QTabBar::tab:selected {background:#3b4c63;} QDoubleSpinBox,QComboBox {background:#252d38;padding:5px;} QGroupBox {border:1px solid #394454;margin-top:12px;padding:12px;}''')
        root=QVBoxLayout(self.window); heading=QLabel('AirCursor   /   Hand-controlled desktop'); heading.setStyleSheet('font-size:24px;font-weight:600;padding:10px'); root.addWidget(heading)
        self.status=QLabel('Starting in dry run'); root.addWidget(self.status)
        bar=QHBoxLayout(); root.addLayout(bar)
        self.control=QPushButton('Enable control'); self.control.clicked.connect(lambda:self.keys.append(ord('c'))); bar.addWidget(self.control)
        for label,key in [('Pause / resume','p'),('Stop & exit','q')]:
            b=QPushButton(label); b.clicked.connect(lambda _,k=key:self.keys.append(ord(k))); bar.addWidget(b)
        body=QHBoxLayout(); root.addLayout(body,1)
        left=QVBoxLayout(); body.addLayout(left,3)
        self.preview=QLabel('Waiting for camera'); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setMinimumSize(320,240); self.preview.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored); left.addWidget(self.preview,1)
        self.details=QLabel(''); left.addWidget(self.details)
        tabs=QTabWidget(); body.addWidget(tabs,2)
        groups={}
        for name in ('Tracking','Gestures','Camera'):
            pane=QWidget(); form=QFormLayout(pane); scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(pane); tabs.addTab(scroll,name); groups[name]=form
        choices={'precision_mode':['Off','On'],'click_stabilize':['Off','On'],'gesture_mode':['Classic','Modern'],'index_action':['Disabled','Left click / drag','Right click','Double click','Middle click'],'middle_action':['Disabled','Left click / drag','Right click','Double click','Middle click'],'ring_action':['Disabled','Left click / drag','Right click','Double click','Middle click'],'horizontal_scroll':['Off','On'],'scroll_enabled':['Off','On'],'scroll_invert':['Normal','Inverted'],'pointer':['Knuckle','Fingertip'],'resolution':['320 × 240','640 × 480','1280 × 720']}
        for key,label,lo,hi,step,_ in SPECS:
            if key in choices:
                w=QComboBox(); w.addItems(choices[key]); w.currentIndexChanged.connect(lambda v,k=key:self.s.set(k,v))
            else:
                w=QDoubleSpinBox(); w.setRange(lo,hi); w.setSingleStep(step); w.setDecimals(2 if step<.1 else 1 if step<1 else 0); w.valueChanged.connect(lambda v,k=key:self.s.set(k,v))
            self.widgets[key]=w
            group='Camera' if key in ('camera_index','resolution') else 'Gestures' if key in choices and key not in ('pointer','precision_mode','click_stabilize') or key.startswith(('pinch','scroll','confirm','right_')) else 'Tracking'
            groups[group].addRow(label.split(' 0=')[0],w)
        pane=QWidget(); layout=QVBoxLayout(pane); tabs.addTab(pane,'Calibration')
        self.cal_label=QLabel('Dry run only. Hold an open hand, then an index pinch when prompted. Thresholds are calculated from samples.'); self.cal_label.setWordWrap(True); layout.addWidget(self.cal_label)
        b=QPushButton('Start guided calibration'); b.clicked.connect(self.start_cal); layout.addWidget(b); layout.addStretch()
        pane=QWidget(); layout=QVBoxLayout(pane); tabs.addTab(pane,'Profiles')
        self.profile=QLabel(''); layout.addWidget(self.profile)
        for label,key in [('Save profile','s'),('Previous profile','['),('Next profile',']'),('New profile','n'),('Undo unsaved changes','u'),('Factory defaults','r')]:
            b=QPushButton(label); b.clicked.connect(lambda _,k=key:self.keys.append(ord(k))); layout.addWidget(b)
        layout.addStretch(); tabs.setVisible(show_settings)
        self.shortcuts=[]
        for k in ('C','P','Q','Esc'):
            sc=QShortcut(QKeySequence(k),self.window); sc.activated.connect(lambda k=k:self.keys.append(27 if k=='Esc' else ord(k.lower()))); self.shortcuts.append(sc)
        self.last_live=False; self.push(); self.window.show()
    def start_cal(self):
        if self.last_live:
            self.cal_label.setText('Disable live control first.'); return
        self.cal=(time.monotonic(),[],[]); self.cal_label.setText('Open your hand. Sampling begins in 2 seconds.')
    def push(self):
        for k,w in self.widgets.items():
            w.blockSignals(True)
            if isinstance(w,QComboBox): w.setCurrentIndex(int(self.s.values[k]))
            else: w.setValue(self.s.values[k])
            w.blockSignals(False)
    def read(self): self.app.processEvents()
    def wait_key(self,delay=1):
        self.app.processEvents()
        if not self.window.isVisible(): return ord('q')
        return self.keys.popleft() if self.keys else 255
    def window_open(self): return self.window.isVisible()
    def close(self): self.window.close(); self.app.quit()
    def show_panel(self): pass
    def draw(self,frame,info):
        self.last_live=info['live']; g=info['gestures']; self.control.setText('Disable control' if info['live'] else 'Enable control')
        self.status.setText(('LIVE' if info['live'] else 'DRY RUN')+(' / PAUSED' if info['paused'] else '')+'   |   '+('Hand detected' if info['lm'] else 'No hand')+f"   |   {info['fps']:.0f} FPS")
        self.profile.setText('Current profile: '+self.s.name+(' (modified)' if self.s.is_modified() else ''))
        self.details.setText((info.get('message') or '') + f' | Pinches: {g.left_dist:.2f} / {g.right_dist:.2f} / {g.double_dist:.2f} | Clicks: '+('ready' if g.armed else 'open fingers to arm')+' | Pointer: '+('paused' if info['paused'] else 'gesture hold' if g.freeze_cursor else 'steady lock' if info.get('stationary') else 'free'))
        if self.cal:
            start,a,b=self.cal; t=time.monotonic()-start
            if info['live']:
                self.cal=None; self.cal_label.setText('Calibration cancelled: live control enabled.')
            elif t<2: self.cal_label.setText('Prepare: open your hand.')
            elif t<4:
                self.cal_label.setText('Hold your hand open…'); a.extend([g.left_dist] if info['lm'] else [])
            elif t<6: self.cal_label.setText('Prepare: pinch thumb and index finger.')
            elif t<8:
                self.cal_label.setText('Hold the pinch…'); b.extend([g.left_dist] if info['lm'] else [])
            else:
                self.cal=None
                try:
                    p,r=thresholds(a,b); self.s.set('pinch_press',p); self.s.set('pinch_release',r); self.push(); self.cal_label.setText(f'Calibrated: press {p:.2f}, release {r:.2f}. Test in dry run.')
                except ValueError as e: self.cal_label.setText(str(e))
        frame=self.render(frame,info); h,w=frame.shape[:2]
        image=QImage(frame.data,w,h,frame.strides[0],QImage.Format.Format_BGR888).copy()
        self.preview.setPixmap(QPixmap.fromImage(image).scaled(self.preview.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
