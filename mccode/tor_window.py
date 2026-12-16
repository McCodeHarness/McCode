"""Window-scoped Windows input for the installed Tor Browser."""

import ctypes
import io
import os
from ctypes import wintypes


SHORTCUTS = {
    'back': ('alt', 'left'), 'forward': ('alt', 'right'),
    'reload': ('ctrl', 'r'), 'new_tab': ('ctrl', 't'),
    'next_tab': ('ctrl', 'tab'), 'previous_tab': ('ctrl', 'shift', 'tab'),
    'close_tab': ('ctrl', 'w'), 'find': ('ctrl', 'f'),
    'new_circuit': ('ctrl', 'shift', 'l'),
    'inspector': ('ctrl', 'shift', 'c'),
    'developer_tools': ('ctrl', 'shift', 'i'),
}
KEYS = {'enter', 'tab', 'esc', 'space', 'up', 'down', 'left', 'right',
        'home', 'end', 'pageup', 'pagedown', 'backspace', 'delete'}
ACTIONS = {'screenshot', 'click', 'double_click', 'right_click', 'move', 'drag', 'scroll',
           'type', 'press', 'shortcut'}


def _is_tor_window(window, executable):
    import win32api
    import win32con
    import win32gui
    import win32process

    if not window or not win32gui.IsWindow(window) or win32gui.GetClassName(window) != 'MozillaWindowClass':
        return False
    try:
        _, pid = win32process.GetWindowThreadProcessId(window)
        process = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ, False, pid)
        try:
            path = win32process.GetModuleFileNameEx(process, 0)
        finally:
            process.Close()
    except (OSError, win32api.error):
        return False
    return os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(executable))


def find_browser_window(executable):
    if os.name != 'nt':
        return None
    import win32con
    import win32gui

    candidates = []

    def visit(window, output):
        if (win32gui.IsWindowVisible(window) and not win32gui.GetWindow(window, win32con.GW_OWNER)
                and win32gui.GetWindowText(window) and _is_tor_window(window, executable)):
            output.append(window)
        return True

    win32gui.EnumWindows(visit, candidates)
    return candidates[0] if candidates else None


def valid_embedded_window(window, executable):
    if os.name != 'nt' or type(window) is not int or window <= 0:
        return False
    import win32gui

    return _is_tor_window(window, executable) and bool(win32gui.GetParent(window))


def _tor_window(executable, window):
    import win32con
    import win32gui
    import win32process

    if not valid_embedded_window(window, executable) or not win32gui.IsWindowVisible(window):
        raise RuntimeError('Open the embedded Tor Browser tab in McCode.')
    host = win32gui.GetAncestor(window, win32con.GA_ROOT)
    if win32gui.GetForegroundWindow() != host:
        raise RuntimeError('Bring the McCode Tor Browser tab to the foreground.')
    _, pid = win32process.GetWindowThreadProcessId(window)
    return window, win32gui.GetWindowRect(window), pid


def _keyboard_in_browser(window):
    import win32gui

    info = _GuiThreadInfo()
    info.size = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetGUIThreadInfo(0, ctypes.byref(info)):
        return False
    focus = info.focus
    return focus == window or bool(focus and win32gui.IsChild(window, focus))


class _GuiThreadInfo(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('flags', wintypes.DWORD),
                ('active', wintypes.HWND), ('focus', wintypes.HWND),
                ('capture', wintypes.HWND), ('menu_owner', wintypes.HWND),
                ('moving', wintypes.HWND), ('caret', wintypes.HWND), ('caret_rect', wintypes.RECT)]


def _capture(window, width, height):
    from PIL import Image
    import win32gui
    import win32ui

    if not 0 < width * height <= 16_000_000:
        raise RuntimeError('The Tor Browser window size is outside the supported capture range.')
    window_dc = win32gui.GetWindowDC(window)
    try:
        source = win32ui.CreateDCFromHandle(window_dc)
        memory = source.CreateCompatibleDC()
        try:
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(source, width, height)
            previous = memory.SelectObject(bitmap)
            try:
                print_window = ctypes.windll.user32.PrintWindow
                print_window.argtypes = (wintypes.HWND, wintypes.HDC, wintypes.UINT)
                if not print_window(window, memory.GetSafeHdc(), 2):
                    raise RuntimeError('Windows could not capture the Tor Browser window.')
                image = Image.frombytes('RGB', (width, height), bitmap.GetBitmapBits(True),
                                        'raw', 'BGRX', 0, 1)
                if all(low == high for low, high in image.getextrema()):
                    raise RuntimeError('Windows returned a blank Tor Browser capture.')
                output = io.BytesIO()
                image.save(output, format='PNG')
                return output.getvalue()
            finally:
                memory.SelectObject(previous)
                win32gui.DeleteObject(bitmap.GetHandle())
        finally:
            memory.DeleteDC()
    finally:
        win32gui.ReleaseDC(window, window_dc)


class _KeyInput(ctypes.Structure):
    _fields_ = [('key', wintypes.WORD), ('scan', wintypes.WORD),
                ('flags', wintypes.DWORD), ('time', wintypes.DWORD),
                ('extra', ctypes.c_size_t)]


class _MouseInput(ctypes.Structure):
    _fields_ = [('x', wintypes.LONG), ('y', wintypes.LONG), ('data', wintypes.DWORD),
                ('flags', wintypes.DWORD), ('time', wintypes.DWORD),
                ('extra', ctypes.c_size_t)]


