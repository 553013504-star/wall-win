# -*- coding: utf-8 -*-
"""HLS 直播解码：内置 ffmpeg 拉帧，主源异常时自动切备用源；可选音频输出。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes as wt
import subprocess
import threading
import time

import imageio_ffmpeg
import numpy as np

from config import log

VIDEO_W, VIDEO_H = 656, 358  # 电视机身内屏（对应原版 2x 画布去掉 12px 边框）
FPS = 20
FRAME_BYTES = VIDEO_W * VIDEO_H * 3
# 降低 HLS 起播延迟：从直播边缘起播 + 缩短探测
FAST_FLAGS = ["-live_start_index", "-1", "-analyzeduration", "1000000", "-probesize", "500000"]


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wt.WORD), ("nChannels", wt.WORD), ("nSamplesPerSec", wt.DWORD),
        ("nAvgBytesPerSec", wt.DWORD), ("nBlockAlign", wt.WORD),
        ("wBitsPerSample", wt.WORD), ("cbSize", wt.WORD),
    ]


class WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_void_p), ("dwBufferLength", wt.DWORD),
        ("dwBytesRecorded", wt.DWORD), ("dwUser", ctypes.c_size_t),
        ("dwFlags", wt.DWORD), ("dwLoops", wt.DWORD),
        ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_size_t),
    ]


winmm = ctypes.windll.winmm
winmm.waveOutOpen.argtypes = [ctypes.POINTER(wt.HANDLE), wt.UINT, ctypes.POINTER(WAVEFORMATEX),
                              ctypes.c_size_t, ctypes.c_size_t, wt.DWORD]
winmm.waveOutPrepareHeader.argtypes = [wt.HANDLE, ctypes.POINTER(WAVEHDR), wt.UINT]
winmm.waveOutWrite.argtypes = [wt.HANDLE, ctypes.POINTER(WAVEHDR), wt.UINT]
winmm.waveOutUnprepareHeader.argtypes = [wt.HANDLE, ctypes.POINTER(WAVEHDR), wt.UINT]
winmm.waveOutReset.argtypes = [wt.HANDLE]
winmm.waveOutClose.argtypes = [wt.HANDLE]
winmm.waveOutSetVolume.argtypes = [wt.HANDLE, wt.DWORD]
WHDR_DONE = 0x00000001
WAVE_MAPPER = -1


class AudioOut:
    """用 winmm 播放 ffmpeg 输出的 PCM 16-bit 立体声。"""

    def __init__(self, url: str, volume: float):
        self.url = url
        self.volume = volume
        self.hwo = wt.HANDLE()
        self.proc = None
        self.thread = None
        self.running = False
        self.buf_size = 8192
        self.buffers: list[WAVEHDR] = []
        self.raw_buffers = []
        fmt = WAVEFORMATEX(1, 2, 44100, 176400, 4, 16, 0)
        rc = winmm.waveOutOpen(ctypes.byref(self.hwo), WAVE_MAPPER, ctypes.byref(fmt), 0, 0, 0)
        if rc != 0:
            raise OSError(f"waveOutOpen failed: {rc}")
        self.set_volume(volume)
        for _ in range(8):
            raw = ctypes.create_string_buffer(self.buf_size)
            hdr = WAVEHDR(ctypes.cast(raw, ctypes.c_void_p), self.buf_size, 0, 0, 0, 0, None, 0)
            winmm.waveOutPrepareHeader(self.hwo, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
            self.raw_buffers.append(raw)
            self.buffers.append(hdr)
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def set_volume(self, volume: float) -> None:
        v = int(min(max(volume, 0.0), 1.0) * 65535)
        winmm.waveOutSetVolume(self.hwo, (v << 16) | v)

    def _run(self) -> None:
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               "-rw_timeout", "8000000"] + FAST_FLAGS + ["-i", self.url, "-vn",
               "-ac", "2", "-ar", "44100", "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1"]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
            while self.running:
                chunk = self.proc.stdout.read(self.buf_size)
                if not chunk:
                    break
                # 找一个已播完的缓冲区
                idx = -1
                for i, hdr in enumerate(self.buffers):
                    if hdr.dwFlags & WHDR_DONE:
                        idx = i
                        break
                if idx < 0:
                    time.sleep(0.01)
                    continue
                hdr = self.buffers[idx]
                n = len(chunk)
                ctypes.memmove(hdr.lpData, chunk, n)
                hdr.dwBufferLength = n
                hdr.dwFlags = 0
                winmm.waveOutWrite(self.hwo, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
        except Exception as e:
            log(f"audio error: {e}")
        finally:
            self.close()

    def close(self) -> None:
        if not self.running:
            return
        self.running = False
        if self.proc:
            try:
                self.proc.kill()
                self.proc.wait(timeout=2)
            except Exception:
                pass
            self.proc = None
        if self.hwo:
            try:
                winmm.waveOutReset(self.hwo)
                for hdr in self.buffers:
                    winmm.waveOutUnprepareHeader(self.hwo, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                winmm.waveOutClose(self.hwo)
            except Exception:
                pass
            self.hwo = wt.HANDLE()


class HLSPlayer:
    def __init__(self):
        self.ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        self.lock = threading.Lock()
        self.frame: np.ndarray | None = None
        self.frame_time = 0.0
        self.proc = None
        self.thread = None
        self.running = False
        self.sources: list[str] = []
        self.source_index = 0
        self.channel_name = ""
        self.audio: AudioOut | None = None
        self.muted = True
        self.volume = 0.0
        self.restarts = 0
        self.started_at = 0.0

    @property
    def source(self) -> str:
        if not self.sources:
            return ""
        return self.sources[min(self.source_index, len(self.sources) - 1)]

    def play(self, channel: dict, muted: bool = True, volume: float = 0.0) -> None:
        self.channel_name = channel.get("name", "")
        self.sources = [u for u in (channel.get("url", ""), channel.get("backup", "")) if u]
        self.source_index = 0
        self.muted = muted
        self.volume = volume
        self.restarts = 0
        with self.lock:
            self.frame = None
            self.frame_time = 0.0
        log(f"play {self.channel_name} src={self.source}")
        self._start()

    def reconnect(self, advance: bool = False) -> None:
        if advance and len(self.sources) > 1:
            self.source_index = (self.source_index + 1) % len(self.sources)
            log(f"failover -> src={self.source_index} {self.source}")
        self.restarts += 1
        self._start()

    def set_audio(self, muted: bool, volume: float) -> None:
        self.muted = muted
        self.volume = volume
        if self.audio:
            self.audio.set_volume(volume)
        if muted:
            if self.audio:
                self.audio.close()
                self.audio = None
        elif self.source:
            try:
                self.audio = AudioOut(self.source, volume)
            except Exception as e:
                log(f"audio unavailable: {e}")

    def latest_frame(self) -> tuple[np.ndarray | None, float]:
        with self.lock:
            return self.frame, time.time() - self.frame_time if self.frame_time else 999.0

    def stop(self) -> None:
        self.running = False
        if self.proc:
            try:
                self.proc.kill()
                self.proc.wait(timeout=2)
            except Exception:
                pass
            self.proc = None
        if self.audio:
            self.audio.close()
            self.audio = None

    def _start(self) -> None:
        self.stop()
        if not self.source:
            return
        self.running = True
        self.started_at = time.time()
        self.thread = threading.Thread(target=self._run, args=(self.source,), daemon=True)
        self.thread.start()
        if not self.muted and not self.audio:
            try:
                self.audio = AudioOut(self.source, self.volume)
            except Exception as e:
                log(f"audio unavailable: {e}")

    def _run(self, url: str) -> None:
        vf = (f"fps={FPS},scale={VIDEO_W}:{VIDEO_H}:"
              f"force_original_aspect_ratio=increase:flags=bilinear,crop={VIDEO_W}:{VIDEO_H}")
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               "-rw_timeout", "8000000"] + FAST_FLAGS + ["-i", url, "-an",
               "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
            got_first = False
            while self.running and self.proc and self.proc.poll() is None:
                data = self.proc.stdout.read(FRAME_BYTES)
                if len(data) != FRAME_BYTES:
                    break
                frame = np.frombuffer(data, dtype=np.uint8).reshape(VIDEO_H, VIDEO_W, 3)
                with self.lock:
                    self.frame = frame
                    self.frame_time = time.time()
                if not got_first:
                    got_first = True
                    log(f"first frame in {time.time() - self.started_at:.1f}s src={url}")
            log(f"stream ended: {url}")
        except Exception as e:
            log(f"stream error: {e}")
