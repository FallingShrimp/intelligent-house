# -*- coding: utf-8 -*-
"""实时 EEG 滚动波形：复用 SCB 现有采集链（scb.acquisition.read_epoch），直接运行即可。

在项目根目录 d:\Project\intelligence-house 下启动：
  python -m scb.waveform_view
关闭绘图窗口即停止采集并释放连接。
"""
from __future__ import annotations

import sys
import threading
import time
from collections import deque
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib.pyplot as plt
import numpy as np
import scipy.signal as sps
from matplotlib.animation import FuncAnimation

from scb.acquisition import build_acquisition
from scb.config import load_config

plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WINDOW_S = 5.0
CHUNK_S = 0.2


def main() -> int:
    cfg = load_config(None)
    acq = build_acquisition(cfg)
    chunks: deque = deque()
    lock = threading.Lock()
    stop_event = threading.Event()
    error: list[Exception] = []

    def acquire() -> None:
        chunk_ms = int(round(CHUNK_S * 1000))
        cursor_ms = int(time.time() * 1000) - chunk_ms
        try:
            while not stop_event.is_set():
                epoch = acq.read_epoch(cursor_ms, CHUNK_S)
                if stop_event.is_set():
                    break
                with lock:
                    chunks.append((cursor_ms, epoch))
                    while len(chunks) > int(round(WINDOW_S / CHUNK_S)):
                        chunks.popleft()
                cursor_ms += chunk_ms
        except Exception as exc:
            error.append(exc)

    worker = threading.Thread(target=acquire, daemon=True)
    worker.start()

    print("[波形] 等待首个 EEG 数据窗 ...", flush=True)
    while not chunks:
        if error:
            acq.close()
            print(f"[波形] 采集失败：{error[0]}", flush=True)
            return 1
        time.sleep(0.5)

    with lock:
        _, first = chunks[0]
    n_channels, _ = first.shape
    srate = acq.srate
    labels = list(acq.channels) if len(acq.channels) == n_channels \
        else [f"Ch{i + 1}" for i in range(n_channels)]

    fig, axes = plt.subplots(n_channels, 1, sharex=True,
                             figsize=(12, 0.9 * n_channels + 1))
    axes = np.atleast_1d(axes)
    lines = [ax.plot([], [], linewidth=0.8)[0] for ax in axes]
    for ax, name in zip(axes, labels):
        ax.set_ylabel(name, rotation=0, ha="right", va="center")
        ax.grid(True, alpha=0.2)
        ax.tick_params(labelbottom=False)
    axes[-1].tick_params(labelbottom=True)
    axes[-1].set_xlabel("时间 (s)")
    axes[0].set_title(f"实时 EEG · {cfg.mode} · {srate}Hz · 0.5-30Hz · µV")
    sos = sps.butter(2, [0.5, 30.0], btype="bandpass", fs=srate, output="sos")

    def update(_frame: int):
        with lock:
            data = [np.asarray(epoch) for _, epoch in chunks]
        if not data:
            return lines
        window = np.concatenate(data, axis=1)
        # 带通显示：原始信号以慢漂移为主，不做高通会把振荡压成一条平线
        if window.shape[1] > 3 * (sos.shape[0] - 1):
            window = sps.sosfiltfilt(sos, window, axis=1)
        x = np.arange(window.shape[1]) / srate \
            + (chunks[0][0] - chunks[-1][0]) / 1000.0
        for i, line in enumerate(lines):
            line.set_data(x, window[i])
            span = max(float(np.percentile(np.abs(window[i]), 99.5)) * 1.5, 0.5)
            axes[i].set_ylim(-span, span)
        axes[-1].set_xlim(x[0], x[-1])
        return lines

    fig.canvas.mpl_connect("close_event", lambda _e: stop_event.set())
    anim = FuncAnimation(fig, update, interval=50, cache_frame_data=False)
    fig._anim = anim  # 保持引用，避免动画对象被 GC 后停止刷新
    try:
        plt.show()
    finally:
        stop_event.set()
        acq.close()
        print("[波形] 已退出，采集资源已释放", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
