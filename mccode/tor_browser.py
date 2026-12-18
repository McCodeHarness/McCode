"""Fail-closed launcher and Tor-route verifier for the installed Tor Browser."""
import ipaddress
import json
import os
import re
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit


DEFAULT_SOCKS_PORT = 9150
TOR_CHECK_HOST = 'check.torproject.org'
TOR_CHECK_PATH = '/api/ip'
BOOTSTRAP_METADATA_URL = 'https://aus1.torproject.org/torbrowser/update_3/release/download-windows-x86_64.json'
TOR_SIGNING_FINGERPRINT = 'EF6E286DDA85EA2A4BA7DE684E2C6E8793298290'
MAX_INSTALLER_BYTES = 300 * 1024 * 1024
_LAUNCH_LOCK = threading.Lock()
_LAUNCHED = {}


def _candidate_roots(cfg):
    configured = cfg.get('tor_browser_path')
    if configured:
        yield Path(os.path.expandvars(os.path.expanduser(str(configured))))
    env_path = os.environ.get('MCCODE_TOR_BROWSER_PATH')
    if env_path:
        yield Path(os.path.expandvars(os.path.expanduser(env_path)))

    home = Path.home()
    local = Path(os.environ.get('LOCALAPPDATA', home / 'AppData' / 'Local'))
    program_files = Path(os.environ.get('PROGRAMFILES', 'C:/Program Files'))
    for root in (
        local / 'McCodeHarness' / 'Tor Browser',
        local / 'Programs' / 'Tor Browser',
        home / 'Downloads' / 'Tor Browser',
        home / 'Desktop' / 'Tor Browser',
        home / 'AppData' / 'Roaming' / 'Tor Browser',
        program_files / 'Tor Browser',
    ):
        yield root


def find_installation(cfg):
    """Return the standard bundle paths, accepting a root or firefox.exe override."""
    seen = set()
    for candidate in _candidate_roots(cfg):
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        key = os.path.normcase(str(candidate))
        if key in seen:
            continue
        seen.add(key)

        if candidate.is_file() and candidate.name.casefold() == 'firefox.exe':
            browser_dir = candidate.parent
        elif candidate.is_dir() and (candidate / 'firefox.exe').is_file():
            browser_dir = candidate
        elif candidate.is_dir() and (candidate / 'Browser' / 'firefox.exe').is_file():
            browser_dir = candidate / 'Browser'
        else:
            continue

        firefox = browser_dir / 'firefox.exe'
        tor_candidates = (
            browser_dir / 'TorBrowser' / 'Tor' / 'tor.exe',
            browser_dir / 'TorBrowser' / 'Data' / 'Tor' / 'tor.exe',
            browser_dir.parent / 'TorBrowser' / 'Tor' / 'tor.exe',
            browser_dir.parent / 'TorBrowser' / 'Data' / 'Tor' / 'tor.exe',
        )
        tor = next((path for path in tor_candidates if path.is_file()), None)
        if tor:
            return {'root': browser_dir.parent, 'browser_dir': browser_dir,
                    'firefox': firefox, 'tor': tor}
    return None


def validate_url(value):
    value = str(value or '').strip()
    if not value or len(value) > 8192 or any(c.isspace() or ord(c) < 32 or c in '\\"' for c in value):
        raise ValueError('Provide a valid URL up to 8192 characters.')
    try:
        parts = urlsplit(value)
        host = (parts.hostname or '').rstrip('.').casefold()
        port = parts.port
    except ValueError as exc:
        raise ValueError('The URL is malformed.') from exc
    if parts.scheme.casefold() not in ('http', 'https') or not host:
        raise ValueError('Only HTTP and HTTPS web URLs can be opened in Tor Browser.')
    if parts.username is not None or parts.password is not None:
        raise ValueError('URLs containing embedded usernames or passwords are not allowed.')
    if port is not None and not 1 <= port <= 65535:
        raise ValueError('The URL port is outside the valid range.')
    onion = host.endswith('.onion')
    if parts.scheme.casefold() != 'https' and not onion:
        raise ValueError('Use HTTPS for public websites. HTTP is allowed only for .onion services.')
    try:
        address = ipaddress.ip_address(host.strip('[]'))
    except ValueError:
        address = None
    if address is not None and (not address.is_global or onion):
        raise ValueError('Local, private, and non-public IP addresses are not allowed.')
    if host in {'localhost', 'localhost.localdomain'} or host.endswith('.localhost'):
        raise ValueError('Localhost addresses are not allowed.')
    return value


