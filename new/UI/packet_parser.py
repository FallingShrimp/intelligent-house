# -*- coding: utf-8 -*-
"""BLE EEG packet parser.

Default packet format is compatible with the legacy 40-byte EEG frame:
<IBB8iH
timestamp:uint32, uid:uint8, chN:uint8, ch[8]:int32, checksum:uint16.
"""

from __future__ import annotations

import struct
import time
import zlib
from dataclasses import dataclass

import numpy as np

import config


EEG_PACKET_STRUCT = struct.Struct("<IBB8iH")
EEG_PACKET_SIZE = EEG_PACKET_STRUCT.size
BLE_FRAME_HEADER_STRUCT = struct.Struct("<HBBIIHHI")
BLE_FRAME_HEADER_SIZE = BLE_FRAME_HEADER_STRUCT.size
BLE_FRAME_TAIL_SIZE = 4


@dataclass
class ParserStats:
    parsed_packets: int = 0
    bad_packets: int = 0
    checksum_failures: int = 0
    short_frames: int = 0
    uid_or_channel_errors: int = 0
    lost_frames_total: int = 0
    lost_frames_last_sec: int = 0
    parsed_ble_frames: int = 0
    frame_crc_failures: int = 0
    frame_header_errors: int = 0
    frame_seq_lost_total: int = 0
    frame_seq_lost_last_sec: int = 0
    bare_packets: int = 0
    resync_drop_bytes: int = 0
    last_error: str = ""


