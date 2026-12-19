from PySide6.QtCore import QSettings, Qt, QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QVBoxLayout,
    QWizard, QWizardPage)
from . import device_links as links

class Job(QThread):
    good = Signal(str)
    bad = Signal(str)
    def __init__(self, fn, args, parent):
        super().__init__(parent); self.fn = fn; self.args = args
    def run(self):
        try: self.good.emit(str(self.fn(*self.args)))
        except Exception as exc: self.bad.emit(str(exc))

def plain(text=""):
    item = QLabel(text); item.setWordWrap(True); item.setTextFormat(Qt.PlainText)
    return item

class Page(QWizardPage):
    def nextId(self): return self.wizard().next_id(self.wizard().currentId())

class ChoicePage(Page):
    def __init__(self, question, choices, key):
        super().__init__(); self.setTitle(question); self.key = key
        layout = QVBoxLayout(self); layout.addStretch()
        row = QHBoxLayout(); row.addStretch()
        for text, value in choices:
            button = QPushButton(text); button.setMinimumWidth(120)
            button.clicked.connect(lambda _checked=False, v=value: self.choose(v))
            row.addWidget(button)
        row.addStretch(); layout.addLayout(row); layout.addStretch()
    def choose(self, value):
        self.wizard().setProperty(self.key, value); self.wizard().next()
    def isComplete(self): return False

class IPhonePage(Page):
    def __init__(self):
        super().__init__(); self.setTitle("iPhone companion")
        layout = QVBoxLayout(self)
        layout.addWidget(plain("Open the Phone companion in the main McCode window, then follow its directions."))
        self.button = QPushButton("Open Phone companion")
        self.button.clicked.connect(self.open_phone)
        self.status = plain("The companion opens in the main window.")
        layout.addWidget(self.button); layout.addWidget(self.status); layout.addStretch()
    def open_phone(self):
        try:
            window = self.wizard().host_window
            window.chat.page().runJavaScript("document.querySelector('#phoneBtn')?.click()")
            self.status.setText("Phone companion open requested.")
        except Exception as exc:
            self.status.setText("Error: " + str(exc) + " Use the button to retry.")

class AndroidPage(Page):
    def __init__(self):
        super().__init__(); self.setTitle("Android setup consent")
        layout = QVBoxLayout(self)
        layout.addWidget(plain("Choose how to set up your phone. Nothing connects, scans, or installs until you continue and press a setup button."))
        self.consent = QCheckBox("I consent to McCode trying the selected phone connection.")
        self.ssh = QRadioButton("Try SSH to my phone")
        self.adb = QRadioButton("Use wireless ADB instead")
        self.manual = QRadioButton("Use the manual package option")
        self.ssh.setChecked(True)
        self.manual.toggled.connect(lambda _: self.completeChanged.emit())
        self.consent.toggled.connect(lambda _checked: self.completeChanged.emit())
        for widget in (self.consent, self.ssh, self.adb, self.manual): layout.addWidget(widget)
        layout.addWidget(plain("Manual option: show the companion package path, then copy and install it yourself."))
        self.manual_button = QPushButton("Show package location")
        self.manual_button.clicked.connect(self.load_apk)
        self.path = QLineEdit(); self.path.setReadOnly(True)
        self.path.setToolTip("Local companion package location.")
        self.status = plain("Nothing has been run yet.")
        for widget in (self.manual_button, self.path, self.status): layout.addWidget(widget)
        layout.addStretch()
    def isComplete(self): return self.consent.isChecked() or self.manual.isChecked()
    def validatePage(self):
        method = "ssh" if self.ssh.isChecked() else "adb" if self.adb.isChecked() else "manual"
        self.wizard().setProperty("android_method", method)
        return True
    def load_apk(self):
        self.wizard().start_job(links.apk, (), self.status, self.manual_button, self.show_path)
    def show_path(self, path):
        self.path.setText(path)
        return "Package location ready. Copy and install it manually; nothing was installed."

