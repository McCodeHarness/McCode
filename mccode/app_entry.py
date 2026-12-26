"""Single-process McCode app: embedded server + desktop window.

When frozen by PyInstaller the exe runs this entry point: it reuses a live
server on 127.0.0.1:5123 if present, otherwise spawns `McCodeApp --serve`,
then opens the Qt desktop window. The server follows desktop heartbeats and
shuts down after the last desktop window closes.
"""
import os, subprocess, sys, time, urllib.request
from pathlib import Path

if getattr(sys, 'frozen', False):
    executable_dir=Path(sys.executable).resolve().parent
    project_dir=executable_dir.parent.parent
    default_root=project_dir if (project_dir/'web'/'index.html').is_file() else executable_dir
    os.environ.setdefault('MCCODE_ROOT', str(default_root))

BASE = 'http://127.0.0.1:5123'
HEALTH_URL = BASE + '/api/health'


def server_up():
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=2) as response:
            return response.status == 200
    except Exception:
        return False


def serve():
    from mccode.store import DATA
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w')
    if sys.stderr is None:
        sys.stderr = open(DATA/'packaged-server-error.log', 'a', encoding='utf-8', buffering=1)
    import uvicorn
    from mccode.server import app
    from mccode import desktop_state
    config=uvicorn.Config(app, host='127.0.0.1', port=5123, loop='asyncio', log_level='warning')
    server=uvicorn.Server(config)
    desktop_state.start_watchdog(server)
    try:
        server.run()
    finally:
        desktop_state.detach_server(server)


def stop_process_tree(process,grace=7.0):
    try:
        process.wait(timeout=grace)
        return
    except subprocess.TimeoutExpired:
        pass
    if os.name=='nt':
        subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
        return
    try:
        process.terminate()
        process.wait(timeout=2)
    except Exception:
        try:process.kill()
        except Exception:pass


def main():
    from mccode.elevation import require_admin
    require_admin()
    try:
        from mccode.process_guard import arm
        arm()
    except Exception:
        pass
    if '--terminal-broker' in sys.argv:
        from mccode.terminal_service import broker_main
        broker_main(sys.argv[sys.argv.index('--terminal-broker')+1])
        return
    if '--self-test' in sys.argv:
        from mccode.packaged_check import main as check_main
        sys.exit(check_main())
    if '--serve' in sys.argv:
        serve()
        return
    server_process=None
    exit_code=0
    try:
        if not server_up():
            kwargs = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
            command=[sys.executable,'--serve'] if getattr(sys,'frozen',False) else [sys.executable,'-m','mccode.app_entry','--serve']
            server_process=subprocess.Popen(command, **kwargs)
            for _ in range(200):
                if server_up():
                    break
                if server_process.poll() is not None:break
                time.sleep(0.1)
            if not server_up():raise RuntimeError('McCode server did not start. See data/packaged-server-error.log.')
        from mccode.desktop import main as desktop_main
        try:
            desktop_main()
        except SystemExit as exc:
            exit_code=exc.code if isinstance(exc.code,int) else 0
    finally:
        if server_process is not None:stop_process_tree(server_process)
    raise SystemExit(exit_code)


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
