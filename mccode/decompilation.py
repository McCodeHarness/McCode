"""Local Ghidra integration for user-selected binaries under the active workspace."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .store import DATA, ROOT, config

ALLOWED_EXTENSIONS = {'.exe','.dll','.sys','.bin','.elf','.so','.dylib','.o','.obj','.rom','.gba','.nds','.nes','.apk','.wasm','.class'}
MAX_BINARY_SIZE = 2 * 1024 * 1024 * 1024
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
MAX_MEMORY_JOBS = 40
TERMINAL_STATES = {'complete', 'failed'}
def _runtime_root() -> Path:
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        return Path(os.environ['LOCALAPPDATA']) / 'McCodeHarness' / 'runtimes'
    return Path.home() / '.mccode-runtimes'


_RUNTIME_ROOT = _runtime_root()
GHIDRA_ROOT = Path(os.environ.get('MCCODE_GHIDRA_HOME', str(_RUNTIME_ROOT / 'ghidra-2c2cd776db3c')))
_GHIDRA_LAUNCHER = GHIDRA_ROOT / 'support' / 'analyzeHeadless.bat'
if not _GHIDRA_LAUNCHER.is_file() and (GHIDRA_ROOT / 'Ghidra' / 'support' / 'analyzeHeadless.bat').is_file():
    GHIDRA_ROOT = GHIDRA_ROOT / 'Ghidra'
GHIDRA_JAVA_HOME = Path(os.environ.get('MCCODE_GHIDRA_JAVA_HOME', str(_RUNTIME_ROOT / 'java-849d380ab0a6')))
APK_TOOL_HOME = Path(os.environ.get('MCCODE_APK_TOOL_HOME', str(_RUNTIME_ROOT / 'apktool-dbf930b076c6')))



def _prune_jobs_locked() -> None:
    """Keep active analyses plus a bounded completed history in memory."""
    if len(JOBS) <= MAX_MEMORY_JOBS:
        return
    removable = sorted(
        (job for job in JOBS.values() if job.get('status') in TERMINAL_STATES),
        key=lambda job: job.get('finished_at') or job.get('started_at') or '',
    )
    for job in removable:
        if len(JOBS) <= MAX_MEMORY_JOBS:
            break
        JOBS.pop(job.get('id'), None)

def _apktool_jar() -> Path | None:
    jars = sorted((APK_TOOL_HOME / 'Apktool').glob('apktool*.jar')) if (APK_TOOL_HOME / 'Apktool').is_dir() else []
    return jars[-1] if jars else None


def _apk_tool() -> dict:
    gui = APK_TOOL_HOME / 'apkeasytool.exe'
    jar = _apktool_jar()
    return {'installed': jar is not None, 'home': str(APK_TOOL_HOME) if (gui.is_file() or jar) else '',
            'gui': str(gui) if gui.is_file() else '', 'apktool': str(jar) if jar else '',
            'ready': jar is not None and _java_executable() is not None}


def _java_executable() -> Path | None:
    preferred = GHIDRA_JAVA_HOME / 'bin' / ('java.exe' if os.name == 'nt' else 'java')
    if preferred.is_file():
        return preferred
    found = shutil.which('java')
    return Path(found) if found else None


def installation() -> dict:
    java = _java_executable()
    launcher = GHIDRA_ROOT / 'support' / 'analyzeHeadless.bat'
    supported_java = False
    if java:
        try:
            probe = subprocess.run([str(java), '-version'], capture_output=True, text=True, timeout=8)
            version = (probe.stderr or probe.stdout).splitlines()[0]
            match = re.search(r'"?(\d+)(?:\.\d+)?', version)
            supported_java = bool(match and int(match.group(1)) == 25)
        except (OSError, subprocess.SubprocessError):
            pass
    return {'installed': launcher.is_file(), 'home': str(GHIDRA_ROOT) if launcher.is_file() else '', 'launcher': str(launcher) if launcher.is_file() else '', 'java': str(java) if java else '', 'java_supported': supported_java, 'ready': launcher.is_file() and supported_java, 'apk_tool': _apk_tool()}


def _selected_binary(value: str, workspace_override: str = '') -> Path:
    raw = Path(str(value or ''))
    if raw.is_symlink() or raw.is_junction():
        raise ValueError('Binary selection cannot be a symbolic link.')
    try:
        if any(part.is_symlink() or part.is_junction() for part in (raw, *raw.parents)):
            raise ValueError('Binary selection cannot pass through a symbolic link or junction.')
        path = raw.resolve(strict=True)
        workspace = Path(workspace_override or config().get('workspace') or '').resolve(strict=True)
        path.relative_to(workspace)
    except (OSError, ValueError) as exc:
        raise ValueError('Select a file inside the currently selected workspace.') from exc
    if not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError('Select a supported executable, library, firmware, archive, or object file from the workspace.')
    if path.stat().st_size <= 0 or path.stat().st_size > MAX_BINARY_SIZE:
        raise ValueError('The selected binary must be between 1 byte and 2 GB.')
    return path


def launch_apk_tool() -> dict:
    """Open the APK Easy Tool desktop GUI for interactive APK decompiling."""
    gui = _apk_tool()
    if not gui['gui']:
        raise RuntimeError('APK Easy Tool was not found at ' + str(APK_TOOL_HOME / 'apkeasytool.exe'))
    subprocess.Popen([gui['gui']], cwd=str(APK_TOOL_HOME))
    return {'launched': True, 'path': gui['gui']}


def start_analysis(path_value: str, criterion: str = '', workspace_override: str = '', tool: str = 'ghidra') -> dict:
    tool = str(tool or 'ghidra').lower()
    binary = _selected_binary(path_value, workspace_override)
    if tool == 'auto':
        tool = 'apktool' if binary.suffix.lower() == '.apk' else 'ghidra'
    if tool not in ('ghidra', 'apktool'):
        raise ValueError("Analysis tool must be 'ghidra' or 'apktool'.")
    global GHIDRA_ROOT, GHIDRA_JAVA_HOME, APK_TOOL_HOME
    if os.name=='nt':
        from .analysis_setup import ensure
        if tool=='apktool':
            if not _apktool_jar():APK_TOOL_HOME=ensure('apktool')
            if not _java_executable():GHIDRA_JAVA_HOME=ensure('java')
        else:
            status=installation()
            if not status['installed']:GHIDRA_ROOT=ensure('ghidra')
            if not status['java_supported'] or not (GHIDRA_JAVA_HOME/'bin/java.exe').is_file():
                GHIDRA_JAVA_HOME=ensure('java')
    if tool == 'apktool':
        apk = _apk_tool()
        if not apk['ready']:
            raise RuntimeError('APK Easy Tool / apktool is not ready. Check the status details shown above.')
    else:
        ghidra = installation()
        if not ghidra['ready']:
            raise RuntimeError('Ghidra is not ready. It requires the complete release directory and a 64-bit JDK 25. Check the status details shown above.')
    job_id = uuid.uuid4().hex
    job_dir = DATA / 'decompilation' / job_id
    project_dir = job_dir / 'project'
    export_dir = job_dir / 'export'
    job_dir.mkdir(parents=True, exist_ok=False)
    export_dir.mkdir()
    project_dir.mkdir()
    job = {'id': job_id, 'status': 'queued', 'tool': tool, 'binary': str(binary), 'criterion': criterion[:2000], 'started_at': datetime.now(timezone.utc).isoformat(), 'job_dir': str(job_dir), 'output': '', 'error': ''}
    with LOCK:
        JOBS[job_id] = job
        _prune_jobs_locked()
    runner = _run_apktool if tool == 'apktool' else _run
    threading.Thread(target=runner, args=(job_id, binary, project_dir, export_dir), daemon=True, name=tool.title()+'-'+job_id[:8]).start()
    return {key: value for key, value in job.items() if key not in {'job_dir'}}


def _run_apktool(job_id: str, binary: Path, project_dir: Path, export_dir: Path) -> None:
    """Headless apktool decode via the Java bundled inside APK Easy Tool."""
    java = _java_executable()
    jar = _apktool_jar()
    command = [str(java), '-jar', str(jar), 'd', '-f', '-o', str(export_dir), str(binary)]
    with LOCK:
        JOBS[job_id]['status'] = 'analyzing'
    try:
        result = subprocess.run(command, cwd=str(APK_TOOL_HOME), capture_output=True, text=True, timeout=900, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        log = (result.stdout or '') + '\n' + (result.stderr or '')
        (project_dir.parent / 'apktool.log').write_text(log[-200_000:], 'utf-8', errors='replace')
        decoded = sorted(p for p in export_dir.rglob('*') if p.is_file())
        if result.returncode or not decoded:
            message = log[-4000:].strip() or f'apktool exited with code {result.returncode} and decoded no files.'
            state = 'failed'
        else:
            state = 'complete'
            message = ''
        with LOCK:
            job = JOBS[job_id]
            job.update(status=state, error=message, output=str(export_dir), files=len(decoded), finished_at=datetime.now(timezone.utc).isoformat())
    except (OSError, subprocess.TimeoutExpired) as exc:
        with LOCK:
            JOBS[job_id].update(status='failed', error=f'{type(exc).__name__}: {exc}', finished_at=datetime.now(timezone.utc).isoformat())


def _run(job_id: str, binary: Path, project_dir: Path, export_dir: Path) -> None:
    launcher = GHIDRA_ROOT / 'support' / 'analyzeHeadless.bat'
    script_dir = ROOT / 'mccode' / 'ghidra_scripts'
    project_name = 'mccode_' + job_id[:12]
    command = [str(launcher), str(project_dir), project_name, '-import', str(binary), '-scriptPath', str(script_dir), '-postScript', 'ExportDecompiledSource.java', str(export_dir)]
    with LOCK:
        JOBS[job_id]['status'] = 'analyzing'
    try:
        environment = os.environ.copy()
        environment['JAVA_HOME'] = str(GHIDRA_JAVA_HOME)
        environment['PATH'] = str(GHIDRA_JAVA_HOME / 'bin') + os.pathsep + environment.get('PATH', '')
        result = subprocess.run(command, cwd=str(GHIDRA_ROOT), env=environment, capture_output=True, text=True, timeout=1800, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        log = (result.stdout or '') + '\n' + (result.stderr or '')
        (project_dir.parent / 'ghidra.log').write_text(log[-200_000:], 'utf-8', errors='replace')
        files = list(export_dir.glob('*.c'))
        if result.returncode or not files:
            message = log[-4000:].strip() or f'Ghidra exited with code {result.returncode} and exported no source.'
            state = 'failed'
        else:
            state = 'complete'
            message = ''
        with LOCK:
            job = JOBS[job_id]
            job.update(status=state, error=message, output=str(files[0]) if files else '', finished_at=datetime.now(timezone.utc).isoformat())
    except (OSError, subprocess.TimeoutExpired) as exc:
        with LOCK:
            JOBS[job_id].update(status='failed', error=f'{type(exc).__name__}: {exc}', finished_at=datetime.now(timezone.utc).isoformat())


def status(job_id: str) -> dict:
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise KeyError(job_id)
        result = dict(job)
    job_dir = result.pop('job_dir', '')
    result['source'] = ''
    if result.get('output') and result.get('tool') == 'apktool':
        output = Path(result['output'])
        try:
            tree = sorted(str(p.relative_to(output)).replace('\\', '/') for p in output.rglob('*') if p.is_file())
            result['files'] = tree[:400]
            result['files_total'] = len(tree)
            result['source'] = '\n'.join(tree[:400])
        except OSError as exc:
            result['error'] = f'Cannot read apktool output: {exc}'
    elif result.get('output'):
        output = Path(result['output'])
        try:
            text = output.read_text('utf-8', errors='replace')
            result['source'] = text[:200_000]
            result['source_truncated'] = len(text) > 200_000
        except OSError as exc:
            result['error'] = f'Cannot read Ghidra output: {exc}'
    try:
        log = Path(job_dir) / ('apktool.log' if result.get('tool') == 'apktool' else 'ghidra.log')
        result['log'] = log.read_text('utf-8', errors='replace')[-12_000:] if log.is_file() else ''
    except OSError:
        result['log'] = ''
    return result


def list_binaries(directory: str = '', workspace_override: str = '') -> dict:
    workspace = Path(workspace_override or config().get('workspace') or '').resolve(strict=True)
    base = Path(directory or workspace)
    try:
        base = base.resolve(strict=True)
        base.relative_to(workspace)
    except (OSError, ValueError) as exc:
        raise ValueError('Folder must be inside the currently selected workspace.') from exc
    if base.is_symlink() or base.is_junction() or not base.is_dir():
        raise ValueError('Select a regular folder inside the currently selected workspace.')
    items = []
    for child in sorted(base.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
        if child.is_symlink() or child.is_junction():
            continue
        if child.is_dir():
            items.append({'name': child.name, 'path': str(child), 'directory': True})
        elif child.is_file() and child.suffix.lower() in ALLOWED_EXTENSIONS and child.stat().st_size <= MAX_BINARY_SIZE:
            items.append({'name': child.name, 'path': str(child), 'directory': False, 'size': child.stat().st_size})
        if len(items) >= 300:
            break
    return {'workspace': str(workspace), 'path': str(base), 'parent': str(base.parent) if base != workspace else '', 'items': items}
