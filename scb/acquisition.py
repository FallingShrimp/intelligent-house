"""SCB 采集层。

- Nd8Acquisition：复用 NDDrone-SDK 的 NDThread（ND8 TCP 采集）+ 共平均参考（CAR）
- BleAcquisition：复用 EEG-Provider 的 BLE 采集链（MI_8CH ESP32-S3 BLE Notify，
  参考 attn_provider_2.py，不修改该工程，经 sys.path 复用其模块）+ CAR
"""
from __future__ import annotations

import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np
from scipy.signal import iirnotch, sosfiltfilt, tf2sos

from scb.config import SDK_SRC_PATH

MAINS_FREQ_HZ = 50.0
MAINS_NOTCH_Q = 30.0
MAINS_HARMONICS_HZ = (50.0, 100.0)


def notch_mains(epoch: np.ndarray, srate: int) -> np.ndarray:
    """滤除工频 50Hz 及其 100Hz 谐波（零相位 sosfiltfilt，逐陷波器级联）。

    FBCCA 三个子带通带均延伸至 90Hz，50Hz 落在全部子带通带内，必须在进入
    解码器前滤除；100Hz 谐波仅靠 FBCCA 阻带边缘衰减，且 BLE 均值降采样无
    抗混叠级，同样显式陷波。
    """
    for freq in MAINS_HARMONICS_HZ:
        if freq >= srate / 2:
            continue
        b, a = iirnotch(freq, MAINS_NOTCH_Q, srate)
        epoch = sosfiltfilt(tf2sos(b, a), epoch, axis=-1)
    return epoch


def ensure_sdk_path() -> None:
    """将 ../NDDrone-SDK/src 插入 sys.path，以复用 engine.thread / analyzer 模块（不修改 SDK）"""
    sdk_src = str(SDK_SRC_PATH)
    if sdk_src not in sys.path:
        sys.path.insert(0, sdk_src)


class BaseAcquisition:
    """采集层统一接口：read_epoch(start_ms, length_s) → np.ndarray（通道 × 采样点）"""

    channels: list[str] = []
    srate: int = 250

    def read_epoch(self, start_ms: int, length_s: float) -> np.ndarray:
        raise NotImplementedError

    @property
    def connected(self) -> bool:
        return True

    def close(self) -> None:  # pragma: no cover - 接口默认空实现
        pass


class Nd8Acquisition(BaseAcquisition):
    """ND8 真实采集：复用 NDDrone-SDK 的 NDThread（TCP 取数 + 50Hz 陷波 + 重采样）。

    - device_address 默认 ("127.0.0.1", 8899)，srate=250，record_srate=1000
    - read_epoch 额外实现共平均参考 CAR（各通道减去全部通道的瞬时均值）
    """

    def __init__(self, device_address: tuple[str, int] = ("127.0.0.1", 8899),
                 srate: int = 250, record_srate: int = 1000,
                 channels: list[str] | None = None):
        ensure_sdk_path()
        from engine.thread.NDThread import NDThread  # noqa: 复用 SDK 采集，延迟导入

        self.channels = channels or []
        self.srate = srate
        self._nd = NDThread(deviceAddress=device_address, srate=srate,
                            record_srate=record_srate)
        self._nd.connect()   # 建立 TCP（失败时 SDK 返回空 socket，run 循环内自旋）
        self._nd.start()     # 后台线程轮询取数，维护滑动缓存

    def read_epoch(self, start_ms: int, length_s: float) -> np.ndarray:
        """按窗口起始时间戳（ms）读取 length_s 秒数据，返回 CAR 后的 (通道 × 采样点)。

        与 NDThread.readFixedData 等价，但在数据未就绪时 sleep 重试（避免 SDK 内
        while 死循环烧满 CPU）；preprocess 含 1000Hz→250Hz 重采样与 50Hz 陷波，
        出口再叠加 50/100Hz 谐波陷波（SDK 未滤谐波）。
        """
        nd = self._nd
        # 与 readFixedData 一致：downRatio = 重采样后的目标点数
        nd.downRatio = int(nd.srate * length_s)
        need_ms = int(length_s * 1000)
        while True:
            data = nd.readEEGData(start_ms, need_ms)
            if data is not None:
                break
            time.sleep(0.05)  # 缓存不足，等待采集线程入库
        data = nd.preprocess(data)
        # 共平均参考 CAR：各通道减去所有通道的瞬时均值
        data = data - data.mean(axis=0, keepdims=True)
        return notch_mains(data, self.srate)

    @property
    def connected(self) -> bool:
        """ND8 TCP 是否在线：采集线程存活且 socket 可 getpeername"""
        sock = getattr(self._nd, "sock", None)
        if sock is None or not self._nd.is_alive():
            return False
        try:
            sock.getpeername()
            return True
        except OSError:
            return False

    def close(self) -> None:
        self._nd.disconnect()


def build_acquisition(cfg) -> BaseAcquisition:
    """按配置构建采集实例（mode: nd8 | ble）"""
    if cfg.mode == "nd8":
        return Nd8Acquisition(device_address=(cfg.nd8_host, cfg.nd8_port),
                              srate=cfg.srate, record_srate=cfg.record_srate,
                              channels=cfg.channels)
    if cfg.mode == "ble":
        return BleAcquisition(srate=cfg.srate,
                              provider_path=Path(cfg.eeg_provider_path),
                              ble_device_name=cfg.ble_device_name)
    raise ValueError(f"未知采集模式：{cfg.mode}（应为 nd8 | ble）")


