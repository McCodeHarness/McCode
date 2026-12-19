
"""Manage McCode's persistent, loopback-only Alpine QEMU guest."""
import asyncio
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from contextlib import suppress

from . import store

INSTANCE = 'mccode-bot-primary'
QMP_PORT = 55127
SSH_PORT = 55128
DISK = 'computer.qcow2'
SEED = 'seed.iso'
_GUEST_WORKSPACE = '/home/alpine/workspace'
_LOCK = asyncio.Lock()


def root():
    return store.DATA / 'bot-runtime'


def qemu(name):
    return root() / 'qemu' / (name + '.exe')


def configured():
    base = root()
    return all(path.is_file() for path in (
        base / DISK, base / SEED, base / 'guest-key',
        qemu('qemu-system-x86_64'), qemu('qemu-img')
    ))


async def _qmp(command, arguments=None):
    async with asyncio.timeout(3):
        reader, writer = await asyncio.open_connection('127.0.0.1', QMP_PORT)
        try:
            greeting = json.loads(await reader.readline())
            if 'QMP' not in greeting:
                raise RuntimeError('The local QEMU monitor did not respond.')
            async def call(cmd, args=None):
                envelope = {'execute': cmd}
                if args is not None:
                    envelope['arguments'] = args
                writer.write((json.dumps(envelope) + '\n').encode())
                await writer.drain()
                while line := await reader.readline():
                    response = json.loads(line)
                    if 'return' in response:
                        return response['return']
                    if 'error' in response:
                        raise RuntimeError(response['error'].get('desc', 'QEMU command failed.'))
                raise RuntimeError('The QEMU monitor closed its connection.')
            await call('qmp_capabilities')
            if (await call('query-name')).get('name') != INSTANCE:
                raise RuntimeError('The local monitor port belongs to another guest.')
            return await call(command, arguments)
        finally:
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()


async def _running():
    try:
        return (await _qmp('query-status')).get('running', False)
    except ConnectionRefusedError:
        return False


async def _exec(exe, *args, timeout=120):
    options = {'creationflags': subprocess.CREATE_NO_WINDOW} if hasattr(subprocess, 'CREATE_NO_WINDOW') else {}
    process = await asyncio.create_subprocess_exec(
        str(exe), *args, cwd=root(), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options,
    )
    try:
        out, err = await asyncio.wait_for(process.communicate(), timeout)
    except BaseException:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise
    return process.returncode, out.decode(errors='replace'), err.decode(errors='replace')


async def _images(*args):
    code, out, err = await _exec(qemu('qemu-img'), *args)
    if code:
        raise RuntimeError(err.strip() or 'The virtual disk operation failed.')
    return out


async def status():
    if not configured():
        return {'state': 'unprovisioned', 'name': INSTANCE, 'snapshots': []}
    try:
        running = await _running()
    except (OSError, ValueError, TimeoutError, RuntimeError) as error:
        return {'state': 'unavailable', 'name': INSTANCE, 'detail': str(error), 'snapshots': []}
    disk = json.loads(await _images('info', '--force-share', '--output=json', DISK))
    return {'state': 'running' if running else 'stopped', 'name': INSTANCE,
            'snapshots': [item['name'] for item in disk.get('snapshots', [])]}


def _ssh_executable():
    if sys.platform == 'win32':
        system_root = os.environ.get('SystemRoot') or os.environ.get('windir') or r'C:\Windows'
        native = os.path.join(system_root, 'System32', 'OpenSSH', 'ssh.exe')
        if os.path.isfile(native):
            return native
    return shutil.which('ssh.exe') or shutil.which('ssh')


async def _ssh(command, timeout=120, *, workspace=True):
    ssh = _ssh_executable()
    if not ssh:
        raise RuntimeError('The Windows OpenSSH client is unavailable.')
    options = [
        '-F', 'NUL', '-T', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
        '-o', 'StrictHostKeyChecking=accept-new', '-o', 'UserKnownHostsFile=known-hosts',
        '-o', 'ConnectTimeout=4', '-p', str(SSH_PORT), '-i', 'guest-key',
        'alpine@127.0.0.1',
    ]
    if workspace:
        command = 'mkdir -p ' + _GUEST_WORKSPACE + ' && cd ' + _GUEST_WORKSPACE + ' && sh -c ' + shlex.quote(command)
    return await _exec(ssh, *options, command, timeout=timeout)


def _install_client():
    from .runtime_setup import ssh_client
    ssh_client()


