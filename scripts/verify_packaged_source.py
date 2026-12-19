"""Compare selected source modules with the code embedded in a PyInstaller EXE.

This deliberately reads archive code objects; it never imports McCode itself.
"""
import argparse
import json
import sys
from pathlib import Path
from types import CodeType

from PyInstaller.archive.readers import CArchiveReader


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXE = ROOT / 'build' / 'release' / 'McCodeApp' / 'McCodeApp.exe'
DEFAULT_MODULES = ('mccode.harness2.engine', 'mccode.agent')


def _constant_equal(left, right):
    if isinstance(left, CodeType) or isinstance(right, CodeType):
        return isinstance(left, CodeType) and isinstance(right, CodeType) and _code_equal(left, right)
    if type(left) is not type(right):
        return False
    if isinstance(left, tuple):
        return len(left) == len(right) and all(_constant_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, frozenset):
        return left == right
    return left == right


def _code_equal(left, right):
    """Compare executable semantics while ignoring source location metadata."""
    fields = (
        'co_code', 'co_exceptiontable', 'co_argcount', 'co_posonlyargcount',
        'co_kwonlyargcount', 'co_nlocals', 'co_stacksize', 'co_flags',
        'co_names', 'co_varnames', 'co_cellvars', 'co_freevars',
    )
    if any(getattr(left, field, None) != getattr(right, field, None) for field in fields):
        return False
    return len(left.co_consts) == len(right.co_consts) and all(
        _constant_equal(a, b) for a, b in zip(left.co_consts, right.co_consts)
    )


def _source_code(module):
    path = ROOT.joinpath(*module.split('.')).with_suffix('.py')
    if not path.is_file():
        raise FileNotFoundError(f'Source module not found: {path}')
    return compile(path.read_text(encoding='utf-8'), '', 'exec', dont_inherit=True, optimize=0)


def _pyz(exe):
    archive = CArchiveReader(exe)
    name = next((name for name, entry in archive.toc.items() if entry[4] == 'z'), None)
    if name is None:
        raise ValueError('No embedded PYZ archive found')
    return archive.open_embedded_archive(name)


def verify(exe, modules):
    pyz = _pyz(exe)
    results = {}
    for module in modules:
        if module not in pyz.toc:
            results[module] = {'match': False, 'reason': 'module_not_embedded'}
            continue
        embedded = pyz.extract(module)
        source = _source_code(module)
        results[module] = {'match': isinstance(embedded, CodeType) and _code_equal(source, embedded)}
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=DEFAULT_EXE)
    parser.add_argument('--module', action='append', dest='modules',
                        help='Dotted source module; may be provided repeatedly.')
    parser.add_argument('--report', type=Path, help='Optional path for the complete JSON report.')
    args = parser.parse_args(argv)
    modules = tuple(args.modules or DEFAULT_MODULES)
    try:
        results = verify(args.exe, modules)
        output = {'exe': str(args.exe), 'match': all(item['match'] for item in results.values()),
                  'modules': results}
    except Exception as exc:
        output = {'exe': str(args.exe), 'match': False, 'error': f'{type(exc).__name__}: {exc}'}
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(output, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps(output, separators=(',', ':'), sort_keys=True))
    return 0 if output['match'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
