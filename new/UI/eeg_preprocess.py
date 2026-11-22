# -*- coding: utf-8 -*-
"""EEG downsampling and display preprocessing."""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, iirnotch, sosfilt, sosfilt_zi, tf2sos

import config


class Downsampler:
    """Average input samples to the target sample rate when needed."""

    def __init__(self, input_rate=None, target_rate=None):
        self.input_rate = float(input_rate or config.DEVICE_SEND_RATE_HZ)
        self.target_rate = float(target_rate or config.TARGET_RATE_HZ)
        if abs(self.input_rate - self.target_rate) < 1.0e-6:
            self.decim = 1
        else:
            self.decim = max(1, int(round(self.input_rate / self.target_rate)))
        self.acc = np.zeros(config.N_CHANNELS, dtype=np.float64)
        self.pc_time_acc = 0.0
        self.device_time_acc = 0.0
        self.count = 0
        self.last_pc_time = 0.0
        self.last_device_time = 0.0

    def reset(self):
        self.acc[:] = 0.0
        self.pc_time_acc = 0.0
        self.device_time_acc = 0.0
        self.count = 0
        self.last_pc_time = 0.0
        self.last_device_time = 0.0

    def process_sample(self, sample: dict):
        """Return a downsampled sample dict, or None until enough samples arrive."""
        channels = np.asarray(sample["channels"], dtype=np.float64)
        if channels.shape != (config.N_CHANNELS,):
            return None

        if self.decim <= 1:
            return {
                "pc_time": float(sample["pc_time"]),
                "device_time": float(sample["device_time"]),
                "channels": channels.copy(),
            }

        self.acc += channels
        self.pc_time_acc += float(sample["pc_time"])
        self.device_time_acc += float(sample["device_time"])
        self.count += 1
        self.last_pc_time = float(sample["pc_time"])
        self.last_device_time = float(sample["device_time"])
        if self.count < self.decim:
            return None

        out = self.acc / float(self.decim)
        out_pc_time = self.pc_time_acc / float(self.decim)
        out_device_time = self.device_time_acc / float(self.decim)
        self.acc[:] = 0.0
        self.pc_time_acc = 0.0
        self.device_time_acc = 0.0
        self.count = 0
        return {
            "pc_time": out_pc_time,
            "device_time": out_device_time,
            "channels": out.copy(),
        }


class DisplayPreprocessor:
    """CAR + bandpass display path. Does not modify raw/downsampled data."""

    def __init__(self, fs=None):
        self.fs = float(fs or config.TARGET_SAMPLE_RATE)
        self.bp_sos = butter(
            N=int(config.DISPLAY_FILTER_ORDER),
            Wn=[float(config.DISPLAY_FILTER_LOW_HZ), float(config.DISPLAY_FILTER_HIGH_HZ)],
            btype="bandpass",
            output="sos",
            fs=self.fs,
        )
        b_notch, a_notch = iirnotch(
            w0=float(config.DISPLAY_NOTCH_HZ),
            Q=float(config.DISPLAY_NOTCH_Q),
            fs=self.fs,
        )
        self.notch_sos = tf2sos(b_notch, a_notch)
        self.bp_zi = [sosfilt_zi(self.bp_sos) * 0.0 for _ in range(config.N_CHANNELS)]
        self.notch_zi = [sosfilt_zi(self.notch_sos) * 0.0 for _ in range(config.N_CHANNELS)]

    def reset(self):
        self.bp_zi = [sosfilt_zi(self.bp_sos) * 0.0 for _ in range(config.N_CHANNELS)]
        self.notch_zi = [sosfilt_zi(self.notch_sos) * 0.0 for _ in range(config.N_CHANNELS)]

    def process_sample(self, channels_v):
        x = np.asarray(channels_v, dtype=np.float64).reshape(config.N_CHANNELS)
        if config.APPLY_DISPLAY_CAR:
            x = x - np.mean(x)

        out = np.zeros(config.N_CHANNELS, dtype=np.float64)
        for ch in range(config.N_CHANNELS):
            y_bp, zf_bp = sosfilt(self.bp_sos, np.asarray([x[ch]], dtype=np.float64), zi=self.bp_zi[ch])
            self.bp_zi[ch] = zf_bp
            y_notch, zf_notch = sosfilt(self.notch_sos, y_bp, zi=self.notch_zi[ch])
            self.notch_zi[ch] = zf_notch
            out[ch] = float(y_notch[0])
        return out


def reorder_channels(channels_v):
    idx = [config.DEVICE_CHANNEL_ORDER.index(ch) for ch in config.TARGET_CHANNEL_ORDER]
    return np.asarray(channels_v, dtype=np.float64)[idx]
