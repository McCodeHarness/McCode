import sys,tempfile,time,os,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication,QLineEdit,QTabBar,QToolBar
from PySide6.QtGui import QAction
from mccode import desktop,store

def wait():
 loop=QEventLoop();QTimer.singleShot(150,loop.quit);loop.exec()

os.environ['QTWEBENGINE_REMOTE_DEBUGGING']='127.0.0.1:0'
tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);desktop.DATA=Path(tmp.name)
store.DATA=Path(tmp.name)
desktop.config=lambda:{'workspace':tmp.name,'voicestudio':{'exe':str(Path(tmp.name)/'VoiceStudio.exe')}}
# Never load the running McCode UI, send desktop commands, or launch companions.
desktop.Window.post=lambda *args,**kwargs:{}
desktop.TorPanel.ensure_embedded=lambda self:None
desktop.QWebEngineView.load=lambda *args:None
desktop.QWebEngineView.setUrl=lambda *args:None
subprocess.Popen=lambda *args,**kwargs:None
app=QApplication([]);app.setStyleSheet(desktop.NATIVE_STYLE);w=desktop.Window();w.timer.stop();w.backend_health_timer.stop();w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen);w.show();wait()
actions={a.text():a for a in w.findChildren(QAction)}
assert not {'Chats','Vault','Workspace'}.intersection(actions)
assert w.right_column_host.isVisible() and w.right_column_collapsed and w.split.count()==2
toolbar=[a.text() for a in w.findChild(QToolBar).actions() if a.text()]
assert toolbar==['☰','PC Assist','Bots','Browser','Tor Browser'],toolbar
assert {r'Encrypt\Decrypt','Crawler','Decompile','CyberSecurity','Voice Studio','Connect devices…','Identify PID'} <= set(actions)
responses=[]
w.post=lambda path,data: responses.append(data)
def open_panel(name):
    w.apply_desktop_commands({'commands':[{'id':'test-panel','action':'open_panel','panel':name}]})
    assert responses[-1].get('id')=='test-panel'
    return responses[-1]
seen=[]
w.open_clipboard_pgp=lambda:seen.append('pgp')
assert 'error' not in open_panel('pgp') and seen==[]
wait();assert seen==['pgp']
assert 'error' in open_panel('kill')
assert 'error' in open_panel(None)
assert w.right_column_collapsed
actions['Browser'].trigger();wait();assert not w.browser_panel.isHidden()
assert w.right_tools.currentWidget() is w.browser_panel and w.right_column_host.isVisible()
actions['Bots'].trigger();wait();assert w.right_column_collapsed
w.new_tab('http://127.0.0.1:5123/browser-home');wait();assert w.right_tools.currentWidget() is w.browser_panel and w.right_tools.isVisible()
assert 'error' not in open_panel('vault') and w.right_column_collapsed
original_panel=w.open_workspace_panel
w.open_workspace_panel=seen.append
for name in ('bots','vault','settings','schedules','skills','files','git','terminal','memory','ssh'):
    assert 'error' not in open_panel(name) and seen[-1]==name+'Btn'
w.open_workspace_panel=original_panel
assert w.right_collapse.isVisible() and w.right_tools.isHidden() and w.split.count()==2
actions['Tor Browser'].trigger();wait();assert w.right_tools.currentWidget() is w.tor_dock
assert not w.tor_panel.findChildren(QLineEdit)
assert not [tab for tab in w.right_tools.findChildren(QTabBar) if tab.parentWidget() is w.right_tools]
tor_panel = w.tor_panel
w.tor_dock_action.trigger();wait()
assert w.tor_is_floating and tor_panel.window() is w.tor_float
assert not w.tor_float.windowIcon().isNull() and w.tor_float.windowIcon().cacheKey() == w.windowIcon().cacheKey()
assert w.tor_dock_action.text() == 'Dock Tor Browser'
actions['Tor Browser'].trigger();wait()
assert w.tor_is_floating and w.tor_panel is tor_panel
w.tor_float.close();wait()
assert not w.tor_is_floating and tor_panel.window() is w
assert w.right_tools.currentWidget() is w.tor_dock
# Prevent opening live crawler instances from this source smoke test.
original_load=desktop.QWebEngineView.setUrl
captured=[]
desktop.QWebEngineView.setUrl=lambda view,url:captured.append(url.toString())
class ReadyCrawler(desktop.QRunnable):
    def __init__(self,script):super().__init__();self.signals=desktop.PollSignals()
    def run(self):self.signals.finished.emit({'ready':True})
