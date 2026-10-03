"""The Win32 bits Qt doesn't expose: clipboard ownership and privacy flags, focus, synthetic paste, hotkeys."""
import ctypes
import os
import winreg
from ctypes import wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
shell32 = ctypes.WinDLL("shell32")
_version = ctypes.WinDLL("version")


def _sig(fn, args, res):
    fn.argtypes, fn.restype = args, res


_sig(user32.GetForegroundWindow, [], wt.HWND)
_sig(user32.SetForegroundWindow, [wt.HWND], wt.BOOL)
_sig(user32.BringWindowToTop, [wt.HWND], wt.BOOL)
_sig(user32.IsIconic, [wt.HWND], wt.BOOL)
_sig(user32.IsWindow, [wt.HWND], wt.BOOL)
_sig(user32.ShowWindow, [wt.HWND, ctypes.c_int], wt.BOOL)
_sig(user32.GetWindowThreadProcessId, [wt.HWND, ctypes.POINTER(wt.DWORD)], wt.DWORD)
_sig(user32.AttachThreadInput, [wt.DWORD, wt.DWORD, wt.BOOL], wt.BOOL)
_sig(user32.GetAncestor, [wt.HWND, wt.UINT], wt.HWND)
_sig(user32.GetClipboardOwner, [], wt.HWND)
_sig(user32.RegisterClipboardFormatW, [wt.LPCWSTR], wt.UINT)
_sig(user32.IsClipboardFormatAvailable, [wt.UINT], wt.BOOL)
_sig(user32.OpenClipboard, [wt.HWND], wt.BOOL)
_sig(user32.CloseClipboard, [], wt.BOOL)
_sig(user32.GetClipboardData, [wt.UINT], wt.HANDLE)
_sig(user32.GetAsyncKeyState, [ctypes.c_int], ctypes.c_short)
_sig(user32.RegisterHotKey, [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT], wt.BOOL)
_sig(user32.UnregisterHotKey, [wt.HWND, ctypes.c_int], wt.BOOL)
_sig(kernel32.GetCurrentThreadId, [], wt.DWORD)
_sig(kernel32.GlobalLock, [wt.HGLOBAL], ctypes.c_void_p)
_sig(kernel32.GlobalUnlock, [wt.HGLOBAL], wt.BOOL)
_sig(kernel32.GlobalSize, [wt.HGLOBAL], ctypes.c_size_t)
_sig(kernel32.OpenProcess, [wt.DWORD, wt.BOOL, wt.DWORD], wt.HANDLE)
_sig(kernel32.QueryFullProcessImageNameW, [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)], wt.BOOL)
_sig(kernel32.CloseHandle, [wt.HANDLE], wt.BOOL)
_sig(kernel32.OpenMutexW, [wt.DWORD, wt.BOOL, wt.LPCWSTR], wt.HANDLE)
_sig(dwmapi.DwmSetWindowAttribute, [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD], ctypes.c_long)
_sig(shell32.SetCurrentProcessExplicitAppUserModelID, [wt.LPCWSTR], ctypes.c_long)
_sig(_version.GetFileVersionInfoSizeW, [wt.LPCWSTR, ctypes.POINTER(wt.DWORD)], wt.DWORD)
_sig(_version.GetFileVersionInfoW, [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p], wt.BOOL)
_sig(_version.VerQueryValueW, [ctypes.c_void_p, wt.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                               ctypes.POINTER(wt.UINT)], wt.BOOL)


def set_app_id(app_id):
    try:
        shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def _colorref(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16) | int(h[2:4], 16) << 8 | int(h[4:6], 16) << 16


def _dwm(hwnd, attr, value):
    v = ctypes.c_int(value)
    dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))


def style_titlebar(hwnd, caption, text, border, dark=True):
    _dwm(hwnd, 20, 1 if dark else 0)
    _dwm(hwnd, 35, _colorref(caption))
    _dwm(hwnd, 36, _colorref(text))
    _dwm(hwnd, 34, _colorref(border))


def apps_dark():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return True