async def start():
    async with _LOCK:
        if not _ssh_executable():
            await asyncio.to_thread(_install_client)
            if not _ssh_executable():
                raise RuntimeError('The Windows OpenSSH client is unavailable.')
        if not configured():
            from . import bot_setup
            try:
                await asyncio.to_thread(bot_setup.ensure, root())
            except Exception as exc:
                raise RuntimeError(f'Bot computer setup failed: {exc}') from exc
            if not configured():
                raise RuntimeError('Bot computer setup did not complete.')
        if not await _running():
            flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            with (root() / 'qemu.log').open('ab') as log:
                proc = subprocess.Popen([
                    str(qemu('qemu-system-x86_64')), '-name', INSTANCE,
                    '-accel', 'whpx', '-accel', 'tcg', '-m', '1536', '-smp', '2',
                    '-display', 'none', '-monitor', 'none', '-serial', 'file:console.log',
                    '-qmp', f'tcp:127.0.0.1:{QMP_PORT},server=on,wait=off',
                    '-netdev', f'user,id=guest,hostfwd=tcp:127.0.0.1:{SSH_PORT}-:22',
                    '-device', 'virtio-net-pci,netdev=guest',
                    '-drive', f'file={DISK},format=qcow2,if=virtio',
                    '-cdrom', SEED,
                ], cwd=root(), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                   creationflags=flags)
            deadline = asyncio.get_running_loop().time() + 10
            while not await _running():
                if proc.poll() is not None or asyncio.get_running_loop().time() >= deadline:
                    raise RuntimeError('QEMU did not start. Check the bot-runtime/qemu.log file.')
                await asyncio.sleep(.3)
        if not _ssh_executable():
            raise RuntimeError('The Windows OpenSSH client is unavailable.')
        deadline = asyncio.get_running_loop().time() + 240
        while asyncio.get_running_loop().time() < deadline:
            if (await _ssh('true', timeout=8, workspace=False))[0] == 0:
                return await status()
            await asyncio.sleep(1)
        raise RuntimeError('The virtual computer is running but SSH did not become ready.')


async def stop():
    async with _LOCK:
        if configured() and await _running():
            await _qmp('system_powerdown')
            deadline = asyncio.get_running_loop().time() + 35
            while await _running():
                if asyncio.get_running_loop().time() >= deadline:
                    raise RuntimeError('The guest has not finished shutting down.')
                await asyncio.sleep(.4)
        return await status()


async def command(text, timeout=120):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Enter a Linux command.')
    if len(text) > 24000 or '\0' in text:
        raise ValueError('The guest command is invalid or too long.')
    if not configured() or not await _running():
        raise ValueError('Start the dedicated computer before running a command.')
    try:
        timeout = int(timeout)
        if not 1 <= timeout <= 1800:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError('Set the guest command timeout to 1–1800 seconds.') from None
    code, out, err = await _ssh(text, timeout=timeout)
    return {'exit_code': code, 'stdout': out[-60000:], 'stderr': err[-12000:]}


async def snapshot(name, restore=False):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}', name):
        raise ValueError('Use letters, digits, underscores, or hyphens in the snapshot name.')
    async with _LOCK:
        if not configured():
            raise ValueError('The dedicated computer has not been provisioned.')
        if await _running():
            raise ValueError('Shut down the virtual computer before managing snapshots.')
        info = await status()
        if restore:
            if name not in info['snapshots']:
                raise ValueError('Snapshot was not found.')
        elif name in info['snapshots']:
            raise ValueError('A snapshot with that name already exists.')
        await _images('snapshot', '-a' if restore else '-c', name, DISK)
        return await status()



def package_names(packages):
    """Only repository package names. Never local files, flags, URLs or shell fragments."""
    if isinstance(packages, str):
        packages = packages.split()
    if not isinstance(packages, list) or not 1 <= len(packages) <= 24:
        raise ValueError('Provide 1–24 Alpine package names, for example ["git","jq"].')
    for name in packages:
        if not isinstance(name, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,95}', name) or name.endswith('.apk'):
            raise ValueError('Use Alpine repository package names only.')
    return list(dict.fromkeys(packages))


async def install(packages):
    names = package_names(packages)
    await start()
    async with _LOCK:
        args = ' '.join(map(shlex.quote,names))
        script = (
            'set -eu\n'
            'missing=""\n'
            f'for item in {args}; do /sbin/apk info -e "$item" >/dev/null || missing="$missing $item"; done\n'
            'if [ -n "$missing" ]; then\n'
            '  doas -n /sbin/apk --no-cache add $missing || exit $?\n'
            'fi\n'
            f'for item in {args}; do /sbin/apk info -e "$item" >/dev/null || exit 2; printf "verified %s\\n" "$item"; done'
        )
        code, out, err = await _ssh(script, timeout=600, workspace=False)
        verified = [n for n in names if 'verified '+n in out.splitlines()]
        ok = code == 0 and verified == names
        hint = ''
        if not ok:
            hint = ('Check the Alpine package name and guest network. Use command with apk search after refreshing indexes. '
                    'Do not install on the Windows host or disable signature checks.')
            if 'doas:' in err:
                hint = 'This guest lacks non-interactive apk permission. Check the guest setup.'
        return dict(ok=ok, verified=verified, exit_code=code, stdout=out[-6000:], stderr=err[-3000:], hint=hint)


