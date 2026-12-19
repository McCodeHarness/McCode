"""Windows applications must go through the operating system's UAC prompt."""
import ctypes,os,subprocess,sys

def require_admin():
    if os.name!='nt' or ctypes.windll.shell32.IsUserAnAdmin():return
    if getattr(sys,'frozen',False):
        args=sys.argv[1:]
    else:
        args=sys.orig_argv[1:]
    elevate=ctypes.windll.shell32.ShellExecuteW
    elevate.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_int]
    elevate.restype=ctypes.c_void_p
    status=elevate(None,'runas',sys.executable,subprocess.list2cmdline(args),os.getcwd(),1)
    raise SystemExit(0 if (status or 0)>32 else 1)

