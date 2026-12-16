"""Native, non-modal password update offers from an isolated browser world."""
import json
from PySide6.QtCore import QObject,Slot,QFile,QIODevice
from PySide6.QtWidgets import QWidget,QHBoxLayout,QLabel,QPushButton,QComboBox
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineScript
from .store import ROOT
from . import password_updates,vault

class PasswordBridge(QObject):
    def __init__(self,owner,page):
        super().__init__(page);self.owner=owner;self.page=page
    @Slot(str)
    def submitted(self,payload):
        try:
            if len(payload)>40000:return
            value=json.loads(payload)
            # Only accept the originating page's current top-level origin.
            if vault.origin(value['url'])!=vault.origin(self.page.url().toString()):return
            self.owner.offer(self.page,value)
        except (ValueError,KeyError,TypeError):return

class PasswordUpdates(QObject):
    def __init__(self,window):
        super().__init__(window);self.window=window;self.pending={}
        self.bar=QWidget();self.bar.setObjectName('PasswordUpdateBar')
        row=QHBoxLayout(self.bar);self.text=QLabel();self.text.setWordWrap(True);row.addWidget(self.text,1)
        self.choices=QComboBox();self.choices.setMaximumWidth(280);row.addWidget(self.choices)
        update=QPushButton('Update password');update.setObjectName('UpdateSavedPassword');update.clicked.connect(self.accept);row.addWidget(update)
        dismiss=QPushButton('Not now');dismiss.setObjectName('DismissPasswordUpdate');dismiss.clicked.connect(self.dismiss);row.addWidget(dismiss)
        self.bar.hide();window.tabs.currentChanged.connect(self.refresh)
    def attach(self,page):
        bridge=PasswordBridge(self,page);channel=QWebChannel(page);channel.registerObject('mccodePasswords',bridge)
        page.setWebChannel(channel,QWebEngineScript.ScriptWorldId.ApplicationWorld)
        # Keep explicit references for the lifetime of the page.
        page._password_bridge=bridge;page._password_channel=channel
        resource=QFile(':/qtwebchannel/qwebchannel.js')
        if not resource.open(QIODevice.OpenModeFlag.ReadOnly):raise RuntimeError('Qt WebChannel script is unavailable')
        library=bytes(resource.readAll()).decode('utf-8');resource.close()
        script=QWebEngineScript();script.setName('McCode password update observer')
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady);script.setRunsOnSubFrames(False)
        script.setSourceCode(library+'\n'+(ROOT/'web'/'password-observer.js').read_text('utf-8'))
        page.scripts().insert(script)
        page.destroyed.connect(lambda:self.pending.pop(page,None))
    def active_page(self):
        current=self.window.current();return current.page() if current else None
    def offer(self,page,value):
        try:
            matches=password_updates.candidates(value['url'],value.get('username',''),value['password'])
            if not matches:return
            self.pending[page]=(value,matches)
            if page is self.active_page():self.refresh()
        except Exception:
            self.window.browser_status.setText('Could not check saved login in the vault')
    def refresh(self,*args):
        pending=self.pending.get(self.active_page());self.bar.setVisible(bool(pending))
        if not pending:return
        value,matches=pending
        self.text.setText('Update the saved password for '+vault.origin(value['url'])+'?')
        self.choices.clear()
        for item in matches:self.choices.addItem(' · '.join(filter(None,[item.get('username'),item.get('account'),item.get('label')])),item['id'])
        self.choices.setVisible(len(matches)>1)
    def dismiss(self):
        self.pending.pop(self.active_page(),None);self.refresh()
    def accept(self):
        pending=self.pending.get(self.active_page())
        if not pending:return
        value,matches=pending
        selected=self.choices.currentData()
        try:
            password_updates.update(selected,value['url'],value.get('username',''),value['password'])
            self.dismiss();self.window.browser_status.setText('Saved password updated in the encrypted vault')
        except Exception:
            self.window.browser_status.setText('Could not update saved password; the vault entry was not changed')
