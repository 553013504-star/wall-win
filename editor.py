# -*- coding: utf-8 -*-
"""四角编辑模式：全屏置顶透明层，拖动四角调透视 / 拖中间整体移动。"""

from __future__ import annotations

import ctypes

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from render import quad_center
from win32util import (CS_DBLCLKS, HWND_TOPMOST, LayeredWindow, SW_HIDE, SW_SHOW, WM_KEYDOWN,
                       WM_LBUTTONDBLCLK, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE, ui_scale,
                       user32)
from config import log


def _font(size: int):
    for name in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        try:
            return ImageFont.truetype("C:/Windows/Fonts/" + name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _pil_to_premul_bgra(img: Image.Image) -> np.ndarray:
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    a = arr[:, :, 3:4] / 255.0
    rgb = arr[:, :, :3][:, :, ::-1] * a  # BGRA 预乘
    return np.concatenate([rgb, arr[:, :, 3:4]], axis=2)


class Editor:
    def __init__(self, on_change, on_done):
        self.on_change = on_change
        self.on_done = on_done
        self.quad: list[list[float]] = []
        self.dragging: int | None = None      # 0..3 为角点，-1 为整体移动
        self.move_start: tuple[float, float] = (0, 0)
        self.move_origin: list[list[float]] = []
        self.active = False
        self.preview = None                   # (premul_bgra, x0, y0)
        self.s = ui_scale()
        self.hit_radius = 18 * self.s
        self.w, self.h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        self.win = LayeredWindow("WallTVEditClass", parent=0,
                                 wndproc=self._wndproc, extra_ex=0, no_activate=False,
                                 style=CS_DBLCLKS)
        user32.ShowWindow(self.win.hwnd, SW_HIDE)
        _EDITORS[id(self.win.hwnd)] = self

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if not self.active:
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        x = ctypes.c_short(lparam & 0xFFFF).value
        y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
        if msg == WM_LBUTTONDOWN:
            idx = self._hit_corner(x, y)
            log(f"edit down ({x},{y}) hit={idx}")
            if idx >= 0:
                self.dragging = idx
            elif _inside(self.quad, x, y):
                self.dragging = -1
                self.move_start = (x, y)
                self.move_origin = [list(p) for p in self.quad]
            if self.dragging is not None:
                # 分层窗口透明区域不触发命中，必须显式捕获鼠标才能拖出画面外
                user32.SetCapture(hwnd)
            return 0
        if msg == WM_MOUSEMOVE and self.dragging is not None:
            if self.dragging >= 0:
                self.quad[self.dragging] = [float(x), float(y)]
            else:
                dx, dy = x - self.move_start[0], y - self.move_start[1]
                self.quad = [[p[0] + dx, p[1] + dy] for p in self.move_origin]
            self.draw()
            self.on_change(self.quad)
            return 0
        if msg == WM_LBUTTONUP:
            if self.dragging is not None:
                self.dragging = None
                user32.ReleaseCapture()
            return 0
        if msg == 0x0215:  # WM_CAPTURECHANGED
            self.dragging = None
            return 0
        if msg == WM_LBUTTONDBLCLK:
            self.finish()
            return 0
        if msg == WM_KEYDOWN and wparam in (13, 27):  # Enter / Esc
            self.finish(save=(wparam == 13))
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _hit_corner(self, x, y) -> int:
        best, best_d = -1, self.hit_radius
        for i, (cx, cy) in enumerate(self.quad):
            d = ((cx - x) ** 2 + (cy - y) ** 2) ** 0.5
            if d < best_d:
                best, best_d = i, d
        return best

    def start(self, quad, preview=None):
        self.quad = [[float(p[0]), float(p[1])] for p in quad]
        self.preview = preview
        self.dragging = None
        self.active = True
        user32.ShowWindow(self.win.hwnd, SW_SHOW)
        self.win.set_topmost(True)
        self.win.move(0, 0, self.w, self.h, HWND_TOPMOST)
        user32.SetForegroundWindow(self.win.hwnd)
        user32.SetFocus(self.win.hwnd)
        self.draw()
        log("edit mode started")

    def finish(self, save: bool = True):
        if not self.active:
            return
        self.active = False
        self.dragging = None
        user32.ShowWindow(self.win.hwnd, SW_HIDE)
        log(f"edit mode finished save={save}")
        self.on_done(self.quad if save else None)

    def set_preview(self, preview):
        self.preview = preview

    def draw(self):
        if not self.active or len(self.quad) != 4:
            return
        canvas = np.zeros((self.h, self.w, 4), dtype=np.float32)  # 预乘 BGRA

        def over(layer: np.ndarray, x: int, y: int):
            h, w = layer.shape[:2]
            x1, y1 = max(0, x), max(0, y)
            x2, y2 = min(self.w, x + w), min(self.h, y + h)
            if x2 <= x1 or y2 <= y1:
                return
            sub = layer[y1 - y:y2 - y, x1 - x:x2 - x]
            dst = canvas[y1:y2, x1:x2]
            dst[:] = sub + dst * (1 - sub[:, :, 3:4] / 255.0)

        if self.preview:
            p, px, py = self.preview
            over(p, px, py)

        s = self.s
        overlay = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        pts = [(int(x), int(y)) for x, y in self.quad]
        # 蓝色虚线框
        line_w = max(2, round(2 * s))
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = max(1, (dx * dx + dy * dy) ** 0.5)
            step = 10.0 * s
            t = 0.0
            while t < length:
                t2 = min(length, t + 6 * s)
                d.line([(a[0] + dx * t / length, a[1] + dy * t / length),
                        (a[0] + dx * t2 / length, a[1] + dy * t2 / length)],
                       fill=(90, 195, 255, 240), width=line_w)
                t += step
        # 四个手柄
        hr = round(7 * s)
        for x, y in pts:
            d.ellipse((x - hr, y - hr, x + hr, y + hr), fill=(255, 255, 255, 255),
                      outline=(40, 140, 255, 255), width=max(2, round(2 * s)))
        # 顶部提示条
        hint = "拖四角调透视 · 拖画面中间整体挪 · 回车保存 / Esc 取消 / 双击空白处完成"
        fnt = _font(round(14 * s))
        box = d.textbbox((0, 0), hint, font=fnt)
        tw, th = box[2] - box[0], box[3] - box[1]
        cx, _ = quad_center(self.quad)
        pad_x, pad_y = round(14 * s), round(8 * s)
        top = round(24 * s)
        px = max(10, min(self.w - tw - pad_x * 2, cx - (tw + pad_x * 2) / 2))
        d.rounded_rectangle((px, top, px + tw + pad_x * 2, top + th + pad_y * 2),
                            radius=round(16 * s), fill=(36, 31, 28, 236))
        d.text((px + pad_x, top + pad_y - box[1]), hint, font=fnt, fill=(255, 255, 255, 255))
        over(_pil_to_premul_bgra(overlay), 0, 0)
        self.win.present(np.clip(canvas, 0, 255).astype(np.uint8), 0, 0)


_EDITORS: dict[int, Editor] = {}


def _inside(quad, x, y) -> bool:
    inside = False
    if len(quad) != 4:
        return False
    j = 3
    for i in range(4):
        ax, ay = quad[i]
        bx, by = quad[j]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
        j = i
    return inside
