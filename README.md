# 桌面壁挂电视 WallTV · Windows 版

按 macOS 原版 `553013504-star/wall`（WallTV.swift）的思路实现的 Windows 版本：在桌面壁纸右侧"挂"一台电视，实时播放央视直播，通过四角透视变换贴合墙面视角；点三下电视弹出节目单换台，托盘图标也可操作。

## 功能对照

| 原版（macOS / Swift） | Windows 版 |
|---|---|
| 透明 NSWindow，层级在桌面图标层之下 | Win32 分层窗口挂到桌面 `WorkerW`/`Progman` 子层最底部（壁纸之上、图标之下） |
| AVFoundation 播放 HLS | 内置 ffmpeg 拉 HLS 帧，主源失败自动切备用源 |
| Core Image `CIPerspectiveTransform` | OpenCV `warpPerspective` 单应性透视变换 |
| 机身 + 画面 + 频道名横幅 | 相同视觉：深色圆角机身、细亮边、切台 2.5 秒频道名 |
| 四角手柄编辑透视 | 全屏置顶编辑层：拖四角调透视、拖中间整体移动、回车/Esc/双击完成 |
| 全局鼠标监听三击换台 | `WH_MOUSE_LL` 全局左键钩子，1.6 秒内三击电视弹出节目单 |
| 菜单栏电视图标 | 系统托盘图标：节目单 / 调整位置 / 重新连接 / 静音 / 开机自启 / 退出 |
| `~/Library/Application Support/WallTV/` | `%APPDATA%\WallTVWin\`（`config.json`、`edit.on`、`menu.on`、`debug.log`、`icon.ico`） |

## 安装与运行

1. 确认已安装 Python 3.9+（勾选 Add to PATH）。
2. 双击 `install.bat`：自动创建 `.venv`、安装依赖并首次启动（`run.bat` 负责后续启动）。
3. 托盘菜单可开启「开机自启」（写入 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`）。

工作区里已带好可直接运行的 `.venv`，在本机双击 `run.bat` 即可；拷到别的电脑请先跑一次 `install.bat`。

无窗口自测：`".venv\Scripts\python.exe" main.py --selftest`

效果预览（实机截图，直播画面 + 机身透视 + 频道横幅）：

![demo](demo.png)

## 使用

- **换台**：在电视画面上 1.6 秒内连点三下；或点击托盘图标选频道；或写入 `%APPDATA%\WallTVWin\menu.on` 触发节目单。
- **调位置 / 透视**：托盘 →「调整位置…」，或创建 `%APPDATA%\WallTVWin\edit.on`。拖四角可拉出梯形贴合墙面，拖画面中间整体平移，回车保存、Esc 取消、双击空白处完成。
- **声音**：默认静音（与原版一致）；托盘菜单「取消静音」可开启声音，音量在 `config.json` 的 `volume`（0~1）中设置。
- **配置文件**：`%APPDATA%\WallTVWin\config.json`，字段 `muted`、`volume`、`corners`（屏幕像素，左上、右上、右下、左下）、`channels`（`name`/`url`/`backup`）、`selected`，与原版兼容，可直接编辑增删频道。

## 配置与测试数据

- `config.json`：仓库根目录带了一份**完整默认配置**（17 个央视频道、默认 CCTV-13、静音、四角位置），对应测试机 `2880×1920` 屏幕。
  想直接套用，把它复制到 `%APPDATA%\WallTVWin\config.json`；换分辨率/显示器时删掉该文件，首次启动会按当前屏幕自动重新生成四角。
- `tests/smoke_test.py`：端到端冒烟测试，自动完成「启动 → 等直播首帧 → 进入四角编辑拖动左上角并回车保存 → 校验 `config.json` 的 `corners` 已更新 → 三击电视弹出节目单」，并把过程截图与日志写入 `tests/artifacts/`：

  ```bat
  .venv\Scripts\python.exe tests\smoke_test.py
  ```

  公开直播源可用性会波动，若默认频道（CCTV-13）当时不通，可用环境变量临时指定测试频道下标：
  `set WALLTV_TEST_CHANNEL=5 && .venv\Scripts\python.exe tests\smoke_test.py`（5 = CCTV-6）。