class _InputData(ctypes.Union):
    _fields_ = [('keyboard', _KeyInput), ('mouse', _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('data', _InputData)]


def _type_text(text, limit=1024):
    if not isinstance(text, str) or not 0 < len(text) <= limit or any(not c.isprintable() for c in text):
        raise ValueError(f'Provide up to {limit} printable characters for the focused browser field.')
    if text.lstrip().casefold().startswith(('javascript:', 'file:', 'data:', 'about:', 'moz-extension:')):
        raise ValueError('Type ordinary text into a browser field. Use open_url for navigation.')
    encoded = text.encode('utf-16-le')
    codes = [int.from_bytes(encoded[i:i + 2], 'little') for i in range(0, len(encoded), 2)]
    events = (_Input * (2 * len(codes)))()
    for index, code in enumerate(codes):
        events[2 * index] = _Input(1, _InputData(keyboard=_KeyInput(0, code, 4, 0, 0)))
        events[2 * index + 1] = _Input(1, _InputData(keyboard=_KeyInput(0, code, 6, 0, 0)))
    send = ctypes.windll.user32.SendInput
    send.argtypes = (wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int)
    send.restype = wintypes.UINT
    if send(len(events), events, ctypes.sizeof(_Input)) != len(events):
        raise RuntimeError('Windows did not deliver all browser input.')


def open_address(executable, window, address):
    """Send a verified URL to Firefox's own address bar in the active viewport."""
    from .tor_browser import validate_url
    import pyautogui
    import win32api
    import win32gui
    import win32process

    address = validate_url(address)
    _tor_window(executable, window)
    if not _keyboard_in_browser(window):
        current = win32api.GetCurrentThreadId()
        browser_thread, _ = win32process.GetWindowThreadProcessId(window)
        try:
            win32process.AttachThreadInput(current, browser_thread, True)
            try:
                win32gui.SetFocus(window)
            finally:
                win32process.AttachThreadInput(current, browser_thread, False)
        except win32api.error as exc:
            raise RuntimeError('Windows could not focus the embedded Tor Browser.') from exc
    if not _keyboard_in_browser(window):
        raise RuntimeError('Click inside the embedded Tor Browser and retry.')
    pyautogui.hotkey('ctrl', 't')
    pyautogui.hotkey('ctrl', 'l')
    if not _keyboard_in_browser(window):
        raise RuntimeError('The embedded browser lost focus before entering the address.')
    _type_text(address, limit=8192)
    if not _keyboard_in_browser(window):
        raise RuntimeError('The embedded browser lost focus before opening the address.')
    pyautogui.press('enter')


class TorWindow:
    def __init__(self):
        self.frame = None

    def act(self, executable, window, args):
        if os.name != 'nt':
            raise RuntimeError('Tor window controls require the McCode Windows desktop.')
        import win32gui
        import win32con
        import pyautogui

        action = args['action']
        target = _tor_window(executable, window)
        window, (left, top, right, bottom), _ = target
        width, height = right - left, bottom - top
        if action == 'screenshot':
            data = _capture(window, width, height)
            self.frame = target
            return data, width, height
        if self.frame != target:
            raise RuntimeError('Capture the current Tor Browser window before sending input.')
        self.frame = None
        if action in ('click', 'double_click', 'right_click', 'move', 'drag', 'scroll'):
            def screen_point(x, y):
                if type(x) is not int or type(y) is not int or not (0 <= x < width and 0 <= y < height):
                    raise ValueError('Use integer coordinates inside the latest Tor Browser screenshot.')
                point = left + x, top + y
                hovered = win32gui.WindowFromPoint(point)
                if hovered != window and not win32gui.IsChild(window, hovered):
                    raise RuntimeError('Another window covers that Tor Browser location.')
                return point

            x, y = screen_point(args.get('x'), args.get('y'))
            if win32gui.GetForegroundWindow() != win32gui.GetAncestor(window, win32con.GA_ROOT):
                raise RuntimeError('Tor Browser lost focus.')
            if action == 'scroll':
                amount = args.get('amount', 1)
                if type(amount) is not int or not -10 <= amount <= 10:
                    raise ValueError('Scroll amount must be an integer from -10 to 10.')
                pyautogui.scroll(amount, x=x, y=y)
            elif action == 'double_click':
                pyautogui.doubleClick(x, y, interval=0.1)
            elif action == 'move':
                pyautogui.moveTo(x, y)
            elif action == 'drag':
                target_x, target_y = screen_point(args.get('target_x'), args.get('target_y'))
                pyautogui.moveTo(x, y)
                pyautogui.dragTo(target_x, target_y, duration=0.4, button='left')
            else:
                pyautogui.click(x, y, button='right' if action == 'right_click' else 'left')
        else:
            if not _keyboard_in_browser(window):
                raise RuntimeError('Click inside the embedded Tor Browser to focus its controls.')
            if action == 'type':
                _type_text(args.get('text'))
            elif action == 'press' and args.get('key') in KEYS:
                pyautogui.press(args['key'])
            elif action == 'shortcut' and args.get('key') in SHORTCUTS:
                pyautogui.hotkey(*SHORTCUTS[args['key']])
            else:
                raise ValueError('Choose a supported Tor Browser key or shortcut.')
        return None
