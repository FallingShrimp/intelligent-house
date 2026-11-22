# -*- coding: utf-8 -*-
"""ESP32-S3 BLE Notify receiver.

This receiver supports the MI_8CH firmware GATT layout:
- data notify characteristic: BLE_EEG_Frame or legacy bare N*40B packets
- control characteristic: START_STREAM / STOP_STREAM / RESET_COUNTERS / GET_STATUS
- status characteristic: optional read/notify text status
"""

from __future__ import annotations

import asyncio
import threading
import time

import config
from packet_parser import EegBleStreamParser

try:
    from bleak import BleakClient, BleakScanner
except Exception:
    BleakClient = None
    BleakScanner = None


class BleEegReceiver:
    """BLE receiver that parses Notify bytes and emits normalized EEG samples."""

    def __init__(self, sample_callback, log_callback=None, stats_callback=None):
        self.sample_callback = sample_callback
        self.log = log_callback or (lambda msg, level="INFO": None)
        self.stats_callback = stats_callback or (lambda stats: None)
        self.parser = EegBleStreamParser()
        self.rx_buffer = self.parser.buffer
        self.stop_event = threading.Event()
        self.capture_enabled = threading.Event()
        self.connected = False
        self.notify_count = 0
        self.byte_count = 0
        self.last_notify_len = 0
        self.last_notify_hex_preview = ""
        self.status_text = ""
        self._debug_notify_limit = 20
        self._debug_path = config.LOG_DIR / "ble_notify_debug.txt"
        self._thread = None

    def start_thread(self):
        if self._thread and self._thread.is_alive():
            return
        self.stop_event.clear()
        self._thread = threading.Thread(target=self._thread_main, name="ble_receiver", daemon=True)
        self._thread.start()

    def enable_capture(self):
        self.capture_enabled.set()

    def disable_capture(self):
        self.capture_enabled.clear()

    def stop(self):
        self.disable_capture()
        self.stop_event.set()

    def reset_stats(self):
        self.parser = EegBleStreamParser()
        self.rx_buffer = self.parser.buffer
        self.notify_count = 0
        self.byte_count = 0
        self.last_notify_len = 0
        self.last_notify_hex_preview = ""
        self.status_text = ""
        try:
            with open(self._debug_path, "w", encoding="utf-8") as f:
                f.write(f"# BLE notify debug started {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        except Exception:
            pass

    def snapshot_stats(self):
        stats = self.parser.stats
        return {
            "connected": bool(self.connected),
            "notify_count": int(self.notify_count),
            "byte_count": int(self.byte_count),
            "parsed_packets": int(stats.parsed_packets),
            "bad_packets": int(stats.bad_packets),
            "checksum_failures": int(stats.checksum_failures),
            "short_frames": int(stats.short_frames),
            "lost_frames_total": int(stats.lost_frames_total),
            "lost_frames_last_sec": int(stats.lost_frames_last_sec),
            "parsed_ble_frames": int(stats.parsed_ble_frames),
            "frame_crc_failures": int(stats.frame_crc_failures),
            "frame_header_errors": int(stats.frame_header_errors),
            "frame_seq_lost_total": int(stats.frame_seq_lost_total),
            "frame_seq_lost_last_sec": int(stats.frame_seq_lost_last_sec),
            "bare_packets": int(stats.bare_packets),
            "resync_drop_bytes": int(stats.resync_drop_bytes),
            "status_text": self.status_text,
            "last_error": str(stats.last_error),
            "last_notify_len": int(self.last_notify_len),
            "last_notify_hex_preview": self.last_notify_hex_preview,
            "rx_buffer_len": int(len(self.rx_buffer)),
        }

    def reset_second_counters(self):
        self.parser.reset_loss_second()

    def _thread_main(self):
        asyncio.run(self._run_loop())

    def _handle_notify(self, _sender, data: bytearray):
        if not self.capture_enabled.is_set():
            return

        self.notify_count += 1
        self.byte_count += len(data)
        self.last_notify_len = len(data)
        data_hex = bytes(data).hex()
        self.last_notify_hex_preview = data_hex[:160]
        if self.notify_count <= self._debug_notify_limit:
            full_msg = f"notify_index={self.notify_count} len={len(data)} data.hex={data_hex}"
            brief_msg = f"notify_index={self.notify_count} len={len(data)} hex_preview={data_hex[:64]}..."
            self.log(brief_msg)
            try:
                with open(self._debug_path, "a", encoding="utf-8") as f:
                    f.write(f"[{time.strftime('%H:%M:%S')}] {full_msg}\n")
            except Exception:
                pass
        for sample in self.parser.feed(bytes(data)):
            self.sample_callback(sample)
        self.stats_callback(self.snapshot_stats())

    def _handle_status_notify(self, _sender, data: bytearray):
        try:
            text = bytes(data).decode("utf-8", errors="replace").strip()
        except Exception:
            text = bytes(data).hex()
        self.status_text = text
        if text:
            self.log(f"状态特征通知：{text}")
        self.stats_callback(self.snapshot_stats())

    async def _write_control(self, client, command: str):
        char_uuid = getattr(config, "BLE_CONTROL_CHAR_UUID", "")
        if not char_uuid:
            return
        payload = (command.rstrip("\n") + "\n").encode("ascii")
        try:
            await client.write_gatt_char(char_uuid, payload, response=False)
            self.log(f"已发送控制命令：{command.strip()}")
        except Exception as exc:
            self.log(f"发送控制命令失败：{command.strip()} | {exc}", "WARN")

    async def _run_loop(self):
        if BleakClient is None or BleakScanner is None:
            self.log("未安装 bleak，请先运行：pip install bleak", "ERROR")
            return

        while not self.stop_event.is_set():
            if not self.capture_enabled.is_set():
                await asyncio.sleep(0.2)
                continue

            try:
                self.log(f"正在扫描 BLE 设备：{config.BLE_DEVICE_NAME}")
                device = await BleakScanner.find_device_by_filter(
                    lambda d, ad: (d.name or "") == config.BLE_DEVICE_NAME,
                    timeout=float(config.BLE_SCAN_TIMEOUT_SEC),
                )
                if device is None:
                    self.log(f"未找到 BLE 设备：{config.BLE_DEVICE_NAME}，稍后重试", "WARN")
                    await asyncio.sleep(1.5)
                    continue

                self.log(f"正在连接：{device.name} [{device.address}]")
                async with BleakClient(device) as client:
                    self.connected = True
                    self.log("BLE 已连接，开始订阅数据 Notify")

                    if config.BLE_SERVICE_UUID:
                        try:
                            services = await client.get_services()
                            if services.get_service(config.BLE_SERVICE_UUID) is None:
                                self.log(f"GATT 表中未找到服务 UUID：{config.BLE_SERVICE_UUID}", "WARN")
                        except Exception:
                            pass

                    await client.start_notify(config.BLE_NOTIFY_CHAR_UUID, self._handle_notify)

                    if getattr(config, "BLE_STATUS_CHAR_UUID", ""):
                        try:
                            await client.start_notify(config.BLE_STATUS_CHAR_UUID, self._handle_status_notify)
                        except Exception as exc:
                            self.log(f"订阅状态特征失败：{exc}", "WARN")

                    if getattr(config, "BLE_SEND_RESET_COUNTERS_ON_START", False):
                        await self._write_control(client, "RESET_COUNTERS")
                    if getattr(config, "BLE_AUTO_START_STREAM", True):
                        await self._write_control(client, "START_STREAM")

                    while self.capture_enabled.is_set() and not self.stop_event.is_set() and client.is_connected:
                        await asyncio.sleep(0.2)

                    if getattr(config, "BLE_SEND_STOP_ON_DISABLE", True) and client.is_connected:
                        await self._write_control(client, "STOP_STREAM")

                    try:
                        await client.stop_notify(config.BLE_NOTIFY_CHAR_UUID)
                    except Exception:
                        pass
                    if getattr(config, "BLE_STATUS_CHAR_UUID", ""):
                        try:
                            await client.stop_notify(config.BLE_STATUS_CHAR_UUID)
                        except Exception:
                            pass

            except Exception as exc:
                self.log(f"BLE 连接或 Notify 异常：{exc}", "ERROR")
            finally:
                self.connected = False
                self.stats_callback(self.snapshot_stats())

            if self.capture_enabled.is_set() and not self.stop_event.is_set():
                self.log("BLE 已断开，将自动重连", "WARN")
                await asyncio.sleep(2.0)

        self.connected = False
        self.log("BLE 接收线程已退出")
