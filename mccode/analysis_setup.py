"""Portable pinned analysis runtimes. Called only after selecting a file."""
from .first_use import download, _root
from pathlib import Path
import os,tempfile,threading,zipfile

_lock=threading.Lock()
_specs={
 'ghidra':('https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip',569712708,'2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67'),
 'apktool':('https://github.com/iBotPeaches/Apktool/releases/download/v3.0.3/apktool_3.0.3.jar',15478013,'dbf930b076c6b9be08d57c449cacefc3bdd6b71ebd59b3066fc0e1f5b14f9423'),
 'java':('https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jdk_x64_windows_hotspot_25.0.5.1_2.zip',141295462,'849d380ab0a64d9098e7d3a2de28beb73841c3b255c8284f019ccd8748c5eb5b')}
def ensure(name):
    spec=_specs[name]
    with _lock:
        base=_root()
        target=base/(name+'-'+spec[2][:12])
        if target.is_dir():return target
        with tempfile.TemporaryDirectory(dir=base) as temp:
            f=Path(temp)/'download'
            download(spec,f)
            stage=Path(temp)/'files'
            if name=='apktool':
                (stage/'Apktool').mkdir(parents=True)
                f.rename(stage/'Apktool'/'apktool_3.0.3.jar')
            else:
                with zipfile.ZipFile(f) as z:
                    for item in z.namelist():
                        if not (stage/item).resolve().is_relative_to(stage.resolve()):raise ValueError('Unexpected archive entry')
                    z.extractall(stage)
                check='support/analyzeHeadless.bat' if name=='ghidra' else 'bin/java.exe'
                stage=next(p for p in stage.iterdir() if (p/check).is_file())
            stage.rename(target)
        return target

