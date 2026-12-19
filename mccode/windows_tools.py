"""Lazy, allowlisted Windows tool resolution and installation."""
import os, shutil, subprocess, sys, threading
from pathlib import Path

_PACKAGES = {
    "cloudflared":"Cloudflare.cloudflared", "adb": "Google.PlatformTools", "git": "Git.Git",
    "ffmpeg": "Gyan.FFmpeg", "ffprobe": "Gyan.FFmpeg",
    "node": "OpenJS.NodeJS.LTS", "gh": "GitHub.cli",
    "java": "Microsoft.OpenJDK.21", "python": "Python.Python.3.14",
}
_TIMEOUT = 600
_LOCKS = {pkg: threading.Lock() for pkg in set(_PACKAGES.values())}
_CACHE = {}

def ensure(name: str) -> str:
    """Return a verified exe path, installing its approved package on first use."""
    if sys.platform != "win32":
        raise RuntimeError("ensure() is only supported on Windows")
    tool = str(name).strip().lower()
    if tool not in _PACKAGES:
        choices = ", ".join(sorted(_PACKAGES))
        raise ValueError(f"Unsupported tool {name!r}; expected one of: {choices}")
    cached = _CACHE.get(tool)
    if cached and _verify(cached): return cached
    package = _PACKAGES[tool]
    with _LOCKS[package]:
        path = _find(tool, package)
        if path is None:
            _install(package)
            path = _find(tool, package)
        if path is None:
            raise RuntimeError(
                f"Installed {package}, but could not verify {tool}.exe in PATH, "
                "standard install paths, or WinGet links"
            )
        _CACHE[tool] = path
        _refresh_path(Path(path).parent)
        return path

def _install(package: str) -> None:
    command = ["winget", "install", "--id", package, "-e", "--source", "winget", "--silent", "--disable-interactivity", "--accept-source-agreements", "--accept-package-agreements"]
    try:
        subprocess.run(command, shell=False, check=True, timeout=_TIMEOUT, capture_output=True, text=True, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except FileNotFoundError as exc:
        raise RuntimeError("winget was not found; install Microsoft App Installer and retry") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"winget timed out installing {package} after {_TIMEOUT} seconds") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        error = f"winget failed to install {package} (exit {exc.returncode})"
        raise RuntimeError(f"{error}: {detail}" if detail else error) from exc

def _find(tool: str, package: str):
    hit = shutil.which(tool)
    if tool=='python' and hit and 'windowsapps' in hit.lower():hit=None
    verified = _verify(hit) if hit else None
    if verified: return verified
    for candidate in _candidates(tool, package):
        verified = _verify(candidate)
        if verified: return verified
    return None

def _verify(candidate):
    try:
        path = Path(candidate).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    ok = path.suffix.lower() == ".exe" and path.is_file() and os.access(path, os.X_OK)
    return str(path) if ok else None

def _candidates(tool: str, package: str):
    pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    pfx = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    bases = [pf, pfx]
    local = os.environ.get("LOCALAPPDATA")
    if local: bases.append(Path(local) / "Programs")
    rels = {"python":("Python314","Python/Python314"),"cloudflared" : ("cloudflared",), "git": ("Git/cmd", "Git/bin"), "node": ("nodejs",), "gh": ("GitHub CLI",),
            "ffmpeg": ("ffmpeg/bin",), "ffprobe": ("ffmpeg/bin",), "adb": ("platform-tools",), "java": ()}[tool]
    for base in bases:
        for rel in rels:
            yield base / rel / f"{tool}.exe"
        if tool == "java":
            yield from base.glob("Microsoft OpenJDK/jdk-21*/bin/java.exe")
            yield from base.glob("Microsoft/jdk-21*/bin/java.exe")
    winget = [pf / "WinGet"]
    if local: winget.insert(0, Path(local) / "Microsoft/WinGet")
    for root in winget:
        yield root / "Links" / f"{tool}.exe"
        yield from root.glob(f"Packages/{package}_*/**/{tool}.exe")

def _refresh_path(directory: Path) -> None:
    current = os.environ.get("PATH", "")
    parts = [part.lower() for part in current.split(os.pathsep)]
    if str(directory).lower() not in parts:
        os.environ["PATH"] = str(directory) + (os.pathsep + current if current else "")

