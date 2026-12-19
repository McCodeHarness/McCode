"""Build the bots' first guest off to the side, then publish it as one directory."""
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading

from scripts import provision_bot_runtime as provision
from . import qemu_setup

ALPINE = (
    'https://dl-cdn.alpinelinux.org/alpine/v3.24/releases/cloud/'
    'generic_alpine-3.24.1-x86_64-bios-cloudinit-r0.qcow2',
    183697408, '6e2e6fe0572b6632527f268d3659e8fccebda4e1ee470fafe2c4d7b85b6a4df6')
ISO_LIBRARY = (
    'https://files.pythonhosted.org/packages/6a/38/0cf20ad9d8371f5a73ebe63891ea3bff92ca9b56948bd686d4ea7c55a5e5/pycdlib-1.23.0-py3-none-any.whl',
    244748, 'c45d8b18b49a9845e1548c697441632dbd87b29f20ecee819837577f11724a77')
_setup_lock = threading.Lock()


def _seed(stage, wheel):
    # Import only from the verified wheel. No pip or global installation.
    sys.path.insert(0, str(wheel))
    try:
        import pycdlib
    finally:
        sys.path.remove(str(wheel))
    iso = pycdlib.PyCdlib()
    iso.new(vol_ident='CIDATA', rock_ridge='1.09', joliet=3)
    try:
        key = (stage / 'guest-key.pub').read_text(encoding='ascii').strip()
        user = provision.render_user_data(key, provision.generate_unknown_password_hash())
        for name, text in [('user-data', user), ('meta-data', provision.META_DATA)]:
            data = text.encode()
            iso.add_fp(io.BytesIO(data), len(data), iso_path='/' + name[:4].upper() + '.DAT;1',
                       rr_name=name, joliet_path='/' + name)
        iso.write(str(stage / 'seed.iso'))
    finally:
        iso.close()


def _create(stage, temp, keygen):
    image, wheel = temp / 'alpine.qcow2', temp / 'pycdlib.whl'
    qemu = stage / 'qemu'
    qemu.mkdir()
    qemu_setup.extract_qemu(qemu)
    qemu_setup.download(ALPINE, image)
    qemu_setup.download(ISO_LIBRARY, wheel)
    builder = provision.Provisioner(stage, qemu, image, ssh_keygen=keygen)
    builder.validate_staged_qemu()
    builder.ensure_key()
    builder.validate_key_material()
    _seed(stage, wheel)
    builder.ensure_disk()


def ensure(root):
    root = Path(root)
    with _setup_lock:
        if root.is_symlink() or getattr(root, 'is_junction', lambda: False)():
            raise RuntimeError('Check the bot-runtime directory before provisioning.')
        if root.exists() and any(root.iterdir()):
            raise RuntimeError('Incomplete bot computer found. Restore the original guest disk, key '
                               'and runtime from backup. Existing files were left untouched.')
        if sys.platform != 'win32':
            raise RuntimeError('Automatic bot computer setup requires Windows x64.')
        native = Path(os.environ['SystemRoot']) / 'System32/OpenSSH/ssh-keygen.exe'
        keygen = str(native) if native.is_file() else shutil.which('ssh-keygen.exe')
        if not keygen:
            from .runtime_setup import ssh_client
            ssh_client()
            if not native.is_file():raise RuntimeError('OpenSSH key generation is unavailable after Windows setup.')
            keygen=str(native)
        root.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(root.parent).free < provision.MIN_FREE_BYTES:
            raise RuntimeError('Free at least 8 GiB before setting up the bot computer.')
        with tempfile.TemporaryDirectory(dir=root.parent, prefix='.guest-', ignore_cleanup_errors=True) as d:
            temp = Path(d)
            stage = temp / 'bot-runtime'
            stage.mkdir()
            _create(stage, temp, keygen)
            # Windows rename refuses to replace an existing destination.
            if root.exists():
                root.rmdir()  # succeeds only for an empty directory
            stage.rename(root)
