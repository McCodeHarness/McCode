from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QTextCursor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizeGrip, QSizePolicy, QToolButton, QVBoxLayout, QWidget

class AssistPanel(QWidget):
    """Floating McCode² PC Assist remote: interface and host signals only."""
    sendRequested = Signal(str); stopRequested = Signal()
    voiceRequested = Signal(bool); targetRequested = Signal(); targetCleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setObjectName("assistPanel")
        self.setWindowTitle("McCode² PC Assist"); self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._settings = QSettings("McCode2", "PCAssistPanel")
        self._restored = self._dragging = False; self._drag_offset = QPoint()
        self._ready, self._busy = True, False; self._status, self._note = "Ready", ""
        self._expanded = True; self.setMinimumSize(380, 360); self.resize(430, 520); self._expanded_size = self.size()
        self._build_ui(); self._apply_style(); self._wire(); self.set_voice(False); self._refresh_status()

    def _build_ui(self):
        root = QVBoxLayout(self); root.setContentsMargins(9, 9, 9, 9)
        shell = QFrame(); shell.setObjectName("shell"); root.addWidget(shell)
        shadow = QGraphicsDropShadowEffect(self); shadow.setBlurRadius(26); shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 145)); shell.setGraphicsEffect(shadow)
        lay = QVBoxLayout(shell); lay.setContentsMargins(11, 10, 11, 10); lay.setSpacing(7)
        def access(w, name, tip): w.setAccessibleName(name); w.setAccessibleDescription(tip); w.setToolTip(tip)

        header = QHBoxLayout(); header.setSpacing(6)
        self.title = QLabel("McCode² PC Assist"); self.title.setObjectName("title")
        self.hint = QLabel("Ctrl+Alt+Space"); self.hint.setObjectName("hint")
        self.collapse_button = QToolButton(); self.collapse_button.setText("▲")
        self.hide_button = QToolButton(); self.hide_button.setText("×")
        header.addWidget(self.title); header.addWidget(self.hint); header.addStretch(1)
        header.addWidget(self.collapse_button); header.addWidget(self.hide_button); lay.addLayout(header)
        for w, n, t in (
            (self.title, "Panel title", "Drag here to move the floating panel."),
            (self.hint, "Keyboard shortcut hint", "Ctrl+Alt+Space is a hint only; the host registers the global shortcut."),
            (self.collapse_button, "Collapse or expand", "Collapse to the compact status remote, or expand the chat controls."),
            (self.hide_button, "Hide panel", "Hide the panel (Esc). Hiding never stops the chat."),
        ): access(w, n, t)

        statusrow = QHBoxLayout(); statusrow.setSpacing(6)
        self.dot = QLabel("●"); self.dot.setObjectName("statusDot"); self.status_label = QLabel("Ready")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.stop_button = QPushButton("Stop"); self.stop_button.setObjectName("stopButton"); self.stop_button.setEnabled(False)
        statusrow.addWidget(self.dot); statusrow.addWidget(self.status_label, 1); statusrow.addWidget(self.stop_button)
        lay.addLayout(statusrow)
        access(self.stop_button, "Stop active work", "Ask the host to stop the active run. This does not hide the panel.")

        self.body = QWidget(); body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0); body.setSpacing(7)
        self.context_label = QLabel("Chat: current chat · Model: —"); self.context_label.setObjectName("contextLabel")
        self.info_label = QLabel("Requests use the current chat; while busy, sending steers the active run. On requests, the underlying model can see the screen and use controls.")
        self.info_label.setObjectName("infoLabel"); self.info_label.setWordWrap(True)
        body.addWidget(self.context_label); body.addWidget(self.info_label)

        targetrow = QHBoxLayout(); targetrow.setSpacing(6)
        self.target_button = QPushButton("Target")
        self.target_chip = QFrame(); self.target_chip.setObjectName("targetChip")
        chip = QHBoxLayout(self.target_chip); chip.setContentsMargins(8, 2, 4, 2); chip.setSpacing(3)
        self.target_label = QLabel(); self.target_label.setObjectName("targetLabel"); self.target_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.target_clear = QToolButton(); self.target_clear.setText("×"); self.target_clear.setObjectName("chipButton")
        chip.addWidget(self.target_label, 1); chip.addWidget(self.target_clear); self.target_chip.hide()
        targetrow.addWidget(self.target_button); targetrow.addWidget(self.target_chip, 1); targetrow.addStretch(1)
        body.addLayout(targetrow)
        access(self.target_button, "Choose target window", "Ask the host to pick a target window/PID for future requests.")
        access(self.target_clear, "Clear target", "Clear the selected target window title.")

        self.input = QPlainTextEdit(); self.input.setPlaceholderText("Ask PC Assist…   Enter sends · Shift+Enter newline")
        self.input.setMinimumHeight(72); self.input.setMaximumHeight(96); body.addWidget(self.input)
        actions = QHBoxLayout(); actions.setSpacing(7)
        self.voice_button = QPushButton("Voice"); self.voice_button.setObjectName("voiceButton"); self.voice_button.setCheckable(True)
        self.send_button = QPushButton("Send"); self.send_button.setObjectName("sendButton")
        actions.addWidget(self.voice_button); actions.addStretch(1); actions.addWidget(self.send_button); body.addLayout(actions)
        access(self.input, "Editable request input", "Type or edit dictation. Enter sends; Shift+Enter inserts a newline.")
        access(self.voice_button, "Toggle voice dictation", "Dictation is off. Click to ask the host to listen; spoken text remains editable.")
        access(self.send_button, "Send request", "Send to the current chat (Enter).")

        self.output = QPlainTextEdit(); self.output.setReadOnly(True)
        self.output.setPlaceholderText("Model replies appear here as plain text.")
        self.output.setMinimumHeight(100); body.addWidget(self.output, 1)
        access(self.output, "Model reply", "Read-only plain-text model output. No rich text is used.")
        bottom = QHBoxLayout(); bottom.setContentsMargins(0, 0, 0, 0)
        self.grip = QSizeGrip(self.body); self.grip.setToolTip("Drag to resize the expanded panel")
        self.grip.setAccessibleName("Resize grip"); self.grip.setAccessibleDescription("Drag to resize the expanded panel.")
        bottom.addStretch(1); bottom.addWidget(self.grip); body.addLayout(bottom); lay.addWidget(self.body, 1)

        self.input.installEventFilter(self)
        self._drag_widgets = (self.title, self.hint, self.status_label)
        for w in self._drag_widgets: w.installEventFilter(self)
        order = [self.collapse_button, self.hide_button, self.stop_button, self.target_button,
                 self.target_clear, self.input, self.voice_button, self.send_button, self.output]
        for a, b in zip(order, order[1:]): QWidget.setTabOrder(a, b)

    def _wire(self):
        self.collapse_button.clicked.connect(lambda checked=False: self._set_expanded(not self._expanded))
        self.hide_button.clicked.connect(lambda checked=False: self.hide())
        self.stop_button.clicked.connect(lambda checked=False: self.stopRequested.emit())
        self.send_button.clicked.connect(lambda checked=False: self._send())
        self.voice_button.clicked.connect(lambda checked=False: self.voiceRequested.emit(checked))
        self.target_button.clicked.connect(lambda checked=False: self.targetRequested.emit())
        self.target_clear.clicked.connect(lambda checked=False: self._clear_target())

    def _apply_style(self):
        self.setStyleSheet("""
QWidget#assistPanel{background:transparent} QWidget#shell{background:#241323;border:1px solid #593450;border-radius:14px}
QLabel{color:#f4e8ef;background:transparent;font-size:12px} QLabel#title{color:#ffd58a;font-size:13px;font-weight:700}
QLabel#hint{color:#ffbf47;background:#321b2d;border:1px solid #765036;border-radius:7px;padding:2px 6px;font-size:10px}
QLabel#contextLabel,QLabel#infoLabel{color:#bfaebb} QLabel#statusDot{font-size:13px} QLabel#targetLabel{color:#ffdca0}
QPushButton,QToolButton{background:#382038;color:#f4e8ef;border:1px solid #66435f;border-radius:8px;padding:5px 9px}
QPushButton:hover,QToolButton:hover{border-color:#f5a524;color:#ffd78f} QPushButton:disabled{color:#7f6d7b;background:#2b192b;border-color:#432a40}
QPushButton#sendButton{background:#d98c00;border-color:#ffbf47;color:#21111f;font-weight:700} QPushButton#sendButton:hover{background:#f5a524}
QPushButton#voiceButton:checked{background:#f5a524;border-color:#ffd58a;color:#241322;font-weight:700}
QPushButton#stopButton:enabled{color:#ffd0a0;border-color:#b85c38} QToolButton#chipButton{border:0;color:#ffbf47;font-weight:700;padding:1px 5px}
QPlainTextEdit{background:#180d18;color:#f6edf3;border:1px solid #56344f;border-radius:9px;padding:7px;selection-background-color:#a66a00}
QPlainTextEdit:focus{border-color:#f5a524} QFrame#targetChip{background:#3a2031;border:1px solid #8a5b32;border-radius:9px}
QScrollBar:vertical{background:transparent;width:9px} QScrollBar::handle:vertical{background:#64415d;border-radius:4px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0} QSizeGrip{background:transparent;width:16px;height:16px}
""")

    def _send(self):
        if not self.send_button.isEnabled(): return
        text = self.input.toPlainText().strip()
        if not text: return
        self.sendRequested.emit(text); self.input.setFocus()

    def set_state(self, state:dict):
        state = state or {}
        self._ready, self._busy = bool(state.get("ready", True)), bool(state.get("busy", False))
        fallback = "Busy" if self._busy else ("Ready" if self._ready else "Not ready")
        self._status = str(state.get("status") or fallback).replace("\n", " ")
        chat = str(state.get("chat") or "current chat").replace("\n", " ")
        model = str(state.get("model") or "—").replace("\n", " ")
        self.context_label.setText(f"Chat: {chat} · Model: {model}")
        reply = str(state.get("reply") or "")
        changed = self.output.toPlainText()!=reply
        if changed:self.output.setPlainText(reply)
        if changed and reply: self.output.verticalScrollBar().setValue(self.output.verticalScrollBar().maximum())
        self.stop_button.setEnabled(bool(state.get("canStop", False)))
        self.send_button.setEnabled(self._ready or self._busy)
        self.send_button.setText("Steer" if self._busy else "Send")
        tip = "Send steering input to the active chat (Enter)." if self._busy else "Send to the current chat (Enter)."; self.send_button.setToolTip(tip); self.send_button.setAccessibleDescription(tip)
        color = "#f5a524" if self._busy else ("#ffd15c" if self._ready else "#80677d")
        self.dot.setStyleSheet(f"color:{color}"); self._refresh_status()

    def set_voice(self, active:bool):
        active = bool(active)
        self.voice_button.blockSignals(True); self.voice_button.setChecked(active); self.voice_button.blockSignals(False)
        self.voice_button.setText("Voice on" if active else "Voice")
        tip = "Dictation is on; speech stays editable before sending. Click to stop." if active else "Dictation is off. Click to ask the host to listen."; self.voice_button.setToolTip(tip); self.voice_button.setAccessibleDescription(tip)

    def add_dictation(self, text:str):
        addition = str(text or "").strip()
        if not addition: return
        current = self.input.toPlainText()
        sep = "" if not current or current.endswith((" ", "\n", "\t")) else " "
        self.input.setPlainText(current + sep + addition)
        cursor = self.input.textCursor(); cursor.movePosition(QTextCursor.MoveOperation.End); self.input.setTextCursor(cursor)

    def set_target(self, text:str):
        title = " ".join(str(text or "").split())
        self.target_label.setText(title); self.target_label.setToolTip(title); self.target_chip.setVisible(bool(title))

    def _clear_target(self):
        if not self.target_chip.isVisible(): return
        self.set_target(""); self.targetCleared.emit()

    def note(self, text:str):
        self._note = " ".join(str(text or "").split()); self._refresh_status()

    def _refresh_status(self):
        text = self._status if not self._note else f"{self._status} · {self._note}"
        self.status_label.setText(text); self.status_label.setToolTip(text)
        self.status_label.setAccessibleName(f"Status: {text}"); self.dot.setToolTip(text)

    def toggle(self):
        if self.isVisible(): self.hide(); return
        self.show(); self.raise_(); self.activateWindow()
        if self._expanded: self.input.setFocus()

    def hideEvent(self, event):
        if self.voice_button.isChecked():
            self.set_voice(False); self.voiceRequested.emit(False)
        self._save_position(); super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._restored: return
        self._restored = True; pos = self._settings.value("pos")
        if isinstance(pos, QPoint) and self._safe_pos(pos): self.move(pos); return
        screen = QGuiApplication.primaryScreen()
        if screen:
            g = screen.availableGeometry(); self.move(g.x() + g.width() - self.width() - 28, g.y() + 64)

    def moveEvent(self, event):
        super().moveEvent(event)
        if self._restored: self._save_position()

    def _save_position(self):
        if self._safe_pos(self.pos()): self._settings.setValue("pos", self.pos())

    def _safe_pos(self, pos):
        rect = QRect(pos, self.size()); need_w, need_h = min(96, rect.width()), min(64, rect.height())
        for screen in QGuiApplication.screens():
            visible = screen.availableGeometry().intersected(rect)
            if visible.width() >= need_w and visible.height() >= need_h: return True
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape: self.hide(); event.accept(); return
        super().keyPressEvent(event)

    def eventFilter(self, obj, event):
        if obj is self.input and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape: self.hide(); return True
            enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            if enter and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier): self._send(); return True
        if obj in self._drag_widgets:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                self._dragging = True; return True
            if event.type() == QEvent.Type.MouseMove and self._dragging:
                self.move(event.globalPosition().toPoint() - self._drag_offset); return True
            if event.type() == QEvent.Type.MouseButtonRelease: self._dragging = False; return True
        return super().eventFilter(obj, event)

    def _set_expanded(self, expanded:bool):
        if expanded == self._expanded: return
        if self._expanded: self._expanded_size = self.size()
        self._expanded = expanded; self.body.setVisible(expanded)
        self.collapse_button.setText("▲" if expanded else "▼")
        tip = "Collapse to the compact status remote." if expanded else "Expand the chat controls."; self.collapse_button.setToolTip(tip); self.collapse_button.setAccessibleDescription(tip)
        if expanded:
            self.setMaximumSize(16777215, 16777215); self.setMinimumSize(380, 360); self.resize(self._expanded_size)
        else:
            self.setMinimumSize(0, 0); self.resize(390, 112); self.setFixedSize(390, 112)
