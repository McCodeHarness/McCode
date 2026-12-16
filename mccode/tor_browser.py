"""Fail-closed launcher and Tor-route verifier for the installed Tor Browser."""
import ipaddress
import json
import os
import socket
import ssl
import struct
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit


DEFAULT_SOCKS_PORT = 9150
TOR_CHECK_HOST = 'check.torproject.org'
TOR_CHECK_PATH = '/api/ip'
_LAUNCH_LOCK = threading.Lock()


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


def _powershell_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def _bundle_process_running(executable, listen_port=None):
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
        f"$expected={expected}; " + select_listener +
        "$process=Get-CimInstance Win32_Process -Filter \"Name='" +
        Path(executable).name + "'\" -ErrorAction SilentlyContinue | "
        "Where-Object { $_.ExecutablePath -and [string]::Equals($_.ExecutablePath,$expected,[StringComparison]::OrdinalIgnoreCase)"
        + condition + " }; "
        "if($process){'running'}else{'stopped'}"
    )
    try:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                                capture_output=True, text=True, timeout=8,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                check=False)
        return result.returncode == 0 and result.stdout.strip().casefold() == 'running'
    except (OSError, subprocess.SubprocessError):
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
        if _bundle_process_running(install['firefox']):
            return False
        from .tor_bidi import ENDPOINT_FILE, record_endpoint
        ENDPOINT_FILE.unlink(missing_ok=True)
        process = subprocess.Popen([str(install['firefox']), '--remote-debugging-port', '0'],
                                   cwd=str(install['browser_dir']), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, close_fds=True)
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
    if not install:
        return {'installed': False, 'tor_connected': False,
                'message': 'Tor Browser was not found. Install the official Tor Browser bundle or set MCCODE_TOR_BROWSER_PATH; McCode will not use a direct-network fallback.'}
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