# -- processes ---------------------------------------------------------------
def _pid_of(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def process_path(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(520), wt.DWORD(520)
        return buf.value if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) else ""
    finally:
        kernel32.CloseHandle(handle)


_names = {}


def app_name(path):
    """A program's friendly name ('Google Chrome' for chrome.exe), falling back to the file name."""
    if path in _names:
        return _names[path]
    name = os.path.splitext(os.path.basename(path))[0] or "Unknown"
    try:
        size = _version.GetFileVersionInfoSizeW(path, None)
        if size:
            data = ctypes.create_string_buffer(size)
            if _version.GetFileVersionInfoW(path, 0, size, data):
                ptr, n = ctypes.c_void_p(), wt.UINT()
                langs = []
                if _version.VerQueryValueW(data, r"\VarFileInfo\Translation", ctypes.byref(ptr), ctypes.byref(n)):
                    pairs = (wt.WORD * (n.value // 2)).from_address(ptr.value)
                    langs = [f"{pairs[i]:04x}{pairs[i + 1]:04x}" for i in range(0, len(pairs) - 1, 2)]
                for lang in langs + ["040904b0", "040904e4"]:
                    if _version.VerQueryValueW(data, rf"\StringFileInfo\{lang}\FileDescription",
                                               ctypes.byref(ptr), ctypes.byref(n)) and n.value > 1:
                        desc = ctypes.wstring_at(ptr.value, n.value - 1).strip()
                        if desc:
                            name = desc
                            break
    except Exception:
        pass
    _names[path] = name
    return name


# -- clipboard -----------------------------------------------------------------
_EXCLUDE = user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
_IGNORE = user32.RegisterClipboardFormatW("Clipboard Viewer Ignore")
_HISTORY = user32.RegisterClipboardFormatW("CanIncludeInClipboardHistory")


def clipboard_owner():
    """(pid, exe path) of the app that put the current clipboard contents there, or (0, '')."""
    hwnd = user32.GetClipboardOwner()
    if not hwnd:
        return 0, ""
    pid = _pid_of(hwnd)
    return pid, process_path(pid)


def clipboard_private():
    """True when the copying app asked clipboard history tools not to record this (password managers do)."""
    if user32.IsClipboardFormatAvailable(_EXCLUDE) or user32.IsClipboardFormatAvailable(_IGNORE):
        return True
    if user32.IsClipboardFormatAvailable(_HISTORY) and user32.OpenClipboard(None):
        try:
            h = user32.GetClipboardData(_HISTORY)
            if h and kernel32.GlobalSize(h) >= 4:
                p = kernel32.GlobalLock(h)
                try:
                    return wt.DWORD.from_address(p).value == 0
                finally:
                    kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()
    return False


def ignore_requested():
    """Another of our tools (Listen) is borrowing the clipboard for a moment and asked us not to record it."""
    handle = kernel32.OpenMutexW(0x00100000, False, r"Local\ClipsIgnoreCopy")  # SYNCHRONIZE
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return False


# -- focus and pasting -------------------------------------------------------
def foreground():
    return user32.GetForegroundWindow()


def window_pid(hwnd):
    return _pid_of(hwnd) if hwnd else 0


def is_window(hwnd):
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def force_foreground(hwnd):
    """Bring a window to the front and give it keyboard focus. Returns True if it worked."""
    if not is_window(hwnd):
        return False
    if user32.GetForegroundWindow() == hwnd:
        return True
    fg = user32.GetForegroundWindow()
    me = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(other and other != me and user32.AttachThreadInput(me, other, True))
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, other, False)
    return user32.GetForegroundWindow() == hwnd


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


_sig(user32.SendInput, [wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int], wt.UINT)
VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN, VK_V = 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x56


def _keys(*events):
    arr = (_INPUT * len(events))()
    for i, (vk, up) in enumerate(events):
        arr[i].type = 1  # INPUT_KEYBOARD
        arr[i].u.ki = _KEYBDINPUT(vk, 0, 2 if up else 0, 0, 0)
    return user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT)) == len(events)


def send_paste(target):
    """Press Ctrl+V, but only if `target` really has focus, so nothing ever lands in the wrong window."""
    if user32.GetForegroundWindow() != target:
        return False
    held = [vk for vk in (VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN) if user32.GetAsyncKeyState(vk) & 0x8000]
    return _keys(*[(vk, True) for vk in held], (VK_CONTROL, False), (VK_V, False), (VK_V, True), (VK_CONTROL, True))


# -- global hotkeys ----------------------------------------------------------
_MODS = {"ctrl": 0x2, "alt": 0x1, "shift": 0x4, "meta": 0x8, "win": 0x8}
_KEYNAMES = {"SPACE": 0x20, "PGUP": 0x21, "PGDOWN": 0x22, "END": 0x23, "HOME": 0x24, "LEFT": 0x25, "UP": 0x26,
             "RIGHT": 0x27, "DOWN": 0x28, "INS": 0x2D, "DEL": 0x2E, ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD,
             ".": 0xBE, "/": 0xBF, "`": 0xC0, "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE}


def parse_hotkey(text):
    parts = [p.strip() for p in (text or "").split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods = 0
    for p in parts[:-1]:
        if p.lower() not in _MODS:
            return None
        mods |= _MODS[p.lower()]
    key = parts[-1].upper()
    if len(key) == 1 and key.isalnum():
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x6F + int(key[1:])
    else:
        vk = _KEYNAMES.get(key)
    return (mods, vk) if vk else None


def register_hotkey(hwnd, hotkey_id, text):
    parsed = parse_hotkey(text)
    if not parsed:
        return False
    mods, vk = parsed
    return bool(user32.RegisterHotKey(hwnd, hotkey_id, mods | 0x4000, vk))


def unregister_hotkey(hwnd, hotkey_id):
    user32.UnregisterHotKey(hwnd, hotkey_id)


# -- start with Windows --------------------------------------------------------
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enabled, command, name="Clips"):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
