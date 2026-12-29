# -*- coding: utf-8 -*-
"""WallTV for Windows —— 桌面壁挂电视（四角透视版）。

对应 macOS 版 WallTV.swift 的 Windows 实现：
透明分层窗口挂在桌面图标之下，ffmpeg 拉央视直播，OpenCV 做四角透视；
托盘图标 / 三击电视弹出节目单 / 四角编辑模式 / config.json 与原版字段兼容。
"""

from __future__ import annotations

import ctypes
import sys
import time
import winreg

import numpy as np
from PIL import Image, ImageDraw

from config import (CONFIG_PATH, DATA_DIR, EDIT_FLAG, MENU_FLAG, Config, log)
from editor import Editor
from player import HLSPlayer
from render import TVRenderer, point_in_quad, quad_center
from win32util import (HWND_TOPMOST, LowLevelMouseHook, LayeredWindow, SW_HIDE,
                       TrayIcon, WM_COMMAND, WM_DESTROY, WM_LBUTTONDBLCLK,
                       WM_LBUTTONUP, WM_RBUTTONUP, WM_TIMER, WM_TRAY, WM_TRIPLE,
                       create_hidden_window, find_desktop_host, raise_above_desktop_icons,
                       screen_size, show_popup, user32, wt)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "WallTVWin"


def enable_dpi_awareness() -> None:
    """让进程使用物理像素坐标，避免全局鼠标钩子坐标与窗口/四角坐标在不同 DPI 下错位。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


enable_dpi_awareness()
_MUTEX_HANDLE = None


def acquire_single_instance() -> bool:
    """命名互斥量防止重复启动留下多台电视。"""
    global _MUTEX_HANDLE
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wt.HANDLE
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    _MUTEX_HANDLE = k32.CreateMutexW(None, False, "Local\\WallTVWin_SingleInstance")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def make_icon() -> str:
    """生成托盘 TV 图标（仅首次）。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "icon.ico"
    if path.exists():
        return str(path)
    try:
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 5, 30, 26), radius=4, fill=(28, 28, 32, 255),
                            outline=(90, 195, 255, 255), width=2)
        d.rectangle((5, 8, 27, 22), fill=(24, 118, 196, 255))
        d.polygon([(16, 20), (13, 13), (19, 13)], fill=(255, 255, 255, 255))
        d.line([(11, 29), (21, 29)], fill=(90, 195, 255, 255), width=2)
        d.line([(16, 26), (16, 29)], fill=(90, 195, 255, 255), width=2)
        img.save(str(path), format="ICO", sizes=[(16, 16), (32, 32)])
    except Exception as e:
        log(f"icon gen failed: {e}")
    return str(path)


def is_autostart() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_WRITE) as k:
            if on:
                from pathlib import Path
                pyw = Path(sys.executable).with_name("pythonw.exe")
                exe = str(pyw) if pyw.exists() else sys.executable
                cmd = f'"{exe}" "{__file__}"'
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
            else:
                winreg.DeleteValue(k, RUN_NAME)
    except OSError as e:
        log(f"autostart error: {e}")