class AdbPage(Page):
    def __init__(self):
        super().__init__(); self.setTitle("Wireless ADB")
        layout = QVBoxLayout(self)
        layout.addWidget(plain("Wireless ADB is an alternative to SSH. Enter the connect address. Pairing address and code are separate and optional."))
        form = QFormLayout()
        self.address = QLineEdit(); self.pair = QLineEdit(); self.code = QLineEdit()
        self.address.setPlaceholderText("Connect address, such as host:port")
        self.pair.setPlaceholderText("Optional pairing address, such as host:port")
        self.code.setEchoMode(QLineEdit.Password)
        self.code.setPlaceholderText("Optional pairing code")
        self.address.setToolTip("Wireless ADB connect address entered by you.")
        self.pair.setToolTip("Optional wireless ADB pairing address.")
        self.code.setToolTip("Optional wireless ADB pairing code.")
        form.addRow("Connect address", self.address)
        form.addRow("Pairing address (optional)", self.pair)
        form.addRow("Pairing code (optional)", self.code)
        layout.addLayout(form)
        self.button = QPushButton("Connect with wireless ADB")
        self.button.clicked.connect(self.go)
        self.status = plain("No wireless ADB attempt has been made.")
        layout.addWidget(self.button); layout.addWidget(self.status); layout.addStretch()
    def go(self):
        address = self.address.text().strip(); pair = self.pair.text().strip(); code = self.code.text().strip()
        if not address:
            self.status.setText("Enter the connect address first."); return
        self.wizard().start_job(links.adb_install, (address, pair, code), self.status, self.button)

class LinkPage(Page):
    INFO = {
        "phone": ("Android phone over SSH", "The SSH connection also transfers the companion APK and attempts installation. First enable an SSH server on Android. Android may ask for installation approval.", "Connect phone"),
        "peer": ("Another computer", "Enter one computer already running McCode. After connecting, use Add another computer to repeat for each additional machine, including laptops. No scan is performed.", "Connect computer"),
        "local": ("This PC SSH", "Local only: this configures the loopback connection on this PC at 127.0.0.1:22. Set up installs Windows OpenSSH Server if needed and enables automatic start. New listeners accept local connections only.", "Set up this PC"),
    }
    def __init__(self, kind):
        super().__init__(); self.kind = kind
        title, text, action = self.INFO[kind]; self.setTitle(title)
        layout = QVBoxLayout(self); layout.addWidget(plain(text))
        form = QFormLayout()
        local = kind == "local"
        self.host = QLineEdit("127.0.0.1" if local else "")
        self.port = QLineEdit("22"); self.user = QLineEdit()
        self.password = QLineEdit(); self.key = QLineEdit()
        self.host.setReadOnly(local); self.port.setReadOnly(local)
        self.linked=False
        if local:
            import getpass
            self.user.setText(getpass.getuser())
        self.host.setToolTip("Host name or IP address entered by you.")
        self.port.setToolTip("SSH port number.")
        self.user.setToolTip("SSH username.")
        self.password.setToolTip("After verification, McCode saves this connection in its encrypted vault.")
        self.key.setToolTip("Optional private key file selected by you.")
        layout.addWidget(plain("After a successful connection McCode saves the connection details in its encrypted vault."))
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Leave blank to try your existing SSH keys" if local else "Password, or choose a key below")
        browse = QPushButton("Browse…"); browse.clicked.connect(self.pick_key)
        key_row = QHBoxLayout(); key_row.addWidget(self.key); key_row.addWidget(browse)
        form.addRow("Host", self.host); form.addRow("Port", self.port)
        form.addRow("Username", self.user); form.addRow("Password", self.password)
        form.addRow("Key file", key_row); layout.addLayout(form)
        self.button = QPushButton(action); self.button.clicked.connect(self.go)
        buttons = QHBoxLayout(); buttons.addWidget(self.button)
        if kind == "peer":
            more = QPushButton("Add another computer"); more.clicked.connect(self.clear_peer)
            buttons.addWidget(more)
        buttons.addStretch(); layout.addLayout(buttons)
        self.status = plain("Not connected yet."); layout.addWidget(self.status)
        if local:
            self.defer=QCheckBox("Set up this computer later from Tools → Connect devices")
            self.defer.toggled.connect(lambda _: self.completeChanged.emit())
            layout.addWidget(self.defer)
        layout.addStretch()
    def isComplete(self):
        return self.kind!='local' or self.linked or self.defer.isChecked()
    def pick_key(self):
        path, _selected = QFileDialog.getOpenFileName(self, "Select SSH key")
        if path: self.key.setText(path)
    def clear_peer(self):
        self.host.clear(); self.user.clear(); self.password.clear(); self.key.clear()
        self.port.setText("22"); self.status.setText("Ready for another computer.")
    def go(self):
        host = self.host.text().strip(); user = self.user.text().strip()
        password = self.password.text(); keyfile = self.key.text().strip()
        try: port = int(self.port.text().strip())
        except ValueError: port = 0
        if not 0 < port < 65536:
            self.status.setText("Error: Port must be a number from 1 to 65535."); return
        if not host or not user or (self.kind!="local" and not (password or keyfile)):
            self.status.setText("Enter host, username, and either a password or key file."); return
        args = (host, port, user, password, keyfile, self.kind)
        self.wizard().start_job(links.link, args, self.status, self.button)

