"""Read-only Windows taskbar button discovery and conservative window matching."""

import ctypes
import os
import re
import unicodedata
import uuid
from collections import Counter
from ctypes import wintypes

__all__ = ["taskbar_buttons", "match_buttons"]

_CLSCTX_INPROC_SERVER = 0x1
_COINIT_MULTITHREADED = 0x0
_RPC_E_CHANGED_MODE = -2147417850
_TREE_SCOPE_DESCENDANTS = 4
_UIA_CONTROL_TYPE_PROPERTY_ID = 30003
_UIA_BUTTON_CONTROL_TYPE_ID = 50000
_VT_I4 = 3

_CLSID_CUIAUTOMATION = "ff48dba4-60ef-4201-aa87-54103eef594e"
_IID_IUIAUTOMATION = "30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"

_APIS = None


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _VARIANT_DATA(ctypes.Union):
    _fields_ = [
        ("lVal", ctypes.c_long),
        ("llVal", ctypes.c_longlong),
        ("decVal", ctypes.c_byte * 16),
    ]


class _VARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", ctypes.c_ushort),
        ("wReserved1", ctypes.c_ushort),
        ("wReserved2", ctypes.c_ushort),
        ("wReserved3", ctypes.c_ushort),
        ("data", _VARIANT_DATA),
    ]


def _guid(text):
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


def _apis():
    global _APIS
    if _APIS is not None:
        return _APIS

    ole32 = ctypes.windll.ole32
    oleaut32 = ctypes.windll.oleaut32
    user32 = ctypes.windll.user32

    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID),
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
    oleaut32.SysFreeString.restype = None
    user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    user32.FindWindowExW.restype = wintypes.HWND

    _APIS = (ole32, oleaut32, user32)
    return _APIS


def _vtable_entry(ptr, index):
    table = ctypes.c_void_p.from_address(int(ptr)).value
    offset = ctypes.sizeof(ctypes.c_void_p) * index
    return ctypes.c_void_p.from_address(table + offset).value


def _comcall(ptr, index, restype, argtypes, *args):
    if isinstance(ptr, ctypes.c_void_p):
        ptr = ptr.value
    prototype = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return prototype(_vtable_entry(ptr, index))(int(ptr), *args)


def _release(ptr):
    if ptr:
        _comcall(ptr, 2, wintypes.ULONG, ())


def _open_uia(ole32):
    hr = ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
    if hr in (0, 1):
        owns_com = True
    elif hr == _RPC_E_CHANGED_MODE:
        owns_com = False
    else:
        return 0, False

    out = ctypes.c_void_p()
    clsid = _guid(_CLSID_CUIAUTOMATION)
    iid = _guid(_IID_IUIAUTOMATION)
    hr = ole32.CoCreateInstance(
        ctypes.byref(clsid), None, _CLSCTX_INPROC_SERVER, ctypes.byref(iid), ctypes.byref(out)
    )
    if hr < 0 or not out.value:
        if owns_com:
            ole32.CoUninitialize()
        return 0, False
    return out.value, owns_com


def _close_uia(ole32, uia, owns_com):
    try:
        if uia:
            _release(uia)
    finally:
        if owns_com:
            ole32.CoUninitialize()


def _same_class_children(user32, parent, class_name):
    result = []
    after = None
    while True:
        hwnd = user32.FindWindowExW(parent, after, class_name, None)
        if not hwnd or hwnd == after:
            break
        result.append(int(hwnd))
        after = hwnd
    return result


def _tray_windows(user32):
    result = []
    seen = set()
    for class_name in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        after = None
        while True:
            hwnd = user32.FindWindowExW(None, after, class_name, None)
            if not hwnd or hwnd == after:
                break
            if int(hwnd) not in seen:
                seen.add(int(hwnd))
                result.append(int(hwnd))
            after = hwnd
    return result


def _classic_tasklist_windows(user32, trays):
    result = []
    for tray in trays:
        for rebar in _same_class_children(user32, tray, "ReBarWindow32"):
            for task_sw in _same_class_children(user32, rebar, "MSTaskSwWClass"):
                result.extend(_same_class_children(user32, task_sw, "MSTaskListWClass"))
    return result


