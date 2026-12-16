"""Portable path policy for scoped file tools (not an operating-system sandbox)."""
import os
import re
import stat
from pathlib import Path, PureWindowsPath


def relative(value, *, allow_root=False):
    text = str(value).replace('\\', '/')
    if allow_root and text in ('', '.'):
        return '.'
    win = PureWindowsPath(text)
    parts = text.split('/')
    if (not text or win.drive or win.root or text.startswith('/')
            or any(p in ('', '.', '..') or ':' in p or '\x00' in p
                   or p.endswith((' ', '.')) for p in parts)):
        raise ValueError(f'Expected a canonical relative path: {value!r}')
    for part in parts:
        if re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', part):
            raise ValueError(f'Reserved device path: {value!r}')
        if any(c in part for c in '<>"|?*'):
            raise ValueError(f'Invalid path character: {value!r}')
    return '/'.join(parts)


def is_link(path):
    """True for symlinks and Windows junction/reparse points, even dangling."""
    path = Path(path)
    if not os.path.lexists(path):
        return False
    st = path.lstat()
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)


def scoped(root, value, *, allow_root=False):
    # Resolve links rather than rejecting them: a workspace that itself sits
    # behind a junction, or contains links pointing inside it, must still work.
    # The is_relative_to check below still blocks links that point outside.
    root = Path(root).resolve()
    rel = relative(value, allow_root=allow_root)
    target = root if rel == '.' else root.joinpath(*rel.split('/'))
    resolved = target.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f'Path escapes workspace: {value!r}')
    return resolved