class EegPacketParser:
    """Parse fixed-size EEG frames and align device timestamp to PC time."""

    def __init__(self):
        self.stats = ParserStats()
        self._dev_ts_anchor_raw = None
        self._dev_ts_anchor_pc = None
        self._dev_ts_last_raw = None
        self._dev_ts_wrap_offset = 0
        self._last_timestamp = None

    @staticmethod
    def checksum_ok(payload: bytes) -> bool:
        if len(payload) < 2:
            return False
        calc = sum(payload[:-2]) & 0xFFFF
        (checksum,) = struct.unpack_from("<H", payload, len(payload) - 2)
        return calc == checksum

    def reset_loss_second(self):
        self.stats.lost_frames_last_sec = 0
        self.stats.frame_seq_lost_last_sec = 0

    def _update_loss_stats(self, dev_ts_raw: int):
        raw = int(dev_ts_raw) & 0xFFFFFFFF
        if self._last_timestamp is not None:
            prev = int(self._last_timestamp) & 0xFFFFFFFF
            diff = (raw - prev) & 0xFFFFFFFF
            expected = 1
            if 1 < diff < 10000:
                lost = max(0, int(diff) - expected)
                self.stats.lost_frames_total += lost
                self.stats.lost_frames_last_sec += lost
        self._last_timestamp = raw

    def _device_time_to_pc_seconds(self, dev_ts_raw: int, pc_time: float) -> float:
        raw = int(dev_ts_raw) & 0xFFFFFFFF
        if self._dev_ts_last_raw is not None and raw < self._dev_ts_last_raw:
            if (self._dev_ts_last_raw - raw) > (config.DEVICE_TIMESTAMP_WRAP // 2):
                self._dev_ts_wrap_offset += config.DEVICE_TIMESTAMP_WRAP
        self._dev_ts_last_raw = raw

        unwrapped = raw + self._dev_ts_wrap_offset
        if self._dev_ts_anchor_raw is None:
            self._dev_ts_anchor_raw = unwrapped
            self._dev_ts_anchor_pc = pc_time

        scale = (
            1000.0
            if config.DEVICE_TIMESTAMP_MODE == "ms"
            else config.DEVICE_SAMPLE_RATE
        )
        return float(
            self._dev_ts_anchor_pc + (unwrapped - self._dev_ts_anchor_raw) / scale
        )

    def parse_eeg_packet_with_error(self, packet: bytes):
        """Return (sample, error_type). error_type is None on success."""
        if len(packet) != EEG_PACKET_SIZE:
            self.stats.bad_packets += 1
            self.stats.short_frames += 1
            self.stats.last_error = "short_frame"
            return None, "short_frame"

        if not self.checksum_ok(packet):
            self.stats.bad_packets += 1
            self.stats.checksum_failures += 1
            self.stats.last_error = "checksum_fail"
            return None, "checksum_fail"

        try:
            dev_ts_raw, uid, ch_n, *rest = EEG_PACKET_STRUCT.unpack(packet)
        except struct.error:
            self.stats.bad_packets += 1
            self.stats.short_frames += 1
            self.stats.last_error = "struct_error"
            return None, "struct_error"

        if int(uid) != config.UID_EEG or int(ch_n) != config.N_CHANNELS:
            self.stats.bad_packets += 1
            self.stats.uid_or_channel_errors += 1
            self.stats.last_error = f"uid_or_ch_error(uid={int(uid)},chN={int(ch_n)})"
            return None, "uid_or_ch_error"

        self._update_loss_stats(dev_ts_raw)
        pc_time = time.time()
        device_time = self._device_time_to_pc_seconds(dev_ts_raw, pc_time)
        counts_i32 = np.asarray(rest[:-1], dtype=np.int32)
        channels_v = counts_i32.astype(np.float64) * float(config.ADC_SCALE_V)

        self.stats.parsed_packets += 1
        self.stats.last_error = ""
        sample = {
            "pc_time": float(pc_time),
            "device_time": float(device_time),
            "channels_volt": channels_v,
            "channels_count": counts_i32,
            "channels": channels_v,
        }
        return sample, None

    def parse_eeg_packet(self, packet: bytes):
        """Return a normalized EEG sample dict, or None on invalid packets."""
        sample, _error = self.parse_eeg_packet_with_error(packet)
        return sample


class EegBleStreamParser:
    """Parse BLE Notify bytes.

    Supports the formal BLE_EEG_Frame:
      Header <HBBIIHHI>, payload sample_count * 40B, tail uint32 CRC32.
    Also supports the legacy bare stream where Notify directly sends N*40B
    ADS_DataPacket frames without the 0xBEEF wrapper.
    """

    def __init__(self):
        self.packet_parser = EegPacketParser()
        self.buffer = bytearray()
        self._last_frame_seq = None

    @property
    def stats(self):
        return self.packet_parser.stats

    def reset_loss_second(self):
        self.packet_parser.reset_loss_second()

    def feed(self, data: bytes):
        self.buffer.extend(bytes(data))
        samples = []

        while True:
            if len(self.buffer) < EEG_PACKET_SIZE:
                break

            if self._starts_with_magic():
                parsed = self._try_parse_ble_frame(samples)
                if parsed is None:
                    break
                if parsed is False:
                    del self.buffer[0]
                    self.stats.resync_drop_bytes += 1
                    self.stats.bad_packets += 1
                    self.stats.last_error = "frame_resync_drop_byte"
                continue

            # No magic at the current byte. Treat as legacy bare 40B stream.
            packet = bytes(self.buffer[:EEG_PACKET_SIZE])
            sample, _error = self.packet_parser.parse_eeg_packet_with_error(packet)
            if sample is not None:
                self.stats.bare_packets += 1
                del self.buffer[:EEG_PACKET_SIZE]
                samples.append(sample)
                continue

            # Best-effort resync. If a frame magic appears later, jump to it.
            next_magic = self._find_magic(start=1)
            if next_magic > 0:
                del self.buffer[:next_magic]
                self.stats.resync_drop_bytes += next_magic
            else:
                del self.buffer[0]
                self.stats.resync_drop_bytes += 1

            if len(self.buffer) > EEG_PACKET_SIZE * 16:
                drop = len(self.buffer) - EEG_PACKET_SIZE
                del self.buffer[:drop]
                self.stats.resync_drop_bytes += drop

        return samples

    def _starts_with_magic(self):
        if len(self.buffer) < 2:
            return False
        (magic,) = struct.unpack_from("<H", self.buffer, 0)
        return int(magic) == int(config.BLE_FRAME_MAGIC)

    def _find_magic(self, start=0):
        magic_bytes = struct.pack("<H", int(config.BLE_FRAME_MAGIC))
        return bytes(self.buffer).find(magic_bytes, int(start))

    def _try_parse_ble_frame(self, samples_out):
        if len(self.buffer) < BLE_FRAME_HEADER_SIZE:
            return None

        try:
            (
                magic,
                version,
                frame_type,
                frame_seq,
                first_sample_seq,
                sample_count,
                payload_bytes,
                flags,
            ) = BLE_FRAME_HEADER_STRUCT.unpack_from(self.buffer, 0)
        except struct.error:
            return None

        if int(magic) != int(config.BLE_FRAME_MAGIC):
            return False
        if int(version) != int(config.BLE_FRAME_VERSION) or int(frame_type) != int(
            config.BLE_FRAME_TYPE_DATA
        ):
            self.stats.frame_header_errors += 1
            return False
        if int(payload_bytes) != int(sample_count) * EEG_PACKET_SIZE:
            self.stats.frame_header_errors += 1
            return False
        if int(sample_count) <= 0 or int(payload_bytes) <= 0:
            self.stats.frame_header_errors += 1
            return False
        if int(sample_count) > 200:
            self.stats.frame_header_errors += 1
            return False

        total_len = BLE_FRAME_HEADER_SIZE + int(payload_bytes) + BLE_FRAME_TAIL_SIZE
        if len(self.buffer) < total_len:
            return None

        frame = bytes(self.buffer[:total_len])
        payload_start = BLE_FRAME_HEADER_SIZE
        payload_end = payload_start + int(payload_bytes)
        payload = frame[payload_start:payload_end]
        (recv_crc,) = struct.unpack_from("<I", frame, payload_end)
        calc_crc = zlib.crc32(frame[:payload_end]) & 0xFFFFFFFF
        crc_ok = int(recv_crc) == int(calc_crc)
        if not crc_ok:
            self.stats.frame_crc_failures += 1
            self.stats.last_error = f"frame_crc_mismatch(recv=0x{int(recv_crc):08x},calc=0x{int(calc_crc):08x})"

        self._update_frame_seq_loss(int(frame_seq))
        for i in range(int(sample_count)):
            packet = payload[i * EEG_PACKET_SIZE : (i + 1) * EEG_PACKET_SIZE]
            sample, _error = self.packet_parser.parse_eeg_packet_with_error(packet)
            if sample is not None:
                samples_out.append(sample)

        self.stats.parsed_ble_frames += 1
        if not crc_ok and not self.stats.last_error:
            self.stats.last_error = "frame_crc_mismatch"
        del self.buffer[:total_len]
        return True

    def _update_frame_seq_loss(self, frame_seq: int):
        if self._last_frame_seq is not None:
            diff = (int(frame_seq) - int(self._last_frame_seq)) & 0xFFFFFFFF
            if 1 < diff < 100000:
                lost = int(diff) - 1
                self.stats.frame_seq_lost_total += lost
                self.stats.frame_seq_lost_last_sec += lost
        self._last_frame_seq = int(frame_seq) & 0xFFFFFFFF
