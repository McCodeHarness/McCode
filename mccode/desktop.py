"""Native McCode window: chat workspace plus a real embedded Chromium browser."""
import os,sys,json,time,subprocess,urllib.request,urllib.parse
from pathlib import Path
os.environ['QTWEBENGINE_REMOTE_DEBUGGING']='127.0.0.1:9223'
from PySide6.QtCore import QUrl,QTimer,Qt,QObject,Signal,QRunnable,QThreadPool
from PySide6.QtGui import QIcon,QAction
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QLineEdit,QPushButton,QTabWidget,QStackedWidget,QLabel,QCheckBox,QSizePolicy,QMessageBox,QToolButton,QDialog,QMenu
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile,QWebEngineSettings
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from .store import ROOT,DATA,config
from . import voicestudio
from .desktop_privacy import ClipboardDialog, TorPanel

BASE='http://127.0.0.1:5123'

# Shared native controls. Keep toolbar actions compact enough for laptop widths.
NATIVE_STYLE = """
QWidget {
    color: #f3edf6; font: 13px "Segoe UI";
    selection-background-color: #713868; selection-color: #ffffff;
}
QMainWindow, QDialog, QStackedWidget, QSplitter, QTabWidget::pane,
QStatusBar, QWidget#McCodeRightColumn { background: #17111c; border: none; }
QToolBar {
    background: #1d1623; border: none; border-bottom: 1px solid #3b2d44;
    padding: 5px 8px; spacing: 5px;
}
QToolButton, QPushButton {
    color: #f0e7f2; background: #302439; border: 1px solid #52405d;
    padding: 6px 10px; border-radius: 6px; font-weight: 500;
}
QToolBar QToolButton { background: #2a202f; border-color: #42334a; padding: 5px 7px; }
QToolBar QToolButton#TorMenuButton { padding-right: 17px; }
QToolButton:hover, QPushButton:hover { color: #fff; background: #432e4b; border-color: #88618e; }
QToolButton:pressed, QPushButton:pressed { background: #532f59; border-color: #ae7ab2; }
QToolButton:focus, QPushButton:focus { border-color: #da9bda; }
QToolButton:disabled, QPushButton:disabled, QComboBox:disabled {
    background: #211a27; color: #a195a8; border-color: #392e40;
}
QToolButton#McCodeRightColumnToggle {
    padding: 4px 0; font-size: 19px; color: #e0bfdf; border-radius: 4px;
}
QPushButton[nav="true"] { font: 16px "Segoe UI Symbol"; padding: 4px 0; }
QPushButton#McCodeModelSelector {
    text-align: left; padding: 6px 9px; color: #f5e5f5; border-color: #684e72;
}
QToolBar QCheckBox { padding: 3px 6px; color: #decfe3; }
QLabel#McCodeAccess {
    color: #f1c4ea; background: #39243b; border: 1px solid #664362;
    border-radius: 5px; padding: 5px 9px; font-size: 11px; font-weight: 600;
}
QCheckBox { spacing: 7px; }
QCheckBox:hover, QCheckBox:checked { color: #ffc8f5; }
QCheckBox:disabled { color: #a297a9; }
QLineEdit, QComboBox, QPlainTextEdit {
    background: #130f18; border: 1px solid #504055; border-radius: 6px;
    padding: 6px 9px; color: #f8f1fa; placeholder-text-color: #b3a3b9;
}
QComboBox:hover, QLineEdit:hover { border-color: #816288; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: #ce88cb; }
QComboBox QAbstractItemView, QMenu, QToolTip {
    background: #271d2c; border: 1px solid #584363; color: #f5ecf8; padding: 4px;
}
QMenu::item { padding: 6px 22px; border-radius: 4px; }
QMenu::item:selected { background: #57335b; }
QMenu::separator { height: 1px; background: #48354d; margin: 4px; }
QTabBar::tab {
    background: #211926; color: #c7b8cf; padding: 7px 12px;
    margin-right: 2px; border-bottom: 2px solid transparent;
}
QTabBar::tab:hover { background: #33263b; color: white; }
QTabBar::tab:selected { background: #38263e; color: white; border-color: #d491d2; }
QSplitter::handle { background: #46354f; width: 3px; }
QSplitter::handle:hover { background: #c289c6; }
QLabel#BrowserStatus, QLabel[tone="muted"] { color: #beb0c5; font-size: 12px; }
QWidget#KeyOptions { background: #211925; border-radius: 8px; }
QWidget#KeyOptions QCheckBox { font-weight: 600; }
QPushButton[primary="true"] { background: #8a317f; border-color: #b755aa; color: white; }
QPushButton[primary="true"]:hover { background: #a13d94; border-color: #df91d5; }
QPushButton[primary="true"]:disabled { background: #36233a; border-color: #513654; color: #b29bb6; }
"""


def launch_voicestudio(parent=None):
    """Stub-friendly toolbar launcher; never installs software automatically."""
    try:
        voicestudio.launch_app(config())
        return 'launched'
    except FileNotFoundError as exc:
        QMessageBox.warning(parent,'VoiceStudio not installed',str(exc))
        return 'missing'
    except (OSError,ValueError) as exc:
        QMessageBox.warning(parent,'Cannot launch VoiceStudio',
                           str(exc)+'\n\nCheck voicestudio.exe and the installation. Official reinstall command:\n'+voicestudio.INSTALL_COMMAND)
        return 'error'

class PollSignals(QObject):
    finished=Signal(object)

