# -*- coding: utf-8 -*-
"""Win32 底层封装：桌面壁纸层、分层窗口绘制、托盘、弹出菜单、全局鼠标钩子。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes as wt
import os

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
shell32 = ctypes.windll.shell32
kernel32 = ctypes.windll.kernel32

# ---- 常量 ----
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_CLIPSIBLINGS = 0x04000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SW_HIDE = 0
SW_SHOW = 5
CS_DBLCLKS = 0x0008
HWND_BOTTOM = 0xFFFFFFFFFFFFFFFF  # -1 as 64-bit pointer
HWND_TOP = 0
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0
BI_RGB = 0

WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_MOUSEMOVE = 0x0200
WM_KEYDOWN = 0x0100
WM_RBUTTONUP = 0x0205
WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_TRIPLE = WM_APP + 2

WH_MOUSE_LL = 14
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
IDI_APPLICATION = 32512
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010

MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
MF_CHECKED = 0x00000008
MF_UNCHECKED = 0x00000000
MF_DISABLED = 0x00000002
MF_GRAYED = 0x00000001
TPM_LEFTALIGN = 0x0000
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

# ---- 结构体 ----
class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", wt.LONG), ("cy", wt.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT), ("lpfnWndProc", ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
        ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
        ("uTimeout", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
        ("guidItem", GUID), ("hBalloonIcon", wt.HICON),
    ]


# ---- 函数签名（64 位安全） ----
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
ENUMWINDOWSPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)

user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND,
                                   wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
user32.RegisterClassW.restype = wt.ATOM
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_void_p]
user32.ShowWindow.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.restype = wt.BOOL
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.UpdateLayeredWindow.restype = wt.BOOL
user32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.POINTER(POINT),
                                       ctypes.POINTER(SIZE), wt.HDC, ctypes.POINTER(POINT),
                                       wt.COLORREF, ctypes.POINTER(BLENDFUNCTION), wt.DWORD]
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.restype = ctypes.c_int
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.FindWindowW.restype = wt.HWND
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowExW.restype = wt.HWND
user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.EnumWindows.restype = wt.BOOL
user32.EnumWindows.argtypes = [ENUMWINDOWSPROC, wt.LPARAM]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                                       wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.PostMessageW.restype = wt.BOOL
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetMessageW.restype = ctypes.c_int
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.SetTimer.restype = ctypes.c_size_t
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.CreatePopupMenu.restype = wt.HMENU
user32.CreatePopupMenu.argtypes = []
user32.AppendMenuW.restype = wt.BOOL
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.TrackPopupMenuEx.restype = ctypes.c_int
user32.TrackPopupMenuEx.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                                    wt.HWND, ctypes.c_void_p]
user32.DestroyMenu.restype = wt.BOOL
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.SetForegroundWindow.restype = wt.BOOL
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetForegroundWindow.argtypes = []
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.AttachThreadInput.restype = wt.BOOL
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.BringWindowToTop.restype = wt.BOOL
user32.BringWindowToTop.argtypes = [wt.HWND]
kernel32.GetCurrentThreadId.restype = wt.DWORD
kernel32.GetCurrentThreadId.argtypes = []
user32.LoadImageW.restype = wt.HANDLE
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int,
                              ctypes.c_int, wt.UINT]
user32.LoadIconW.restype = wt.HICON
user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.LoadCursorW.restype = wt.HANDLE
user32.LoadCursorW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.UnhookWindowsHookEx.restype = wt.BOOL
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.SetCapture.restype = wt.HWND
user32.SetCapture.argtypes = [wt.HWND]
user32.ReleaseCapture.restype = wt.BOOL
user32.ReleaseCapture.argtypes = []
user32.SetFocus.restype = wt.HWND
user32.SetFocus.argtypes = [wt.HWND]
user32.SetParent.restype = wt.HWND
user32.SetParent.argtypes = [wt.HWND, wt.HWND]
user32.GetCursorPos.restype = wt.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
shell32.Shell_NotifyIconW.restype = wt.BOOL
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]

gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.DeleteDC.restype = wt.BOOL
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(BITMAPINFO), wt.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.DeleteObject.restype = wt.BOOL
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]

_HINST = kernel32.GetModuleHandleW(None)
_CLASSES: dict[str, WNDPROC] = {}


def register_class(name: str, wndproc, style: int = 0) -> None:
    """注册窗口类；wndproc 可为 None（使用 DefWindowProc）。"""
    if name in _CLASSES:
        return
    if wndproc is None:
        cb = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))
    else:
        cb = WNDPROC(wndproc)
    cls = WNDCLASSW()
    cls.style = style
    cls.lpfnWndProc = ctypes.cast(cb, ctypes.c_void_p)
    cls.hInstance = _HINST
    cls.hCursor = user32.LoadCursorW(None, ctypes.cast(32512, wt.LPCWSTR))  # IDC_ARROW
    cls.lpszClassName = name
    user32.RegisterClassW(ctypes.byref(cls))
    _CLASSES[name] = cb  # 保持回调存活


def create_hidden_window(class_name: str, wndproc) -> int:
    """创建屏幕外的辅助窗口：可见标志为真以便能取得前台焦点（弹出菜单需要），但不在屏幕内显示。"""
    register_class(class_name, wndproc)
    return user32.CreateWindowExW(WS_EX_TOOLWINDOW, class_name, None, WS_POPUP | WS_VISIBLE,
                                  -32000, -32000, 1, 1, 0, None, _HINST, None)


def screen_size() -> tuple[int, int]:
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def ui_scale() -> float:
    """系统 DPI 缩放系数（96 DPI = 1.0）。"""
    try:
        return max(1.0, user32.GetDpiForSystem() / 96.0)
    except Exception:
        return 1.0


def find_desktop_host() -> int:
    """找到承载桌面图标的 WorkerW（Win10/11），找不到则退回 Progman。"""
    progman = user32.FindWindowW("Progman", None)
    if progman:
        res = ctypes.c_size_t()
        # 触发 Explorer 创建 WorkerW 承载 SHELLDLL_DefView
        user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(res))

    found = []

    @ENUMWINDOWSPROC
    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        if buf.value == "WorkerW":
            if user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(cb, 0)
    host = found[0] if found else progman
    return host or user32.GetDesktopWindow()


class LayeredCanvas:
    """32 位 BGRA 预乘 DIB 画布，配合 UpdateLayeredWindow 显示任意透明图形。"""

    def __init__(self, w: int, h: int):
        self.w = 0
        self.h = 0
        self.hdc = gdi32.CreateCompatibleDC(None)
        self.hbmp = None
        self.old_bmp = None
        self.bits = ctypes.c_void_p()
        self.resize(max(1, w), max(1, h))

    def resize(self, w: int, h: int) -> None:
        w, h = max(1, int(w)), max(1, int(h))
        if w == self.w and h == self.h and self.hbmp:
            return
        if self.hbmp:
            gdi32.SelectObject(self.hdc, self.old_bmp)
            gdi32.DeleteObject(self.hbmp)
            self.hbmp = None
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # 顶向下
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        self.bits = ctypes.c_void_p()
        self.hbmp = gdi32.CreateDIBSection(self.hdc, ctypes.byref(bmi), DIB_RGB_COLORS,
                                           ctypes.byref(self.bits), None, 0)
        self.old_bmp = gdi32.SelectObject(self.hdc, self.hbmp)
        self.w, self.h = w, h

    def present(self, hwnd: int, bgra, x: int = 0, y: int = 0) -> None:
        """bgra: (h, w, 4) uint8，BGRA 顺序，RGB 需预乘 alpha。"""
        import numpy as np
        h, w = bgra.shape[:2]
        self.resize(w, h)
        arr = np.ascontiguousarray(bgra, dtype=np.uint8)
        ctypes.memmove(self.bits, arr.ctypes.data, arr.nbytes)
        hdc_screen = user32.GetDC(None)
        try:
            size = SIZE(w, h)
            pt_zero = POINT(0, 0)
            bf = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            user32.UpdateLayeredWindow(hwnd, hdc_screen, None, ctypes.byref(size),
                                       self.hdc, ctypes.byref(pt_zero), 0,
                                       ctypes.byref(bf), ULW_ALPHA)
        finally:
            user32.ReleaseDC(None, hdc_screen)

    def close(self) -> None:
        if self.hbmp:
            gdi32.SelectObject(self.hdc, self.old_bmp)
            gdi32.DeleteObject(self.hbmp)
            self.hbmp = None
        if self.hdc:
            gdi32.DeleteDC(self.hdc)
            self.hdc = None


class LayeredWindow:
    """透明分层窗口；parent 可为桌面 WorkerW（图标之下）或 0（独立顶层）。"""

    def __init__(self, class_name: str, parent: int = 0, wndproc=None,
                 extra_ex: int = 0, topmost: bool = False, no_activate: bool = True,
                 style: int = 0):
        register_class(class_name, wndproc, style=style)
        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW | extra_ex
        if no_activate:
            ex |= WS_EX_NOACTIVATE
        self.parent = parent
        self.hwnd = user32.CreateWindowExW(
            ex, class_name, None, WS_POPUP | WS_VISIBLE | WS_CLIPSIBLINGS,
            0, 0, 1, 1, parent, None, _HINST, None)
        if topmost:
            self.set_topmost(True)
        self.canvas = LayeredCanvas(1, 1)

    def set_topmost(self, on: bool = True) -> None:
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST,
                            0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def move(self, x: int, y: int, w: int, h: int, z: int = HWND_BOTTOM) -> None:
        user32.SetWindowPos(self.hwnd, z, int(x), int(y), max(1, int(w)), max(1, int(h)),
                            SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def present(self, bgra, x: int, y: int) -> None:
        h, w = bgra.shape[:2]
        self.move(x, y, w, h)
        self.canvas.present(self.hwnd, bgra)

    def close(self) -> None:
        self.canvas.close()
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_DESTROY, 0, 0)


def raise_above_desktop_icons(hwnd: int) -> None:
    """把窗口压到其父窗口（WorkerW）子窗口的最底层：壁纸之上、图标之下。"""
    user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def make_popup(items: list[tuple]) -> int:
    """items: (id, text, checked, enabled) 或 (0, None, False, False) 表示分隔线。"""
    menu = user32.CreatePopupMenu()
    for mid, text, checked, enabled in items:
        if text is None:
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        else:
            flags = MF_STRING | (MF_CHECKED if checked else MF_UNCHECKED)
            if not enabled:
                flags |= MF_DISABLED | MF_GRAYED
            user32.AppendMenuW(menu, flags, int(mid), str(text))
    return menu


def _become_foreground(hwnd: int) -> bool:
    """后台进程弹原生菜单前必须取得前台焦点，否则菜单收不到鼠标/键盘事件。"""
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_tid and fg_tid != cur_tid:
        attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
    user32.BringWindowToTop(hwnd)
    ok = bool(user32.SetForegroundWindow(hwnd))
    if attached:
        user32.AttachThreadInput(cur_tid, fg_tid, False)
    return ok and user32.GetForegroundWindow() == hwnd


def show_popup(hwnd: int, items: list[tuple], x: int, y: int) -> int:
    """在屏幕坐标 (x,y) 弹出菜单，返回选中的 id（0 表示取消）。"""
    import time as _t
    menu = make_popup(items)
    try:
        fg_ok = _become_foreground(hwnd)
        _t.sleep(0.02)
        result = user32.TrackPopupMenuEx(menu, TPM_RETURNCMD | TPM_LEFTALIGN | TPM_RIGHTBUTTON,
                                         int(x), int(y), hwnd, None)
        user32.PostMessageW(hwnd, WM_NULL, 0, 0)
        return result
    finally:
        user32.DestroyMenu(menu)


class TrayIcon:
    def __init__(self, hwnd: int, icon_path: str | None = None, tip: str = "壁挂电视 WallTV"):
        self.hwnd = hwnd
        self.data = NOTIFYICONDATAW()
        self.data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        self.data.hWnd = hwnd
        self.data.uID = 1
        self.data.uCallbackMessage = WM_TRAY
        self.data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        hicon = 0
        if icon_path and os.path.exists(icon_path):
            hicon = user32.LoadImageW(None, icon_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        if not hicon:
            hicon = user32.LoadIconW(None, ctypes.cast(IDI_APPLICATION, wt.LPCWSTR))
        self.data.hIcon = hicon
        self.data.szTip = tip
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self.data))

    def set_tip(self, tip: str) -> None:
        self.data.szTip = tip
        self.data.uFlags = NIF_TIP
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self.data))

    def remove(self) -> None:
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self.data))


class LowLevelMouseHook:
    """全局左键监听；回调接收屏幕 (x, y)，必须快速返回。"""

    def __init__(self, on_left_down):
        self.on_left_down = on_left_down
        self.hhook = None
        self._cb = HOOKPROC(self._proc)

    def _proc(self, ncode, wparam, lparam):
        if ncode >= 0 and wparam == WM_LBUTTONDOWN:
            info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            try:
                self.on_left_down(info.pt.x, info.pt.y)
            except Exception:
                pass
        return user32.CallNextHookEx(None, ncode, wparam, lparam)

    def start(self) -> bool:
        self.hhook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._cb, _HINST, 0)
        return bool(self.hhook)

    def stop(self) -> None:
        if self.hhook:
            user32.UnhookWindowsHookEx(self.hhook)
            self.hhook = None
