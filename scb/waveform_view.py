# -*- coding: utf-8 -*-
"""实时 EEG 波形查看器：复用 SCB 现有采集链，把原始 EEG 以滚动波形画出全部通道。

数据入口与 SCB 解码管线完全一致，不另造数据源：
  scb.acquisition.build_acquisition(cfg) → BaseAcquisition.read_epoch(start_ms, length_s)
    - nd8：NDDrone-SDK NDThread，TCP 取数 + 50Hz 陷波 + 重采样 + CAR
    - ble：EEG-Provider 的 BleEegReceiver 推流（与 new/UI 同一套 BLE 接收/缓冲代码）
           通道重排 → µV → 降采样 → 时间戳环形缓存 → CAR
read_epoch 返回 (通道 × 采样点)，本脚本仅负责连续切窗、环形缓存与滚动绘制。

启动方式（项目根目录 d:\\Project\\intelligence-house 下）：
  python -m scb.waveform_view
  python -m scb.waveform_view --mode ble --window 8
  python scb/waveform_view.py --mode nd8 --window 5 --chunk 0.2
关闭绘图窗口即停止采集并释放 BLE/TCP 连接。
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.animation import FuncAnimation

from scb.acquisition import BaseAcquisition, build_acquisition
from scb.config import load_config

plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

LINE_COLORS = ["#0072BD", "#D95319", "#77AC30", "#A2142F",
               "#EDB120", "#7E2F8E", "#4DBEEE", "#FF6F61"]
Y_FLOOR_UV = 1.0


class WaveformRingBuffer:
    """固定容量环形缓存：按采样点存时间戳（PC ms）与多通道 µV 数据。"""

    def __init__(self, n_channels: int, srate: int, window_s: float) -> None:
        self.capacity: int = max(1, int(round(srate * window_s)))
        self.n_channels: int = int(n_channels)
        self.srate: int = int(srate)
        self.times_ms: np.ndarray = np.zeros(self.capacity, dtype=np.float64)
        self.samples: np.ndarray = np.zeros((self.capacity, self.n_channels),
                                            dtype=np.float64)
        self.lock = threading.Lock()
        self.write_idx: int = 0
        self.count: int = 0

    def append_epoch(self, epoch: np.ndarray, start_ms: float) -> None:
        n = int(epoch.shape[1])
        idx = (self.write_idx + np.arange(n)) % self.capacity
        ts = float(start_ms) + np.arange(n, dtype=np.float64) * (1000.0 / self.srate)
        with self.lock:
            self.times_ms[idx] = ts
            self.samples[idx, :] = epoch.T
            self.write_idx = (self.write_idx + n) % self.capacity
            self.count = min(self.capacity, self.count + n)

    def snapshot(self) -> tuple[np.ndarray, np.ndarray] | None:
        with self.lock:
            if self.count <= 0:
                return None
            if self.count < self.capacity:
                idx = np.arange(self.count)
            else:
                idx = (np.arange(self.write_idx, self.write_idx + self.capacity)
                       % self.capacity)
            return self.times_ms[idx].copy(), self.samples[idx, :].copy()


class AcquisitionWorker(threading.Thread):
    """后台线程：按连续时间窗循环调用 read_epoch，把数据写入环形缓存。

    时间基与 SCF/SCB 一致（PC 墙钟毫秒），窗口首尾相接顺序推进，
    read_epoch 内部在数据未就绪时自行 sleep 等待，不额外造数。
    """

    def __init__(self, acq: BaseAcquisition, chunk_s: float,
                 window_s: float) -> None:
        super().__init__(name="eeg-waveform-acq", daemon=True)
        self.acq = acq
        self.chunk_s: float = float(chunk_s)
        self.window_s: float = float(window_s)
        self.stop_event = threading.Event()
        self.buffer: WaveformRingBuffer | None = None
        self.epoch_count: int = 0
        self.error: Exception | None = None

    def run(self) -> None:
        chunk_ms = int(round(self.chunk_s * 1000))
        try:
            cursor_ms = int(time.time() * 1000) - chunk_ms
            while not self.stop_event.is_set():
                epoch = self.acq.read_epoch(cursor_ms, self.chunk_s)
                if self.stop_event.is_set():
                    break
                if self.buffer is None:
                    self.buffer = WaveformRingBuffer(epoch.shape[0],
                                                     self.acq.srate, self.window_s)
                self.buffer.append_epoch(epoch, cursor_ms)
                cursor_ms += chunk_ms
                self.epoch_count += 1
        except Exception as exc:
            if not self.stop_event.is_set():
                self.error = exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="实时 EEG 多通道滚动波形（复用 scb.acquisition 采集链）")
    parser.add_argument("--config", help="SCB 配置文件路径（默认 scb/config.json）")
    parser.add_argument("--mode", choices=["nd8", "ble"],
                        help="覆盖配置文件中的采集模式")
    parser.add_argument("--window", type=float, default=5.0,
                        help="滚动窗口长度（秒），默认 5")
    parser.add_argument("--chunk", type=float, default=0.2,
                        help="每次 read_epoch 切窗长度（秒），默认 0.2")
    parser.add_argument("--interval", type=float, default=50.0,
                        help="画布刷新间隔（ms），默认 50")
    return parser.parse_args()


def wait_first_epoch(worker: AcquisitionWorker, acq: BaseAcquisition) -> WaveformRingBuffer:
    """阻塞等待首个数据窗（BLE 扫描/ND8 建链期间持续打印连接状态）。"""
    print("[波形] 等待首个 EEG 数据窗 ...", flush=True)
    while worker.buffer is None:
        if worker.error is not None:
            raise worker.error
        print(f"[波形] 采集链路就绪中 ... connected={acq.connected}", flush=True)
        time.sleep(1.0)
    return worker.buffer


def run_viewer(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if args.mode:
        cfg.mode = args.mode
    print(f"[波形] 配置：mode={cfg.mode} srate={cfg.srate}Hz "
          f"window={args.window}s chunk={args.chunk}s", flush=True)

    acq = build_acquisition(cfg)
    worker = AcquisitionWorker(acq, args.chunk, args.window)
    worker.start()
    try:
        ring = wait_first_epoch(worker, acq)
    except Exception as exc:
        worker.stop_event.set()
        acq.close()
        print(f"[波形] 采集启动失败：{exc}", flush=True)
        return 1

    n_channels = ring.n_channels
    if len(acq.channels) == n_channels:
        labels = list(acq.channels)
    else:
        labels = [f"Ch{i + 1}" for i in range(n_channels)]

    fig, axes = plt.subplots(n_channels, 1, sharex=True,
                             figsize=(12, 0.9 * n_channels + 1.4))
    axes = np.atleast_1d(axes)
    lines = []
    for i, (ax, name) in enumerate(zip(axes, labels)):
        line, = ax.plot([], [], linewidth=0.8,
                        color=LINE_COLORS[i % len(LINE_COLORS)])
        ax.set_ylabel(name, rotation=0, ha="right", va="center")
        ax.grid(True, alpha=0.2)
        ax.tick_params(labelbottom=False)
        lines.append(line)
    axes[-1].tick_params(labelbottom=True)
    axes[-1].set_xlabel("相对时间 (s)")
    axes[0].set_title(f"实时 EEG 波形 · mode={cfg.mode} · {acq.srate}Hz · "
                      f"幅度 µV（read_epoch 输出，含 CAR）")
    status = fig.text(0.99, 0.006, "启动中", ha="right", va="bottom",
                      fontsize=9, color="#444444")
    fig.tight_layout(rect=(0, 0.025, 1, 1))

    def update(_frame: int):
        snap = ring.snapshot()
        if snap is None:
            return lines
        times_ms, data = snap
        x = (times_ms - times_ms[-1]) / 1000.0
        for i, line in enumerate(lines):
            line.set_data(x, data[:, i])
            span = max(float(np.abs(data[:, i]).max()) * 1.1, Y_FLOOR_UV)
            axes[i].set_ylim(-span, span)
        axes[-1].set_xlim(-args.window, 0.0)
        if worker.error is not None:
            status.set_text(f"采集线程异常：{worker.error}")
            status.set_color("#c0392b")
        else:
            latency_ms = int(time.time() * 1000.0 - times_ms[-1])
            state = "已连接" if acq.connected else "未连接/自动重连中"
            status.set_text(f"采集：{state} | 端到端延迟 {latency_ms}ms | "
                            f"缓存 {len(times_ms)} 点 | 已读数据窗 {worker.epoch_count} 个")
            status.set_color("#444444")
        return lines

    def on_close(_event) -> None:
        worker.stop_event.set()

    fig.canvas.mpl_connect("close_event", on_close)
    FuncAnimation(fig, update, interval=args.interval, cache_frame_data=False)
    try:
        plt.show()
    finally:
        worker.stop_event.set()
        acq.close()
        print("[波形] 窗口已关闭，采集资源已释放", flush=True)
    return 0


def main() -> int:
    args = parse_args()
    try:
        return run_viewer(args)
    except KeyboardInterrupt:
        print("[波形] 收到 Ctrl+C，退出", flush=True)
        return 0


if __name__ == "__main__":
    sys.exit(main())
