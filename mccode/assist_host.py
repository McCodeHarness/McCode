"""Bridge the native PC Assist panel to McCode's own chat page only."""
import ctypes as C
from ctypes import wintypes
import json
from PySide6.QtCore import Qt, QObject, QTimer, QAbstractNativeEventFilter
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QMenu, QLabel, QComboBox
from .pid_overlay import snapshot, identify, same_target, window_message
from .pc_assist_panel import AssistPanel


class Shortcut(QAbstractNativeEventFilter):
    def __init__(self,callback):
        super().__init__()
        self.callback=callback
        self.active=bool(C.windll.user32.RegisterHotKey(None,0x44A2,0x4003,0x20))
        if self.active:QApplication.instance().installNativeEventFilter(self)

    def nativeEventFilter(self,kind,message):
        if self.active and bytes(kind) in (b'windows_generic_MSG',b'windows_dispatcher_MSG'):
            msg=wintypes.MSG.from_address(int(message))
            if msg.message==0x312 and msg.wParam==0x44A2:
                QTimer.singleShot(0,self.callback)
                return True,0
        return False,0

    def close(self):
        if self.active:
            C.windll.user32.UnregisterHotKey(None,0x44A2)
            QApplication.instance().removeNativeEventFilter(self)
            self.active=False


class AssistHost(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.window=window
        self.panel=AssistPanel()
        self.target=None
        self.waiting=False
        self.mode=QComboBox(self.panel)
        self.mode.addItem('Guide me   ·   Look and point only','guide')
        self.mode.addItem('Do it   ·   Allow mouse and keyboard','act')
        self.mode.setAccessibleName('PC Assist permissions')
        self.panel.body.layout().insertWidget(0,self.mode)
        self.panel.targetRequested.connect(self.pick)
        self.panel.targetCleared.connect(self.clear)
        self.panel.sendRequested.connect(self.send)
        self.panel.stopRequested.connect(lambda:self.call('stop()'))
        self.panel.voiceRequested.connect(lambda on:self.call('listen('+json.dumps(on)+')'))
        self.hotkey=Shortcut(self.toggle)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(400)
        self.marker=QLabel('◎')
        self.marker.setWindowFlags(Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.marker.setAttribute(Qt.WA_TranslucentBackground)
        self.marker.setAttribute(Qt.WA_ShowWithoutActivating)
        self.marker.setStyleSheet('color:#ffca45;background:rgba(48,17,63,170);border-radius:23px;font:36px "Segoe UI Symbol"')
        self.marker.setAlignment(Qt.AlignCenter)
        self.marker.resize(46,46)
        self.hide_marker=QTimer(self);self.hide_marker.setSingleShot(True)
        self.hide_marker.timeout.connect(self.marker.hide)
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    def toggle(self):
        self.panel.toggle()
        if self.panel.isVisible():
            self.poll()
            if not self.hotkey.active:self.panel.note('Ctrl+Alt+Space is in use. Use the PC Assist toolbar button.')

    def call(self,expr,reply=None):
        view=self.window.chat
        if view.url().toString().split('?')[0]!='http://127.0.0.1:5123/':
            if reply:reply(None)
            return
        code="location.origin==='http://127.0.0.1:5123' && location.pathname==='/' && window.mcAssist?."+expr
        if reply:view.page().runJavaScript(code,reply)
        else:view.page().runJavaScript(code)

    def poll(self):
        if not self.waiting and self.panel.isVisible():
            self.waiting=True
            self.call('state()',self.update)

    def update(self,raw):
        self.waiting=False
        if not self.panel.isVisible():return
        if not raw:
            self.panel.note('Waiting for the local chat interface.')
            return
        data=json.loads(raw)
        self.panel.set_state(data)
        self.panel.set_voice(data['voice'])
        for piece in data['dictation']:self.panel.add_dictation(piece)
        if data['notice'] in ('Sent','Request accepted') and self.panel.input.toPlainText().strip()==getattr(self,'submitted',None):
            self.panel.input.clear()
        if data['notice']:self.panel.note(data['notice'])
        if data['point']:
            scale=QApplication.primaryScreen().devicePixelRatio()
            self.marker.move(round(data['point']['x']/scale)-23,round(data['point']['y']/scale)-23)
            self.marker.show()
            self.hide_marker.start(3800)

    def pick(self):
        menu=QMenu(self.panel)
        entries={}
        for row in snapshot():
            title=row['title'][:100].replace('&','&&')
            entries[menu.addAction(f"{row['exe']} · PID {row['pid']} · {title}")]=row
        selection=menu.exec(QCursor.pos())
        if selection in entries:
            self.target=entries[selection]
            self.panel.set_target(f"PID {self.target['pid']} · {self.target['title'][:100]}")
        menu.deleteLater()

    def clear(self):self.target=None

    def send(self,text):
        if not text.strip():return
        self.submitted=text.strip()
        if self.target:
            if not same_target(self.target,identify(self.target['hwnd'])):
                self.panel.note('The window changed. Select it again.')
                return
            text+='\n'+window_message(self.target)
        self.call('send('+json.dumps(text)+','+json.dumps(self.mode.currentData())+')')

    def shutdown(self):
        self.timer.stop();self.hotkey.close()
        self.marker.hide();self.panel.hide()