def _read_exact(sock, size):
    chunks = []
    remaining = size
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise OSError('The Tor SOCKS connection closed unexpectedly.')
        chunks.append(chunk)
        remaining -= len(chunk)
    return b''.join(chunks)


def _decode_chunked(body):
    decoded = bytearray()
    offset = 0
    while True:
        end = body.find(b'\r\n', offset)
        if end < 0:
            raise ValueError('Malformed chunked Tor check response.')
        size = int(body[offset:end].split(b';', 1)[0], 16)
        offset = end + 2
        if size == 0:
            return bytes(decoded)
        next_offset = offset + size
        if next_offset + 2 > len(body):
            raise ValueError('Truncated chunked Tor check response.')
        decoded.extend(body[offset:next_offset])
        if body[next_offset:next_offset + 2] != b'\r\n':
            raise ValueError('Malformed chunked Tor check response.')
        offset = next_offset + 2


def check_tor_route(port=DEFAULT_SOCKS_PORT, timeout=8):
    """Query Tor Project's check API through SOCKS5 with remote DNS resolution."""
    sock = socket.create_connection(('127.0.0.1', int(port)), timeout=timeout)
    try:
        sock.settimeout(timeout)
        sock.sendall(b'\x05\x01\x00')
        if _read_exact(sock, 2) != b'\x05\x00':
            return False
        hostname = TOR_CHECK_HOST.encode('idna')
        sock.sendall(b'\x05\x01\x00\x03' + bytes([len(hostname)]) + hostname + struct.pack('!H', 443))
        reply = _read_exact(sock, 4)
        if reply[0] != 5 or reply[1] != 0:
            return False
        if reply[3] == 1:
            _read_exact(sock, 4)
        elif reply[3] == 3:
            _read_exact(sock, _read_exact(sock, 1)[0])
        elif reply[3] == 4:
            _read_exact(sock, 16)
        else:
            return False
        _read_exact(sock, 2)

        context = ssl.create_default_context()
        with context.wrap_socket(sock, server_hostname=TOR_CHECK_HOST) as secure:
            secure.settimeout(timeout)
            request = (f'GET {TOR_CHECK_PATH} HTTP/1.1\r\n'
                       f'Host: {TOR_CHECK_HOST}\r\n'
                       'Accept: application/json\r\n'
                       'Connection: close\r\n\r\n').encode('ascii')
            secure.sendall(request)
            response = bytearray()
            while len(response) < 65536:
                chunk = secure.recv(8192)
                if not chunk:
                    break
                response.extend(chunk)
        header, separator, body = bytes(response).partition(b'\r\n\r\n')
        if not separator or not header.startswith(b'HTTP/1.1 200'):
            return False
        if b'transfer-encoding: chunked' in header.lower():
            body = _decode_chunked(body)
        data = json.loads(body.decode('utf-8'))
        return data.get('IsTor') is True or data.get('isTor') is True
    finally:
        try:
            sock.close()
        except OSError:
            pass


def _release_url(value):
    try:
        parts = urlsplit(str(value))
    except ValueError:
        return False
    return (parts.scheme == 'https' and parts.netloc.casefold() in {'dist.torproject.org', 'archive.torproject.org'}
            and parts.path.startswith('/torbrowser/'))


def _fetch_bytes(url, limit=65536):
    request = urllib.request.Request(url, headers={'User-Agent': 'McCode-Tor-Bootstrap'})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.geturl() != BOOTSTRAP_METADATA_URL:
            raise RuntimeError('Unexpected metadata redirect.')
        if response.status != 200:
            raise RuntimeError(f'Tor Browser release metadata returned HTTP {response.status}.')
        data = response.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError('Tor Browser release metadata was unexpectedly large.')
    return data


