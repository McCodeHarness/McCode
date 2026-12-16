"""Grounded skill discovery and shared, sequence-level GUI ownership."""
import re
import threading
from pathlib import Path

from .desktop_host_lock import DEFAULT_SCOPE, DesktopHostLock, DesktopLockBusy, UnsupportedDesktopLockError
from .store import ROOT


def is_gui_tool(name):
    """Conservative recognition for named third-party desktop/browser tools."""
    return bool(re.search(r'computer|browser|desktop|playwright|puppeteer|screenshot|click|hotkey|mouse|keyboard',
                          str(name), re.I))


class SkillCatalog:
    def __init__(self, cfg):
        self.entries = {}
        for path in sorted((ROOT / 'skills').glob('*/SKILL.md')):
            self.entries[path.parent.name] = (str(path), path)
        tree = (cfg.get('_harness') or {}).get('tree') or {}
        for rel, text in tree.items():
            match = re.fullmatch(r'skills/([A-Za-z0-9_-]+)/SKILL\.md', rel)
            if match and isinstance(text, str) and text.strip():
                self.entries[match[1]] = ('harness:' + rel, text)

    def read(self, name):
        if not isinstance(name, str):
            raise ValueError('Skill name must be a string from the skills catalog.')
        if name not in self.entries:
            raise ValueError(f'No skill named {name!r}. Available skills: {", ".join(sorted(self.entries))}')
        source, body = self.entries[name]
        return body.read_text('utf-8-sig') if isinstance(body, Path) else body

    def listing(self):
        rows = []
        for name, (source, _) in sorted(self.entries.items()):
            text = self.read(name)
            description = next((line.split(':', 1)[1].strip() for line in text.splitlines()
                                if line.strip().startswith('description:')), '')
            rows.append({'name': name, 'description': description, 'source': source})
        return rows

    def prompt_summary(self):
        return [{'name': r['name'], 'when': r['description'][:110]} for r in self.listing()]

    def instructions(self, name):
        body = self.read(name)
        return f'Automatically loaded skill: {name}\nSource: {self.entries[name][0]}\n{body}'


class DesktopOwnership:
    """A non-waiting lease, held for a whole workflow, not individual clicks.

    Shared by a run and all its descendants, and backed on Windows by a named
    mutex so independent McCode processes coordinate the same desktop. Busy
    callers receive an actionable error instead of waiting (a parent waiting on
    its child could deadlock). Only explicit release, runtime close, or process
    exit ends a workflow.
    """

    def __init__(self, scope=DEFAULT_SCOPE):
        self.owner = None
        self.scope = scope
        self._host_lock = DesktopHostLock(scope)
        self._claim = None
        self._state_lock = threading.RLock()

    @staticmethod
    def _busy_message(owner=None):
        owner_text = str(owner) if owner else 'another local process'
        return (
            f'Shared desktop/browser is owned by {owner_text}. No GUI action executed. '
            'Do non-GUI work until that agent finishes or explicitly calls '
            'computer(action="release"). Delegate GUI workflows sequentially, not in parallel.')

    def claim(self, identity):
        with self._state_lock:
            if self.owner == identity:
                if self._claim is None or self._claim.active:
                    return
                self.owner = None
                self._claim = None
            if self.owner is not None:
                raise ValueError(self._busy_message(self.owner))
            try:
                token = self._host_lock.claim(identity)
            except UnsupportedDesktopLockError:
                token = None
            except DesktopLockBusy as exc:
                raise ValueError(self._busy_message(exc.owner)) from exc
            self._claim = token
            self.owner = identity

    def release(self, identity):
        with self._state_lock:
            if self.owner != identity:
                return False
            token = self._claim
            if token is None:
                self.owner = None
                return True
            released = token.release(identity=identity)
            if released or not token.active:
                self.owner = None
                self._claim = None
            return released
