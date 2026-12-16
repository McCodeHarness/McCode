"""Non-destructive Windows-oriented provisioner for the McCode Alpine QEMU guest."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

INSTANCE = 'mccode-bot-primary'
QMP_PORT = 55127
SSH_PORT = 55128
DISK = 'computer.qcow2'
SEED = 'seed.iso'
GUEST_KEY = 'guest-key'
GUEST_KEY_PUB = 'guest-key.pub'
KNOWN_HOSTS = 'known-hosts'
REQUIRED_QEMU = ('qemu-system-x86_64.exe', 'qemu-img.exe')
MIN_FREE_BYTES = 8 * 1024 ** 3

USER_DATA_TEMPLATE = """#cloud-config
hostname: mccode-bot-primary
preserve_hostname: false
users:
  - name: alpine
    shell: /bin/sh
    lock_passwd: false
    hashed_passwd: __ALPINE_PASSWORD_HASH__
    ssh_authorized_keys:
      - __GUEST_PUBLIC_KEY__
ssh_pwauth: false
disable_root: true
growpart:
  mode: auto
  devices: ['/']
resize_rootfs: true
write_files:
  - path: /etc/ssh/sshd_config.d/99-mccode.conf
    owner: root:root
    permissions: '0644'
    content: |
      PasswordAuthentication no
      KbdInteractiveAuthentication no
      PermitRootLogin no
      PubkeyAuthentication yes
      AllowUsers alpine
runcmd:
  - [sh, -c, 'mkdir -p /home/alpine/workspace && chown alpine:alpine /home/alpine/workspace']
  - [sh, -c, 'rc-update add sshd default 2>/dev/null || true']
  - [sh, -c, 'rc-service sshd restart 2>/dev/null || rc-service sshd start']
