"""Native controls for Tor Browser and clipboard OpenPGP."""

from ctypes import c_short, wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QRunnable, QThreadPool, QTimer, QUrl, Signal, Qt
from PySide6.QtGui import QDesktopServices, QWindow
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QCheckBox, QHBoxLayout,
    QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from . import clipboard_pgp, tor_browser, tor_window
from .store import config


class JobSignals(QObject):
    finished = Signal(object, str)


class Job(QRunnable):
    def __init__(self, task):
        super().__init__()
        self.task = task
        self.signals = JobSignals()

    def run(self):
        try:
            result = self.task()
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))
        else:
            self.signals.finished.emit(result, '')
        finally:
            self.task = None


def run_in_background(task, completed):
    job = Job(task)
    job.signals.finished.connect(completed, Qt.ConnectionType.QueuedConnection)
    QThreadPool.globalInstance().start(job)


class ClipboardDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Encrypt / Decrypt · OpenPGP Notepad')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1060, 620)
        self.busy = False
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText('Enter a message to encrypt or decrypt…')
        self.editor.setAccessibleName('OpenPGP notepad')
        self.editor.setUndoRedoEnabled(False)
        self.editor.setStyleSheet('QPlainTextEdit { padding: 12px; font: 11pt Consolas; }')
        self.sidebar = QWidget()
        self.sidebar.setObjectName('KeyOptions')
        self.sidebar.setFixedWidth(340)
        side = QVBoxLayout(self.sidebar)
        side.setSpacing(9)
        side.setContentsMargins(14, 14, 14, 14)
        self.sign = QCheckBox('Sign as')
        self.own = QCheckBox('Encrypt for me')
        self.others = QCheckBox('Encrypt for others')
        self.password = QCheckBox('Encrypt with password')
        self.signers, self.mine, self.contacts, self.private = [QComboBox() for _ in range(4)]
        for label, combo in ((self.sign, self.signers), (self.own, self.mine),
                             (self.others, self.contacts), (QLabel('Private key for decryption'), self.private)):
            side.addWidget(label)
            combo.setMinimumHeight(32)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.currentIndexChanged.connect(self.update_controls)
            side.addWidget(combo)
            side.addSpacing(5)
        side.addWidget(self.password)
        hint = QLabel('GnuPG will ask for the password. Anyone with it can read this message.')
        hint.setProperty('tone', 'muted')
        hint.setWordWrap(True)
        side.addWidget(hint)
        side.addStretch()
        self.load = QPushButton('Import key file…')
        self.load.clicked.connect(self.choose_file)
        side.addWidget(self.load)
        note = QLabel('Import a public or private key into McCode on this device. Hover over a key to check its fingerprint.')
        note.setProperty('tone', 'muted')
        note.setWordWrap(True)
        side.addWidget(note)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setAccessibleName('OpenPGP status')
        self.decrypt = QPushButton('Decrypt / Verify Notepad')
        self.import_pad = QPushButton('Import Notepad')
        self.paste = QPushButton('Read clipboard')
        self.copy = QPushButton('Copy')
        self.encrypt = QPushButton('Encrypt Notepad')
        for action in (self.encrypt, self.decrypt):
            action.setProperty('primary', True)
        self.decrypt.clicked.connect(self.decrypt_message)
        self.import_pad.clicked.connect(self.import_text)
        self.paste.clicked.connect(lambda: self.editor.setPlainText(QApplication.clipboard().text()))
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.editor.toPlainText()))
        self.encrypt.clicked.connect(self.encrypt_message)
        buttons = QHBoxLayout()
        for button in (self.decrypt, self.import_pad, self.paste, self.copy, self.encrypt):
            button.setAutoDefault(False)
            if button == self.encrypt:
                buttons.addStretch()
            buttons.addWidget(button)
        self.load.setAutoDefault(False)
        area = QHBoxLayout()
        area.addWidget(self.editor, 1)
        area.addWidget(self.sidebar)
        layout = QVBoxLayout(self)
        layout.addLayout(area, 1)
        layout.addWidget(self.status)
        layout.addLayout(buttons)
        self.finished.connect(self.editor.clear)
        self.editor.textChanged.connect(self.edited)
        for check in (self.sign, self.own, self.others, self.password):
            check.toggled.connect(self.update_controls)
        self.setup_gpg = QPushButton('Set up GnuPG…')
        self.setup_gpg.clicked.connect(self.offer_gpg)
        layout.addWidget(self.setup_gpg)
        self.setup_gpg.hide()
        try:
            clipboard_pgp._gpg_executable()
        except RuntimeError:
            self.setup_gpg.show()
            QTimer.singleShot(150, lambda: self.offer_gpg() if self.isVisible() else None)
            self.status.setText('GnuPG is required. Install it to use OpenPGP. Kleopatra is optional.')
            self.update_controls()
        else:
            self.start('Reading local keys…', lambda: (clipboard_pgp.key_choices(), None), self.loaded)

    def offer_gpg(self):
        from PySide6.QtWidgets import QMessageBox
        from . import first_use
        try:
            clipboard_pgp._gpg_executable()
        except RuntimeError:
            if QMessageBox.question(self, 'Set up GnuPG',
                    'Download the official GnuPG installer (6 MB), verify its checksum and open the setup wizard?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        def setup():
            try:
                clipboard_pgp._gpg_executable()
            except RuntimeError:
                first_use.install('GnuPG')
            return clipboard_pgp.key_choices(), None
        self.setup_gpg.setEnabled(False)
        self.start('Setting up GnuPG… Complete the installer if prompted.', setup, self.loaded)

    def edited(self):
        self.status.clear()
        self.update_controls()

    def update_controls(self):
        text = self.editor.toPlainText().strip().lstrip('\ufeff')
        self.editor.setReadOnly(self.busy)
        self.sidebar.setEnabled(not self.busy)
        self.paste.setEnabled(not self.busy)
        self.copy.setEnabled(bool(text) and not self.busy)
        self.import_pad.setEnabled(not self.busy and text.startswith(
            ('-----BEGIN PGP PRIVATE KEY BLOCK-----', '-----BEGIN PGP PUBLIC KEY BLOCK-----')))
        self.decrypt.setEnabled(not self.busy and text.startswith(
            (clipboard_pgp.MESSAGE_BEGIN, '-----BEGIN PGP SIGNED MESSAGE-----')))
        ready = self.password.isChecked()
        valid = True
        for check, combo in ((self.sign, self.signers), (self.own, self.mine), (self.others, self.contacts)):
            combo.setEnabled(check.isChecked())
            if check.isChecked():
                ready = True
                valid &= bool(combo.currentData())
        for combo in (self.mine, self.contacts, self.signers, self.private):
            combo.setToolTip(combo.currentData() or '')
        encrypting = self.password.isChecked() or self.own.isChecked() or self.others.isChecked()
        self.encrypt.setText('Sign / Encrypt Notepad' if self.sign.isChecked() and encrypting else
                             'Sign Notepad' if self.sign.isChecked() else 'Encrypt Notepad')
        self.encrypt.setEnabled(not self.busy and ready and valid and bool(text)
                                and not text.startswith('-----BEGIN PGP '))

    def start(self, message, task, handler):
        self.busy = True
        self.status.setText(message)
        self.update_controls()
        run_in_background(task, handler)

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import public or private key', '',
                                               'OpenPGP keys (*.asc *.pgp *.gpg);;All files (*)')
        if path:
            self.import_source(lambda: clipboard_pgp.import_file(path), False)

    def import_text(self):
        data = self.editor.toPlainText().strip().encode('utf-8')
        self.import_source(lambda: clipboard_pgp.import_key(data), True)

    def import_source(self, importer, clear):
        def task():
            kind, fingerprint = importer()
            return clipboard_pgp.key_choices(), (kind, fingerprint, clear)
        self.start('Importing key into the local keyring…', task, self.loaded)

    def loaded(self, result, error):
        self.setup_gpg.setEnabled(True)
        if not error:
            self.setup_gpg.hide()
        self.busy = False
        if error:
            self.status.setText(error)
        else:
            choices, imported = result
            for combo, category in ((self.mine, 'own'), (self.signers, 'sign'),
                                    (self.contacts, 'recipients'), (self.private, 'decrypt')):
                previous = combo.currentData()
                combo.clear()
                if category == 'decrypt':
                    combo.addItem('Automatically match the message', '')
                for label, key in choices[category]:
                    combo.addItem(label, key)
                    combo.setItemData(combo.count() - 1, key, Qt.ItemDataRole.ToolTipRole)
                if previous:
                    combo.setCurrentIndex(combo.findData(previous))
                elif category == 'recipients':
                    combo.setCurrentIndex(-1)
                    combo.setPlaceholderText('Select a recipient')
            if imported:
                kind, key, clear = imported
                if clear:
                    self.editor.clear()
                if kind == 'pub':
                    self.contacts.setCurrentIndex(self.contacts.findData(key))
                    self.others.setChecked(True)
                else:
                    self.mine.setCurrentIndex(self.mine.findData(key))
                    self.own.setChecked(self.mine.currentIndex() >= 0)
                    self.private.setCurrentIndex(0)
                self.status.setText(('Private' if kind == 'sec' else 'Public') + ' key imported · ' + key)
            else:
                self.own.setChecked(bool(choices['own']))
                self.status.setText('Verify recipient fingerprints before encrypting. Decryption matches keys automatically.')
        self.update_controls()

    def encrypt_message(self):
        text = self.editor.toPlainText()
        recipients = [combo.currentData() for check, combo in ((self.own, self.mine), (self.others, self.contacts))
                      if check.isChecked()]
        signer = self.signers.currentData() if self.sign.isChecked() else ''
        password = self.password.isChecked()
        self.start('Working… Complete any GnuPG prompt.',
                   lambda: (clipboard_pgp.compose(text, recipients, signer, password), 'Notepad ready to copy.'),
                   self.completed)

    def decrypt_message(self):
        text = self.editor.toPlainText()
        private = self.private.currentData() or ''
        self.start('Decrypting / verifying… Complete any GnuPG prompt.',
                   lambda: clipboard_pgp.decrypt_verify(text, private), self.completed)

    def completed(self, result, error):
        self.busy = False
        if not error:
            self.editor.setPlainText(result[0])
        self.status.setText(error or result[1])
        self.update_controls()


