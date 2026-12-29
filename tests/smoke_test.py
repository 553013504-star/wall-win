# -*- coding: utf-8 -*-
"""端到端冒烟测试：启动 WallTVWin，验证直播渲染、四角编辑、三击菜单。

用法（在 wall-win 目录下，先激活 .venv）：
    .venv\\Scripts\\python.exe tests\\smoke_test.py

脚本会清空 %APPDATA%\\WallTVWin 的旧配置与日志，把过程截图与日志写入
tests/artifacts/，测试结束后关闭程序。
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "tests" / "artifacts"
APP_DATA = Path(os.environ.get("APPDATA", str(Path.home()))) / "WallTVWin"
CONFIG = APP_DATA / "config.json"
LOG = APP_DATA / "debug.log"
EDIT_FLAG = APP_DATA / "edit.on"

user32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def shot(name: str, crop: tuple[int, int, int, int] | None = None, small: bool = True) -> Path:
    from PIL import ImageGrab, Image

    # 编辑覆盖层是无父窗口的分层窗口，默认 BitBlt 抓不到，须包含 layered windows
    im = ImageGrab.grab(include_layered_windows=True)
    out = ART / name
    if crop:
        im = im.crop(crop)
    elif small:
        im.thumbnail((1440, 960))
    im.save(out)
    return out


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def cursor_pos() -> tuple[int, int]:
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def move_to(x: float, y: float) -> None:
    """移动光标并确认到位（偶发首次 SetCursorPos 不生效，重试几次）。"""
    tx, ty = int(round(x)), int(round(y))
    for _ in range(12):
        user32.SetCursorPos(tx, ty)
        time.sleep(0.03)
        if cursor_pos() == (tx, ty):
            return
    raise RuntimeError(f"光标未能移动到 ({tx},{ty})，当前 {cursor_pos()}")


def click(x: float, y: float, hold: float = 0.05) -> None:
    move_to(x, y)
    time.sleep(0.06)
    user32.mouse_event(2, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(hold)
    user32.mouse_event(4, 0, 0, 0, 0)  # LEFTUP


def drag(x0: float, y0: float, x1: float, y1: float, steps: int = 12) -> None:
    move_to(x0, y0)
    time.sleep(0.1)
    user32.mouse_event(2, 0, 0, 0, 0)
    time.sleep(0.1)
    for i in range(1, steps + 1):
        move_to(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
        time.sleep(0.03)
    time.sleep(0.12)
    user32.mouse_event(4, 0, 0, 0, 0)


def key(vk: int) -> None:
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    user32.keybd_event(vk, 0, 2, 0)


def read_log() -> str:
    try:
        return LOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def wait_for(cond, timeout: float, step: float = 0.2) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(step)
    return False


def main() -> int:
    ART.mkdir(parents=True, exist_ok=True)
    # 干净起点
    if APP_DATA.exists():
        shutil.rmtree(APP_DATA, ignore_errors=True)
    APP_DATA.mkdir(parents=True, exist_ok=True)
    # 公开直播源可用性会波动：可用环境变量 WALLTV_TEST_CHANNEL 指定本次测试的频道下标
    ch_env = os.environ.get("WALLTV_TEST_CHANNEL")
    if ch_env:
        sys.path.insert(0, str(ROOT))
        import config as appcfg

        w, h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        idx = int(ch_env)
        CONFIG.write_text(json.dumps({
            "muted": True, "volume": 0.0,
            "corners": appcfg.default_corners(w, h),
            "channels": [dict(c) for c in appcfg.DEFAULT_CHANNELS],
            "selected": idx,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[0] 指定测试频道 #{idx}: {appcfg.DEFAULT_CHANNELS[idx]['name']}")

    python = str(Path(sys.executable))
    proc = subprocess.Popen([python, "-u", str(ROOT / "main.py")], cwd=str(ROOT),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print("[1] 启动 main.py pid=", proc.pid)
    ok = wait_for(lambda: "first frame" in read_log(), 45)
    if not ok:
        print("FAIL: 45 秒内未收到直播首帧")
        print(read_log()[-1500:])
        proc.terminate()
        return 1
    time.sleep(1.5)  # 等横幅出现
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    corners = cfg["corners"]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    tv_box = (int(min(xs) - 60), int(min(ys) - 90), int(max(xs) + 60), int(max(ys) + 60))
    shot("01_launch.png")
    shot("01_launch_tv.png", crop=tv_box, small=False)
    print("[2] 直播渲染 OK，corners=", corners)

    # ---- 四角编辑：拖左上角 ----
    EDIT_FLAG.touch()
    ok = wait_for(lambda: "edit mode started" in read_log(), 5)
    if not ok:
        print("FAIL: 未进入编辑模式")
        proc.terminate()
        return 1
    time.sleep(1.4)
    shot("02_edit_mode.png")
    x0, y0 = corners[0]
    drag(x0, y0, x0 - 140, y0 - 70)
    time.sleep(0.5)
    shot("03_edit_dragged.png")
    key(0x0D)  # Enter 保存
    time.sleep(0.9)
    if EDIT_FLAG.exists():
        print("FAIL: 保存后 edit.on 未清除")
        proc.terminate()
        return 1
    cfg2 = json.loads(CONFIG.read_text(encoding="utf-8"))
    moved = abs(cfg2["corners"][0][0] - x0) > 20 and abs(cfg2["corners"][0][1] - y0) > 10
    print("[3] 四角编辑:", "OK" if moved else "FAIL", "新 corners=", cfg2["corners"])
    time.sleep(1.2)
    shot("04_after_save.png")
    shot("04_after_save_tv.png", crop=tv_box, small=False)
    if not moved:
        proc.terminate()
        return 1

    # ---- 三击电视弹出节目单 ----
    cx = sum(p[0] for p in cfg2["corners"]) / 4
    cy = sum(p[1] for p in cfg2["corners"]) / 4
    for _ in range(3):
        click(cx, cy)
        time.sleep(0.12)
    ok = wait_for(lambda: "channel menu ->" in read_log() or "global click in tv n=3" in read_log(), 3)
    time.sleep(0.8)
    shot("05_menu.png")
    menu_open = "global click in tv n=3" in read_log()
    print("[4] 三击换台:", "OK" if ok else "FAIL")
    key(0x1B)  # Esc 关闭菜单
    time.sleep(0.5)

    log_text = read_log()
    (ART / "debug.log").write_text(log_text, encoding="utf-8")
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    print("[5] 结束，日志已保存到 tests/artifacts/debug.log")
    return 0 if (ok and menu_open) else 1


if __name__ == "__main__":
    sys.exit(main())
