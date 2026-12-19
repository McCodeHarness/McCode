import pytest
from mccode import device_links as links

def test_unknown_peer_needs_matching_fingerprint(monkeypatch,tmp_path):
    saved=[]
    monkeypatch.setattr(links.store,'DATA',tmp_path)
    monkeypatch.setattr(links.vault,'read',lambda:[])
    monkeypatch.setattr(links.vault,'put',saved.append)
    key=links.paramiko.RSAKey.generate(2048)
    class Fake(links.paramiko.SSHClient):
        def connect(self,host,**kw):
            self._policy.missing_host_key(self,host,key)
        def exec_command(self,command,**kw):
            assert command=='whoami'
            class Response:
                def read(self):return b'test'
                def recv_exit_status(self):return 0
            out=Response();out.channel=out
            return None,out,None
    monkeypatch.setattr(links.paramiko,'SSHClient',Fake)
    args=('peer.invalid',22,'test','mock-password','','peer')
    with pytest.raises(ValueError,match='fingerprint') as exc:links.link(*args)
    assert not saved
    with pytest.raises(ValueError,match='fingerprint'):links.link(*args,'wrong')
    assert not saved
    assert 'connected' in links.link(*args,str(exc.value).split()[-1])
    assert len(saved)==1 and saved[0]['host']=='peer.invalid'
    assert (tmp_path/'ssh_known_hosts').is_file()

def test_local_bootstrap_no_firewall_rule(monkeypatch):
    commands=[]
    monkeypatch.setattr(links,'_run',lambda args,**kw:commands.append(args[-1]))
    links.local_server()
    assert 'ListenAddress 127.0.0.1' in commands[0] and 'New-NetFirewallRule' not in commands[0]