original_crawler_startup=desktop.CrawlerStartup
desktop.CrawlerStartup=ReadyCrawler
captured.clear()
actions['Crawler'].trigger();wait();assert w.right_tools.currentWidget() is w.crawler_view
actions['Crawler'].trigger();wait();assert w.right_tools.currentWidget() is w.crawler_view
assert captured==['http://127.0.0.1:5127/new']*2
assert 'error' not in open_panel('crawler') and w.right_tools.currentWidget() is w.crawler_view
w.apply_desktop_commands({'commands':[{'id':'test-agent-crawler','action':'open_crawler','url':'http://127.0.0.1:5127/bots/abcdef123456/'}]})
assert w.right_tools.currentWidget() is w.crawler_view
assert captured[-1]=='http://127.0.0.1:5127/bots/abcdef123456/'
w.apply_desktop_commands({'commands':[{'id':'test-browser-open','action':'navigate','url':'https://example.test/'}]})
assert w.right_tools.currentWidget() is w.browser_panel
desktop.QWebEngineView.setUrl=original_load
desktop.CrawlerStartup=original_crawler_startup
# VoiceStudio startup is asynchronous; prove the right pane opens immediately
# while the backend readiness task completes in the background.
class ReadyVoiceStudio(desktop.QRunnable):
    def __init__(self,cfg):super().__init__();self.signals=desktop.PollSignals()
    def run(self):self.signals.finished.emit({'running':True})
original_voice_startup=desktop.VoiceStudioStartup
desktop.VoiceStudioStartup=ReadyVoiceStudio
actions['Voice Studio'].trigger();assert w.right_tools.currentWidget() is w.voice_view and w.right_column_host.isVisible()
wait();assert not w.voice_start_pending
assert 'error' not in open_panel('voice') and w.right_tools.currentWidget() is w.voice_view
wait()
desktop.VoiceStudioStartup=original_voice_startup
for name,widget in [('browser',w.browser_panel),('tor_browser',w.tor_dock),('cybersecurity',w.cybersecurity_view),('decompile',w.decompilation_view)]:
    assert 'error' not in open_panel(name) and w.right_tools.currentWidget() is widget
w.right_collapse.click();wait();assert w.right_column_host.isVisible() and w.right_column_collapsed and w.right_tools.isHidden() and w.split.count()==2
w.right_collapse.click();wait();assert w.right_column_host.isVisible() and not w.right_column_collapsed and w.right_tools.currentWidget() is w.decompilation_view and w.split.count()==2
w.right_collapse.click();wait();assert w.right_column_host.isVisible() and w.right_column_collapsed and w.split.count()==2
# Exercise the actual launcher with fake installation and subprocess/dialog stubs.
dialogs=[]
desktop.QMessageBox.warning=lambda *args:dialogs.append(args)
assert desktop.launch_voicestudio(w)=='missing'
assert desktop.voicestudio.INSTALL_COMMAND in dialogs[-1][-1]
fake_exe=Path(tmp.name)/'VoiceStudio.exe';fake_exe.touch()
processes=[]
subprocess.Popen=lambda *args,**kwargs:processes.append((args,kwargs))
assert desktop.launch_voicestudio(w)=='launched'
assert processes[0][0]==([str(fake_exe)],)
def fail_launch(*args,**kwargs):raise PermissionError('fixture launch denied')
subprocess.Popen=fail_launch
assert desktop.launch_voicestudio(w)=='error'
assert 'fixture launch denied' in dialogs[-1][-1]
# A slow backend must leave Qt free to process input and paint.
def slow_post(*args):
 time.sleep(1);return {}
w.post=slow_post;w.poll();heartbeat=[];QTimer.singleShot(30,lambda:heartbeat.append(True));wait();assert heartbeat and w.desktop_poll_pending
for _ in range(9):wait()
assert not w.desktop_poll_pending
print('Native toolbar smoke passed: chip order, panel dispatch, Tor docking, and shared right column.')
w.close();app.processEvents()
