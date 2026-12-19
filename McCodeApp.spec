# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all

from pathlib import Path
datas = [(str(Path(SPECPATH)/'resources'/'McCode-Companion.apk'), 'resources')]
private_solver_manifest = Path(SPECPATH) / 'mccode' / 'private_solver_module.txt'
if private_solver_manifest.is_file():
    datas.append((str(private_solver_manifest), 'mccode'))
binaries = []
hiddenimports = []

spell_dictionary = Path(SPECPATH) / 'resources' / 'spellcheck' / 'en-US-10-2.bdic'
if spell_dictionary.is_file():
    datas.append((str(spell_dictionary), 'spellcheck'))
hiddenimports += collect_submodules('mccode')
tmp_ret = collect_all('playwright')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['mccode/app_entry.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# The packaged self-check is required even when an older analysis cache marked
# it invalid during an interrupted edit. Compile this source explicitly rather
# than shipping an executable that cannot verify itself.
if not any(entry[0] == 'mccode.packaged_check' for entry in a.pure):
    
    a.pure.append(('mccode.packaged_check', str(Path(SPECPATH) / 'mccode' / 'packaged_check.py'), 'PYMODULE'))
pyz = PYZ(a.pure)

# Qt on Windows uses the OS ICU API. A Poppler directory on the builder's
# PATH can contribute an incompatible, version-suffixed icuuc.dll instead.
# Do not shadow the Windows DLL with that unrelated library.
a.binaries = [entry for entry in a.binaries if entry[0].lower() != 'icuuc.dll']

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='McCodeApp',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    uac_admin=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['web/mccode.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='McCodeApp',
)

