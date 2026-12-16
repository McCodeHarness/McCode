"""Bounded Windows directory-change collection during a terminal command."""
import os,threading,time
from pathlib import Path

class FileChanges:
    def __init__(self,cwd):
        self.root=Path(cwd).resolve();self.paths=set();self.handle=None;self.thread=None
        self.stopping=threading.Event();self.ready=threading.Event()
    def start(self):
        if os.name!='nt':return self
        import win32file,win32con
        try:self.handle=win32file.CreateFile(str(self.root),1,win32con.FILE_SHARE_READ|win32con.FILE_SHARE_WRITE|win32con.FILE_SHARE_DELETE,None,win32con.OPEN_EXISTING,win32con.FILE_FLAG_BACKUP_SEMANTICS|win32con.FILE_FLAG_OVERLAPPED,None)
        except OSError:return self
        self.thread=threading.Thread(target=self.read,daemon=True);self.thread.start();self.ready.wait(1);return self
    def read(self):
        import win32file,win32con,win32event,pywintypes
        ignored={'.git','.venv','venv','node_modules','__pycache__','build','dist','terminal-broker','logs'}
        buffer=win32file.AllocateReadBuffer(65536)
        overlap=pywintypes.OVERLAPPED();overlap.hEvent=win32event.CreateEvent(None,False,False,None)
        try:
            while not self.stopping.is_set():
                win32file.ReadDirectoryChangesW(self.handle,buffer,True,win32con.FILE_NOTIFY_CHANGE_FILE_NAME|win32con.FILE_NOTIFY_CHANGE_LAST_WRITE|win32con.FILE_NOTIFY_CHANGE_SIZE,overlap,None)
                self.ready.set()
                while win32event.WaitForSingleObject(overlap.hEvent,50)!=win32event.WAIT_OBJECT_0:
                    if self.stopping.is_set():
                        win32file.CancelIoEx(self.handle,overlap)
                        try:win32file.GetOverlappedResult(self.handle,overlap,True)
                        except Exception:pass
                        return
                size=win32file.GetOverlappedResult(self.handle,overlap,False)
                for action,name in win32file.FILE_NOTIFY_INFORMATION(buffer,size):
                    path=self.root/name
                    if action not in (1,3,5) or any(part.lower() in ignored for part in Path(name).parts):continue
                    if path.suffix.lower() in ('.log','.pyc','.sqlite','.sqlite-wal','.sqlite-shm'):continue
                    if path.is_file() and len(self.paths)<200:self.paths.add(str(path))
        except Exception:pass
        finally:
            self.ready.set();overlap.hEvent.Close();self.handle.Close()
    def stop(self):
        if not self.stopping.is_set():time.sleep(.03);self.stopping.set()
        if self.thread:self.thread.join(timeout=1)
        return sorted(self.paths,key=str.casefold)