class WallTVApp:
    def __init__(self):
        self.w, self.h = screen_size()
        self.config = Config(self.w, self.h)
        self.renderer = TVRenderer()
        self.player = HLSPlayer()
        self.running = True

        self.host = find_desktop_host()
        self.tv = LayeredWindow("WallTVLayerClass", parent=self.host)
        self.editor = Editor(self.on_edit_change, self.on_edit_done)
        self.hidden = create_hidden_window("WallTVMsgClass", self._msgproc)
        self.tray = TrayIcon(self.hidden, make_icon(), "壁挂电视 WallTV")
        self.hook = LowLevelMouseHook(self.on_global_click)
        self.hook.start()

        self.taps: list[float] = []
        self.global_taps: list[float] = []
        self.banner: str | None = None
        self.banner_until = 0.0
        self.banner_shown = False
        self._pending_banner: str | None = self.config.current["name"]
        self.last_frame_id = None
        self.last_render = 0.0
        self.last_preview = None       # (premul_bgra, x0, y0)
        self.last_editor_refresh = 0.0
        self.tick_no = 0
        self.host_check_no = 0
        self._restarting = False

        user32.SetTimer(self.hidden, 1, 50, None)
        log(f"launched win v1 screen={self.w}x{self.h} host={self.host} hook={bool(self.hook.hhook)}")

        self.player.play(self.config.current, self.config.muted, self.config.volume)
        self.apply_quad(self.config.corners, force=True)

    # ---- 消息循环 ----

    def _msgproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            ev = lparam & 0xFFFF
            if ev in (WM_RBUTTONUP, WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self.show_tray_menu()
            return 0
        if msg == WM_TRIPLE:
            x, y = wparam, lparam
            self.show_channel_popup(int(x), int(y))
            return 0
        if msg == WM_COMMAND:
            self.on_menu(int(wparam & 0xFFFF))
            return 0
        if msg == WM_TIMER:
            self.tick()
            return 0
        if msg == WM_DESTROY:
            self.running = False
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self) -> None:
        msg = wt.MSG()
        try:
            while self.running:
                rc = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if rc <= 0:
                    break
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        self.hook.stop()
        self.player.stop()
        self.tray.remove()
        user32.KillTimer(self.hidden, 1)
        self.editor.win.close()
        self.tv.close()
        log("exited")

    # ---- 频道与菜单 ----

    def set_banner(self, text: str) -> None:
        self.banner = text
        self.banner_until = time.time() + 2.5
        self.last_render = 0.0  # 强制重绘

    def pick_channel(self, idx: int) -> None:
        if not (0 <= idx < len(self.config.channels)):
            return
        self.config.selected = idx
        self.config.save()
        ch = self.config.current
        self.player.play(ch, self.config.muted, self.config.volume)
        self._pending_banner = ch["name"]
        log(f"picked {ch['name']}")

    def on_menu(self, mid: int) -> None:
        if 1000 <= mid < 1000 + len(self.config.channels):
            self.pick_channel(mid - 1000)
        elif mid == 2001:
            self.start_edit()
        elif mid == 2002:
            self.player.reconnect()
        elif mid == 2003:
            self.config.muted = not self.config.muted
            if not self.config.muted and self.config.volume <= 0:
                self.config.volume = 0.5
            self.config.save()
            self.player.set_audio(self.config.muted, self.config.volume)
            log(f"muted={self.config.muted} volume={self.config.volume}")
        elif mid == 2004:
            set_autostart(not is_autostart())
        elif mid == 2005:
            self.running = False
            user32.PostMessageW(self.hidden, WM_DESTROY, 0, 0)

    def channel_items(self) -> list[tuple]:
        items = []
        for i, ch in enumerate(self.config.channels):
            items.append((1000 + i, ch["name"], i == self.config.selected, True))
        return items

    def show_tray_menu(self) -> None:
        items = self.channel_items()
        items.append((0, None, False, False))
        items.append((2001, "调整位置…", False, True))
        items.append((2002, "重新连接", False, True))
        items.append((2003, "取消静音" if self.config.muted else "静音", False, True))
        items.append((2004, "开机自启", is_autostart(), True))
        items.append((0, None, False, False))
        items.append((2005, "退出", False, True))
        import win32util
        x, y = self._cursor_pos()
        mid = win32util.show_popup(self.hidden, items, x, y)
        log(f"tray menu -> {mid}")
        if mid:
            self.on_menu(mid)

    def show_channel_popup(self, x: int, y: int) -> None:
        items = self.channel_items()
        items.append((0, None, False, False))
        items.append((2001, "调整位置…", False, True))
        items.append((2002, "重新连接", False, True))
        import win32util
        mid = win32util.show_popup(self.hidden, items, x, y)
        log(f"channel menu -> {mid}")
        if mid:
            self.on_menu(mid)

    @staticmethod
    def _cursor_pos() -> tuple[int, int]:
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    # ---- 三击检测 ----

    def on_global_click(self, x: int, y: int) -> None:
        if self.editor.active:
            return
        if not point_in_quad(self.config.corners, x, y):
            return
        now = time.time()
        self.global_taps = [t for t in self.global_taps if now - t < 1.6]
        self.global_taps.append(now)
        log(f"global click in tv n={len(self.global_taps)}")
        if len(self.global_taps) >= 3:
            self.global_taps.clear()
            user32.PostMessageW(self.hidden, WM_TRIPLE, x, y)

    # ---- 四角编辑 ----

    def start_edit(self) -> None:
        if self.editor.active:
            return
        self.global_taps.clear()
        self.editor.start(self.config.corners, self.last_preview)

    def on_edit_change(self, quad) -> None:
        self.last_preview = None
        self.apply_quad(quad, force=True)

    def on_edit_done(self, quad) -> None:
        if quad is not None:
            self.config.corners = [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in quad]
            self.config.save()
        try:
            EDIT_FLAG.unlink(missing_ok=True)
        except OSError:
            pass
        self.apply_quad(self.config.corners, force=True)

    # ---- 渲染与巡检 ----

    def apply_quad(self, quad, force: bool = False) -> None:
        self.last_render = 0.0
        self.render_frame(force=True)

    def render_frame(self, force: bool = False) -> None:
        frame, age = self.player.latest_frame()
        if self._pending_banner and frame is not None:
            # 新频道第一帧到达后才开始显示 2.5 秒频道名横幅（与原版观感一致）
            self.banner = self._pending_banner
            self.banner_until = time.time() + 2.5
            self._pending_banner = None
            force = True
        fid = (self.player.restarts, self.player.frame_time)
        banner_on = bool(self.banner and time.time() < self.banner_until)
        if self.banner_shown and not banner_on:
            # 横幅刚过期：强制重绘一帧把横幅清掉（即使视频冻住）
            force = True
            self.banner_shown = False
        elif banner_on:
            self.banner_shown = True
        if not force and fid == self.last_frame_id and not banner_on:
            return
        if frame is None and not force:
            return
        self.last_frame_id = fid
        tv = self.renderer.compose(frame, self.banner if banner_on else None)
        bgra, x0, y0 = self.renderer.warp(tv, self.editor.quad if self.editor.active
                                          else self.config.corners)
        self.last_preview = (bgra, x0, y0)
        if self.editor.active:
            self.editor.set_preview(self.last_preview)
            if time.time() - self.last_editor_refresh > 0.12:
                self.last_editor_refresh = time.time()
                self.editor.draw()
        else:
            self.tv.present(bgra, x0, y0)
            raise_above_desktop_icons(self.tv.hwnd)
        self.last_render = time.time()

    def tick(self) -> None:
        self.tick_no += 1
        # 直播帧渲染
        self.render_frame()
        # 卡顿/断流兜底：首帧最多等 15 秒；已有画面后连续 10 秒无新帧即重连/切备用源
        frame, age = self.player.latest_frame()
        now = time.time()
        since_start = now - self.player.started_at
        stalled = ((frame is None and since_start > 15.0)
                   or (frame is not None and age > 10.0))
        if stalled and self.player.source and not self._restarting:
            log(f"stall frame={'none' if frame is None else 'old'} age={age:.1f}s since_start={since_start:.1f}s -> reconnect")
            self._restarting = True
            self.player.reconnect(advance=len(self.player.sources) > 1)
            self._restarting = False
        # 每 ~0.5 秒重新压到桌面图标层之下
        if self.tick_no % 10 == 0 and not self.editor.active:
            raise_above_desktop_icons(self.tv.hwnd)
        # 每 2 秒检查宿主窗口是否变化（桌面刷新可能重建 WorkerW）
        self.host_check_no += 1
        if self.host_check_no % 40 == 0:
            host = find_desktop_host()
            if host != self.host:
                log(f"desktop host changed {self.host} -> {host}")
                self.host = host
                user32.SetParent(self.tv.hwnd, host)
                raise_above_desktop_icons(self.tv.hwnd)
        # 外部标记文件（与 macOS 版 edit.on / menu.on 一致）
        if EDIT_FLAG.exists() and not self.editor.active:
            self.start_edit()
        if MENU_FLAG.exists() and not self.editor.active:
            try:
                MENU_FLAG.unlink(missing_ok=True)
            except OSError:
                pass
            cx, cy = quad_center(self.config.corners)
            user32.PostMessageW(self.hidden, WM_TRIPLE, cx, cy)


