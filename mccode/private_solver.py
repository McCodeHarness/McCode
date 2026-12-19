"""Optional private solver hook.

The public application ships without a private solver. A private build can
bundle ``private_solver_module.txt`` beside this file containing the module to
load, or set MCCODE_PRIVATE_SOLVER_MODULE for development. The solver module
must expose PROFILE, add_profile, selected, run and solve.
"""
import importlib
import os
import sys
from pathlib import Path

MANIFEST = 'private_solver_module.txt'


def _roots():
    roots = [Path(__file__).resolve().parent]
    bundle = getattr(sys, '_MEIPASS', None)
    if bundle:
        roots.extend((Path(bundle) / 'mccode', Path(bundle)))
    unique = []
    for root in roots:
        if root not in unique:
            unique.append(root)
    return unique


def module_name():
    configured = os.environ.get('MCCODE_PRIVATE_SOLVER_MODULE', '').strip()
    if configured:
        return configured
    for root in _roots():
        manifest = root / MANIFEST
        if manifest.is_file():
            for line in manifest.read_text('utf-8').splitlines():
                line = line.strip()
                if line and not line.startswith('#'):
                    return line
    return ''


def module():
    name = module_name()
    if not name:
        return None
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name == name:
            return None
        raise


def add_profile(cfg):
    solver = module()
    return solver.add_profile(cfg) if solver else cfg


def selected(cfg, profile):
    solver = module()
    return bool(solver and solver.selected(cfg, profile))


def profile_id():
    solver = module()
    return getattr(solver, 'PROFILE', None) if solver else None
