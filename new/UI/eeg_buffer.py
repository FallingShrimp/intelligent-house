# -*- coding: utf-8 -*-
"""Thread-safe 250 Hz EEG ring buffer with reconstructed sample-time epochs."""

from __future__ import annotations

import threading

import numpy as np

import config


class EegRingBuffer:
    def __init__(self, fs=None, seconds=None):
        self.fs = float(fs or config.TARGET_SAMPLE_RATE)
        self.capacity = int(round(self.fs * float(seconds or config.RING_BUFFER_SECONDS)))
        self.lock = threading.Lock()
        self.pc_times = np.zeros(self.capacity, dtype=np.float64)
        self.device_times = np.zeros(self.capacity, dtype=np.float64)
        self.raw = np.zeros((self.capacity, config.N_CHANNELS), dtype=np.float64)
        self.display = np.zeros((self.capacity, config.N_CHANNELS), dtype=np.float64)
        self.valid = np.zeros(self.capacity, dtype=bool)
        self.write_idx = 0
        self.count = 0

    def clear(self):
        with self.lock:
            self.pc_times[:] = 0.0
            self.device_times[:] = 0.0
            self.raw[:] = 0.0
            self.display[:] = 0.0
            self.valid[:] = False
            self.write_idx = 0
            self.count = 0

    def append(self, pc_time, device_time, raw_channels_v, display_channels_v):
        with self.lock:
            i = self.write_idx
            self.pc_times[i] = float(pc_time)
            self.device_times[i] = float(device_time)
            self.raw[i, :] = np.asarray(raw_channels_v, dtype=np.float64)
            self.display[i, :] = np.asarray(display_channels_v, dtype=np.float64)
            self.valid[i] = True
            self.write_idx = (self.write_idx + 1) % self.capacity
            self.count = min(self.count + 1, self.capacity)

    def snapshot(self):
        with self.lock:
            if self.count <= 0:
                return {
                    "pc_times": np.asarray([], dtype=np.float64),
                    "device_times": np.asarray([], dtype=np.float64),
                    "raw": np.zeros((0, config.N_CHANNELS), dtype=np.float64),
                    "display": np.zeros((0, config.N_CHANNELS), dtype=np.float64),
                }

            if self.count < self.capacity:
                idx = np.arange(0, self.count)
            else:
                idx = (np.arange(self.write_idx, self.write_idx + self.capacity) % self.capacity)
            idx = idx[self.valid[idx]]
            order = np.argsort(self.device_times[idx])
            idx = idx[order]
            return {
                "pc_times": self.pc_times[idx].copy(),
                "device_times": self.device_times[idx].copy(),
                "raw": self.raw[idx, :].copy(),
                "display": self.display[idx, :].copy(),
            }

    @property
    def latest_time(self):
        with self.lock:
            if self.count <= 0:
                return 0.0
            if self.count < self.capacity:
                idx = np.arange(0, self.count)
            else:
                idx = np.arange(0, self.capacity)
            idx = idx[self.valid[idx]]
            if idx.size == 0:
                return 0.0
            return float(np.max(self.device_times[idx]))

    def get_epoch(self, start_time, duration, use_display=False):
        """Extract [start_time, start_time + duration) by reconstructed sample time."""
        end_time = float(start_time) + float(duration)
        snap = self.snapshot()
        times = snap["device_times"]
        if times.size == 0:
            data = np.zeros((0, config.N_CHANNELS), dtype=np.float64)
            return {
                "times": times,
                "pc_times": snap["pc_times"],
                "data": data,
                "start_time": float(start_time),
                "end_time": float(end_time),
                "n_samples": 0,
                "expected_samples": int(round(duration * self.fs)),
                "valid_ratio": 0.0,
            }

        mask = (times >= float(start_time)) & (times < end_time)
        data_key = "display" if use_display else "raw"
        out_times = times[mask]
        out_data = snap[data_key][mask, :]
        expected = int(round(float(duration) * self.fs))
        valid_ratio = min(1.0, float(out_times.size) / max(expected, 1))
        return {
            "times": out_times,
            "pc_times": snap["pc_times"][mask],
            "data": out_data,
            "start_time": float(start_time),
            "end_time": float(end_time),
            "n_samples": int(out_times.size),
            "expected_samples": expected,
            "valid_ratio": float(valid_ratio),
        }
