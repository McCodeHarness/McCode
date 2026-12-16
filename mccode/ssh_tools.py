import asyncio,time,socket,threading
from pathlib import Path
import paramiko
from . import vault,store

def connect(id):
    item=vault.get(id)
    if not item or item['kind']!='ssh':raise ValueError('SSH connection not found. Add it under SSH connections.')
    client=paramiko.SSHClient();client.load_system_host_keys()
    known=store.DATA/'ssh_known_hosts'
    if known.exists():client.load_host_keys(str(known))
    # Trust on first use, then retain and verify the host key on later connections.
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(item['host'],port=int(item.get('port') or 22),username=item['username'],password=item.get('password') or None,key_filename=item.get('key_file') or None,passphrase=item.get('key_passphrase') or None,timeout=20,banner_timeout=20,auth_timeout=20,allow_agent=True,look_for_keys=True)
        client.save_host_keys(str(known));return client
    except BaseException:client.close();raise

def execute(id,command,timeout=120,cancel=None):
    client=connect(id)
    try:
        channel=client.get_transport().open_session(timeout=20);channel.exec_command(command)
        output=bytearray();errors=bytearray();started=time.monotonic()
        while True:
            if cancel and cancel.is_set():raise RuntimeError('Remote command stopped')
            if time.monotonic()-started>timeout:raise TimeoutError('SSH command timed out')
            while channel.recv_ready():output.extend(channel.recv(65536))
            while channel.recv_stderr_ready():errors.extend(channel.recv_stderr(65536))
            if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():break
            time.sleep(.03)
        return {'exit_code':channel.recv_exit_status(),'stdout':output.decode('utf-8','replace')[-80000:],'stderr':errors.decode('utf-8','replace')[-30000:]}
    finally:client.close()

def transfer(id,action,local,remote):
    client=connect(id)
    try:
        with client.open_sftp() as sftp:
            if action=='upload':sftp.put(local,remote)
            elif action=='download':Path(local).parent.mkdir(parents=True,exist_ok=True);sftp.get(remote,local)
            elif action=='list':return [{'name':x.filename,'size':x.st_size,'mode':x.st_mode} for x in sftp.listdir_attr(remote or '.')]
            else:raise ValueError('Unknown SFTP action')
        return {'transferred':True,'local':local,'remote':remote}
    finally:client.close()

async def run(a):
    action=a['action']
    if action=='list_connections':return vault.list_items('ssh')
    if action=='exec':
        cancel=threading.Event()
        try:return await asyncio.to_thread(execute,a['id'],a['command'],a.get('timeout',120),cancel)
        except asyncio.CancelledError:cancel.set();raise
    if action in ('upload','download','list'):return await asyncio.to_thread(transfer,a['id'],action,a.get('local',''),a.get('remote','.'))
    raise ValueError('Unknown SSH action')
