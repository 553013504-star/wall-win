# -*- coding: utf-8 -*-
"""配置与日志：与 macOS 版 WallTV 的 config.json 字段保持兼容。"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

APP_NAME = "WallTVWin"
DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_PATH = DATA_DIR / "config.json"
LOG_PATH = DATA_DIR / "debug.log"
EDIT_FLAG = DATA_DIR / "edit.on"
MENU_FLAG = DATA_DIR / "menu.on"

# 直播源沿用原版 WallTV.swift（取自公开 IPTV 聚合列表，逐台核对过台标）
DEFAULT_CHANNELS = [
    {"name": "CCTV-1 综合", "url": "http://39.165.39.49:19901/tsfile/live/1001_1.m3u8", "backup": ""},
    {"name": "CCTV-2 财经", "url": "http://120.70.60.179:9901/tsfile/live/1014_1.m3u8",
     "backup": "http://39.165.39.49:85/tsfile/live/1002_1.m3u8?key=txiptv&playlive=1&authid=0"},
    {"name": "CCTV-3 综艺", "url": "http://gaoyitv.6600.org:9901/tsfile/live/faacts/0003_1.m3u8",
     "backup": "http://39.165.39.49:19901/tsfile/live/1003_1.m3u8"},
    {"name": "CCTV-4 中文国际", "url": "http://120.198.95.220:9901/tsfile/live/1018_1.m3u8?key=txiptv&playlive=1&down=1",
     "backup": "http://221.14.142.118:9003/hls/4/index.m3u8"},
    {"name": "CCTV-5 体育", "url": "http://39.165.39.49:85/tsfile/live/1005_1.m3u8?key=txiptv&playlive=1&authid=0", "backup": ""},
    {"name": "CCTV-6 电影", "url": "http://gaoyitv.6600.org:9901/tsfile/live/faacts/0006_1.m3u8", "backup": ""},
    {"name": "CCTV-7 国防军事", "url": "http://gaoyitv.6600.org:9901/tsfile/live/faacts/0007_1.m3u8",
     "backup": "http://39.165.39.49:19901/tsfile/live/1007_1.m3u8"},
    {"name": "CCTV-8 电视剧", "url": "http://39.165.39.49:85/tsfile/live/1008_1.m3u8?key=txiptv&playlive=1&authid=0", "backup": ""},
    {"name": "CCTV-9 纪录", "url": "http://39.165.39.49:85/tsfile/live/1009_1.m3u8?key=txiptv&playlive=1&authid=0", "backup": ""},
    {"name": "CCTV-10 科教", "url": "http://120.198.95.220:9901/tsfile/live/1025_1.m3u8?key=txiptv&playlive=1&down=1", "backup": ""},
    {"name": "CCTV-11 戏曲", "url": "http://120.198.95.220:9901/tsfile/live/1026_1.m3u8?key=txiptv&playlive=1&down=1", "backup": ""},
    {"name": "CCTV-12 社会与法", "url": "http://gaoyitv.6600.org:9901/tsfile/live/faacts/0012_1.m3u8", "backup": ""},
    {"name": "CCTV-13 新闻", "url": "http://120.76.248.139/live/bfgd/4200000067.m3u8",
     "backup": "http://120.198.95.220:9901/tsfile/live/1028_1.m3u8?key=txiptv&playlive=1&down=1"},
    {"name": "CCTV-14 少儿", "url": "http://gaoyitv.6600.org:9901/tsfile/live/faacts/0014_1.m3u8",
     "backup": "http://39.165.39.49:85/tsfile/live/1085_1.m3u8?key=txiptv&playlive=1&authid=0"},
    {"name": "CCTV-15 音乐", "url": "http://39.165.39.49:85/tsfile/live/1086_1.m3u8?key=txiptv&playlive=1&authid=0", "backup": ""},
    {"name": "CCTV-17 农业农村", "url": "http://39.165.39.49:85/tsfile/live/1088_1.m3u8?key=txiptv&playlive=1&authid=0", "backup": ""},
    {"name": "CCTV-5+ 体育赛事", "url": "http://223.112.114.228:50080/newlive/live/hls/180/live.m3u8",
     "backup": "http://120.76.248.139/live/bfgd/4200000246.m3u8"},
]
DEFAULT_SELECTED = 12  # CCTV-13 新闻


def default_corners(screen_w: int, screen_h: int) -> list[list[float]]:
    """默认摆在主屏右侧墙面，带轻微透视倾斜（左上、右上、右下、左下）。"""
    return [
        [round(screen_w * 0.78, 1), round(screen_h * 0.38, 1)],
        [round(screen_w * 0.92, 1), round(screen_h * 0.40, 1)],
        [round(screen_w * 0.91, 1), round(screen_h * 0.55, 1)],
        [round(screen_w * 0.77, 1), round(screen_h * 0.53, 1)],
    ]


def log(msg: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n"
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


class Config:
    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.muted = True
        self.volume = 0.0
        self.corners = default_corners(screen_w, screen_h)
        self.channels = [dict(c) for c in DEFAULT_CHANNELS]
        self.selected = DEFAULT_SELECTED
        self.load()

    @property
    def current(self) -> dict:
        i = min(max(self.selected, 0), len(self.channels) - 1)
        return self.channels[i]

    def load(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if CONFIG_PATH.exists():
            try:
                d = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                self.muted = bool(d.get("muted", True))
                self.volume = float(d.get("volume", 0.0))
                corners = d.get("corners")
                if isinstance(corners, list) and len(corners) == 4 and all(
                    isinstance(p, (list, tuple)) and len(p) == 2 for p in corners
                ):
                    self.corners = [[float(p[0]), float(p[1])] for p in corners]
                ch = d.get("channels")
                if isinstance(ch, list) and ch and all(
                    isinstance(c, dict) and c.get("url") and c.get("name") for c in ch
                ):
                    self.channels = [
                        {"name": str(c["name"]), "url": str(c["url"]), "backup": str(c.get("backup", ""))}
                        for c in ch
                    ]
                self.selected = int(d.get("selected", DEFAULT_SELECTED))
                self.selected = min(max(self.selected, 0), len(self.channels) - 1)
                return
            except (ValueError, TypeError, OSError) as e:
                log(f"config load failed: {e}, using defaults")
        self.save()

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        data = {
            "muted": self.muted,
            "volume": self.volume,
            "corners": self.corners,
            "channels": self.channels,
            "selected": self.selected,
        }
        try:
            CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as e:
            log(f"config save failed: {e}")
