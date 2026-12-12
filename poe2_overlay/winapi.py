"""Windows-only window style tweaks. Only touches our own overlay window."""

from __future__ import annotations

import sys

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000


def apply_overlay_styles(hwnd: int, click_through: bool) -> None:
    """Keep the overlay from taking focus and, if asked, let clicks pass through it."""
    if sys.platform != "win32" or not hwnd:
        return
    import ctypes

    user32 = ctypes.windll.user32
    get = user32.GetWindowLongPtrW if hasattr(user32, "GetWindowLongPtrW") else user32.GetWindowLongW
    set_ = user32.SetWindowLongPtrW if hasattr(user32, "SetWindowLongPtrW") else user32.SetWindowLongW
    style = get(hwnd, GWL_EXSTYLE)
    style |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    if click_through:
        style |= WS_EX_TRANSPARENT
    else:
        style &= ~WS_EX_TRANSPARENT
    set_(hwnd, GWL_EXSTYLE, style)


def foreground_is(expected_path: str | tuple[str, ...]) -> bool:
    """Check only the foreground window's executable path, never game memory."""
    if sys.platform != "win32":
        return True
    import ctypes as c
    from ctypes import wintypes as w
    import os

    u, k = c.windll.user32, c.windll.kernel32
    u.GetForegroundWindow.restype = w.HWND
    u.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    u.IsIconic.argtypes = [w.HWND]
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    k.CloseHandle.argtypes = [w.HANDLE]
    hwnd = u.GetForegroundWindow()
    if not hwnd or u.IsIconic(hwnd):
        return False
    pid = w.DWORD()
    if not u.GetWindowThreadProcessId(hwnd, c.byref(pid)):
        return False
    handle = k.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return False
    try:
        buf = c.create_unicode_buffer(32768)
        n = w.DWORD(len(buf))
        if not k.QueryFullProcessImageNameW(handle, 0, buf, c.byref(n)):
            return False
        paths = (expected_path,) if isinstance(expected_path, str) else expected_path
        return any(os.path.normcase(buf.value) == os.path.normcase(p) for p in paths)
    finally:
        k.CloseHandle(handle)

def place_market(hwnd: int, on_top: bool, *, reveal: bool = False) -> None:
    """Show and raise only our interactive market dialog."""
    if sys.platform != "win32" or not hwnd:
        return
    import ctypes as c
    from ctypes import wintypes as t
    u = c.windll.user32
    u.SetWindowPos.argtypes = [t.HWND, t.HWND, c.c_int, c.c_int, c.c_int, c.c_int, t.UINT]
    u.ShowWindow.argtypes = [t.HWND, c.c_int]
    if reveal:
        u.ShowWindow(hwnd, 9)  # SW_RESTORE; overrides the background launch's first-show setting.
    u.SetWindowPos(hwnd, -1 if on_top else -2, 0, 0, 0, 0,
                   0x0001 | 0x0002 | (0x0040 if reveal else 0x0010))