def _button_condition(uia):
    value = _VARIANT()
    value.vt = _VT_I4
    value.data.lVal = _UIA_BUTTON_CONTROL_TYPE_ID
    out = ctypes.c_void_p()
    hr = _comcall(
        uia,
        23,
        ctypes.c_long,
        (ctypes.c_int, _VARIANT, ctypes.POINTER(ctypes.c_void_p)),
        _UIA_CONTROL_TYPE_PROPERTY_ID,
        value,
        ctypes.byref(out),
    )
    return out.value if hr >= 0 else 0


def _bstr_property(element, index, oleaut32):
    out = ctypes.c_void_p()
    hr = _comcall(element, index, ctypes.c_long, (ctypes.POINTER(ctypes.c_void_p),), ctypes.byref(out))
    try:
        if hr >= 0 and out.value:
            return ctypes.wstring_at(out.value)
        return ""
    finally:
        if out.value:
            oleaut32.SysFreeString(out.value)


def _bounding_rectangle(element):
    rect = wintypes.RECT()
    hr = _comcall(element, 43, ctypes.c_long, (ctypes.POINTER(wintypes.RECT),), ctypes.byref(rect))
    if hr < 0:
        return None
    result = (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    if result[2] <= result[0] or result[3] <= result[1]:
        return None
    return result


def _is_offscreen(element):
    value = ctypes.c_int()
    hr = _comcall(element, 38, ctypes.c_long, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(value))
    return hr >= 0 and bool(value.value)


def _compact(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(ch for ch in normalized if ch.isalnum())


def _id_tokens(*values):
    tokens = set()
    for value in values:
        if not value:
            continue
        tokens.add(_compact(value))
        for part in re.split(r"[.\\/\s:_-]+", value):
            tokens.add(_compact(part))
    tokens.discard("")
    return tokens


_APP_CLASS_TOKENS = frozenset(
    {"tasklistbutton", "taskbarbutton", "taskbaritem", "tasklistitem", "mstasklistwclass"}
)
_SYSTEM_TOKENS = frozenset(
    {
        "startbutton",
        "startmenubutton",
        "searchbutton",
        "searchbox",
        "taskviewbutton",
        "widgetsbutton",
        "widgetsboardbutton",
        "chatbutton",
        "copilotbutton",
        "systemtrayicon",
        "notificationchevron",
        "notifychevron",
        "clockbutton",
        "datetimebutton",
        "showdesktop",
        "showdesktopbutton",
        "overflowbutton",
        "overflowchevron",
        "inputindicatorbutton",
        "touchkeyboardbutton",
        "penmenubutton",
        "actioncenterbutton",
        "notificationcenterbutton",
        "networkicon",
        "volumeicon",
        "batteryicon",
        "powericon",
        "microphonebutton",
        "meetnowbutton",
    }
)


def _button_rank(automation_id, class_name):
    tokens = _id_tokens(automation_id, class_name)
    if tokens & _APP_CLASS_TOKENS or any(t.endswith("tasklistbutton") for t in tokens):
        return 2
    if tokens & _SYSTEM_TOKENS or any(t.startswith("systemtray") for t in tokens):
        return 0
    return 1


def _collect_buttons(root, condition, oleaut32):
    array = ctypes.c_void_p()
    hr = _comcall(
        root,
        6,
        ctypes.c_long,
        (ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
        _TREE_SCOPE_DESCENDANTS,
        condition,
        ctypes.byref(array),
    )
    if hr < 0 or not array.value:
        return []

    rows = []
    try:
        count = ctypes.c_int()
        hr = _comcall(array.value, 3, ctypes.c_long, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(count))
        if hr < 0:
            return []
        for index in range(count.value):
            item_out = ctypes.c_void_p()
            hr = _comcall(
                array.value,
                4,
                ctypes.c_long,
                (ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)),
                index,
                ctypes.byref(item_out),
            )
            if hr < 0 or not item_out.value:
                continue
            item = item_out.value
            try:
                name = _bstr_property(item, 23, oleaut32).strip()
                rect = _bounding_rectangle(item)
                if not name or rect is None or _is_offscreen(item):
                    continue
                rank = _button_rank(
                    _bstr_property(item, 29, oleaut32), _bstr_property(item, 30, oleaut32)
                )
                if rank:
                    rows.append((rank, name, rect))
            finally:
                _release(item)
    finally:
        _release(array.value)

    if any(rank == 2 for rank, _, _ in rows):
        rows = [row for row in rows if row[0] == 2]
    return [(name, rect) for _, name, rect in rows]


def _read_root_buttons(uia, hwnd, condition, oleaut32):
    out = ctypes.c_void_p()
    hr = _comcall(
        uia,
        6,
        ctypes.c_long,
        (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
        hwnd,
        ctypes.byref(out),
    )
    if hr < 0 or not out.value:
        return []
    try:
        return _collect_buttons(out.value, condition, oleaut32)
    finally:
        _release(out.value)


def taskbar_buttons():
    """Return visible taskbar app-button names and virtual-screen rectangles.

    The result is a list of ``(name, left, top, right, bottom)`` tuples.  Only
    taskbar tray windows and their descendants are queried.  The function is
    read-only and returns an empty list when UI Automation is unavailable.
    """
    if os.name != "nt":
        return []
    try:
        ole32, oleaut32, user32 = _apis()
        uia, owns_com = _open_uia(ole32)
        if not uia:
            return []
        try:
            condition = _button_condition(uia)
            if not condition:
                return []
            try:
                trays = _tray_windows(user32)
                if not trays:
                    return []
                roots = _classic_tasklist_windows(user32, trays) or trays
                rows = []
                for hwnd in roots:
                    rows.extend(_read_root_buttons(uia, hwnd, condition, oleaut32))

                result = []
                seen = set()
                for name, rect in rows:
                    key = (name, rect)
                    if key not in seen:
                        seen.add(key)
                        result.append((name, rect[0], rect[1], rect[2], rect[3]))
                return result
            finally:
                _release(condition)
        finally:
            _close_uia(ole32, uia, owns_com)
    except Exception:
        return []


def _clean_text(value):
    value = unicodedata.normalize("NFKC", str(value or ""))
    return " ".join(value.split()).casefold()


def _exe_parts(exe):
    basename = re.split(r"[\\/]", str(exe or ""))[-1]
    basename = _clean_text(basename)
    parts = {basename} if basename else set()
    if basename.endswith(".exe"):
        parts.add(basename[:-4])
    return {part for part in parts if part}


def _title_suffix(title_key):
    parts = re.split(r"\s+[-\u2013\u2014]\s+", title_key)
    if len(parts) > 1 and parts[-1] != title_key:
        return parts[-1]
    return ""


def _window_rows(windows):
    rows = []
    seen_hwnds = set()
    for window in windows:
        if not isinstance(window, dict):
            continue
        try:
            hwnd = int(window.get("hwnd", 0))
        except (TypeError, ValueError):
            continue
        if not hwnd or hwnd in seen_hwnds:
            continue
        seen_hwnds.add(hwnd)
        title_key = _clean_text(window.get("title", ""))
        exe_keys = _exe_parts(window.get("exe", ""))
        stem = min(exe_keys, key=len) if exe_keys else ""
        rows.append(
            {
                "hwnd": hwnd,
                "title": title_key,
                "stem": stem,
                "suffix": _title_suffix(title_key),
                "tokens": set(exe_keys),
            }
        )

    suffix_counts = Counter(
        (row["stem"], row["suffix"]) for row in rows if row["stem"] and row["suffix"]
    )
    for row in rows:
        if row["suffix"] and suffix_counts[(row["stem"], row["suffix"])] > 1:
            row["tokens"].add(row["suffix"])
    return rows


def match_buttons(buttons, windows):
    """Match taskbar buttons to candidate window handles without fuzzy guesses.

    A complete window-title match is strongest.  If no title matches exactly,
    the button text may exactly match an executable basename/stem or a repeated
    final dash-delimited title component.  Every input button produces one
    ``((left, top, right, bottom), [hwnd, ...])`` entry; grouped buttons can
    therefore carry several handles.  Substrings are never used as evidence.
    """
    rows = _window_rows(windows)
    result = []
    for button in buttons:
        try:
            name, left, top, right, bottom = button
        except (TypeError, ValueError):
            continue
        rect = (int(left), int(top), int(right), int(bottom))
        key = _clean_text(name)
        key = re.sub(r"\s+[-–—]\s+\d+ running windows?\.?$", "", key)
        aliases = {"google chrome":"chrome", "microsoft edge":"msedge", "file explorer":"explorer", "mozilla firefox":"firefox"}
        matches = []
        if key:
            matches = [row for row in rows if row["title"] == key]
            if not matches:
                matches = [row for row in rows if key in row["tokens"]]
            if not matches:
                application = aliases.get(key) or aliases.get(_title_suffix(key)) or _title_suffix(key)
                if application:
                    matches = [row for row in rows if application in row["tokens"]]
        result.append((rect, [row["hwnd"] for row in matches]))
    return result


