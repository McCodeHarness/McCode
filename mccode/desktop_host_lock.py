"""Cooperative Windows desktop ownership across independent processes.

The lock is a safe wrapper around a Windows named mutex. A dedicated owner
thread performs the kernel acquisition and release so callers may claim in one
Python thread and release from another. If a process exits without releasing,
Windows marks the mutex abandoned and the next claimant can acquire it.
"""

import atexit
import ctypes
import hashlib
import os
import threading
from ctypes import wintypes

DEFAULT_SCOPE = "mccode-desktop"
_MAX_TEXT_CHARS = 256

_WAIT_OBJECT_0 = 0x00000000
_WAIT_ABANDONED = 0x00000080
_WAIT_TIMEOUT = 0x00000102
_WAIT_FAILED = 0xFFFFFFFF


class DesktopLockError(RuntimeError):
    """Base error for desktop host lock failures."""


class UnsupportedDesktopLockError(DesktopLockError):
    """Raised when a claim is attempted on a non-Windows platform."""


class DesktopLockBusy(DesktopLockError):
    """Raised immediately when another live owner holds the lock."""

    def __init__(self, scope, owner=None, claim_in_progress=False):
        self.scope = scope
        self.owner = owner
        self.claim_in_progress = claim_in_progress
        if owner is not None:
            detail = f"by {owner!r} in this process"
        elif claim_in_progress:
            detail = "by another claim currently in progress in this process"
        else:
            detail = "by another live thread or process"
        super().__init__(
            f"Desktop host lock for scope {scope!r} is already owned {detail}. "
            "No desktop ownership was acquired; do non-GUI work or retry after "
            "the current owner releases it."
        )


def _validate_text(value, label):
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string")
    if not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    if len(value) > _MAX_TEXT_CHARS:
        raise ValueError(f"{label} must be at most {_MAX_TEXT_CHARS} characters")
    return value


def _validate_identity(identity):
    return _validate_text(identity, "identity")


def _validate_scope(scope):
    return _validate_text(scope, "scope")


def _kernel_object_name(scope):
    """Return the deterministic Windows object name for a logical scope."""
    scope = _validate_scope(scope)
    digest = hashlib.sha256(scope.encode("utf-8")).hexdigest()
    return "Local\\McCodeDesktopHostLock." + digest


_KERNEL32 = None
_KERNEL32_LOCK = threading.Lock()


def _load_kernel32():
    global _KERNEL32
    if os.name != "nt" or not hasattr(ctypes, "WinDLL"):
        raise UnsupportedDesktopLockError(
            "desktop_host_lock requires Windows because it uses named Win32 mutexes"
        )
    with _KERNEL32_LOCK:
        if _KERNEL32 is None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateMutexW.argtypes = [
                wintypes.LPVOID,
                wintypes.BOOL,
                wintypes.LPCWSTR,
            ]
            kernel32.CreateMutexW.restype = wintypes.HANDLE
            kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            kernel32.WaitForSingleObject.restype = wintypes.DWORD
            kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
            kernel32.ReleaseMutex.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            _KERNEL32 = kernel32
    return _KERNEL32


def _windows_error(prefix):
    error = ctypes.get_last_error()
    return f"{prefix} (Win32 error {error})"


class _MutexOwnerThread:
    """Owns one named mutex from a single dedicated OS thread."""

    def __init__(self, object_name):
        self.object_name = object_name
        self.ready = threading.Event()
        self.release_requested = threading.Event()
        self.done = threading.Event()
        self.status = None
        self.error = None
        self.abandoned = False
        self.release_error = None
        self._thread = threading.Thread(
            target=self._run,
            name="McCodeDesktopLockOwner",
            daemon=True,
        )

    def acquire_nonblocking(self):
        try:
            self._thread.start()
        except Exception as exc:
            raise DesktopLockError(f"could not start desktop lock owner thread: {exc}") from exc

        if not self.ready.wait(timeout=5.0):
            # The kernel wait itself is zero-time. This timeout only covers a
            # badly unscheduled Python thread. Ask it to release immediately if
            # it eventually wins the race, then report an internal error.
            self.release_requested.set()
            raise DesktopLockError("timed out waiting for the lock owner thread to start")
        return self.status, self.error, self.abandoned

    def release(self):
        self.release_requested.set()
        self.done.wait()
        if self.release_error is not None:
            raise DesktopLockError(self.release_error)

    def _run(self):
        kernel32 = _load_kernel32()
        handle = None
        try:
            handle = kernel32.CreateMutexW(None, False, self.object_name)
            if not handle:
                self.status = "error"
                self.error = _windows_error("CreateMutexW failed")
                return

            result = kernel32.WaitForSingleObject(handle, 0)
            if result in (_WAIT_OBJECT_0, _WAIT_ABANDONED):
                self.abandoned = result == _WAIT_ABANDONED
                self.status = "acquired"
                self.ready.set()
                self.release_requested.wait()
                if not kernel32.ReleaseMutex(handle):
                    self.release_error = _windows_error("ReleaseMutex failed")
            elif result == _WAIT_TIMEOUT:
                self.status = "busy"
            elif result == _WAIT_FAILED:
                self.status = "error"
                self.error = _windows_error("WaitForSingleObject failed")
            else:
                self.status = "error"
                self.error = f"WaitForSingleObject returned unexpected value {result}"
        except Exception as exc:  # pragma: no cover - defensive diagnostics
            self.status = "error"
            self.error = f"desktop lock owner thread failed: {exc}"
        finally:
            if handle:
                kernel32.CloseHandle(handle)
            self.ready.set()
            self.done.set()