def selftest() -> None:
    """无窗口自测：验证配置、合成、透视、三击命中。"""
    w, h = screen_size()
    cfg = Config(w, h)
    ren = TVRenderer()
    dummy = np.zeros((358, 656, 3), dtype=np.uint8)
    dummy[:, :] = (180, 120, 40)
    tv = ren.compose(dummy, cfg.current["name"])
    bgra, x0, y0 = ren.warp(tv, cfg.corners)
    assert tv.shape == (382, 680, 3)
    assert bgra.shape[2] == 4 and bgra[:, :, 3].max() == 255
    assert np.count_nonzero(bgra[:, :, 3]) > 10000
    cx, cy = quad_center(cfg.corners)
    assert point_in_quad(cfg.corners, cx, cy)
    assert not point_in_quad(cfg.corners, 10, 10)
    out = DATA_DIR / "selftest_preview.png"
    Image.fromarray(bgra[:, :, [2, 1, 0, 3]], "RGBA").save(str(out))
    print(f"OK screen={w}x{h} corners={cfg.corners} bbox=({x0},{y0},{bgra.shape[1]}x{bgra.shape[0]})")
    print(f"config={CONFIG_PATH}")
    print(f"preview={out}")
    log("selftest passed")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        if not acquire_single_instance():
            log("already running, exit")
            sys.exit(0)
        WallTVApp().run()