class BleAcquisition(BaseAcquisition):
    """MI_8CH BLE 采集：复用 EEG-Provider 采集链（attn_provider_2.py 同款），CAR 后出数。

    采集链（与参考工程一致）：
        MI_8CH → BLE Notify → EegBleStreamParser（V 单位）
          → reorder_channels → ×1e6 转 µV → 均值降采样（1000Hz → srate）
          → pc_time 时间戳环形缓存
        → read_epoch 出口 50/100Hz 工频陷波（EEG-Provider 的陷波仅在显示与
          注意力解调路径，原始推流无滤波，必须在此补齐）+ CAR
    read_epoch(start_ms, length_s) 按时间戳切窗，等待窗口数据积累后返回 CAR 结果。
    """

    def __init__(self, srate: int = 250, provider_path: Path | None = None,
                 ble_device_name: str | None = None, buffer_s: float = 40.0):
        if provider_path is not None and str(provider_path) not in sys.path:
            sys.path.insert(0, str(provider_path))
        import config as provider_config  # noqa: 复用 EEG-Provider 参数（UUID/采样率/通道表）
        from ble_receiver import BleEegReceiver  # noqa: 复用 EEG-Provider 采集，延迟导入
        from eeg_preprocess import reorder_channels

        if ble_device_name:
            provider_config.BLE_DEVICE_NAME = ble_device_name
        self.device_name = ble_device_name or provider_config.BLE_DEVICE_NAME

        self.channels = list(provider_config.TARGET_CHANNEL_ORDER)
        self.srate = int(srate)
        device_rate = float(provider_config.DEVICE_SEND_RATE_HZ)
        self._decim = (1 if abs(device_rate - self.srate) < 1e-6
                       else max(1, int(round(device_rate / self.srate))))
        self._lock = threading.Lock()
        self._buf: deque[tuple[float, np.ndarray]] = deque(
            maxlen=int(buffer_s * self.srate))
        self._acc = np.zeros(len(self.channels), dtype=np.float64)
        self._acc_time = 0.0
        self._acc_count = 0
        self._reorder = reorder_channels

        def log(msg: str, level: str = "INFO") -> None:
            print(f"{time.strftime('%H:%M:%S')} [{level}] [BLE采集] {msg}", flush=True)

        self._log = log
        self._receiver = BleEegReceiver(self._on_sample, log)
        self._receiver.start_thread()
        self._receiver.enable_capture()
        log(f"BLE 接收线程已启动（扫描 {self.device_name}，{device_rate:g}Hz → {self.srate}Hz，自动重连）")

    def _on_sample(self, sample) -> None:
        """BLE 回调：通道重排 → µV → 降采样入缓存（异常样本静默丢弃）"""
        try:
            channels_uv = self._reorder(sample["channels"]) * 1e6
            if not np.isfinite(channels_uv).all():
                return
            pc_ms = float(sample["pc_time"]) * 1000.0
            with self._lock:
                if self._decim <= 1:
                    self._buf.append((pc_ms, channels_uv))
                    return
                self._acc += channels_uv
                self._acc_time += pc_ms
                self._acc_count += 1
                if self._acc_count >= self._decim:
                    self._buf.append((self._acc_time / self._decim,
                                      self._acc / self._decim))
                    self._acc = np.zeros_like(self._acc)
                    self._acc_time = 0.0
                    self._acc_count = 0
        except Exception as exc:
            self._log(f"样本处理异常：{exc}", "WARN")

    def read_epoch(self, start_ms: int, length_s: float) -> np.ndarray:
        """按窗口起始时间戳（ms）切出 length_s 秒数据，返回 CAR 后 (通道 × 采样点)。

        窗口未积累时 sleep 等待（与 Nd8Acquisition 一致）；窗口已过去但因丢帧
        点数不足时以末值补齐，保证 FBCCA 输入形状（lag + winLEN）。
        """
        need = int(round(self.srate * length_s))
        end_ms = start_ms + int(length_s * 1000)
        while True:
            with self._lock:
                data = [v for ts, v in self._buf if start_ms <= ts < end_ms]
                newest = self._buf[-1][0] if self._buf else 0.0
            if len(data) >= need:
                break
            if newest < end_ms:
                time.sleep(0.05)  # 窗口尚未积累，等待采集线程入库
                continue
            if not data:  # 缓存已翻转（start_ms 过旧），从最早可见数据补起
                data = [self._buf[0][1]] if self._buf else []
            real = len(data)
            while len(data) < need:
                data.append(data[-1])
            self._log(f"窗口 {start_ms} 丢帧，仅 {real}/{need} 点真实数据，末值补齐", "WARN")
            break
        epoch = np.stack(data[:need], axis=0).T
        # 共平均参考 CAR：各通道减去所有通道的瞬时均值
        epoch = epoch - epoch.mean(axis=0, keepdims=True)
        return notch_mains(epoch, self.srate)

    @property
    def connected(self) -> bool:
        return bool(self._receiver.connected)

    def close(self) -> None:
        self._receiver.stop()