class TorClickFocus(QAbstractNativeEventFilter):
    """Keep native keyboard focus aligned with clicks in Tor and its Qt host."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def nativeEventFilter(self, event_type, message):
        if event_type != b'windows_generic_MSG':
            return False, 0
        import win32con

        msg = wintypes.MSG.from_address(int(message))
        click = (msg.wParam & 0xFFFF) if msg.message == win32con.WM_PARENTNOTIFY else msg.message
        if click not in (win32con.WM_LBUTTONDOWN, win32con.WM_RBUTTONDOWN, win32con.WM_MBUTTONDOWN):
            return False, 0
        import win32api
        import win32gui
        import win32process

        panel = self.panel
        if not panel.isVisible() or panel.rehosting:
            return False, 0
        browser = panel.window_handle()
        if not browser:
            return False, 0
        recipient = msg.hWnd
        # Only handle native messages delivered to Qt's own GUI thread.
        if win32process.GetWindowThreadProcessId(recipient)[0] != win32api.GetCurrentThreadId():
            return False, 0

        position = c_short(msg.lParam & 0xFFFF).value, c_short((msg.lParam >> 16) & 0xFFFF).value
        try:
            hit = win32gui.WindowFromPoint(win32gui.ClientToScreen(recipient, position))
        except win32gui.error:
            return False, 0
        if hit == browser or win32gui.IsChild(browser, hit):
            host = int(panel.window().winId())
            QTimer.singleShot(0, panel, lambda: panel.focus_after_click(browser, host))
        elif tor_window._keyboard_in_browser(browser):
            qt_host = win32gui.GetAncestor(recipient, win32con.GA_ROOT)
            # Finish delivering the click before handing native focus back to Qt.
            QTimer.singleShot(0, panel, lambda: panel.restore_qt_focus(browser, recipient, qt_host))
        return False, 0


class TorPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.browser = None
        self.click_focus = None
        self.install = None
        self.starting = False
        self.rehosting = False
        self.first_show = True
        self.lost_checks = 0
        self.attach_timer = QTimer(self)
        self.attach_timer.setInterval(300)
        self.attach_timer.timeout.connect(self.find_window)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.placeholder = QWidget()
        placeholder_layout = QVBoxLayout(self.placeholder)
        placeholder_layout.setContentsMargins(24, 24, 24, 24)
        placeholder_layout.setSpacing(12)
        self.status = QLabel('Opening Tor Browser…')
        self.status.setWordWrap(True)
        placeholder_layout.addWidget(self.status)
        self.download = QLabel('<a style="color:#e6a9e2" href="https://www.torproject.org/download/">Official Tor Browser download</a>')
        self.download.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        self.download.hide()
        placeholder_layout.addWidget(self.download)
        self.retry = QPushButton('Retry opening Tor Browser')
        self.retry.clicked.connect(self.ensure_embedded)
        self.retry.hide()
        placeholder_layout.addWidget(self.retry, alignment=Qt.AlignmentFlag.AlignLeft)
        placeholder_layout.addStretch()
        self.layout.addWidget(self.placeholder, 1)

    def show_error(self, message, missing_install=False):
        self.status.setText(message)
        self.download.setVisible(missing_install)
        self.retry.show()

    def showEvent(self, event):
        super().showEvent(event)
        self.open_once()

    def open_once(self):
        # Qt emits show events on restore and when a foreign window moves
        # between hosts. Only the initial presentation may start Firefox.
        if self.first_show and not self.rehosting:
            self.first_show = False
            self.ensure_embedded()

    def move_to(self, layout):
        self.rehosting = True
        old_layout = self.parentWidget().layout()
        old_layout.removeWidget(self)
        layout.addWidget(self)
        self.show()
        QTimer.singleShot(0, self, self.finish_move)

    def finish_move(self):
        if not self.rehosting:
            return
        self.rehosting = False
        if self.browser and not self.window_handle():
            # Some window managers keep a foreign container under its original
            # top-level window. Rewrap the same Firefox HWND in the new host.
            handle = self.browser[0]
            try:
                self.detach()
                self.attach(handle)
            except (OSError, RuntimeError) as exc:
                self.attach_timer.stop()
                self.starting = False
                self.show_error(str(exc))
        else:
            self.open_once()

    def ensure_embedded(self):
        if self.rehosting or self.window_handle() or self.starting:
            return
        self.retry.hide()
        self.download.hide()
        self.install = tor_browser.find_installation(config())
        if not self.install:
            self.status.setText('Downloading and verifying the official Tor Browser…')
            self.starting = True
            run_in_background(lambda: tor_browser.install_browser(config()), self.bootstrap_finished)
            return
        self.status.setText('Connecting the Tor Browser window to McCode…')
        self.starting = True
        self.attempts = 0
        self.attach_timer.start()
        run_in_background(lambda: tor_browser.run(config(), {'action': 'launch'}), self.launch_finished)

    def bootstrap_finished(self, result, error):
        self.starting = False
        if error:
            self.show_error(error, missing_install=True)
            return
        self.install = result
        if self.rehosting is True:
            self.first_show = True
            return
        self.status.setText('Tor Browser installed. Connecting it to McCode…')
        self.ensure_embedded()

    def launch_finished(self, result, error):
        if not self.window_handle() and (error or not result.get('browser_running')):
            self.starting = False
            self.attach_timer.stop()
            self.show_error(error or result['message'])

    def find_window(self):
        if self.rehosting or self.window_handle():
            self.lost_checks = 0
            return
        if self.browser:
            # A transient HWND lookup failure must not tear down a live view.
            self.lost_checks += 1
            if self.lost_checks < 3:
                return
            self.detach()
            self.attempts = 0
            self.status.setText('Reconnecting the Tor Browser view…')
        self.attempts += 1
        handle = tor_window.find_browser_window(self.install['firefox'])
        if handle:
            try:
                self.attach(handle)
            except (OSError, RuntimeError) as exc:
                self.attach_timer.stop()
                self.starting = False
                self.show_error(str(exc))
            return
        if self.attempts >= 65:
            self.starting = False
            self.attach_timer.stop()
            self.show_error('The Tor Browser window did not appear.')

    def attach(self, handle):
        import win32con
        import win32gui

        had_focus = win32gui.GetForegroundWindow() == handle
        style = win32gui.GetWindowLong(handle, win32con.GWL_STYLE)
        placement = win32gui.GetWindowPlacement(handle)
        window = QWindow.fromWinId(handle)
        if window is None:
            raise RuntimeError('Qt could not embed the Tor Browser window.')
        container = QWidget.createWindowContainer(window, self)
        container.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        container.setAccessibleName('Embedded Tor Browser')
        self.lost_checks = 0
        self.browser = (handle, window, container, style, placement)
        self.click_focus = TorClickFocus(self)
        QApplication.instance().installNativeEventFilter(self.click_focus)
        self.layout.addWidget(container, 1)
        self.placeholder.hide()
        container.show()
        if had_focus:
            self.window().activateWindow()
        QTimer.singleShot(0, self.confirm_embedded)

    def confirm_embedded(self):
        if self.rehosting:
            return
        self.starting = False
        if not self.window_handle():
            self.attach_timer.stop()
            self.detach()
            self.show_error('Windows could not attach Tor Browser to McCode.')

    def window_handle(self):
        if self.browser and self.install:
            import win32gui

            handle, _, _, _, _ = self.browser
            if (tor_window.valid_embedded_window(handle, self.install['firefox'])
                    and win32gui.IsChild(int(self.window().winId()), handle)):
                return handle
        return None

    def focus_after_click(self, browser, host):
        import win32gui

        if (not self.isVisible() or self.rehosting or self.window_handle() != browser
                or int(self.window().winId()) != host or win32gui.GetForegroundWindow() != host
                or tor_window._keyboard_in_browser(browser)):
            return
        self.browser[2].setFocus(Qt.FocusReason.MouseFocusReason)
        try:
            win32gui.SetFocus(browser)
        except win32gui.error:
            # The browser can close or move between the window check and SetFocus.
            pass

    def restore_qt_focus(self, browser, recipient, host):
        import win32gui

        if win32gui.GetForegroundWindow() != host or not tor_window._keyboard_in_browser(browser):
            return
        try:
            win32gui.SetFocus(recipient)
        except win32gui.error:
            pass

    def detach(self):
        if self.browser:
            import shiboken6
            import win32con
            import win32gui

            handle, window, container, style, placement = self.browser
            QApplication.instance().removeNativeEventFilter(self.click_focus)
            self.click_focus = None
            self.browser = None
            window.setParent(None)
            self.layout.removeWidget(container)
            shiboken6.delete(container)
            if shiboken6.isValid(window):
                shiboken6.delete(window)
            if tor_window._is_tor_window(handle, self.install['firefox']):
                win32gui.SetWindowLong(handle, win32con.GWL_STYLE, style)
                win32gui.SetWindowPlacement(handle, placement)
                win32gui.SetWindowPos(handle, 0, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE |
                                      win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED)
        self.placeholder.show()

    def shutdown(self):
        self.rehosting = False
        self.attach_timer.stop()
        self.detach()

    def navigate(self, handle, url):
        if handle != self.window_handle() or not self.isVisible():
            raise RuntimeError('The embedded Tor Browser tab changed before navigation.')
        self.browser[2].setFocus(Qt.FocusReason.OtherFocusReason)
        tor_window.open_address(self.install['firefox'], handle, url)