def _download_release_file(url, destination):
    is_signature = destination.suffix.lower() == '.asc'
    limit = 1024 * 1024 if is_signature else MAX_INSTALLER_BYTES
    request = urllib.request.Request(url, headers={'User-Agent': 'McCode-Tor-Bootstrap'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            if response.status != 200:
                raise RuntimeError(f'Tor Browser download returned HTTP {response.status}.')
            if not _release_url(response.geturl()):
                raise RuntimeError('Unexpected Tor Browser download redirect.')
            total = 0
            with destination.open('wb') as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limit:
                        raise RuntimeError('The Tor Browser installer exceeds the supported download size.')
                    output.write(chunk)
        if total < (1 if is_signature else 20 * 1024 * 1024):
            raise RuntimeError('The Tor Browser installer download was truncated.')
        return total
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def release_download():
    data = json.loads(_fetch_bytes(BOOTSTRAP_METADATA_URL).decode('utf-8'))
    version = str(data.get('version') or '')
    binary = str(data.get('binary') or '')
    signature = str(data.get('sig') or '')
    if not re.fullmatch(r'\d+\.\d+(?:\.\d+)?', version):
        raise RuntimeError('Tor Project returned an unrecognized Tor Browser version.')
    if not _release_url(binary) or not _release_url(signature):
        raise RuntimeError('Tor Project returned an unexpected Tor Browser download location.')
    expected = f'/torbrowser/{version}/tor-browser-windows-x86_64-portable-{version}.exe'
    if urlsplit(binary).path != expected or signature != binary + '.asc':
        raise RuntimeError('Tor Browser release metadata does not match its download files.')
    return {'version': version, 'binary': binary, 'sig': signature}


def _verify_authenticode(installer):
    if os.name != 'nt':
        return
    path = _powershell_quote(Path(installer).resolve())
    command = (
        f'$path={path}; $s=Get-AuthenticodeSignature -LiteralPath $path; '
        '$subject=\'\'; if($s.SignerCertificate){$subject=$s.SignerCertificate.Subject}; '
        'if($s.Status -eq \'Valid\' -and $subject.StartsWith(\'CN="THE TOR PROJECT, INC."\',[StringComparison]::OrdinalIgnoreCase)){\'valid\'}'
        'else{\'invalid:\' + $s.Status + \':\' + $subject}'
    )
    result = subprocess.run([str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'), '-NoProfile', '-NonInteractive', '-Command', command],
                            capture_output=True, text=True, timeout=30,
                            env={k:v for k,v in os.environ.items() if k.upper() != 'PSMODULEPATH'},
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
    if result.returncode or result.stdout.strip() != 'valid':
        detail = result.stdout.strip() or result.stderr.strip() or f'exit {result.returncode}'
        raise RuntimeError(f'The Tor Browser installer failed Windows signature verification ({detail}).')


def _local_gpg():
    home = Path.home()
    local = Path(os.environ.get('LOCALAPPDATA', home / 'AppData' / 'Local'))
    candidates = [local / 'McCode' / 'GnuPG' / 'bin' / 'gpg.exe']
    for variable in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)'):
        prefix = os.environ.get(variable)
        if prefix:
            candidates.append(Path(prefix) / 'GnuPG' / 'bin' / 'gpg.exe')
    return next((str(path) for path in candidates if path.is_file()), '')


def _verify_openpgp(installer, signature, work):
    executable = _local_gpg()
    if not executable:
        return False
    home = work / 'gnupg'
    home.mkdir(parents=True, exist_ok=True)
    base = [executable, '--batch', '--no-tty', '--homedir', str(home)]
    options = dict(capture_output=True, text=True, timeout=120,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
    located = subprocess.run(base + ['--auto-key-locate', 'nodefault,wkd', '--locate-keys', 'torbrowser@torproject.org'], **options)
    if located.returncode:
        return False
    listing = subprocess.run(base + ['--with-colons', '--list-keys', TOR_SIGNING_FINGERPRINT], **options)
    if listing.returncode or TOR_SIGNING_FINGERPRINT not in listing.stdout.replace(' ', ''):
        raise RuntimeError('The Tor Browser OpenPGP signing key fingerprint did not match the Tor Project key.')
    verified = subprocess.run(base + ['--status-fd', '1', '--verify', str(signature), str(installer)], **options)
    valid = any(line.startswith('[GNUPG:] VALIDSIG ') and TOR_SIGNING_FINGERPRINT in line.split()
                for line in verified.stdout.splitlines())
    if verified.returncode or not valid:
        detail = (verified.stderr or verified.stdout).strip().splitlines()
        raise RuntimeError('The Tor Browser installer failed OpenPGP verification' + (f': {detail[-1]}' if detail else '.'))
    return True


def install_browser(cfg):
    """Download, verify, and install the official Windows Tor Browser bundle."""
    if os.name != 'nt':
        raise RuntimeError('Automatic Tor Browser installation is currently supported on Windows only.')
    with _LAUNCH_LOCK:
        existing = find_installation(cfg)
        if existing:
            return existing
        release = release_download()
        local = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local'))
        parent = local / 'McCodeHarness'
        parent.mkdir(parents=True, exist_ok=True)
        destination = parent / 'Tor Browser'
        if os.path.lexists(destination):
            raise RuntimeError('Incomplete Tor Browser folder. Move it aside before retrying: ' + str(destination))
        with tempfile.TemporaryDirectory(dir=parent, prefix='TorBootstrap-', ignore_cleanup_errors=True) as temp:
            work = Path(temp)
            installer = work / 'tor-browser-windows-x86_64-portable.exe'
            signature = work / 'tor-browser-windows-x86_64-portable.exe.asc'
            _download_release_file(release['binary'], installer)
            _download_release_file(release['sig'], signature)
            _verify_authenticode(installer)
            _verify_openpgp(installer, signature, work)

            staged = work / 'bundle'
            command = '"' + str(installer.resolve()) + '" /S /D=' + str(staged)
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=300,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
            if result.returncode:
                raise RuntimeError(f'The Tor Browser installer exited with code {result.returncode}.')
            candidate = find_installation({'tor_browser_path': str(staged)})
            if not candidate or candidate['root'] != staged.resolve():
                raise RuntimeError('The installer did not produce a complete Tor Browser bundle.')
            # Windows rename fails if another process already created the destination.
            try:
                staged.rename(destination)
            except FileExistsError:
                if not find_installation(cfg):
                    raise
            install = find_installation(cfg)
            if not install:
                raise RuntimeError('McCode could not locate Tor Browser after installation.')
            install['bootstrapped'] = True
            install['bootstrap_version'] = release['version']
            return install


def _powershell_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def _bundle_process_running(executable, listen_port=None, *, strict=False):
    """Check the exact bundled executable path; another Tor process is insufficient."""
    if os.name != 'nt':
        try:
            import psutil
            expected = os.path.normcase(os.path.realpath(executable))
            for proc in psutil.process_iter(['exe']):
                try:
                    actual = proc.info.get('exe')
                    if actual and os.path.normcase(os.path.realpath(actual)) == expected:
                        if listen_port is None or any(
                            connection.status == psutil.CONN_LISTEN
                            and connection.laddr == ('127.0.0.1', listen_port)
                            for connection in proc.net_connections(kind='tcp4')
                        ):
                            return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except ImportError:
            return False
        return False

    expected = _powershell_quote(Path(executable).resolve())
    select_listener = ''
    condition = ''
    if listen_port is not None:
        select_listener = ("$owners=@(Get-NetTCPConnection -State Listen "
                           f"-LocalAddress 127.0.0.1 -LocalPort {int(listen_port)} "
                           "-ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess); ")
        condition = " -and ($owners -contains $_.ProcessId)"
    command = (
        "$ErrorActionPreference='Stop'; " + f"$expected={expected}; " + select_listener +
        "$process=Get-CimInstance Win32_Process -Filter \"Name='" +
        Path(executable).name + "'\" -ErrorAction Stop | "
        "Where-Object { $_.ExecutablePath -and [string]::Equals($_.ExecutablePath,$expected,[StringComparison]::OrdinalIgnoreCase)"
        + condition + " }; "
        "if($process){'running'}else{'stopped'}"
    )
    try:
        result = subprocess.run([str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'), '-NoProfile', '-NonInteractive', '-Command', command],
                                env={k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'},
                                capture_output=True, text=True, timeout=8,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                check=False)
        state = result.stdout.strip().casefold()
        if result.returncode == 0 and state in ('running', 'stopped'):
            return state == 'running'
    except (OSError, subprocess.SubprocessError):
        pass
    if strict:
        raise RuntimeError('Could not check for an existing Tor Browser. Retry when Windows responds.')
    return False


def _status(install):
    tor_running = _bundle_process_running(install['tor'], DEFAULT_SOCKS_PORT)
    browser_running = _bundle_process_running(install['firefox'])
    connected = False
    if tor_running and browser_running:
        try:
            connected = check_tor_route()
        except (OSError, ValueError, ssl.SSLError, json.JSONDecodeError):
            connected = False
    return {'installed': True, 'browser_running': browser_running,
            'bundled_tor_running': tor_running, 'tor_connected': connected,
            'socks_port': DEFAULT_SOCKS_PORT,
            'message': ('The Tor Project confirmed a Tor exit through the local SOCKS port.' if connected else
                        'Tor is not verified. Open Tor Browser and wait for it to connect before browsing.')}


def _launch(install):
    with _LAUNCH_LOCK:
        key = os.path.normcase(os.path.realpath(install['firefox']))
        process = _LAUNCHED.get(key)
        if process is not None and process.poll() is None:
            return False
        _LAUNCHED.pop(key, None)
        if _bundle_process_running(install['firefox'], strict=True):
            return False
        from .tor_bidi import ENDPOINT_FILE, record_endpoint
        ENDPOINT_FILE.unlink(missing_ok=True)
        process = subprocess.Popen([str(install['firefox']), '--remote-debugging-port', '0'],
                                   cwd=str(install['browser_dir']), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, close_fds=True)
        _LAUNCHED[key] = process
        threading.Thread(target=record_endpoint, args=(process, process.stdout), daemon=True).start()
        return True


def _browser_command(install, *arguments):
    subprocess.Popen([str(install['firefox']), *arguments], cwd=str(install['browser_dir']),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True)


def run(cfg, args, *, embedded_window=None):
    action = str(args.get('action', '')).strip().casefold()
    if action not in {'status', 'launch', 'open_url'}:
        raise ValueError('Tor Browser action must be status, launch, or open_url.')
    install = find_installation(cfg)
    if not install and action == 'launch':
        install = install_browser(cfg)
    if not install:
        return {'installed': False, 'tor_connected': False,
                'message': 'Tor Browser was not found. Open the McCode Tor Browser tab to install it automatically, or set MCCODE_TOR_BROWSER_PATH; McCode will not use a direct-network fallback.'}
    if action == 'status':
        return _status(install)
    if action == 'launch':
        started = _launch(install)
        return {'installed': True, 'launched': started, 'browser_running': True,
                'message': ('Tor Browser is starting. Connect in its window if prompted.' if started else
                            'Tor Browser is already open. Switch to its window to browse.')}

    validate_url(args.get('url'))
    from .tor_window import valid_embedded_window

    if not valid_embedded_window(embedded_window, install['firefox']):
        raise RuntimeError('The embedded Tor Browser window is unavailable.')

    deadline = time.monotonic() + 90
    connected = False
    while time.monotonic() < deadline:
        if not valid_embedded_window(embedded_window, install['firefox']):
            raise RuntimeError('The embedded Tor Browser closed before the route was verified.')
        if _bundle_process_running(install['tor'], DEFAULT_SOCKS_PORT) and _bundle_process_running(install['firefox']):
            try:
                connected = check_tor_route(timeout=min(8, max(1, deadline - time.monotonic())))
            except (OSError, ValueError, ssl.SSLError, json.JSONDecodeError):
                connected = False
            if connected:
                break
        time.sleep(2)
    if not connected:
        return {'installed': True, 'browser_running': _bundle_process_running(install['firefox']),
                'bundled_tor_running': _bundle_process_running(install['tor']),
                'tor_connected': False,
                'message': 'Tor did not verify within 90 seconds. No destination URL was opened; Tor Browser may need a manual connection step before retrying.'}

    if not valid_embedded_window(embedded_window, install['firefox']):
        raise RuntimeError('The embedded Tor Browser closed before the URL could be opened.')
    return {'installed': True, 'tor_connected': True, 'ready': True,
            'message': 'The Tor Project confirmed a Tor exit. The embedded browser can open the address.'}
