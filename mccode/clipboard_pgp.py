"""Local OpenPGP operations for the native clipboard dialog."""

import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


MAX_BYTES = 2 * 1024 * 1024
FINGERPRINT = re.compile(r'(?:[0-9A-F]{40}|[0-9A-F]{64})')
MESSAGE_BEGIN = '-----BEGIN PGP MESSAGE-----'
MESSAGE_END = '-----END PGP MESSAGE-----'
PUBLIC_BEGIN = b'-----BEGIN PGP PUBLIC KEY BLOCK-----'
PUBLIC_END = b'-----END PGP PUBLIC KEY BLOCK-----'


def classify(text):
    trimmed = text.lstrip('\ufeff').strip()
    if not trimmed:
        return 'empty'
    if trimmed.startswith(MESSAGE_BEGIN):
        if not trimmed.endswith(MESSAGE_END) or trimmed.count(MESSAGE_BEGIN) != 1:
            raise ValueError('The clipboard does not contain one complete OpenPGP message.')
        return 'decrypt'
    if trimmed.startswith('-----BEGIN PGP SIGNED MESSAGE-----'):
        if not trimmed.endswith('-----END PGP SIGNATURE-----'):
            raise ValueError('Paste a complete signed message.')
        return 'verify'
    if trimmed.startswith('-----BEGIN PGP '):
        raise ValueError('Copy an encrypted OpenPGP message or ordinary text.')
    return 'encrypt'


def _local_pgp_root():
    local = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
    return local / 'McCode'


def _gpg_executable():
    if os.name == 'nt':
        engine = _local_pgp_root() / 'GnuPG' / 'bin' / 'gpg.exe'
        if engine.is_file():
            return str(engine)
        engine = _local_pgp_root().parent / 'Programs/GnuPG/bin/gpg.exe'
        if engine.is_file():
            return str(engine)
    for variable in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)'):
        if prefix := os.environ.get(variable):
            executable = Path(prefix) / 'GnuPG' / 'bin' / 'gpg.exe'
            if executable.is_file():
                return str(executable)
    executable = shutil.which('gpg')
    if executable:
        return executable
    raise RuntimeError('GnuPG is required. Install Gpg4win to use Clipboard OpenPGP.')


def _keyring_home():
    # The app's private keys stay on this Windows account even when its workspace is shared.
    home = _local_pgp_root() / 'OpenPGP'
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    return home


