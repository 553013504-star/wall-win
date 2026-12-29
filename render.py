# -*- coding: utf-8 -*-
"""电视机身合成 + 四角透视变换（对应原版 Core Image CIPerspectiveTransform）。"""

from __future__ import annotations

import math
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from player import VIDEO_H, VIDEO_W

NOMINAL_W, NOMINAL_H = 680, 382
INSET = 12
RADIUS = 6


def _font(size: int):
    for name in ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "simsun.ttc"):
        path = "C:/Windows/Fonts/" + name
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


class TVRenderer:
    def __init__(self):
        self.body, self.mask = self._make_body()
        self._banner_cache: dict[str, np.ndarray] = {}
        self._banner_font = _font(30)

    @staticmethod
    def _make_body() -> tuple[np.ndarray, np.ndarray]:
        """返回 (BGR 机身, 单通道 alpha 遮罩)。"""
        body = np.zeros((NOMINAL_H, NOMINAL_W, 3), dtype=np.uint8)
        body[:] = (13, 12, 11)  # BGR ≈ srgb(0.045,0.045,0.05)
        mask = np.zeros((NOMINAL_H, NOMINAL_W), dtype=np.uint8)
        cv2.rectangle(mask, (RADIUS, 0), (NOMINAL_W - RADIUS - 1, NOMINAL_H - 1), 255, -1)
        cv2.rectangle(mask, (0, RADIUS), (NOMINAL_W - 1, NOMINAL_H - RADIUS - 1), 255, -1)
        for cx, cy in ((RADIUS, RADIUS), (NOMINAL_W - RADIUS - 1, RADIUS),
                       (RADIUS, NOMINAL_H - RADIUS - 1), (NOMINAL_W - RADIUS - 1, NOMINAL_H - RADIUS - 1)):
            cv2.circle(mask, (cx, cy), RADIUS, 255, -1)
        # 内侧一圈细亮边，模拟玻璃反光
        cv2.rectangle(body, (10, 10), (NOMINAL_W - 11, NOMINAL_H - 11), (26, 26, 26), 2)
        return body, mask

    def _banner(self, text: str) -> np.ndarray:
        if text in self._banner_cache:
            return self._banner_cache[text]
        canvas = Image.new("RGBA", (NOMINAL_W, NOMINAL_H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        bbox = draw.textbbox((0, 0), text, font=self._banner_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 16, 12
        box = (26, 26, 26 + tw + pad_x * 2, 26 + th + pad_y * 2)
        draw.rounded_rectangle(box, radius=9, fill=(0, 0, 0, 168))
        draw.text((box[0] + pad_x, box[1] + pad_y - bbox[1]), text,
                  font=self._banner_font, fill=(255, 255, 255, 255))
        # PIL RGBA -> 预乘 BGRA（用于直接叠加到 BGR 画布）
        arr = np.array(canvas, dtype=np.float32)
        a = arr[:, :, 3:4] / 255.0
        rgb_premul = arr[:, :, :3] * a  # RGB 顺序
        out = np.concatenate([rgb_premul[:, :, ::-1], arr[:, :, 3:4]], axis=2).astype(np.uint8)
        self._banner_cache[text] = out
        return out

    def compose(self, frame: np.ndarray | None, banner: str | None = None) -> np.ndarray:
        """合成完整电视机身 BGR 画面（含频道名横幅）。"""
        canvas = self.body.copy()
        if frame is not None:
            if frame.shape[:2] != (VIDEO_H, VIDEO_W):
                frame = cv2.resize(frame, (VIDEO_W, VIDEO_H), interpolation=cv2.INTER_LINEAR)
            canvas[INSET:INSET + VIDEO_H, INSET:INSET + VIDEO_W] = frame
        if banner:
            ov = self._banner(banner)
            a = ov[:, :, 3:4].astype(np.float32) / 255.0
            canvas = np.clip(canvas * (1 - a) + ov[:, :, :3], 0, 255).astype(np.uint8)
        return canvas

    def warp(self, tv_bgr: np.ndarray, quad: list[list[float]]) -> tuple[np.ndarray, int, int]:
        """把机身画面透视贴到四角，返回 (预乘 BGRA, bbox_x, bbox_y)。"""
        q = np.array(quad, dtype=np.float32)  # TL, TR, BR, BL（屏幕坐标）
        min_x, min_y = np.floor(q[:, 0].min()), np.floor(q[:, 1].min())
        max_x, max_y = np.ceil(q[:, 0].max()), np.ceil(q[:, 1].max())
        x0, y0 = int(min_x), int(min_y)
        w, h = max(1, int(max_x - min_x) + 1), max(1, int(max_y - min_y) + 1)
        local = q - np.array([x0, y0], dtype=np.float32)

        src = np.array([[0, 0], [NOMINAL_W - 1, 0], [NOMINAL_W - 1, NOMINAL_H - 1],
                        [0, NOMINAL_H - 1]], dtype=np.float32)
        H = cv2.getPerspectiveTransform(src, local)
        warped = cv2.warpPerspective(tv_bgr, H, (w, h), flags=cv2.INTER_LINEAR,
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
        alpha = cv2.warpPerspective(self.mask, H, (w, h), flags=cv2.INTER_LINEAR,
                                    borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        a = alpha.astype(np.float32)[:, :, None] / 255.0
        bgra = np.empty((h, w, 4), dtype=np.uint8)
        bgra[:, :, :3] = np.clip(warped * a, 0, 255).astype(np.uint8)  # 预乘 alpha
        bgra[:, :, 3] = alpha
        return bgra, x0, y0


def point_in_quad(quad: list[list[float]], x: float, y: float) -> bool:
    inside = False
    j = len(quad) - 1
    for i in range(len(quad)):
        ax, ay = quad[i]
        bx, by = quad[j]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
        j = i
    return inside


def quad_center(quad: list[list[float]]) -> tuple[int, int]:
    return (int(sum(p[0] for p in quad) / 4), int(sum(p[1] for p in quad) / 4))
