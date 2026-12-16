"""File-only Harness² runtime.

No process, Python, network, desktop, shared-memory, hooks, or delegation tools.
This is an application-level capability boundary, NOT OS isolation. It does
not defend against a separate local process racing filesystem path checks.
"""
import re
from pathlib import Path

from .paths import relative, scoped
from . import surface

MAX_TEXT = 1_000_000


def _spec(name, description, properties, required=()):
    return {'type': 'function', 'function': {
        'name': name, 'description': description,
        'parameters': {'type': 'object', 'properties': properties,
                       'required': list(required), 'additionalProperties': False}}}


S = {'type': 'string'}
TOOLS = [
    _spec('files', 'List workspace files under a relative directory (no links).', {'path': S}),
    _spec('read_file', 'Read UTF-8 file; optional line offset and limit.', {
        'path': S, 'offset': {'type': 'integer'}, 'limit': {'type': 'integer'}}, ('path',)),
    _spec('write_file', 'Write UTF-8 content to an allowed relative file.', {'path': S, 'content': S}, ('path', 'content')),
    _spec('edit_file', 'Replace an exact unique text occurrence.', {'path': S, 'old': S, 'new': S}, ('path', 'old', 'new')),
    _spec('search', 'Search text literally inside workspace files.', {'query': S, 'path': S}, ('query',)),
    _spec('skills', 'Read a skill from this candidate harness (never execute scripts).', {'name': S}),
]


class RestrictedRuntime:
    def __init__(self, cfg, emit=None, delegate=None):
        self.cfg = cfg
        self.root = Path(cfg['workspace']).absolute()
        policy = cfg.get('_h2_restricted')
        if not isinstance(policy, dict) or not isinstance(policy.get('writable'), list):
            raise ValueError('Restricted runtime requires an explicit writable-path policy')
        self.writable = [relative(p, allow_root=True) for p in policy['writable']]
        scoped(self.root, '.', allow_root=True)

    def schemas(self):
        return [s for s in TOOLS if self.writable or s['function']['name'] not in ('write_file', 'edit_file')]

    def path(self, value, *, write=False, directory=False):
        rel = relative(value, allow_root=directory)
        path = scoped(self.root, rel, allow_root=directory)
        if write:
            if not any(p == '.' or rel.startswith(p + '/') for p in self.writable):
                raise ValueError(f'Read-only evidence: {rel}')
            if 'context/harness' in self.writable:
                component = rel.removeprefix('context/harness/')
                if not surface.is_allowed(component):
                    raise ValueError(f'Off-surface harness component: {component}')
        return path

    def _read(self, path):
        if path.stat().st_size > MAX_TEXT:
            raise ValueError(f'File exceeds {MAX_TEXT}-byte text-tool limit: {path.name}')
        return path.read_text('utf-8')

    def _files(self, value='.'):
        directory = self.path(value, directory=True)
        files = []
        for p in sorted(directory.rglob('*')):
            rel = p.relative_to(self.root).as_posix()
            checked = self.path(rel)
            if checked.is_file():
                files.append(rel)
            if len(files) > 5000:
                raise ValueError('File listing exceeds 5000-file limit')
        return files

    async def run(self, name, args):
        if not isinstance(args, dict):
            raise ValueError('Tool arguments must be an object')
        if name not in {s['function']['name'] for s in self.schemas()}:
            raise ValueError(f'Tool {name!r} is unavailable in Harness² file-only sessions')
        if name == 'files':
            return self._files(args.get('path', '.'))
        if name == 'read_file':
            text = self._read(self.path(args['path']))
            offset = max(0, int(args.get('offset', 0)))
            limit = min(2000, max(1, int(args.get('limit', 400))))
            lines = text.splitlines()
            return {'content': '\n'.join(lines[offset:offset + limit]),
                    'offset': offset, 'total_lines': len(lines)}
        if name in ('write_file', 'edit_file'):
            path = self.path(args['path'], write=True)
            content = args.get('content')
            if name == 'edit_file':
                content = self._read(path)
                old = args['old']
                if not old or content.count(old) != 1:
                    raise ValueError('old must match exactly once')
                content = content.replace(old, args['new'], 1)
            if not isinstance(content, str) or len(content.encode('utf-8')) > MAX_TEXT:
                raise ValueError(f'content must be text no larger than {MAX_TEXT} bytes')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
            return {'written': args['path']}
        if name == 'search':
            query = args['query']
            if not isinstance(query, str) or not query:
                raise ValueError('query must be nonempty text')
            hits = []
            for rel in self._files(args.get('path', '.')):
                try:
                    text = self._read(self.path(rel))
                except (UnicodeError, ValueError):
                    continue
                for i, line in enumerate(text.splitlines(), 1):
                    if query in line:
                        hits.append({'path': rel, 'line': i, 'text': line[:2000]})
                        if len(hits) >= 200:
                            return hits
            return hits
        tree = (self.cfg.get('_harness') or {}).get('tree') or {}
        names = surface.skill_names(tree)
        name = args.get('name')
        if not name:
            return names
        if name not in names:
            raise ValueError('Unknown candidate skill')
        return tree[f'skills/{name}/SKILL.md']

    execute = run

    async def close(self):
        pass