def _gpg(args, payload=b'', home=None):
    command = [_gpg_executable(), '--no-options', '--batch', '--no-tty',
               '--no-auto-key-retrieve', '--no-auto-key-locate', '--status-fd', '2',
               '--homedir', str(_keyring_home() if home is None else home)]
    try:
        return subprocess.run(command + args, input=payload, capture_output=True,
                              timeout=120, check=False,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        raise RuntimeError('GnuPG timed out. Check for an open passphrase prompt.') from None
    except OSError:
        raise RuntimeError('McCode could not start GnuPG.') from None


def _fingerprints(result):
    records = []
    primary = None
    for line in result.stdout.decode('utf-8', errors='replace').splitlines():
        fields = line.split(':')
        if len(fields) < 10:
            continue
        if fields[0] in ('pub', 'sec'):
            primary = (fields[0], fields[1], fields[11] if len(fields) > 11 else '')
        elif fields[0] in ('sub', 'ssb'):
            primary = None
        elif fields[0] == 'fpr' and primary is not None:
            if FINGERPRINT.fullmatch(fields[9]):
                records.append((*primary, fields[9]))
            primary = None
    return records


def recipients():
    result = _gpg(['--with-colons', '--list-keys'])
    if result.returncode:
        raise RuntimeError('McCode could not read its public keyring.')
    return [fingerprint for kind, validity, capabilities, fingerprint in _fingerprints(result)
            if kind == 'pub' and validity not in ('d', 'e', 'r', 'i')
            and 'E' in capabilities and 'D' not in capabilities]


def key_choices():
    """Build display labels separately from the fingerprints passed to GnuPG."""
    secret = _gpg(['--with-colons', '--list-secret-keys'])
    public = _gpg(['--with-colons', '--list-keys'])
    if secret.returncode or public.returncode:
        raise RuntimeError('Could not read the McCode keyring.')
    decrypt = set(_decrypt_keys(secret))
    signing = set()
    primary = None
    for line in secret.stdout.decode('utf-8', errors='replace').splitlines():
        fields = line.split(':')
        if fields[0] == 'sec':
            primary = ''
        if fields[0] == 'fpr' and primary == '':
            primary = fields[9]
        if (fields[0] in ('sec', 'ssb') and len(fields) > 14 and 's' in fields[11]
                and fields[14] not in ('', '#') and fields[1] not in ('d', 'e', 'r', 'i')):
            if primary:
                signing.add(primary)
            else:
                # Primary fingerprint follows the sec record.
                primary = None
        elif fields[0] == 'fpr' and primary is None:
            primary = fields[9]
            signing.add(primary)
    labels = {}
    primary = None
    for line in public.stdout.decode('utf-8', errors='replace').splitlines():
        fields = line.split(':')
        if fields[0] == 'pub':
            primary = ''
        elif fields[0] == 'fpr' and primary == '':
            primary = fields[9]
        elif fields[0] == 'uid' and primary and fields[1] not in ('r', 'i', 'e'):
            labels.setdefault(primary, fields[9].replace(r'\x3a', ':'))
    choices = dict(sign=[], own=[], recipients=[], decrypt=[])
    for _, validity, caps, key in _fingerprints(public):
        item = (labels.get(key, 'OpenPGP') + '  ·  ' + key[-16:], key)
        if key in decrypt:
            choices['decrypt'].append(item)
        if validity in ('d', 'e', 'r', 'i') or 'D' in caps:
            continue
        if key in signing and 'S' in caps:
            choices['sign'].append(item)
        if 'E' in caps:
            choices['recipients'].append(item)
            if key in decrypt:
                choices['own'].append(item)
    return choices


def private_keys():
    result = _gpg(['--with-colons', '--list-secret-keys'])
    if result.returncode:
        raise RuntimeError('McCode could not read its private keyring.')
    return _decrypt_keys(result)


def _decrypt_keys(result):
    keys = []
    primary = ''
    primary_fingerprint = False
    can_decrypt = False
    for line in result.stdout.decode('utf-8', errors='replace').splitlines():
        fields = line.split(':')
        kind = fields[0]
        if kind == 'sec':
            if primary and can_decrypt:
                keys.append(primary)
            primary, primary_fingerprint, can_decrypt = '', True, False
        if kind in ('sec', 'ssb') and len(fields) > 14:
            # A '#' is only a stub. Expired encryption keys can still decrypt old messages.
            can_decrypt |= 'e' in fields[11] and bool(fields[14]) and fields[14] != '#'
        if kind == 'fpr' and primary_fingerprint and len(fields) > 9:
            primary = fields[9] if FINGERPRINT.fullmatch(fields[9]) else ''
            primary_fingerprint = False
    if primary and can_decrypt:
        keys.append(primary)
    return keys


def _encrypt(payload, fingerprint, home=None):
    result = _gpg(['--trust-model', 'always', '--armor', '--recipient', fingerprint,
                   '--output', '-', '--encrypt'], payload, home)
    if result.returncode or not result.stdout.startswith(MESSAGE_BEGIN.encode('ascii')):
        raise RuntimeError('GnuPG could not encrypt with that public key. Check its fingerprint and expiration.')
    return result.stdout.decode('ascii').replace('\r\n', '\n')


def process(text, fingerprint='', public_key=None, private_key=''):
    operation = classify(text)
    payload = text.encode('utf-8')
    if operation == 'empty' or len(payload) > MAX_BYTES:
        raise ValueError('Copy text of up to 2 MiB to the clipboard.')
    if operation == 'encrypt':
        if public_key is None:
            if not FINGERPRINT.fullmatch(fingerprint):
                raise ValueError('Choose a public key or enter its full fingerprint.')
            return _encrypt(payload, fingerprint)
        with TemporaryDirectory(prefix='mccode-pgp-public-') as directory:
            home = Path(directory)
            result = _gpg(['--with-colons', '--import-options', 'show-only',
                           '--dry-run', '--import'], public_key, home)
            records = _fingerprints(result)
            if (result.returncode or len(records) != 1 or records[0][0] != 'pub'
                    or records[0][3] != fingerprint):
                raise ValueError('The attachment must contain the confirmed public key.')
            if _gpg(['--import'], public_key, home).returncode:
                raise RuntimeError('GnuPG could not load the attached public key.')
            try:
                return _encrypt(payload, fingerprint, home)
            finally:
                _stop_temporary_agent(home)
    return decrypt_verify(text, private_key)[0]


def compose(text, recipients=(), signer='', password=False):
    payload = text.encode('utf-8')
    if classify(text) != 'encrypt' or len(payload) > MAX_BYTES:
        raise ValueError('Enter up to 2 MiB of plain text.')
    if not (recipients or signer or password):
        raise ValueError('Choose a recipient, a password or a signing key.')
    args = ['--armor', '--output', '-', '--trust-model', 'always', '--no-symkey-cache']
    for key in dict.fromkeys(recipients):
        if not FINGERPRINT.fullmatch(key):
            raise ValueError('Choose a recipient key.')
        args.extend(['--recipient', key])
    if signer:
        if not FINGERPRINT.fullmatch(signer):
            raise ValueError('Choose a signing key.')
        args.extend(['--local-user', signer, '--sign' if recipients or password else '--clearsign'])
    if password:
        args.append('--symmetric')
    if recipients:
        args.append('--encrypt')
    result = _gpg(args, payload)
    if result.returncode or not result.stdout.startswith(b'-----BEGIN PGP '):
        raise RuntimeError('GnuPG could not complete the operation. Check your keys and any passphrase prompt.')
    return result.stdout.decode('utf-8').replace('\r\n', '\n')


def decrypt_verify(text, private_key=''):
    operation = classify(text)
    payload = text.lstrip('\ufeff').encode('utf-8')
    if operation not in ('decrypt', 'verify') or len(payload) > MAX_BYTES * 2:
        raise ValueError('Enter a complete encrypted or signed message (up to 4 MiB).')
    options = []
    if private_key and operation == 'decrypt':
        if not FINGERPRINT.fullmatch(private_key):
            raise ValueError('Choose a valid private key fingerprint.')
        options = ['--try-secret-key', private_key]
    result = _gpg(options + ['--no-symkey-cache', '--max-output', str(MAX_BYTES),
                             '--output', '-', '--decrypt'], payload.strip())
    records = [line.split() for line in result.stderr.splitlines()
               if line.startswith(b'[GNUPG:] ')]
    status = {fields[1] for fields in records if len(fields) >= 2}
    if b'NO_SECKEY' in status and b'DECRYPTION_OKAY' not in status:
        raise RuntimeError('Import the matching private key with Import key file, then decrypt again.')
    if status & {b'BADSIG', b'REVKEYSIG', b'EXPKEYSIG', b'EXPSIG', b'BADMDC', b'ERRMDC', b'DECRYPTION_FAILED'}:
        raise RuntimeError('GnuPG rejected the signature or message integrity. No text was released.')
    missing_signer = b'NO_PUBKEY' in status and operation == 'decrypt'
    if (result.returncode and not missing_signer) or (operation == 'verify' and b'VALIDSIG' not in status):
        raise RuntimeError('Could not decrypt or verify. Check the passphrase, message and signer’s public key.')
    if operation == 'decrypt':
        if b'DECRYPTION_OKAY' not in status:
            raise RuntimeError('GnuPG could not decrypt this message.')
        if private_key and not any(len(fields) >= 4 and fields[1] == b'DECRYPTION_KEY'
                                   and fields[3] == private_key.encode('ascii') for fields in records):
            raise RuntimeError('Choose the matching private key or use automatic matching.')
    signatures = [fields[2].decode('ascii') for fields in records
                  if len(fields) >= 3 and fields[1] == b'VALIDSIG']
    if missing_signer:
        notice = 'Decrypted. Signature unverified because the signer’s public key is missing.'
    elif signatures:
        notice = 'Valid signature · verify the signing fingerprint: ' + ', '.join(signatures)
    else:
        notice = 'Decrypted · unsigned message.'
    try:
        text = result.stdout.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('The decrypted message is not UTF-8 clipboard text.') from None
    if '\x00' in text:
        raise ValueError('The decrypted message contains binary data.')
    return text, notice


def _stop_temporary_agent(home):
    gpgconf = Path(_gpg_executable()).with_name('gpgconf.exe' if os.name == 'nt' else 'gpgconf')
    if gpgconf.is_file():
        subprocess.run([str(gpgconf), '--homedir', str(home), '--kill', 'gpg-agent'],
                       capture_output=True, check=False, timeout=10,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def public_attachment(path):
    with open(path, 'rb') as handle:
        data = handle.read(MAX_BYTES + 1)
    payload = data.strip()
    if (len(data) > MAX_BYTES or not payload.startswith(PUBLIC_BEGIN) or not payload.endswith(PUBLIC_END)
            or payload.count(b'-----BEGIN PGP ') != 1):
        raise ValueError('Choose one armored OpenPGP public key file of up to 2 MiB.')
    with TemporaryDirectory(prefix='mccode-pgp-inspect-') as directory:
        home = Path(directory)
        try:
            result = _gpg(['--with-colons', '--import-options', 'show-only',
                           '--dry-run', '--import'], payload, home)
        finally:
            _stop_temporary_agent(home)
    records = _fingerprints(result)
    if result.returncode or len(records) != 1 or records[0][0] != 'pub':
        raise ValueError('Choose a file containing exactly one OpenPGP public key.')
    return records[0][3], payload


def import_private_key(path):
    import_file(path, private_only=True)
    return private_keys()


def import_file(path, private_only=False):
    with open(path, 'rb') as handle:
        payload = handle.read(MAX_BYTES + 1)
    return import_key(payload, private_only)


def import_key(payload, private_only=False):
    if not payload or len(payload) > MAX_BYTES:
        raise ValueError('Choose an OpenPGP key file of up to 2 MiB.')
    payload = payload.removeprefix(b'\xef\xbb\xbf')
    with TemporaryDirectory(prefix='mccode-pgp-inspect-') as directory:
        home = Path(directory)
        try:
            preview = _gpg(['--with-colons', '--import-options', 'show-only',
                            '--dry-run', '--import'], payload, home)
        finally:
            _stop_temporary_agent(home)
    records = _fingerprints(preview)
    if preview.returncode or len(records) != 1:
        raise ValueError('Choose a file containing one exported OpenPGP key.')
    kind, _, caps, fingerprint = records[0]
    if private_only and kind != 'sec':
        raise ValueError('Choose a private key export, not a public certificate.')
    result = _gpg(['--import'], payload)
    if result.returncode:
        raise RuntimeError('Could not import the key. Complete any GnuPG prompt and try again.')
    if kind == 'sec' and 'E' in caps and fingerprint not in private_keys():
        raise ValueError('The encryption subkey is missing. Use the full secret key export and GnuPG 2.5.25 or later.')
    return kind, fingerprint
