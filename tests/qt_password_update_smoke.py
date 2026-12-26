"""Standalone real-Qt test; only temporary fixture credentials are used."""
import sys,tempfile,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEventLoop,QTimer,Qt,QUrl
from PySide6.QtWidgets import QApplication,QWidget,QTabWidget,QLabel,QPushButton
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage
from mccode import store,vault
from mccode.desktop_passwords import PasswordUpdates

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        data=b'<form onsubmit="event.preventDefault()"><input autocomplete="username"><input type="password"><button type="submit">Log in</button></form>'
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(data)
    def log_message(self,*args):pass

def wait(predicate,seconds=12):
    deadline=time.monotonic()+seconds
    while not predicate():
        if time.monotonic()>deadline:raise AssertionError('Qt fixture timed out')
        loop=QEventLoop();QTimer.singleShot(40,loop.quit);loop.exec()

def javascript(page,source,world=0):
    result=[];page.runJavaScript(source,world,lambda value:result.append(value));wait(lambda:bool(result));return result[0]

class Host(QWidget):
    def __init__(self):
        super().__init__();self.tabs=QTabWidget(self);self.browser_status=QLabel(self)
    def current(self):return self.tabs.currentWidget()

def main():
    temp=tempfile.TemporaryDirectory(prefix='mccode-password-fixture-');store.DATA=Path(temp.name)
    app=QApplication([]);host=Host();host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen);host.resize(800,600)
    profile=QWebEngineProfile(host);view=QWebEngineView(host);view.resize(700,500);page=QWebEnginePage(profile,view);view.setPage(page)
    updates=PasswordUpdates(host);updates.attach(page);host.tabs.addTab(view,'Fixture');host.show()
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    url='http://127.0.0.1:'+str(server.server_port)
    item=vault.put({'kind':'password','label':'Fixture login','url':url,'username':'fixture-user','password':'fixture-old'})
    page.load(QUrl(url));wait(lambda:javascript(page,"document.readyState==='complete'"))
    wait(lambda:javascript(page,"typeof qt!=='undefined' && typeof QWebChannel==='function'",1))
    # Main-world pages cannot access the native update bridge.
    assert javascript(page,"typeof qt==='undefined'")
    def submit(password):
        import json
        javascript(page,"document.querySelector('[autocomplete=username]').value='fixture-user';document.querySelector('[type=password]').value="+json.dumps(password)+";document.querySelector('form').requestSubmit();true")
    submit('fixture-new');wait(lambda:bool(updates.pending))
    assert vault.get(item['id'])['password']=='fixture-old'
    updates.bar.findChild(QPushButton,'DismissPasswordUpdate').click();assert not updates.pending
    # Different candidate reoffers; saving requires the native update action.
    submit('fixture-final');wait(lambda:bool(updates.pending));updates.bar.findChild(QPushButton,'UpdateSavedPassword').click()
    assert vault.get(item['id'])['password']=='fixture-final' and not updates.pending
    submit('fixture-final')
    loop=QEventLoop();QTimer.singleShot(200,loop.quit);loop.exec();assert not updates.pending
    print('Real Qt password prompt, dismiss, update, same-password and isolated-world checks passed')
    server.shutdown();host.close()
    # Chromium may retain temporary profile files until process exit.

if __name__=='__main__':main()
