"""User-requested links. Never scan the network or record a pairing code."""
from pathlib import Path
import base64, hashlib, re, subprocess, sys
import paramiko
from . import store, vault

def apk():
    for base in [store.ROOT,Path(getattr(sys,'_MEIPASS',store.ROOT))]:
        for p in (base/'resources'/'McCode-Companion.apk',base/'android'/'dist'/'McCode-Companion.apk'):
            if p.is_file():return p
    raise FileNotFoundError('Build the companion with android/build-apk.ps1 or reinstall McCode to restore the companion package.')

def _run(args,stdin=None,timeout=90):
    result=subprocess.run(args,input=stdin,text=True,capture_output=True,timeout=timeout,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:raise RuntimeError('Setup failed. Check permissions, installation and connection, then retry.')
    return result.stdout.strip()

def _endpoint(value):
    host,_,port=value.strip().rpartition(':')
    if not re.fullmatch(r'[a-zA-Z0-9][\w.-]*|\[[0-9a-fA-F:]+\]',host) or not port.isdecimal() or not 1<=int(port)<=65535:
        raise ValueError('Enter the address and port shown on your phone.')
    return host+':'+port

def adb_install(address,pair_address='',code=''):
    from .windows_tools import ensure
    target=_endpoint(address)
    if pair_address or code:
        pair_address=_endpoint(pair_address)
        if not re.fullmatch('[0-9]{6}',code):raise ValueError('Enter the six digits shown by Android.')
    package=apk()
    adb=ensure('adb')
    if pair_address and 'successfully paired' not in _run([adb,'pair',pair_address],code+'\n').lower():
        raise RuntimeError('Pairing failed. Request a new pairing code on Android.')
    _run([adb,'connect',target])
    device=[adb,'-s',target]
    if _run(device+['get-state'])!='device':raise RuntimeError('Authorize this computer on the phone, then retry.')
    if 'Success' not in _run(device+['install','-r',str(package)],timeout=240):
        raise RuntimeError('Android did not confirm installation.')
    if not re.search(r'\bversionCode=8\b',_run(device+['shell','dumpsys','package','com.mccode.companion'])):
        raise RuntimeError('Could not verify the installed version.')
    return 'McCode Companion 1.7 installed and verified.'

def local_server():
    # Bind a fresh server only to loopback. Never change an existing listener.
    _run(['powershell.exe','-NoProfile','-NonInteractive','-Command',r"""
$ErrorActionPreference='Stop'
if (!(Get-Service sshd -ErrorAction SilentlyContinue)) {
 $r=Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
 if ($r.RestartNeeded) {throw 'Please restart before continuing.'}
}
$path=Join-Path $env:ProgramData 'ssh\sshd_config'
if (!(Test-Path -LiteralPath $path)) {
 $default=Get-Content -Raw -LiteralPath "$env:WINDIR\System32\OpenSSH\sshd_config_default"
 if ($default -match '(?im)^\s*ListenAddress\s') {throw 'Check existing listener settings'}
 New-Item -ItemType Directory -Force -Path (Split-Path $path)|Out-Null
 Set-Content -LiteralPath $path -Encoding ascii -Value ("ListenAddress 127.0.0.1"+[Environment]::NewLine+$default)
} elseif ((Get-Service sshd).Status -ne 'Running' -and
          !((Get-Content $path -Raw) -match '(?im)^ListenAddress 127\.0\.0\.1\s*$')) {
 throw 'Check existing server bindings before starting OpenSSH.'
}
Start-Service sshd
Set-Service sshd -StartupType Automatic
"""],timeout=600)

def _phone(client):
    with client.open_sftp() as sftp:
        sftp.get_channel().settimeout(90)
        sftp.put(str(apk()),'McCode-Companion.apk',confirm=True)
    _,out,_=client.exec_command('pm install -r "$HOME/McCode-Companion.apk" 2>/dev/null && pm list packages --show-versioncode com.mccode.companion',timeout=60)
    if b'com.mccode.companion versionCode:8' in out.read():
        return 'Companion 1.7 installed and verified.'
    _,out,_=client.exec_command('termux-open --view "$HOME/McCode-Companion.apk"',timeout=30)
    if out.channel.recv_exit_status()==0:return 'Confirm the installer on the phone to finish. Installation is pending.'
    return 'APK transferred. Use Wireless debugging to install and verify, or open McCode-Companion.apk on the phone.'

def link(host,port,username,password,keyfile,kind,approved=None):
    if kind not in ('local','peer','phone'):raise ValueError('Choose a connection type.')
    host=host.strip()
    if not re.fullmatch(r'[a-zA-Z0-9_.:-]+',host) or not username.strip() or not 1<=int(port)<=65535:raise ValueError('Enter a host, user and port.')
    if kind=='local':
        host,port='127.0.0.1',22
        local_server()
    known=store.DATA/'ssh_known_hosts'
    class Check(paramiko.MissingHostKeyPolicy):
        def missing_host_key(self,client,hostname,key):
            fp='SHA256:'+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
            if kind=='local':
                import os
                keys=Path(os.environ['ProgramData'])/'ssh'
                if not any(key.get_base64() in p.read_text().split() for p in keys.glob('ssh_host_*_key.pub')):
                    raise ValueError('The local server identity does not match Windows OpenSSH.')
            elif approved!=fp:
                raise ValueError('Verify this fingerprint on the other device before trusting it: '+fp)
            client.get_host_keys().add(hostname,key.get_name(),key)
    with paramiko.SSHClient() as client:
        client.load_system_host_keys()
        if known.exists():client.load_host_keys(str(known))
        client.set_missing_host_key_policy(Check())
        client.connect(host,port=int(port),username=username.strip(),password=password or None,
                       key_filename=keyfile or None,timeout=15,banner_timeout=15,auth_timeout=20)
        _,out,_=client.exec_command('whoami',timeout=15)
        if not out.read().strip() or out.channel.recv_exit_status()!=0:raise RuntimeError('The remote shell is unavailable.')
        client.save_host_keys(str(known))
        item=dict(kind='ssh',label='McCode '+kind+' · '+host,host=host,port=str(port),username=username.strip(),password=password,key_file=keyfile)
        with vault.LOCK:
            old=next((r for r in vault.read() if all(r.get(k)==item[k] for k in ('kind','label','port','username','host'))),None)
        if old:item['id']=old['id']
        vault.put(item)
        return 'SSH connected. '+(_phone(client) if kind=='phone' else 'Connection saved in your vault.')