"""

META_DATA = """instance-id: mccode-bot-primary-v1
local-hostname: mccode-bot-primary
"""

SHA512_CRYPT_ALPHABET = './0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
SHA512_CRYPT_SALT_LENGTH = 16
UNKNOWN_PASSWORD_BYTES = 32
HASHED_PASSWD_PREFIX = '    hashed_passwd: '


def sha512_crypt(password, salt):
    if isinstance(password, str):
        password = password.encode('utf-8')
    if not isinstance(password, bytes) or not password:
        raise ValueError('password must be non-empty bytes or text')
    if not isinstance(salt, str):
        raise ValueError('salt must be text')
    if not 1 <= len(salt) <= SHA512_CRYPT_SALT_LENGTH or any(char not in SHA512_CRYPT_ALPHABET for char in salt):
        raise ValueError('salt must contain 1 to 16 sha512-crypt alphabet characters')
    salt_bytes = salt.encode('ascii')
    password_length = len(password)
    salt_length = len(salt_bytes)

    digest_b_context = hashlib.sha512()
    digest_b_context.update(password)
    digest_b_context.update(salt_bytes)
    digest_b_context.update(password)
    digest_b = digest_b_context.digest()

    digest_a_context = hashlib.sha512()
    digest_a_context.update(password)
    digest_a_context.update(salt_bytes)
    remaining = password_length
    while remaining > len(digest_b):
        digest_a_context.update(digest_b)
        remaining -= len(digest_b)
    digest_a_context.update(digest_b[:remaining])
    remaining = password_length
    while remaining:
        digest_a_context.update(digest_b if remaining & 1 else password)
        remaining >>= 1
    digest = digest_a_context.digest()

    digest_p_context = hashlib.sha512()
    for _ in range(password_length):
        digest_p_context.update(password)
    digest_p = digest_p_context.digest()
    p_bytes = (digest_p * ((password_length + len(digest_p) - 1) // len(digest_p)))[:password_length]

    digest_s_context = hashlib.sha512()
    for _ in range(16 + digest[0]):
        digest_s_context.update(salt_bytes)
    digest_s = digest_s_context.digest()
    s_bytes = (digest_s * ((salt_length + len(digest_s) - 1) // len(digest_s)))[:salt_length]

    for round_index in range(5000):
        round_context = hashlib.sha512()
        round_context.update(p_bytes if round_index & 1 else digest)
        if round_index % 3:
            round_context.update(s_bytes)
        if round_index % 7:
            round_context.update(p_bytes)
        round_context.update(digest if round_index & 1 else p_bytes)
        digest = round_context.digest()

    def crypt64(byte2, byte1, byte0, count):
        value = (byte2 << 16) | (byte1 << 8) | byte0
        encoded = []
        for _ in range(count):
            encoded.append(SHA512_CRYPT_ALPHABET[value & 0x3f])
            value >>= 6
        return ''.join(encoded)

    encoded_digest = ''.join((
        crypt64(digest[0], digest[21], digest[42], 4),
        crypt64(digest[22], digest[43], digest[1], 4),
        crypt64(digest[44], digest[2], digest[23], 4),
        crypt64(digest[3], digest[24], digest[45], 4),
        crypt64(digest[25], digest[46], digest[4], 4),
        crypt64(digest[47], digest[5], digest[26], 4),
        crypt64(digest[6], digest[27], digest[48], 4),
        crypt64(digest[28], digest[49], digest[7], 4),
        crypt64(digest[50], digest[8], digest[29], 4),
        crypt64(digest[9], digest[30], digest[51], 4),
        crypt64(digest[31], digest[52], digest[10], 4),
        crypt64(digest[53], digest[11], digest[32], 4),
        crypt64(digest[12], digest[33], digest[54], 4),
        crypt64(digest[34], digest[55], digest[13], 4),
        crypt64(digest[56], digest[14], digest[35], 4),
        crypt64(digest[15], digest[36], digest[57], 4),
        crypt64(digest[37], digest[58], digest[16], 4),
        crypt64(digest[59], digest[17], digest[38], 4),
        crypt64(digest[18], digest[39], digest[60], 4),
        crypt64(digest[40], digest[61], digest[19], 4),
        crypt64(digest[62], digest[20], digest[41], 4),
        crypt64(0, 0, digest[63], 2),
    ))
    return f'$6${salt}${encoded_digest}'


def is_sha512_crypt_hash(value):
    parts = value.split('$')
    if len(parts) != 4 or parts[0] or parts[1] != '6':
        return False
    salt, encoded_digest = parts[2], parts[3]
    return (
        1 <= len(salt) <= SHA512_CRYPT_SALT_LENGTH
        and len(encoded_digest) == 86
        and all(char in SHA512_CRYPT_ALPHABET for char in salt + encoded_digest)
    )


def generate_unknown_password_hash():
    password = secrets.token_bytes(UNKNOWN_PASSWORD_BYTES)
    salt = ''.join(secrets.choice(SHA512_CRYPT_ALPHABET) for _ in range(SHA512_CRYPT_SALT_LENGTH))
    return sha512_crypt(password, salt)


def render_user_data(public_key, password_hash):
    return USER_DATA_TEMPLATE.replace('__GUEST_PUBLIC_KEY__', public_key).replace(
        '__ALPINE_PASSWORD_HASH__', password_hash
    )


def alpine_password_hash_from_text(text):
    for line in text.splitlines():
        if line.startswith(HASHED_PASSWD_PREFIX):
            candidate = line[len(HASHED_PASSWD_PREFIX):].strip()
            if is_sha512_crypt_hash(candidate):
                return candidate
    return None


def existing_alpine_password_hash(user_data_path):
    if not user_data_path.is_file():
        return None
    return alpine_password_hash_from_text(user_data_path.read_text(encoding='utf-8', errors='replace'))


class ProvisionError(RuntimeError):
    pass


def default_runner(argv, cwd=None):
    options = {}
    if os.name == 'nt' and hasattr(subprocess, 'CREATE_NO_WINDOW'):
        options['creationflags'] = subprocess.CREATE_NO_WINDOW
    try:
        return subprocess.run(
            [str(part) for part in argv],
            cwd=None if cwd is None else str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
            **options,
        )
    except FileNotFoundError as exc:
        raise ProvisionError(f'Executable not found: {argv[0]}') from exc
    except subprocess.TimeoutExpired as exc:
        raise ProvisionError(f'Command timed out: {argv[0]}') from exc
    except OSError as exc:
        raise ProvisionError(f'Could not execute {argv[0]}: {exc}') from exc


def run_checked(runner, argv, cwd=None, purpose=None):
    label = purpose or str(argv[0])
    result = runner(argv, cwd=cwd)
    if result.returncode:
        detail = (result.stderr or result.stdout or '').strip()
        raise ProvisionError(f'{label} failed' + (f': {detail}' if detail else ''))
    return result


def sha512_file(path):
    digest = hashlib.sha512()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_if_changed(path, content):
    data = content.encode('utf-8') if isinstance(content, str) else content
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def move_no_replace(source, target):
    if target.exists():
        raise ProvisionError(f'Refusing to replace existing file: {target}')
    try:
        os.link(source, target)
    except FileExistsError as exc:
        raise ProvisionError(f'Refusing to replace existing file: {target}') from exc
    except OSError:
        try:
            with open(source, 'rb') as inp, open(target, 'xb') as out:
                shutil.copyfileobj(inp, out, 1024 * 1024)
        except FileExistsError as exc:
            raise ProvisionError(f'Refusing to replace existing file: {target}') from exc
    source.unlink()


def find_executable(*names):
    for name in names:
        if not name:
            continue
        candidate = Path(name)
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(name)
        if found:
            return found
    return None


def first_line(text):
    lines = (text or '').splitlines()
    return lines[0] if lines else ''


def parse_img_info(output, description):
    try:
        info = json.loads(output)
    except json.JSONDecodeError as exc:
        raise ProvisionError(f'Could not parse qemu-img info for {description}.') from exc
    if info.get('format') != 'qcow2':
        raise ProvisionError(f'{description} is not a QCOW2 image.')
    if info.get('backing-filename') or info.get('backing-file'):
        raise ProvisionError(f'{description} has a backing-file dependency, which is not allowed.')
    return info


def expected_sha512_for(image, explicit=None):
    if explicit:
        value = explicit.strip().lower()
    else:
        sidecar = Path(str(image) + '.sha512')
        if not sidecar.is_file():
            raise ProvisionError(
                f'A SHA512 checksum is required for the Alpine cloud image. Provide --alpine-sha512 '
                f'or place it next to the image as {sidecar.name}.'
            )
        value = ''
        for line in sidecar.read_text(encoding='utf-8', errors='replace').splitlines():
            for token in line.replace('*', ' ').split():
                if len(token) == 128 and all(char in '0123456789abcdefABCDEF' for char in token):
                    value = token.lower()
                    break
            if value:
                break
    if len(value) != 128 or not all(char in '0123456789abcdef' for char in value):
        raise ProvisionError('The Alpine cloud image SHA512 checksum is missing or invalid.')
    return value


def nearest_existing_path(path):
    current = path
    while not current.exists() and current != current.parent:
        current = current.parent
    return current


def qmp_call(stream, command):
    stream.write(json.dumps({'execute': command}) + '\n')
    stream.flush()
    while True:
        line = stream.readline()
        if not line:
            raise ProvisionError('The QEMU monitor closed its connection.')
        response = json.loads(line)
        if 'return' in response:
            return response['return']
        if 'error' in response:
            raise ProvisionError(response['error'].get('desc', 'QEMU monitor command failed.'))


def probe_qmp(port=QMP_PORT, timeout=1.0):
    try:
        sock = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    except (ConnectionRefusedError, TimeoutError, OSError):
        return None
    try:
        with sock:
            sock.settimeout(timeout)
            stream = sock.makefile('rw', encoding='utf-8', newline='\n')
            greeting = json.loads(stream.readline() or '{}')
            if 'QMP' not in greeting:
                raise ProvisionError(f'Loopback TCP port {port} is in use by a non-QMP service.')
            qmp_call(stream, 'qmp_capabilities')
            name = qmp_call(stream, 'query-name').get('name')
            status = qmp_call(stream, 'query-status')
            return {'name': name, 'running': bool(status.get('running'))}
    except (TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ProvisionError(f'Loopback QMP port {port} did not complete the QMP handshake: {exc}') from exc


class Provisioner:
    def __init__(
        self,
        runtime_root,
        qemu_dir,
        alpine_image,
        *,
        runner=None,
        dry_run=False,
        alpine_sha512=None,
        xorriso=None,
        ssh_keygen=None,
        port_checker=None,
        min_free_bytes=MIN_FREE_BYTES,
    ):
        self.runtime_root = Path(runtime_root).expanduser().resolve()
        self.qemu_dir = Path(qemu_dir).expanduser().resolve()
        self.alpine_image = Path(alpine_image).expanduser().resolve()
        self.runner = runner or default_runner
        self.dry_run = dry_run
        self.alpine_sha512 = alpine_sha512
        self.xorriso = xorriso
        self.ssh_keygen = ssh_keygen
        self.port_checker = port_checker
        self.min_free_bytes = min_free_bytes

    def result(self, mode, changed=False, actions=None, warnings=None, facts=None):
        return {
            'ok': True,
            'changed': bool(changed),
            'failed': False,
            'mode': mode,
            'dry_run': bool(self.dry_run),
            'actions': actions or [],
            'warnings': warnings or [],
            'facts': facts or {},
        }

    def validate_inputs(self):
        errors = []
        facts = {}
        if sys.version_info < (3, 11):
            errors.append('Python 3.11 or newer is required.')

        qemu_system = self.qemu_dir / 'qemu-system-x86_64.exe'
        qemu_img = self.qemu_dir / 'qemu-img.exe'
        qemu_files_ready = True
        if not self.qemu_dir.is_dir():
            errors.append(
                f'QEMU directory not found: {self.qemu_dir} '
                '(expected qemu-system-x86_64.exe and qemu-img.exe with their DLLs)'
            )
            qemu_files_ready = False
        else:
            for exe in (qemu_system, qemu_img):
                if not exe.is_file():
                    errors.append(f'Required QEMU executable missing: {exe}')
                    qemu_files_ready = False

        if qemu_files_ready:
            try:
                result = run_checked(self.runner, [qemu_system, '--version'], purpose='qemu-system-x86_64.exe --version')
                facts['qemu_system_version'] = first_line(result.stdout)
            except ProvisionError as exc:
                errors.append(str(exc))
            try:
                result = run_checked(self.runner, [qemu_img, '--version'], purpose='qemu-img.exe --version')
                facts['qemu_img_version'] = first_line(result.stdout)
            except ProvisionError as exc:
                errors.append(str(exc))

        image_ready = self.alpine_image.is_file()
        if not image_ready:
            errors.append(f'Alpine cloud image not found: {self.alpine_image}')
        try:
            expected = expected_sha512_for(self.alpine_image, self.alpine_sha512)
            facts['alpine_sha512'] = expected
        except ProvisionError as exc:
            errors.append(str(exc))
            expected = None

        if image_ready and expected:
            actual = sha512_file(self.alpine_image)
            facts['alpine_sha512'] = actual
            if actual != expected:
                errors.append(
                    f'SHA512 mismatch for Alpine cloud image {self.alpine_image}: expected {expected}, got {actual}.'
                )

        if image_ready and qemu_img.is_file():
            try:
                result = run_checked(
                    self.runner,
                    [qemu_img, 'info', '--force-share', '--output=json', self.alpine_image],
                    purpose='qemu-img inspection of the Alpine cloud image',
                )
                facts['alpine_image'] = parse_img_info(result.stdout, 'The Alpine cloud image')
            except ProvisionError as exc:
                errors.append(str(exc))

        xorriso = self.xorriso or find_executable('xorriso.exe', 'xorriso')
        if not xorriso:
            errors.append('xorriso is required on PATH, or pass --xorriso with an explicit executable path.')
        else:
            try:
                result = run_checked(self.runner, [xorriso, '-version'], purpose='xorriso -version')
                facts['xorriso'] = xorriso
                facts['xorriso_version'] = first_line(result.stdout or result.stderr)
            except ProvisionError as exc:
                errors.append(str(exc))

        ssh_keygen = self.ssh_keygen or find_executable('ssh-keygen.exe', 'ssh-keygen')
        if not ssh_keygen:
            errors.append('ssh-keygen is required on PATH, or pass --ssh-keygen with an explicit executable path.')
        elif self.ssh_keygen and not find_executable(ssh_keygen):
            errors.append(f'ssh-keygen executable not found: {ssh_keygen}')
        else:
            facts['ssh_keygen'] = ssh_keygen

        ssh_client = find_executable('ssh.exe', 'ssh')
        if not ssh_client:
            errors.append('The Windows OpenSSH client ssh.exe or ssh is required on PATH.')
        else:
            facts['ssh_client'] = ssh_client

        free_path = nearest_existing_path(self.runtime_root)
        try:
            free_bytes = shutil.disk_usage(free_path).free
            facts['free_bytes'] = free_bytes
            if free_bytes < self.min_free_bytes:
                errors.append(
                    f'At least {self.min_free_bytes} bytes of free disk space are required below {self.runtime_root}; '
                    f'only {free_bytes} bytes are available.'
                )
        except OSError as exc:
            errors.append(f'Could not check free disk space for {self.runtime_root}: {exc}')

        if errors:
            raise ProvisionError('Missing or invalid provisioning prerequisites:\n- ' + '\n- '.join(errors))
        return facts

    def check_loopback_ports(self):
        if self.port_checker is not None:
            return self.port_checker()
        qmp = probe_qmp()
        if qmp and qmp.get('name') != INSTANCE:
            raise ProvisionError(
                f'Loopback QMP port {QMP_PORT} belongs to {qmp.get("name")!r}, not {INSTANCE!r}.'
            )
        if qmp:
            return {'state': 'running' if qmp.get('running') else 'present', 'qmp': qmp}
        try:
            with socket.create_connection(('127.0.0.1', SSH_PORT), timeout=0.5):
                raise ProvisionError(
                    f'Loopback SSH forwarding port {SSH_PORT} is in use while QMP port {QMP_PORT} is not the correct guest.'
                )
        except (ConnectionRefusedError, TimeoutError, OSError):
            pass
        return {'state': 'free'}

    def preflight(self):
        facts = self.validate_inputs()
        facts['ports'] = self.check_loopback_ports()
        return self.result('preflight', facts=facts)

    def planned_actions(self):
        actions = []
        target_qemu = self.runtime_root / 'qemu'
        if not (target_qemu / 'qemu-system-x86_64.exe').exists() or not (target_qemu / 'qemu-img.exe').exists():
            actions.append('copy QEMU distribution without overwriting existing files')
        if not (self.runtime_root / GUEST_KEY).exists():
            if (self.runtime_root / DISK).exists():
                actions.append('fail because the disk exists but its authorized key is missing')
            else:
                actions.append('generate a new ed25519 guest key')
        if not (self.runtime_root / SEED).exists():
            actions.append('generate the NoCloud seed ISO')
        else:
            actions.append('compare a freshly generated NoCloud seed without replacing the existing ISO')
        if not (self.runtime_root / DISK).exists():
            actions.append('convert the verified Alpine image into the persistent disk exactly once')
        else:
            actions.append('validate the existing persistent disk without modifying it')
        actions.append('write provisioning manifest evidence')
        return actions

    def provision(self):
        facts = self.validate_inputs()
        facts['ports'] = self.check_loopback_ports()
        if self.dry_run:
            return self.result('provision', changed=False, actions=self.planned_actions(), facts=facts)

        changed = False
        actions = []
        warnings = []
        self.runtime_root.mkdir(parents=True, exist_ok=True)
        (self.runtime_root / 'provision-work' / 'seed').mkdir(parents=True, exist_ok=True)

        if self.copy_qemu():
            changed = True
            actions.append('copied missing QEMU distribution files')
        self.validate_staged_qemu()

        if self.ensure_key():
            changed = True
            actions.append('generated or repaired guest SSH public-key material')

        seed_changed, seed_warning = self.build_seed()
        changed = changed or seed_changed
        if seed_changed:
            actions.append('created NoCloud seed ISO')
        if seed_warning:
            warnings.append(seed_warning)

        if self.ensure_disk():
            changed = True
            actions.append('created persistent guest disk from the verified Alpine image')
        else:
            actions.append('validated existing persistent guest disk without replacing it')

        if self.write_manifest(facts):
            changed = True
            actions.append('updated provisioning manifest')

        return self.result('provision', changed=changed, actions=actions, warnings=warnings, facts=facts)

    def verify(self):
        facts = self.validate_inputs()
        errors = []
        root = self.runtime_root
        required = [root / DISK, root / SEED, root / GUEST_KEY, root / GUEST_KEY_PUB,
                    root / 'qemu' / 'qemu-system-x86_64.exe', root / 'qemu' / 'qemu-img.exe']
        for path in required:
            if not path.is_file():
                errors.append(f'Required runtime file missing: {path}')
        if not errors:
            try:
                self.validate_staged_qemu()
            except ProvisionError as exc:
                errors.append(str(exc))
            try:
                self.validate_key_material()
            except ProvisionError as exc:
                errors.append(str(exc))
            try:
                self.validate_disk(root / DISK, check=True)
            except ProvisionError as exc:
                errors.append(str(exc))
        if errors:
            raise ProvisionError('Runtime verification failed:\n- ' + '\n- '.join(errors))
        facts['ports'] = self.check_loopback_ports()
        return self.result('verify', facts=facts)

    def copy_qemu(self):
        source = self.qemu_dir
        target = self.runtime_root / 'qemu'
        changed = False
        for src in sorted(source.rglob('*')):
            relative = src.relative_to(source)
            dst = target / relative
            if src.is_dir():
                dst.mkdir(parents=True, exist_ok=True)
                continue
            if not src.is_file():
                continue
            if dst.exists():
                try:
                    if os.path.samefile(src, dst):
                        continue
                except OSError:
                    pass
                if sha512_file(src) != sha512_file(dst):
                    raise ProvisionError(
                        f'Existing QEMU file differs from the supplied distribution: {dst}. '
                        'Refusing to overwrite it during provisioning.'
                    )
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            changed = True
        return changed

    def validate_staged_qemu(self):
        qemu_dir = self.runtime_root / 'qemu'
        for name in REQUIRED_QEMU:
            exe = qemu_dir / name
            if not exe.is_file():
                raise ProvisionError(f'Required staged QEMU executable missing: {exe}')
            run_checked(self.runner, [exe, '--version'], purpose=f'{name} --version')

    def key_executable(self):
        return self.ssh_keygen or find_executable('ssh-keygen.exe', 'ssh-keygen')

    def derive_public_key(self):
        key = self.runtime_root / GUEST_KEY
        result = run_checked(
            self.runner,
            [self.key_executable(), '-y', '-f', key],
            purpose='ssh-keygen public-key derivation',
        )
        public = (result.stdout or '').strip()
        if not public.startswith('ssh-ed25519 '):
            raise ProvisionError(f'Existing guest key is missing, corrupt, or is not ed25519: {key}')
        return public

    def validate_key_material(self):
        public = self.derive_public_key()
        pub_path = self.runtime_root / GUEST_KEY_PUB
        if not pub_path.is_file() or pub_path.read_text(encoding='utf-8').strip() != public:
            raise ProvisionError('guest-key.pub does not match guest-key.')
        return public

    def ensure_key(self):
        key = self.runtime_root / GUEST_KEY
        disk = self.runtime_root / DISK
        changed = False
        if not key.exists():
            if disk.exists():
                raise ProvisionError(
                    'Refusing to create a new key for an existing disk; the guest will not trust it. '
                    'Restore the original guest-key or perform a deliberate reset.'
                )
            run_checked(
                self.runner,
                [self.key_executable(), '-q', '-t', 'ed25519', '-N', '', '-C',
                 'mccode-bot-primary-alpine', '-f', key],
                purpose='guest SSH key generation',
            )
            if not key.is_file():
                raise ProvisionError(f'ssh-keygen did not create the guest key: {key}')
            changed = True
        public = self.derive_public_key()
        if write_if_changed(self.runtime_root / GUEST_KEY_PUB, public + '\n'):
            changed = True
        self.harden_key_acl(key)
        return changed

    def harden_key_acl(self, key):
        if os.name != 'nt':
            return
        icacls = find_executable('icacls.exe', 'icacls')
        user = os.environ.get('USERNAME') or os.environ.get('USER')
        if not icacls or not user:
            return
        run_checked(self.runner, [icacls, key, '/inheritance:r'], purpose='guest-key ACL inheritance removal')
        run_checked(self.runner, [icacls, key, '/grant:r', user + ':F'], purpose='guest-key ACL user grant')

    def extract_seed_contents(self, seed, work):
        xorriso = self.xorriso or find_executable('xorriso.exe', 'xorriso')
        extract_dir = Path(tempfile.mkdtemp(prefix='seed.extract.', dir=work))
        try:
            user_data = extract_dir / 'user-data'
            meta_data = extract_dir / 'meta-data'
            run_checked(
                self.runner,
                [xorriso, '-osirrox', 'on', '-indev', seed,
                 '-extract', '/user-data', 'user-data',
                 '-extract', '/meta-data', 'meta-data'],
                cwd=extract_dir,
                purpose='existing NoCloud seed ISO inspection',
            )
            missing = [path.name for path in (user_data, meta_data) if not path.is_file()]
            if missing:
                raise ProvisionError(
                    'Existing seed.iso is missing required NoCloud file(s): ' + ', '.join(missing)
                )
            return {'user-data': user_data.read_bytes(), 'meta-data': meta_data.read_bytes()}
        finally:
            shutil.rmtree(extract_dir, ignore_errors=True)

    def build_seed(self):
        work = self.runtime_root / 'provision-work'
        seed_dir = work / 'seed'
        seed_dir.mkdir(parents=True, exist_ok=True)
        seed = self.runtime_root / SEED
        public = (self.runtime_root / GUEST_KEY_PUB).read_text(encoding='utf-8').strip()

        existing_contents = None
        if seed.exists():
            existing_contents = self.extract_seed_contents(seed, work)
            password_hash = alpine_password_hash_from_text(
                existing_contents['user-data'].decode('utf-8', errors='replace')
            ) or generate_unknown_password_hash()
        else:
            password_hash = existing_alpine_password_hash(seed_dir / 'user-data') or generate_unknown_password_hash()

        user_data = render_user_data(public, password_hash)
        write_if_changed(seed_dir / 'meta-data', META_DATA)
        write_if_changed(seed_dir / 'user-data', user_data)

        fd, temp_name = tempfile.mkstemp(prefix='seed.iso.', suffix='.tmp', dir=work)
        os.close(fd)
        temp_seed = Path(temp_name)
        temp_seed.unlink()
        try:
            run_checked(
                self.runner,
                [self.xorriso or find_executable('xorriso.exe', 'xorriso'), '-as', 'mkisofs', '-quiet',
                 '-R', '-J', '-V', 'CIDATA', '-o', temp_seed, 'user-data', 'meta-data'],
                cwd=seed_dir,
                purpose='NoCloud seed ISO generation',
            )
            if not temp_seed.is_file():
                raise ProvisionError('xorriso did not create the temporary NoCloud seed ISO.')
            if not seed.exists():
                move_no_replace(temp_seed, seed)
                return True, None
            warning = None
            if existing_contents is not None and (
                existing_contents['user-data'] != user_data.encode('utf-8')
                or existing_contents['meta-data'] != META_DATA.encode('utf-8')
            ):
                warning = 'Existing seed.iso differs from the generated NoCloud seed; leaving it unchanged.'
            return False, warning
        finally:
            if temp_seed.exists():
                temp_seed.unlink()

    def validate_disk(self, disk, *, check):
        qemu_img = self.runtime_root / 'qemu' / 'qemu-img.exe'
        result = run_checked(
            self.runner,
            [qemu_img, 'info', '--force-share', '--output=json', disk],
            purpose='persistent disk inspection',
        )
        info = parse_img_info(result.stdout, 'The persistent guest disk')
        if check:
            run_checked(self.runner, [qemu_img, 'check', disk], purpose='persistent disk health check')
        return info

    def ensure_disk(self):
        disk = self.runtime_root / DISK
        qemu_img = self.runtime_root / 'qemu' / 'qemu-img.exe'
        if disk.exists():
            self.validate_disk(disk, check=True)
            return False

        temp_disk = self.runtime_root / f'{DISK}.new-{os.getpid()}-{uuid.uuid4().hex}'
        try:
            run_checked(
                self.runner,
                [qemu_img, 'convert', '-O', 'qcow2', self.alpine_image, temp_disk],
                purpose='persistent disk conversion',
            )
            run_checked(self.runner, [qemu_img, 'resize', temp_disk, '8G'], purpose='initial persistent disk expansion')
            run_checked(self.runner, [qemu_img, 'check', temp_disk], purpose='new persistent disk health check')
            result = run_checked(
                self.runner,
                [qemu_img, 'info', '--force-share', '--output=json', temp_disk],
                purpose='new persistent disk inspection',
            )
            parse_img_info(result.stdout, 'The new persistent guest disk')
            move_no_replace(temp_disk, disk)
            return True
        finally:
            if temp_disk.exists():
                temp_disk.unlink()

    def write_manifest(self, facts):
        values = {
            'INSTANCE': INSTANCE,
            'QMP_PORT': str(QMP_PORT),
            'SSH_PORT': str(SSH_PORT),
            'DISK_FILE': DISK,
            'SEED_FILE': SEED,
            'GUEST_USER': 'alpine',
            'GUEST_WORKSPACE': '/home/alpine/workspace',
            'ALPINE_IMAGE_FILE': self.alpine_image.name,
            'ALPINE_IMAGE_SOURCE': 'local-file',
            'ALPINE_IMAGE_SHA512': facts.get('alpine_sha512', 'unverified'),
            'ALPINE_SIGNATURE_VERIFICATION': 'not-provided',
            'BOOT_METHOD_VERIFICATION': 'not-run-qemu-start-disabled',
            'QEMU_SYSTEM_VERSION': facts.get('qemu_system_version', 'unknown'),
            'QEMU_IMG_VERSION': facts.get('qemu_img_version', 'unknown'),
            'XORRISO_VERSION': facts.get('xorriso_version', 'unknown'),
        }
        content = ''.join(f'{key}={shlex.quote(value)}\n' for key, value in values.items())
        return write_if_changed(self.runtime_root / 'provision-work' / 'manifest.env', content)


def build_parser():
    parser = argparse.ArgumentParser(
        description='Provision the loopback-only Alpine QEMU guest without replacing existing guest state.'
    )
    parser.add_argument('mode', choices=('preflight', 'provision', 'verify', 'reset'))
    parser.add_argument('--runtime-root', required=True, type=Path)
    parser.add_argument('--qemu-dir', required=True, type=Path,
                        help='local Windows QEMU bin directory containing qemu-system-x86_64.exe, qemu-img.exe, and DLLs')
    parser.add_argument('--alpine-image', required=True, type=Path,
                        help='local pinned Alpine cloudinit QCOW2 image')
    parser.add_argument('--alpine-sha512', help='expected SHA512 for the Alpine image; otherwise <image>.sha512 is required')
    parser.add_argument('--xorriso', help='xorriso executable path or command name')
    parser.add_argument('--ssh-keygen', help='ssh-keygen executable path or command name')
    parser.add_argument('--dry-run', action='store_true', help='print planned actions without writing')
    parser.add_argument('--i-understand-this-replaces-the-guest-disk', action='store_true')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.mode == 'reset':
            raise ProvisionError(
                'reset is intentionally not part of normal provisioning. This implementation does not perform destructive resets; '
                'use a separate operator-controlled backup and reset procedure.'
            )
        provisioner = Provisioner(
            runtime_root=args.runtime_root,
            qemu_dir=args.qemu_dir,
            alpine_image=args.alpine_image,
            dry_run=args.dry_run,
            alpine_sha512=args.alpine_sha512,
            xorriso=args.xorriso,
            ssh_keygen=args.ssh_keygen,
        )
        if args.mode == 'preflight':
            result = provisioner.preflight()
        elif args.mode == 'provision':
            result = provisioner.provision()
        else:
            result = provisioner.verify()
    except ProvisionError as exc:
        payload = {
            'ok': False,
            'changed': False,
            'failed': True,
            'mode': args.mode,
            'dry_run': bool(args.dry_run),
            'error': str(exc),
        }
        print(json.dumps(payload, indent=2, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