class DesktopPoll(QRunnable):
    def __init__(self,post,pages,active,url,tor_window):
        super().__init__();self.post=post;self.pages=pages;self.active=active;self.url=url;self.tor_window=tor_window;self.signals=PollSignals()
    def run(self):
        try:result=self.post('/api/desktop/poll',{'active_target':self.active,'url':self.url,'tabs':self.pages,'tor_window':self.tor_window})
        except Exception:result={}
        self.signals.finished.emit(result)

class BackendHealthSignals(QObject):
    finished=Signal(bool)

class BackendHealth(QRunnable):
    """Probe the local service away from Qt's UI thread."""
    def __init__(self):
        super().__init__();self.signals=BackendHealthSignals()
    def run(self):
        try:
            with urllib.request.urlopen(BASE+'/api/health',timeout=2) as response:
                alive=response.status==200
        except Exception:alive=False
        self.signals.finished.emit(alive)

class VoiceStudioStartup(QRunnable):
    """Start Voice Studio without blocking the McCode window's UI thread."""
    def __init__(self,cfg):
        super().__init__();self.cfg=cfg;self.signals=PollSignals()
    def run(self):
        import asyncio
        try:result=asyncio.run(voicestudio.start(self.cfg))
        except Exception as exc:result={'running':False,'error':str(exc)}
        self.signals.finished.emit(result)

class CrawlerStartup(QRunnable):
    """Launch File Scout once and wait without blocking the desktop UI."""
    def __init__(self,script,timeout=600):
        super().__init__();self.script=Path(script);self.timeout=timeout;self.signals=PollSignals()
    @staticmethod
    def ready():
        try:
            with urllib.request.urlopen('http://127.0.0.1:5127/api/health',timeout=3) as response:
                return response.status==200
        except Exception:return False
    def run(self):
        result={'ready':False}
        try:
            if not self.ready():
                from .crawler_tool import start_worker
                start_worker()
            deadline=time.monotonic()+self.timeout
            while time.monotonic()<deadline:
                if self.ready():result={'ready':True};break
                time.sleep(2)
            if not result['ready']:result['error']=f'File Scout did not become ready within {self.timeout} seconds.'
        except Exception as exc:result={'ready':False,'error':str(exc)}
        self.signals.finished.emit(result)

class BrowserPage(QWebEnginePage):
    def __init__(self,profile,window,parent=None):
        super().__init__(profile,parent);self.window=window
    def createWindow(self,kind):return self.window.new_tab('about:blank').page()

