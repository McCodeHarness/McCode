import socket,threading,time,os
from pathlib import Path
import paramiko
from mccode import ssh_tools,vault,store

class Auth(paramiko.ServerInterface):
    def check_auth_password(self,username,password):return paramiko.AUTH_SUCCESSFUL if (username,password)==('tester','fixture-password') else paramiko.AUTH_FAILED
    def get_allowed_auths(self,username):return 'password'
    def check_channel_request(self,kind,chanid):return paramiko.OPEN_SUCCEEDED if kind=='session' else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
    def check_channel_exec_request(self,channel,command):
        def respond():
            channel.send(b'SSH fixture result: 42\n');channel.send_exit_status(0);time.sleep(.1);channel.close()
        threading.Thread(target=respond,daemon=True).start();return True

class Files(paramiko.SFTPServerInterface):
    root=None
    def resolve(self,path):return self.root/path.lstrip('/')
    def list_folder(self,path):
        result=[]
        for file in self.resolve(path).iterdir():
            attrs=paramiko.SFTPAttributes.from_stat(file.stat());attrs.filename=file.name;result.append(attrs)
        return result
    def stat(self,path):return paramiko.SFTPAttributes.from_stat(self.resolve(path).stat())
    def open(self,path,flags,attr):
        file=self.resolve(path);file.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(file,flags,0o600);mode='r+b' if flags&os.O_RDWR else 'wb' if flags&os.O_WRONLY else 'rb'
        stream=os.fdopen(fd,mode);handle=paramiko.SFTPHandle(flags);handle.readfile=stream;handle.writefile=stream;return handle

def test_real_ssh_command_and_sftp_roundtrip(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'DATA',tmp_path);Files.root=tmp_path/'remote';Files.root.mkdir()
    key=paramiko.RSAKey.generate(2048);sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen(5);sock.settimeout(.2);port=sock.getsockname()[1];stop=threading.Event();transports=[]
    def serve():
        while not stop.is_set():
            try:client,_=sock.accept()
            except socket.timeout:continue
            except OSError:return
            def session(client):
                t=paramiko.Transport(client);transports.append(t);t.add_server_key(key);t.set_subsystem_handler('sftp',paramiko.SFTPServer,Files)
                try:
                    t.start_server(server=Auth())
                    while t.is_active() and not stop.is_set():time.sleep(.05)
                finally:t.close()
            threading.Thread(target=session,args=(client,),daemon=True).start()
    thread=threading.Thread(target=serve,daemon=True);thread.start()
    try:
        item=vault.put({'kind':'ssh','label':'Fixture SSH','host':'127.0.0.1','port':str(port),'username':'tester','password':'fixture-password'})
        result=ssh_tools.execute(item['id'],'echo 42',timeout=10)
        assert result['exit_code']==0 and '42' in result['stdout']
        local=tmp_path/'upload.txt';local.write_text('SFTP roundtrip')
        ssh_tools.transfer(item['id'],'upload',str(local),'/upload.txt')
        downloaded=tmp_path/'downloaded.txt';ssh_tools.transfer(item['id'],'download',str(downloaded),'/upload.txt')
        assert downloaded.read_text()=='SFTP roundtrip'
        assert ssh_tools.transfer(item['id'],'list','', '/')[0]['name']=='upload.txt'
    finally:
        stop.set();sock.close()
        for t in transports:t.close()
        thread.join(timeout=1)
