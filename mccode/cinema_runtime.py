"""Pinned CPU fallback for local text-to-video. No accounts, no uploaded prompts."""
from pathlib import Path
import hashlib, os, shutil, subprocess, threading, urllib.request, zipfile
from .store import DATA

BASE = 'https://huggingface.co/Comfy-Org/Wan-2.1/resolve/d6258323e18f14c60d37899da97ca555f3118259/split_files/'
FILES = {
 'runtime.zip': ('https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1260-4aaf34b/sd-master-4aaf34b-bin-win-cpu-x64.zip',20695845,'fa991190195da788f873747ce691e61029372ced8bcf40a34dc7dacce32826bc'),
 'vae.safetensors': (BASE+'vae/wan_2.1_vae.safetensors',253815318,'2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b'),
 'wan.safetensors': (BASE+'diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors',2838303560,'be531024cd9018cb5b48c40cfbb6a6191645b1c792eb8bf4f8c1c6e10f924dc5'),
 'encoder.gguf': ('https://huggingface.co/city96/umt5-xxl-encoder-gguf/resolve/b535255bee98c2b0a59ea7c0ae2dcd0c6657b3b7/umt5-xxl-encoder-Q4_K_M.gguf',3655145312,'17cf97a5bbbc60a646d6105b832b6f657ce904a8a1ad970e4b59df0c67584a40')
}
_lock=threading.Lock()

def root():
    return DATA/'cinema'/'wan21-cpu-v1'

def file_hash(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def install(progress, cancelled):
    with _lock:
        folder=root()
        folder.mkdir(exist_ok=True,parents=True)
        for name,(url,size,sha) in FILES.items():
            dest=folder/name
            if dest.is_file() and dest.stat().st_size==size and file_hash(dest)==sha:
                continue
            tmp=folder/(name+'.download')
            offset=tmp.stat().st_size if tmp.exists() else 0
            if offset>size:offset=0
            if shutil.disk_usage(folder).free < size-offset+300000000:
                raise RuntimeError('Insufficient disk space for '+name)
            if offset<size:
                req=urllib.request.Request(url,headers={'Range':'bytes='+str(offset)+'-'} if offset else {})
                with urllib.request.urlopen(req,timeout=90) as response:
                    if response.status!=206:offset=0
                    elif not response.headers.get('Content-Range','').startswith('bytes '+str(offset)+'-'):
                        raise RuntimeError('Unexpected model download range')
                    with tmp.open('ab' if offset else 'wb') as f:
                        while chunk:=response.read(1024*1024):
                            if cancelled():raise RuntimeError('Setup stopped.')
                            f.write(chunk)
                            if f.tell()>size:raise RuntimeError('Unexpected download length')
                            progress(name,f.tell(),size)
            if tmp.stat().st_size!=size:raise RuntimeError('Incomplete download. Retry setup to resume.')
            if file_hash(tmp)!=sha:
                tmp.unlink()
                raise RuntimeError('Model verification failed: '+name)
            tmp.replace(dest)
            if name=='runtime.zip':unpack(folder)
        if not executable():unpack(folder)
        if not executable():raise RuntimeError('No sd-cli executable in runtime archive.')

def unpack(folder):
    archive=folder/'runtime.zip'
    if file_hash(archive)!=FILES['runtime.zip'][2]:raise RuntimeError('Runtime verification failed')
    with zipfile.ZipFile(archive) as z:
        for m in z.infolist():
            if not (folder/'bin'/m.filename).resolve().is_relative_to((folder/'bin').resolve()):
                raise RuntimeError('Invalid runtime archive path')
        z.extractall(folder/'bin')

def executable():
    return next((root()/'bin').rglob('sd-cli.exe'),None)

def ready():
    return bool(executable()) and all((root()/n).is_file() and (root()/n).stat().st_size==v[1] for n,v in FILES.items())

