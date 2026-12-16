"""Kill every child process when this process exits — clean exit, crash or
force-kill alike. Windows Job Objects enforce this at the kernel level, which
covers cases a Python finally/atexit block cannot (taskkill, hard crashes)."""
import os

_JOB=None

def arm():
    """Assign the current process to a Job with KILL_ON_JOB_CLOSE.

    Every process spawned after this call — MCP stdio servers, terminal-tool
    commands, crawler/File Scout helpers, VoiceStudio, Chromium children —
    joins the job automatically and dies with the owner. Returns the job
    handle or None when job objects are unavailable (non-Windows host or the
    process is already inside a job that forbids nesting)."""
    global _JOB
    if _JOB is not None:return _JOB
    if os.name!='nt':return None
    try:
        import win32api,win32job
        job=win32job.CreateJobObject(None,'McCodeCleanup-%d'%os.getpid())
        info=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
        info['BasicLimitInformation']['LimitFlags']|=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,info)
        win32job.AssignProcessToJobObject(job,win32api.GetCurrentProcess())
        _JOB=job
        return job
    except Exception:
        return None