class DesktopLockClaim:
    """Capability representing one active desktop ownership claim.

    The object is context-manager capable, but no runtime or harness context is
    required. Calling :meth:`release` without an identity uses possession of
    this capability as proof; passing ``identity=`` additionally enforces an
    exact identity match.
    """

    def __init__(self, identity, scope, owner_thread, recovered):
        self.identity = identity
        self.scope = scope
        self.recovered = recovered
        self._owner_thread = owner_thread
        self._state_lock = threading.Lock()
        self._active = True

    @property
    def active(self):
        """Whether this claim has not been released."""
        return self._active

    def release(self, identity=None):
        """Release ownership once, optionally requiring an exact identity.

        Returns ``True`` only for the call that actually released the lock. A
        mismatched identity, repeated release, or release after another thread
        already released it returns ``False`` and does not affect ownership.
        """
        if identity is not None and identity != self.identity:
            return False

        with self._state_lock:
            if not self._active:
                return False
            self._owner_thread.release()
            self._active = False

        with _REGISTRY_LOCK:
            if _ACTIVE.get(self.scope) is self:
                del _ACTIVE[self.scope]
        return True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False

    def __repr__(self):
        state = "active" if self.active else "released"
        return f"<DesktopLockClaim identity={self.identity!r} scope={self.scope!r} {state}>"


_REGISTRY_LOCK = threading.RLock()
_ACTIVE = {}
_CLAIM_IN_PROGRESS = object()


def claim(identity, *, scope=DEFAULT_SCOPE):
    """Claim desktop ownership without waiting.

    ``identity`` must uniquely name the logical claimant or run. ``scope`` is
    the shared lock namespace; all cooperating McCode processes must use the
    same value (normally :data:`DEFAULT_SCOPE`).

    Returns a :class:`DesktopLockClaim` on success. Raises
    :class:`DesktopLockBusy` immediately if any live owner holds the scope.
    """
    identity = _validate_identity(identity)
    scope = _validate_scope(scope)
    _load_kernel32()

    with _REGISTRY_LOCK:
        existing = _ACTIVE.get(scope)
        if isinstance(existing, DesktopLockClaim) and existing.active:
            raise DesktopLockBusy(scope, owner=existing.identity)
        if existing is _CLAIM_IN_PROGRESS:
            raise DesktopLockBusy(scope, claim_in_progress=True)
        _ACTIVE[scope] = _CLAIM_IN_PROGRESS

    owner_thread = _MutexOwnerThread(_kernel_object_name(scope))
    try:
        status, error, abandoned = owner_thread.acquire_nonblocking()
    except BaseException:
        with _REGISTRY_LOCK:
            if _ACTIVE.get(scope) is _CLAIM_IN_PROGRESS:
                del _ACTIVE[scope]
        raise

    if status != "acquired":
        with _REGISTRY_LOCK:
            if _ACTIVE.get(scope) is _CLAIM_IN_PROGRESS:
                del _ACTIVE[scope]
        if status == "busy":
            raise DesktopLockBusy(scope)
        raise DesktopLockError(error or "could not acquire the desktop host lock")

    token = DesktopLockClaim(identity, scope, owner_thread, abandoned)
    with _REGISTRY_LOCK:
        _ACTIVE[scope] = token
    return token


def release(identity, *, scope=DEFAULT_SCOPE):
    """Release a local claim only when ``identity`` exactly matches it.

    Returns ``True`` when ownership was released and ``False`` when this
    process has no active claim for the scope or the identity does not match.
    The Windows mutex itself additionally prevents other processes from
    releasing ownership they do not hold.
    """
    identity = _validate_identity(identity)
    scope = _validate_scope(scope)
    with _REGISTRY_LOCK:
        token = _ACTIVE.get(scope)
        if not isinstance(token, DesktopLockClaim) or token.identity != identity:
            return False
    return token.release(identity=identity)


class DesktopHostLock:
    """Small explicit-scope facade for integrations that prefer an object API."""

    def __init__(self, scope=DEFAULT_SCOPE):
        self.scope = _validate_scope(scope)

    def claim(self, identity):
        return claim(identity, scope=self.scope)

    def release(self, identity):
        return release(identity, scope=self.scope)


def _release_all_at_exit():
    with _REGISTRY_LOCK:
        tokens = [value for value in _ACTIVE.values() if isinstance(value, DesktopLockClaim)]
    for token in tokens:
        try:
            token.release()
        except Exception:
            pass


atexit.register(_release_all_at_exit)

__all__ = [
    "DEFAULT_SCOPE",
    "DesktopHostLock",
    "DesktopLockBusy",
    "DesktopLockClaim",
    "DesktopLockError",
    "UnsupportedDesktopLockError",
    "claim",
    "release",
]