class Window(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('McCode²');self.setWindowIcon(QIcon(str(ROOT/'web'/'mccode.ico')));self.resize(1550,980)
        self.profile=QWebEngineProfile('McCodeBrowser',self)
        self.profile.setPersistentStoragePath(str(DATA/'chromium'/'storage'));self.profile.setCachePath(str(DATA/'chromium'/'cache'))
        spellcheck_dir=DATA/'qtwebengine_dictionaries';spellcheck_dir.mkdir(exist_ok=True)
        self._prepare_spell_dictionary(spellcheck_dir)
        spelling_enabled=config().get('spellcheck_enabled',True) is not False
        if spelling_enabled:self.profile.setSpellCheckLanguages(['en-US'])
        self.profile.setSpellCheckEnabled(spelling_enabled)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        self.profile.downloadRequested.connect(self.download)
        self.download_seen=False
        self.ui_profile=QWebEngineProfile('McCodeUI',self)
        self.ui_profile.setPersistentStoragePath(str(DATA/'chromium-ui'))
        if spelling_enabled:self.ui_profile.setSpellCheckLanguages(['en-US'])
        self.ui_profile.setSpellCheckEnabled(spelling_enabled)
        self.ui_profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        self.chat=QWebEngineView();self.chat.setPage(QWebEnginePage(self.ui_profile,self.chat));self.chat.load(QUrl(BASE+'/?desktop=1'))
        self.chat.page().permissionRequested.connect(lambda p:p.grant())
        self.split=QSplitter(Qt.Orientation.Horizontal);self.split.addWidget(self.chat)
        self.right_tools=QStackedWidget();self.right_tools.setObjectName('McCodeRightColumnTools')
        self.browser_panel=QWidget();layout=QVBoxLayout(self.browser_panel);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        bar=QHBoxLayout();bar.setContentsMargins(8,8,8,8);bar.setSpacing(4)
        for label,fn in [('←',lambda:self.current().back()),('→',lambda:self.current().forward()),('↻',lambda:self.current().reload()),('+',lambda:self.new_tab())]:
            button=QPushButton(label)
            button.setProperty('nav', True)
            button.setToolTip({'←':'Back','→':'Forward','↻':'Reload','+':'New tab'}[label])
            button.setAccessibleName(button.toolTip())
            button.setFixedWidth(32);button.clicked.connect(fn);bar.addWidget(button)
        self.address=QLineEdit();self.address.setPlaceholderText('Search the web or enter a URL');self.address.returnPressed.connect(self.navigate);bar.addWidget(self.address)
        self.downloads_button=QPushButton('Downloads');self.downloads_button.setObjectName('McCodeBrowserDownloads');self.downloads_button.setToolTip('Open the folder containing files downloaded through the McCode browser');self.downloads_button.setEnabled(self._has_browser_downloads());self.downloads_button.clicked.connect(self.open_downloads_folder);bar.addWidget(self.downloads_button)
        hide=QPushButton('×');hide.setProperty('nav', True);hide.setFixedWidth(30);hide.setToolTip('Hide right column');hide.clicked.connect(self.hide_right_column);bar.addWidget(hide)
        layout.addLayout(bar)
        self.tabs=QTabWidget();self.tabs.setTabsClosable(True);self.tabs.setMovable(True);self.tabs.tabCloseRequested.connect(self.close_tab);self.tabs.currentChanged.connect(self.sync_address);layout.addWidget(self.tabs)
        self.browser_status=QLabel('Chromium · Local profile');self.browser_status.setObjectName('BrowserStatus');self.browser_status.setContentsMargins(10,5,10,5);layout.addWidget(self.browser_status)
        self.right_tools.addWidget(self.browser_panel)
        self.crawler_view=QWebEngineView();self.crawler_view.setPage(QWebEnginePage(self.profile,self.crawler_view));self.crawler_view.page().permissionRequested.connect(lambda p:p.grant());self.crawler_target_url='http://127.0.0.1:5127/new';self.crawler_start_pending=False;self.crawler_ready=False;self.crawler_view.setHtml(self._tool_status_html('Crawler','Open Crawler to start the local File Scout service.'));self.right_tools.addWidget(self.crawler_view)
        self.voice_view=QWebEngineView();self.voice_view.setPage(QWebEnginePage(self.profile,self.voice_view));self.voice_view.page().permissionRequested.connect(lambda p:p.grant());self.voice_view.setHtml(self._tool_status_html('Voice Studio','Open Voice Studio to start its local speech service.'));self.right_tools.addWidget(self.voice_view)
        self.voice_start_pending=False
        self.decompilation_view=QWebEngineView();self.decompilation_view.setPage(QWebEnginePage(self.ui_profile,self.decompilation_view));self.decompilation_view.setUrl(QUrl(BASE+'/static/decompilation.html'));self.right_tools.addWidget(self.decompilation_view)
        self.cybersecurity_view=QWebEngineView();self.cybersecurity_view.setPage(QWebEnginePage(self.ui_profile,self.cybersecurity_view));self.cybersecurity_view.setUrl(QUrl(BASE+'/static/cybersecurity.html'));self.right_tools.addWidget(self.cybersecurity_view)
        self.tor_panel = TorPanel()
        self.tor_dock = QWidget()
        self.tor_dock_layout = QVBoxLayout(self.tor_dock)
        self.tor_dock_layout.setContentsMargins(0, 0, 0, 0)
        self.tor_dock_layout.addWidget(self.tor_panel)
        self.tor_dock_placeholder = QWidget()
        tor_dock_placeholder_layout = QVBoxLayout(self.tor_dock_placeholder)
        tor_dock_placeholder_layout.addWidget(QLabel('Tor Browser is in a separate window.'))
        show_float = QPushButton('Show Tor Browser')
        show_float.clicked.connect(self.show_tor_browser)
        tor_dock_placeholder_layout.addWidget(show_float, alignment=Qt.AlignmentFlag.AlignLeft)
        tor_dock_placeholder_layout.addStretch()
        self.tor_dock_placeholder.hide()
        self.tor_dock_layout.addWidget(self.tor_dock_placeholder)
        self.right_tools.addWidget(self.tor_dock)
        self.tor_float = QDialog(self, Qt.WindowType.Window)
        self.tor_float.setWindowTitle('Tor Browser · McCode²')
        self.tor_float.setWindowIcon(self.windowIcon())
        self.tor_float.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.tor_float.resize(1050, 760)
        self.tor_float_layout = QVBoxLayout(self.tor_float)
        self.tor_float_layout.setContentsMargins(0, 0, 0, 0)
        self.tor_float.finished.connect(self.dock_tor_browser)
        self.tor_is_floating = False
        self.right_column_host=QWidget();self.right_column_host.setObjectName('McCodeRightColumn');self.right_column_host.setMinimumWidth(0)
        self.right_column_layout=QHBoxLayout(self.right_column_host);self.right_column_layout.setContentsMargins(0,0,0,0);self.right_column_layout.setSpacing(0)
        self.right_column_width=750
        self.right_column_collapsed=False
        self.right_collapse=QToolButton();self.right_collapse.setObjectName('McCodeRightColumnToggle');self.right_collapse.setText('›');self.right_collapse.setToolTip('Collapse right column');self.right_collapse.setAccessibleName('Collapse right column');self.right_collapse.setFixedWidth(22);self.right_collapse.clicked.connect(self.toggle_right_column)
        self.right_column_layout.addWidget(self.right_collapse);self.right_column_layout.addWidget(self.right_tools,1)
        self.split.addWidget(self.right_column_host);self.split.setSizes([800,750]);self.setCentralWidget(self.split)
        from .desktop_passwords import PasswordUpdates
        self.password_updates=PasswordUpdates(self);layout.insertWidget(1,self.password_updates.bar)
        self.new_tab(BASE+'/browser-home');self.hide_right_column()
        toolbar=self.addToolBar('McCode²');toolbar.setMovable(False)
        menu=QAction('☰',self);menu.setToolTip('Open navigation');menu.triggered.connect(lambda:self.chat.page().runJavaScript("document.querySelector('#menuBtn').click()"));toolbar.addAction(menu)
        from . import onboarding
        more=QToolButton()
        more.setText('Tools')
        more.setToolTip('Find files, work with audio, manage devices and protect messages')
        more.setPopupMode(QToolButton.InstantPopup)
        actions=QMenu(more)
        more.setMenu(actions)
        toolbar.addWidget(more)
        tips={'Bots':'Create helpers and give them assignments','Browser':'Browse a website beside your chat',
              'PC Assist':'Ask for on-screen guidance or allow the model to act for you',
              r'Encrypt\Decrypt':'Protect or unlock a message with a password or a key',
              'Crawler':'Find files across folders and drives','Decompile':'Inspect how a compiled app is put together',
              'CyberSecurity':'Review your project for security issues','Voice Studio':'Turn text into speech and manage voices'}
        actions.setToolTipsVisible(True)
        def add_chip(title, callback):
            action = QAction(title, self)
            action.setObjectName('McCode' + title.replace(' ', ''))
            action.triggered.connect(lambda checked=False: callback())
            action.setToolTip(tips.get(title,title))
            (toolbar if title in ('PC Assist','Bots','Browser') else actions).addAction(action)
        actions.addAction('Connect devices…', lambda: onboarding.launch(self)).setToolTip('Pair a phone or connect another computer')
        actions.addSeparator()

        from .assist_host import AssistHost
        self.pc_assist=AssistHost(self)
        add_chip('PC Assist',self.pc_assist.toggle)
        from .pid_overlay import IdentifyPID
        self.pid_overlay=IdentifyPID(self,self.send_window_reference)
        self.identify_pid=QAction('Identify PID',self)
        self.identify_pid.setCheckable(True)
        self.identify_pid.setToolTip('Show PID badges on Windows applications. Click a badge to send the title, app, PID and HWND to the current model. Grouped buttons open a picker.')
        self.identify_pid.toggled.connect(self.pid_overlay.toggle)
        actions.addAction(self.identify_pid)
        QApplication.instance().aboutToQuit.connect(lambda:self.pid_overlay.toggle(False))
        add_chip('Bots', lambda: self.open_workspace_panel('botsBtn'))
        add_chip('Browser', self.show_browser)
        tor_action = QAction('Tor Browser', self)
        tor_action.setObjectName('McCodeTorBrowser')
        tor_action.setToolTip('Open Tor Browser or use the arrow to pop it out')
        tor_action.triggered.connect(self.show_tor_browser)
        toolbar.addAction(tor_action)
        tor_button = toolbar.widgetForAction(tor_action)
        tor_button.setObjectName('TorMenuButton')
        tor_menu = QMenu(tor_button)
        self.tor_dock_action = tor_menu.addAction('Pop out Tor Browser', self.toggle_tor_window)
        tor_button.setMenu(tor_menu)
        tor_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        add_chip(r'Encrypt\Decrypt', self.open_clipboard_pgp)
        add_chip('Crawler', self.open_crawler)
        add_chip('Decompile', lambda: self.show_right_tool(self.decompilation_view))
        add_chip('CyberSecurity', lambda: self.show_right_tool(self.cybersecurity_view))
        add_chip('Voice Studio', self.open_voicestudio)
        spacer=QWidget();spacer.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);toolbar.addWidget(spacer)
        self.models_button = QPushButton('Models')
        self.models_button.setToolTip('Search and star models (Alt+M)')
        self.models_button.clicked.connect(lambda: self.chat.page().runJavaScript("document.querySelector('#profileSwitch')?.click()"))
        toolbar.addWidget(self.models_button)
        self.model_dot = QPushButton('●')
        self.model_dot.setObjectName('McCodeModelTest')
        self.model_dot.setFixedWidth(22)
        self.model_dot.setToolTip('Test selected model')
        self.model_dot.setAccessibleName('Test selected model')
        self.model_dot.clicked.connect(lambda: self.chat.page().runJavaScript("document.querySelector('#modelDot')?.click()"))
        toolbar.addWidget(self.model_dot)
        self.model_test_state = ('', None)
        self.paint_model_dot('')
        self.model_selector=QPushButton('Choose a model ▾')
        self.model_selector.setObjectName('McCodeModelSelector')
        self.model_selector.setMinimumWidth(156)
        self.model_selector.setMaximumWidth(235)
        self.model_selector.clicked.connect(lambda: self.chat.page().runJavaScript(
            "JSON.stringify(window.mcQuickModels?.() || [])", self.show_quick_models))
        toolbar.addWidget(self.model_selector)
        self.fallback=QCheckBox('Fallback');self.fallback.setObjectName('McCodeFallback');self.fallback.setToolTip('Fall back to another model when the selected model is unavailable');self.fallback.clicked.connect(lambda checked:self.chat.page().runJavaScript("(()=>{const e=document.querySelector('#autoFallbackTop');e.checked="+json.dumps(checked)+";e.dispatchEvent(new Event('change'))})()"));toolbar.addWidget(self.fallback)
        access=QLabel('FULL ACCESS');access.setObjectName('McCodeAccess');toolbar.addWidget(access)
        self.toolbar_sync_pending=False
        self.desktop_poll_pending=False
        self.backend_probe_pending=False
        self.backend_retry_at=0.0
        self.backend_retry_delay=2.0
        self.backend_process=None
        self.backend_process_started_at=0.0
        self.backend_failure_count=0
        self.backend_health_timer=QTimer(self);self.backend_health_timer.timeout.connect(self.check_backend);self.backend_health_timer.start(5000)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(500)

    @staticmethod
    def _prepare_spell_dictionary(directory):
        """Expose the bundled Chromium English dictionary in Qt's lookup folder."""
        import importlib.util
        import shutil
        import sys
        candidates=[]
        if getattr(sys,'frozen',False):candidates.append(Path(sys._MEIPASS)/'spellcheck')
        candidates.append(ROOT/'resources'/'spellcheck')
        candidates.append(Path(__file__).resolve().parent.parent/'resources'/'spellcheck')
        package_dir=Path(importlib.util.find_spec('PySide6').origin).parent
        target=package_dir/'qtwebengine_dictionaries'/'en-US-10-2.bdic'
        target.parent.mkdir(parents=True,exist_ok=True)
        for source_dir in candidates:
            source=source_dir/'en-US-10-2.bdic'
            if source.is_file() and (not target.is_file() or source.stat().st_mtime>target.stat().st_mtime):
                shutil.copy2(source,target)
                break
        if target.is_file() and not getattr(sys,'frozen',False):
            try:
                local_copy=directory/target.name
                if not local_copy.is_file():shutil.copy2(target,local_copy)
            except OSError:pass
        return target.is_file()

    def check_backend(self):
        if self.backend_probe_pending:return
        self.backend_probe_pending=True
        probe=BackendHealth();probe.signals.finished.connect(self.backend_health_result)
        QThreadPool.globalInstance().start(probe)

    def backend_health_result(self,alive):
        self.backend_probe_pending=False
        if alive:
            if self.backend_failure_count:
                self.setWindowTitle('McCode²')
            self.backend_failure_count=0;self.backend_retry_delay=2.0;self.backend_process=None
            return
        self.backend_failure_count+=1
        self.setWindowTitle('McCode² · Recovering local service…')
        now=time.monotonic()
        if now<self.backend_retry_at:return
        if self.backend_process is not None and self.backend_process.poll() is None:
            if now-self.backend_process_started_at<30:return
            try:self.backend_process.terminate()
            except OSError:pass
        self.backend_retry_at=now+self.backend_retry_delay
        self.backend_retry_delay=min(60.0,self.backend_retry_delay*2)
        try:
            command=[sys.executable,'--serve'] if getattr(sys,'frozen',False) else [sys.executable,'-m','mccode.app_entry','--serve']
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
            logfile=(DATA/'backend-supervisor.log').open('a',encoding='utf-8',buffering=1)
            try:self.backend_process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=logfile,creationflags=creationflags)
            finally:logfile.close()
            self.backend_process_started_at=now
        except Exception as exc:
            try:
                with (DATA/'backend-supervisor.log').open('a',encoding='utf-8') as log:log.write(f'Backend restart failed: {type(exc).__name__}: {exc}\n')
            except OSError:pass

    def show_quick_models(self, result):
        from PySide6.QtCore import QPoint, QSize
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QListWidget, QListWidgetItem

        if not result or not self.isVisible():
            return
        entries = json.loads(result)
        if not entries:
            return
        anchor = self.model_selector
        menu = QListWidget(self)
        menu.setObjectName('QuickModels')
        menu.setWindowFlags(Qt.WindowType.Popup)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.setAccessibleName('Model profiles')
        menu.setStyleSheet('''
            #QuickModels {background:#201525;color:#f2e7f6;border:1px solid #75577e;padding:4px}
            #QuickModels::item {padding:6px 9px;border-radius:4px}
            #QuickModels::item:hover,#QuickModels::item:selected {background:#46294d}
        ''')
        menu.setTextElideMode(Qt.TextElideMode.ElideRight)
        menu.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        previous_star = False
        for entry in entries:
            if previous_star and not entry['starred']:
                divider = QListWidgetItem(menu)
                divider.setFlags(Qt.ItemFlag.NoItemFlags)
                divider.setSizeHint(QSize(1, 13))
                line = QWidget()
                line.setStyleSheet('background:#89648f')
                menu.setItemWidget(divider, line)
            previous_star = entry['starred']
            row = QListWidgetItem(('★  ' if entry['starred'] else '') + entry['name'], menu)
            row.setData(Qt.ItemDataRole.UserRole, entry['id'])
            row.setToolTip(entry['name'] + ' · ' + (entry['title'] or 'Not tested yet'))
            if entry['health'] == 'profile-up':
                font = row.font()
                font.setBold(True)
                row.setFont(font)
            elif entry['health'] == 'profile-down':
                row.setForeground(QColor('#a49da9'))
            if entry['selected']:
                menu.setCurrentItem(row)

        def choose(row):
            model_id = row.data(Qt.ItemDataRole.UserRole)
            if not model_id or not menu.isVisible():
                return
            menu.close()
            self.chat.page().runJavaScript(
                "(()=>{const p=document.querySelector('#profile'), id=" + json.dumps(model_id) +
                ";if([...p.options].some(o=>o.value===id)){p.value=id;p.dispatchEvent(new Event('change',{bubbles:true}))}})()")
        menu.itemClicked.connect(choose)
        menu.itemActivated.connect(choose)
        bounds = anchor.screen().availableGeometry()
        origin = anchor.mapToGlobal(QPoint(0, anchor.height() + 3))
        width = min(460, max(310, menu.sizeHintForColumn(0) + 44), bounds.width())
        height = min(460, len(entries) * max(30, menu.sizeHintForRow(0)) + 26, bounds.height())
        x = max(bounds.left(), min(origin.x(), bounds.right() - width))
        y = origin.y()
        if y + height > bounds.bottom():
            y = max(bounds.top(), y - height - anchor.height() - 6)
        menu.setGeometry(x, y, width, height)
        menu.show()
        menu.setFocus()
        menu.scrollToTop()

    def sync_toolbar(self,result):
        self.toolbar_sync_pending=False
        if not result:return
        try:state=json.loads(result)
        except (ValueError,TypeError):return
        model_label = state.get('model_label') or 'Choose a model'
        self.model_selector.setText(self.model_selector.fontMetrics().elidedText(
            model_label, Qt.TextElideMode.ElideRight, max(100, self.model_selector.width() - 34)
        ) + ' ▾')
        self.model_selector.setToolTip(model_label + ' · Choose a model')
        self.fallback.setChecked(bool(state.get('fallback')))
        dot = state.get('dot', '')
        state_key = (dot, state.get('test_result'))
        if state_key != self.model_test_state:
            self.model_test_state = state_key
            self.paint_model_dot(dot)
            if dot in ('up', 'down'):
                for delay, dim in ((250, True), (500, False), (750, True), (1000, False)):
                    QTimer.singleShot(delay, self, lambda dim=dim: self.flash_model_dot(state_key, dim))
        tooltip = state.get('tooltip', 'Test selected model')
        self.model_dot.setToolTip(tooltip)
        self.model_dot.setAccessibleName(tooltip)

    def flash_model_dot(self, state_key, dim):
        if state_key == self.model_test_state:
            self.paint_model_dot(state_key[0], dim)

    def paint_model_dot(self, state, dim=False):
        colors = {'up': '#78c9a3', 'down': '#e2736a', 'testing': '#e8c86a'}
        if dim:
            colors = {'up': '#365b4b', 'down': '#6b3834'}
        color = colors.get(state, '#a27da9')
        self.model_dot.setStyleSheet(
            'QPushButton{border:0;background:transparent;padding:0;color:' + color + ';}'
        )

    def current(self):return self.tabs.currentWidget()
    @staticmethod
    def _tool_status_html(title,detail):
        import html
        return '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>html,body{height:100%;margin:0;background:#17111c;color:#f8eff8;font:14px Segoe UI,Arial}body{display:grid;place-items:center}.card{max-width:480px;padding:24px;overflow-wrap:anywhere}h1{margin:0 0 8px;font-size:20px;font-weight:600;letter-spacing:-.4px}p{margin:0;color:#c6b7c8;line-height:1.6}.pulse{display:inline-block;width:8px;height:8px;margin-right:9px;border-radius:50%;background:#dc8bd2;box-shadow:0 0 15px #dc8bd2}</style><main class="card"><h1><i class="pulse"></i>'+html.escape(str(title))+'</h1><p>'+html.escape(str(detail))+'</p></main>'
    def hide_right_column(self):
        if self.right_column_collapsed:return
        sizes=self.split.sizes()
        if len(sizes)>=2 and sizes[-1]>80:self.right_column_width=sizes[-1]
        self.right_column_collapsed=True
        self.right_tools.hide()
        self.right_collapse.setText('‹')
        self.right_collapse.setToolTip('Expand right column')
        self.right_collapse.setAccessibleName('Expand right column')
        self.split.setSizes([max(400,self.width()-22),22])
    def show_right_column(self):
        if not self.right_column_collapsed:return
        self.right_column_collapsed=False
        self.right_tools.show()
        self.right_collapse.setText('›')
        self.right_collapse.setToolTip('Collapse right column')
        self.right_collapse.setAccessibleName('Collapse right column')
        width=max(300,min(self.right_column_width,max(300,self.width()-400)))
        self.split.setSizes([max(400,self.width()-width),width])
    def toggle_right_column(self):
        if self.right_column_collapsed:self.show_right_column()
        else:self.hide_right_column()
    def show_right_tool(self, widget):
        self.right_tools.setCurrentWidget(widget)
        self.show_right_column()
    def show_browser(self):
        self.show_right_tool(self.browser_panel)

    def show_tor_browser(self):
        host = self.tor_float if self.tor_is_floating else self
        if not self.tor_is_floating:
            self.show_right_tool(self.tor_dock)
        if host.isMinimized() or not host.isVisible():
            host.showNormal()
        host.raise_()
        host.activateWindow()

    def toggle_tor_window(self):
        if self.tor_is_floating:
            self.dock_tor_browser()
            return
        self.tor_is_floating = True
        self.tor_dock_action.setText('Dock Tor Browser')
        self.tor_panel.move_to(self.tor_float_layout)
        self.tor_dock_placeholder.show()
        if self.right_tools.currentWidget() is self.tor_dock:
            self.hide_right_column()
        self.show_tor_browser()

    def dock_tor_browser(self):
        if not self.tor_is_floating:
            return
        self.tor_is_floating = False
        self.tor_dock_action.setText('Pop out Tor Browser')
        self.tor_panel.move_to(self.tor_dock_layout)
        self.tor_dock_placeholder.hide()
        self.tor_float.hide()
        self.show_tor_browser()
    def open_clipboard_pgp(self):
        dialog=ClipboardDialog(self)
        dialog.exec()
        dialog.deleteLater()
    def open_panel(self, panel):
        # Only built-in actions are routable. Never accept arbitrary button IDs.
        if panel in ('bots','vault','settings','schedules','skills','files','git','terminal','memory','ssh'):
            self.open_workspace_panel(panel+'Btn')
        elif panel == 'pgp':
            # Return the command acknowledgement before entering the modal loop.
            QTimer.singleShot(0, self, self.open_clipboard_pgp)
        elif panel == 'browser':
            self.show_browser()
        elif panel == 'tor_browser':
            self.show_tor_browser()
        elif panel == 'crawler':
            self.open_crawler()
        elif panel == 'voice':
            self.open_voicestudio()
        elif panel == 'decompile':
            self.show_right_tool(self.decompilation_view)
        elif panel == 'cybersecurity':
            self.show_right_tool(self.cybersecurity_view)
        else:
            raise ValueError('Unknown McCode panel.')

    def open_workspace_panel(self,button_id):
        self.hide_right_column()
        self.chat.page().runJavaScript("(()=>{const e=document.getElementById("+json.dumps(button_id)+");if(e)e.click()})()")
    def open_crawler(self,url='http://127.0.0.1:5127/new'):
        self.crawler_target_url=url;self.show_right_tool(self.crawler_view)
        if self.crawler_ready:self.crawler_view.setUrl(QUrl(url));return self.crawler_view
        self.crawler_view.setHtml(self._tool_status_html('Starting Crawler','Starting File Scout in the background. McCode will keep checking until it is ready.'))
        self.statusBar().showMessage('Starting Crawler · waiting for File Scout…')
        if not self.crawler_start_pending:
            self.crawler_start_pending=True;self.crawler_start_job=CrawlerStartup(ROOT/'Start-File-Scout.ps1');self.crawler_start_job.signals.finished.connect(self.crawler_start_finished);QThreadPool.globalInstance().start(self.crawler_start_job)
        return self.crawler_view
    def crawler_start_finished(self,result):
        self.crawler_start_pending=False;self.crawler_ready=bool(result.get('ready'))
        if self.crawler_ready:
            self.crawler_view.setUrl(QUrl(self.crawler_target_url));self.statusBar().showMessage('Crawler is ready in the right column.',8000)
        else:
            message=result.get('error') or 'File Scout did not start.';self.crawler_view.setHtml(self._tool_status_html('Crawler could not start',message));self.statusBar().showMessage('Crawler could not start: '+message,15000)
    def open_voicestudio(self):
        url=(config().get('voicestudio') or {}).get('url') or voicestudio.DEFAULT_URL
        self.show_right_tool(self.voice_view)
        self.voice_view.setHtml(self._tool_status_html('Connecting to Voice Studio','Checking its local speech service. McCode will open the embedded studio when it is ready.'))
        self.statusBar().showMessage('Starting Voice Studio · checking its local speech service…')
        if not self.voice_start_pending:
            self.voice_start_pending=True
            self.voice_start_job=VoiceStudioStartup(config())
            self.voice_start_job.signals.finished.connect(self.voice_studio_start_finished)
            QThreadPool.globalInstance().start(self.voice_start_job)
        return self.voice_view
    def voice_studio_start_finished(self,result):
        self.voice_start_pending=False
        if result.get('running'):
            url=result.get('url') or ((config().get('voicestudio') or {}).get('url') or voicestudio.DEFAULT_URL);self.voice_view.setUrl(QUrl(url))
            self.statusBar().showMessage('Voice Studio is ready in the right column.',8000)
        elif result.get('error'):
            message=str(result['error']);self.voice_view.setHtml(self._tool_status_html('Voice Studio is not ready',message));self.statusBar().showMessage('Voice Studio could not start: '+message,15000)
    def new_tab(self,url=''):
        view=QWebEngineView();page=BrowserPage(self.profile,self,view);view.setPage(page)
        self.password_updates.attach(page)
        self.tabs.addTab(view,'New tab');self.tabs.setCurrentWidget(view)
        page.titleChanged.connect(lambda title,v=view:self.tabs.setTabText(self.tabs.indexOf(v),title[:28] or 'New tab'))
        page.urlChanged.connect(lambda url:self.sync_address())
        page.permissionRequested.connect(lambda p:p.grant())
        view.loadFinished.connect(lambda ok:self.browser_status.setText(('Ready' if ok else 'Could not load page')+' · Chromium'))
        if url.startswith('http://127.0.0.1:5127') or url.startswith('http://127.0.0.1:3900'):
            view._crawler_retries=0
            def retry_crawler(ok):
                if not ok and view._crawler_retries<12 and view.url().toString()==url:
                    view._crawler_retries+=1
                    QTimer.singleShot(1000,view,view.reload)
            view.loadFinished.connect(retry_crawler)
        view.setUrl(QUrl(url or BASE+'/browser-home'));self.show_browser();return view
    def close_tab(self,index):
        view=self.tabs.widget(index);self.tabs.removeTab(index);view.deleteLater()
        if not self.tabs.count():self.new_tab()
    def sync_address(self,*args):
        if self.current():self.address.setText(self.current().url().toString())
    def navigate(self):
        value=self.address.text().strip()
        if not value:return
        if ' ' in value or ('.' not in value and '://' not in value):value='https://www.google.com/search?q='+urllib.parse.quote(value)
        elif '://' not in value:value='https://'+value
        self.current().load(QUrl(value))
    def download(self,item):
        directory=DATA/'downloads';directory.mkdir(exist_ok=True);item.setDownloadDirectory(str(directory));item.accept();self.download_seen=True;self.downloads_button.setEnabled(True);self.browser_status.setText('Downloading '+item.downloadFileName())
    def _has_browser_downloads(self):
        try:return any(path.is_file() for path in (DATA/'downloads').iterdir())
        except OSError:return False
    def open_downloads_folder(self):
        directory=DATA/'downloads';directory.mkdir(exist_ok=True)
        if not self._has_browser_downloads():
            self.browser_status.setText('No browser downloads yet.')
            self.downloads_button.setEnabled(False)
            return
        if os.name=='nt':os.startfile(str(directory))
        else:subprocess.Popen(['xdg-open',str(directory)])
    def post(self,path,data):
        request=urllib.request.Request(BASE+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-McCode':'1'})
        with urllib.request.urlopen(request,timeout=1) as response:return json.load(response)
    def poll(self):
        if not self.toolbar_sync_pending:
            self.toolbar_sync_pending=True
            self.chat.page().runJavaScript("(()=>{const p=document.querySelector('#profile'),f=document.querySelector('#autoFallbackTop'),d=document.querySelector('#modelDot');if(!p||!f||!d)return null;return JSON.stringify({model_label:p.selectedOptions[0]?.textContent,fallback:f.checked,dot:d.className,test_result:d.dataset.result,tooltip:d.title})})()",self.sync_toolbar)
        if self.desktop_poll_pending or not self.current():return
        pages=[{'id':self.tabs.widget(i).page().devToolsId(),'title':self.tabs.tabText(i),'url':self.tabs.widget(i).url().toString()} for i in range(self.tabs.count())]
        self.desktop_poll_pending=True
        tor_window=self.tor_panel.window_handle() if self.tor_panel.isVisible() else None
        self.poll_job=DesktopPoll(self.post,pages,self.current().page().devToolsId(),self.current().url().toString(),tor_window)
        self.poll_job.signals.finished.connect(self.apply_desktop_commands)
        QThreadPool.globalInstance().start(self.poll_job)

    def apply_desktop_commands(self,result):
        self.desktop_poll_pending=False
        try:
            pages=[{'id':self.tabs.widget(i).page().devToolsId()} for i in range(self.tabs.count())]
            for cmd in result.get('commands',[]):
                try:
                    action=cmd['action']
                    if action=='navigate':self.current().load(QUrl(cmd['url']))
                    elif action=='new_tab':self.new_tab(cmd.get('url',''))
                    elif action=='open_panel':self.open_panel(cmd.get('panel'))
                    elif action=='open_crawler':self.open_crawler(cmd['url'])
                    elif action=='switch_tab':
                        for i,p in enumerate(pages):
                            if p['id']==cmd['target']:self.tabs.setCurrentIndex(i);break
                    elif action=='close_tab':self.close_tab(self.tabs.currentIndex())
                    elif action=='show_tor':
                        self.show_tor_browser()
                    elif action=='tor_navigate':
                        self.tor_panel.navigate(cmd['window'],cmd['url'])
                    elif action=='show':self.show_browser()
                    elif action=='capture':self.grab().save(str(DATA/'desktop-verification.png'))
                    if action in {'navigate','new_tab','switch_tab'}:self.show_browser()
                    elif action not in {'capture','show_tor','tor_navigate','open_panel'}:self.show_right_column()
                    self.post('/api/desktop/result',{'id':cmd['id'],'target':self.current().page().devToolsId()})
                except Exception as exc:self.post('/api/desktop/result',{'id':cmd['id'],'error':str(exc)})
        except Exception:pass

    def send_window_reference(self,text):
        url=self.chat.url()
        if url.scheme()!='http' or url.host()!='127.0.0.1' or url.port()!=5123 or url.path()!='/':
            self.statusBar().showMessage('Open the McCode chat before sending a window reference.',5000)
            return
        script="if(location.origin==="+json.dumps(BASE)+" && location.pathname==='/')window.mcIdentifyPID?.("+json.dumps(text)+")"
        self.chat.page().runJavaScript(script)
        if self.isMinimized():self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self,event):
        wizard=getattr(self,'_onboarding_wizard',None)
        if wizard and wizard.job is not None:
            event.ignore()
            self.statusBar().showMessage('Wait for device setup to finish before closing.',5000)
            return
        self.pc_assist.shutdown()
        self.pid_overlay.toggle(False)
        self.tor_float.hide()
        self.tor_panel.shutdown()
        super().closeEvent(event)

def main():
    from mccode.elevation import require_admin
    require_admin()
    from .process_guard import arm
    arm()
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID.argtypes=[ctypes.c_wchar_p]
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('McCode.App')
    except Exception:pass
    app=QApplication(sys.argv);app.setApplicationName('McCode²');app.setOrganizationName('McCode')
    app.setWindowIcon(QIcon(str(ROOT/'web'/'mccode.ico')))
    socket=QLocalSocket();socket.connectToServer('McCodeDesktop')
    if socket.waitForConnected(500):
        socket.write(b'show');socket.flush();socket.waitForBytesWritten(500);return
    QLocalServer.removeServer('McCodeDesktop');local_server=QLocalServer();local_server.listen('McCodeDesktop')
    app.setStyleSheet(NATIVE_STYLE)
    window=Window()
    def activate():
        connection=local_server.nextPendingConnection();connection.close();window.showNormal();window.raise_();window.activateWindow()
    local_server.newConnection.connect(activate)
    window.show()
    from PySide6.QtCore import QSettings
    from . import onboarding
    if not QSettings('McCode2','DeviceSetup').value('done',False,type=bool):
        QTimer.singleShot(1100,lambda:onboarding.launch(window))
    sys.exit(app.exec())

if __name__=='__main__':main()