- `tests/artifacts/`：最近一次实测的产物（测试机 2880×1920、150% 缩放）：

  | 文件 | 内容 |
  |---|---|
  | `01_launch.png` / `01_launch_tv.png` | 启动后桌面实拍 + 电视区域放大（CCTV-6 直播画面、机身透视、频道横幅） |
  | `02_edit_mode.png` | 四角编辑覆盖层：蓝色虚线框、四个手柄、顶部提示条 |
  | `03_edit_dragged.png` | 拖动左上角后的编辑状态 |
  | `04_after_save.png` / `04_after_save_tv.png` | 回车保存后的桌面电视（透视随四角变化） |
  | `05_menu.png` | 三击电视弹出的原生节目单（17 个频道 + 调整位置 / 重新连接） |
  | `debug.log` | 本次实测运行日志 |

  另附不带测试脚本的 `demo.png` 效果图（启动时频道横幅状态）。

## 已知限制

- 仅适配主屏（与原版一致）；多屏或分辨率变化后需重新调整四角。
- 直播源沿用原版公开第三方 IPTV 聚合列表，非央视官方源，可能随时失效：首帧最多等 15 秒，已有画面后连续 10 秒无新帧会自动切备用源/重连；若某路长期不可用，可在 `config.json` 中替换 `url` / `backup`（实测备用源有时连不上，属源站问题）。
- 起播受源站影响，实测首帧约 2~10 秒；频道名横幅在新频道第一帧出现后才开始计时 2.5 秒。
- Windows 桌面图标由 Explorer 管理：程序每 2 秒检查一次桌面宿主，按 F5 刷新桌面或 Explorer 重启后会自动重新挂接；个别第三方桌面整理软件可能影响层级。
- 程序为 DPI 感知（物理像素），150% 缩放下窗口与鼠标坐标一致；四角默认按主屏比例生成。
- 托盘「取消静音」使用 winmm 输出 PCM；若声卡不支持会记录到 `debug.log` 并保持静音。

## 已在 Windows 上验证

- 启动后首帧 0.8~4 秒到达，电视以透视变形贴在桌面右侧、位于桌面图标之下（不被窗口遮挡逻辑与原版一致：切到其他窗口时电视被窗口盖住）。
- 四角编辑：拖角、整体平移、回车保存（`tests/smoke_test.py` 实测拖动左上角从 `(2246,730)` 到 `(2106,660)`，保存后 `config.json` 的 `corners[0]` 同步变为 `[2106.0, 660.0]`，画面跟随变形）。
- 三击换台：1.6 秒内连点三下弹出原生节目单；选中后切换频道并显示频道横幅（实测由节目单击选 CCTV-1 切台成功）。
- 托盘图标可用；内置单实例互斥量，重复启动会被忽略（不会出现两台电视）。
- 以上过程的截图与日志见 `tests/artifacts/`。

## 文件说明

- `main.py`：程序入口、托盘/菜单、三击检测、桌面层巡检
- `config.py`：17 个央视频道默认列表与配置读写
- `player.py`：ffmpeg HLS 解码、备用源切换、winmm 音频
- `render.py`：机身/横幅合成与四角透视变换
- `editor.py`：四角编辑覆盖层
- `win32util.py`：Win32 分层窗口、桌面宿主探测、托盘、菜单、鼠标钩子
- `install.bat` / `run.bat` / `requirements.txt`：安装与启动脚本
- `config.json`：默认配置（频道列表 + 四角 + 选中频道）
- `tests/smoke_test.py`：端到端冒烟测试脚本
- `tests/artifacts/`：实测截图与运行日志
- `demo.png`：实机效果截图