class OnboardingWizard(QWizard):
    def __init__(self, window):
        super().__init__(window)
        self.host_window = window; self.job = None
        self._status = None; self._button = None; self._after = None
        self.setWindowTitle("McCode first launch setup")
        self.setModal(False); self.setWizardStyle(QWizard.ClassicStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage, True); self.resize(660, 500)
        self.setStyleSheet("QWizard,QWizardPage{background:#301626;color:#f5dfb3}QLabel,QCheckBox,QRadioButton{color:#f5dfb3}"
            "QPushButton{background:#6f2b52;color:#f8d98b;border:1px solid #d4a84e;border-radius:6px;padding:7px 12px}"
            "QPushButton:hover{background:#834066}QPushButton:disabled{background:#4b3042;color:#aa9a87}"
            "QLineEdit{background:#402038;color:#fff1cf;border:1px solid #a9764b;border-radius:4px;padding:5px}"
            "QLineEdit:focus{border-color:#e4bd5b}QLineEdit:read-only{background:#382033}")
        self.setPage(0, ChoicePage("Do you carry an iPhone or an Android cellular device?", (("iPhone", "iphone"), ("Android", "android")), "device"))
        self.setPage(1, IPhonePage()); self.setPage(2, AndroidPage())
        self.setPage(3, LinkPage("phone")); self.setPage(4, AdbPage())
        self.setPage(5, ChoicePage("Do other computers have McCode?", (("Yes", True), ("No", False)), "peers"))
        self.setPage(6, LinkPage("peer"))
        local = LinkPage("local"); local.setFinalPage(True); self.setPage(7, local)
        self.setStartId(0); self.finished.connect(self.finish)
    def validateCurrentPage(self):
        return self.job is None and super().validateCurrentPage()
    def accept(self):
        if self.job is None and self.currentPage().isComplete():super().accept()
    def next_id(self, ident):
        if ident == 0: return 1 if self.property("device") == "iphone" else 2
        if ident == 1: return 5
        if ident == 2:
            method = self.property("android_method")
            return 3 if method == "ssh" else 4 if method == "adb" else 5
        if ident in (3, 4): return 5
        if ident == 5: return 6 if self.property("peers") else 7
        if ident == 6: return 7
        return -1
    def navigate(self, enabled):
        complete = not self.currentPage() or self.currentPage().isComplete()
        for kind in (QWizard.BackButton, QWizard.NextButton, QWizard.FinishButton, QWizard.CancelButton):
            button = self.button(kind)
            if button: button.setEnabled(enabled and (complete or kind not in (QWizard.NextButton, QWizard.FinishButton)))
    def start_job(self, fn, args, status, button, after=None):
        if self.job is not None:
            status.setText("Another setup operation is still running."); return
        self._status = status; self._button = button; self._after = after
        self.navigate(False); status.setText("Working…"); button.setEnabled(False)
        job = Job(fn, args, self); self.job = job
        job.good.connect(self._job_good); job.bad.connect(self._job_bad); job.finished.connect(self._job_done)
        job.start()
    def _job_good(self, message):
        if self._after: message = self._after(message)
        self._status.setText(message or "Done.")
        page=self.currentPage()
        if isinstance(page,LinkPage) and page.kind=='local':
            page.linked=True
            page.defer.hide()
            page.completeChanged.emit()
        for field in self.currentPage().findChildren(QLineEdit):
            if field.echoMode()==QLineEdit.Password:field.clear()
    def reject(self):
        if self.job is None:super().reject()
    def _job_bad(self, message):
        if message.startswith('Verify this fingerprint') and self.job and self.job.fn==links.link:
            self._check=(message,self.job.args)
            return
        self._status.setText("Error: " + message + " Use the operation button to retry.")
    def _job_done(self):
        check=getattr(self,'_check',None)
        self._check=None
        self.navigate(True)
        if self._button: self._button.setEnabled(True)
        job = self.job; self.job = None; self._after = None
        if job:
            job.fn = None; job.args = (); job.deleteLater()
        if check:
            from PySide6.QtWidgets import QMessageBox
            message,args=check
            if QMessageBox.question(self,'Check the device identity',args[0]+'\n'+message+'\nDoes it match?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
                self.start_job(links.link,(*args[:6],message.split()[-1]),self._status,self._button)
            else:self._status.setText('Connection cancelled. Verify the other device before retrying.')
    def finish(self, result):
        for field in self.findChildren(QLineEdit):
            if field.echoMode()==QLineEdit.Password:field.clear()
        if result == QDialog.Accepted:
            QSettings("McCode2", "DeviceSetup").setValue("done", True)

def launch(window):
    prior=getattr(window,'_onboarding_wizard',None)
    if prior and prior.isVisible():
        prior.raise_()
        return prior
    wizard = OnboardingWizard(window)
    window._onboarding_wizard = wizard
    wizard.show()
    return wizard
