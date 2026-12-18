"""Stage pinned upstream Windows tools without running a system installer."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import urllib.request
from urllib.parse import urlsplit

# Digests from the publisher's GitHub release metadata for 7-Zip 26.06.
_BASE = 'https://github.com/ip7z/7zip/releases/download/26.06/'
_REDUCED = (_BASE + '7zr.exe', 600064,
            'e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc')
_FULL = (_BASE + '7z2606-x64.exe', 1659704,
         '9b697f65ecc2d9b0152f5ee96d72dde522a7827690349d9307935dacf40f42ec')
# QEMU 11.1.0, independently checked against the publisher's .sha512 file.
QEMU = ('https://qemu.weilnetz.de/w64/2026/qemu-w64-setup-20260811.exe', 206615928,
        'f98a8aeb5f7faea9765b6dee28316c266cd179d80354a2fed8e50176f9a2e59f')


def download(spec, target):
    url, size, digest = spec
    checksum = hashlib.sha256()
    total = 0
    request = urllib.request.Request(url, headers={'User-Agent': 'McCode-Windows-Setup'})
    with urllib.request.urlopen(request, timeout=120) as response:
        if response.status != 200 or urlsplit(response.geturl()).scheme != 'https':
            raise RuntimeError('Unexpected bot computer download response.')
        with target.open('xb') as output:
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > size:
                    raise RuntimeError(f'Unexpected download size for {target.name}.')
                checksum.update(chunk)
                output.write(chunk)
    if total != size or checksum.hexdigest() != digest:
        raise RuntimeError(f'Bot computer download verification failed for {target.name}.')


def extract_qemu(destination):
    """Populate an empty staging directory owned by the caller."""
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise RuntimeError('Refusing to overwrite an existing QEMU installation.')
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        work = Path(folder)
        download(_REDUCED, work / '7zr.exe')
        download(_FULL, work / '7zip.exe')
        download(QEMU, work / 'qemu.exe')
        # The small public-domain extractor reads the 7z self-extractor.
        # The resulting full 7-Zip CLI can unpack the QEMU NSIS archive.
        for args in (
            [work / '7zr.exe', 'e', '7zip.exe', '7z.exe', '7z.dll', '-y'],
            [work / '7z.exe', 'x', 'qemu.exe', '-o' + str(destination), '-y',
             'qemu-system-x86_64.exe', 'qemu-img.exe', '*.dll', 'share\\*',
             '-x!share\\doc\\*', '-x!share\\man\\*', '-x!share\\locale\\*'],
        ):
            subprocess.run(args, cwd=work, check=True, timeout=300,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for name in ('qemu-system-x86_64.exe', 'qemu-img.exe', 'share/bios-256k.bin'):
        if not (destination / name).is_file():
            raise RuntimeError(f'QEMU archive is missing {name}.')
    return destination
