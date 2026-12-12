# -*- coding: utf-8 -*-
"""Project configuration for the BLE EEG + offline SSVEP collector."""

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
SAVED_EPOCHS_DIR = BASE_DIR / "saved_epochs"
REALTIME_STATUS_PATH = LOG_DIR / "realtime_status.json"

for _path in (DATA_DIR, LOG_DIR, SAVED_EPOCHS_DIR):
    _path.mkdir(parents=True, exist_ok=True)


# ---------------- BLE: ESP32-S3 MI_8CH firmware ----------------
BLE_DEVICE_NAME = "BCI_test"
BLE_SERVICE_UUID = "2d5a1000-8a77-4d88-9f55-1b76d0b1a1c0"
BLE_NOTIFY_CHAR_UUID = "2d5a1001-8a77-4d88-9f55-1b76d0b1a1c0"   # Data notify
BLE_CONTROL_CHAR_UUID = "2d5a1002-8a77-4d88-9f55-1b76d0b1a1c0"  # Write / Write No Response
BLE_STATUS_CHAR_UUID = "2d5a1003-8a77-4d88-9f55-1b76d0b1a1c0"   # Read / Notify
BLE_SCAN_TIMEOUT_SEC = 5.0
BLE_AUTO_START_STREAM = True
BLE_SEND_RESET_COUNTERS_ON_START = False
BLE_SEND_STOP_ON_DISABLE = True

# Formal notify frame. Bare N*40B ADS_DataPacket stream is still accepted.
BLE_FRAME_MAGIC = 0xBEEF
BLE_FRAME_VERSION = 1
BLE_FRAME_TYPE_DATA = 1


# ---------------- EEG packet / sampling ----------------
UID_EEG = 0x01
N_CHANNELS = 8
CHANNEL_NAMES = ["Ch1", "Ch2", "Ch3", "Ch4", "Ch5", "Ch6", "Ch7", "Ch8"]
DEVICE_CHANNEL_ORDER = ["Ch1", "Ch2", "Ch3", "Ch4", "Ch5", "Ch6", "Ch7", "Ch8"]
TARGET_CHANNEL_ORDER = ["Ch1", "Ch2", "Ch3", "Ch4", "Ch5", "Ch6", "Ch7", "Ch8"]

DEVICE_SEND_RATE_HZ = 1000.0
TARGET_RATE_HZ = 250.0
DECIM = 1 if abs(float(DEVICE_SEND_RATE_HZ) - float(TARGET_RATE_HZ)) < 1.0e-6 else int(round(float(DEVICE_SEND_RATE_HZ) / float(TARGET_RATE_HZ)))

# Backward-compatible aliases used by older modules.
DEVICE_SAMPLE_RATE = DEVICE_SEND_RATE_HZ
TARGET_SAMPLE_RATE = TARGET_RATE_HZ

# Set to "device" when ESP32 sends 1000 Hz raw samples; set to "target" when it already sends 250 Hz.
INPUT_SAMPLE_RATE_MODE = "target" if DECIM == 1 else "device"

# Device timestamp mode: "sample_seq" for ADS sample counter, "ms" for millisecond tick.
DEVICE_TIMESTAMP_MODE = "sample_seq"
DEVICE_TIMESTAMP_WRAP = 2 ** 32

# ADS1299 ADC count -> Volt.
VREF = 5.0
GAIN = 24.0
ADC_SCALE_V = (VREF / GAIN) / (2 ** 23)


# ---------------- Display preprocessing ----------------
DISPLAY_FILTER_LOW_HZ = 8.0
DISPLAY_FILTER_HIGH_HZ = 30.0
DISPLAY_FILTER_ORDER = 4
DISPLAY_NOTCH_HZ = 50.0
DISPLAY_NOTCH_Q = 30.0
APPLY_DISPLAY_CAR = True


# ---------------- Runtime / display ----------------
RING_BUFFER_SECONDS = 180.0
GUI_WINDOW_SECONDS_DEFAULT = 4.0
GUI_DRAW_MAX_SECONDS_PER_TICK = 0.20
CONTINUOUS_CSV_FLUSH_SEC = 1.0


# ---------------- SSVEP offline epoch collection ----------------
SSVEP_FREQS = [8, 9, 10, 11, 12, 13, 14, 15, 16]
SSVEP_LABELS = list(range(len(SSVEP_FREQS)))
SSVEP_LABEL_TO_FREQ = dict(zip(SSVEP_LABELS, SSVEP_FREQS))

FOUR_CLASS_LABELS = [1, 5, 6, 7]
FOUR_CLASS_REPEAT = 10
FOUR_CLASS_FREQS = [SSVEP_LABEL_TO_FREQ[label] for label in FOUR_CLASS_LABELS]

SSVEP_PREPARE_SEC = 1.0
SSVEP_STIM_SEC = 3.0
SSVEP_REST_MIN_SEC = 1.0
SSVEP_REST_MAX_SEC = 2.0
SSVEP_EPOCH_LEN_SEC = 3.0
SSVEP_VISUAL_DELAY_SEC = 0.14
SSVEP_MIN_VALID_RATIO = 0.90

# ---------------- SSVEP online MVP control ----------------
ONLINE_RING_BUFFER_SECONDS = 4.0

# Online drone-control targets. Keep this aligned with the MATLAB
# fbcca_opt_compatible.m offline candidate frequencies and saved_epochs labels:
# label 0..8 -> 8..16 Hz.
ONLINE_SSVEP_TARGET_FREQS = list(SSVEP_FREQS)

# State-dependent command mapping:
# - before takeoff, only ONLINE_TAKEOFF_FREQ is allowed to trigger TAKEOFF;
# - after takeoff, all nine frequencies are interpreted as flight commands.
# 16 Hz is intentionally assigned to HOVER/no-op because the current 45-trial
# offline check shows 16 Hz is weak and should not trigger a risky command.
ONLINE_TAKEOFF_FREQ = 13
ONLINE_SSVEP_FREQ_TO_ACTION = {
    8: "FORWARD",
    9: "BACKWARD",
    10: "LEFT",
    11: "RIGHT",
    12: "UP",
    13: "DOWN",
    14: "CW",
    15: "CCW",
    16: "HOVER",
}
ONLINE_SSVEP_FREQ_TO_LABEL = {
    8: "FORWARD",
    9: "BACKWARD",
    10: "LEFT",
    11: "RIGHT",
    12: "UP",
    13: "DOWN/TAKEOFF",
    14: "CW",
    15: "CCW",
    16: "HOVER",
}
ONLINE_SSVEP_EPOCH_SEC = 3.0
# SPACE-triggered online trial timing. Flicker includes the visual onset delay
# so the decoder can use a full 3.0 s segment beginning after that delay.
ONLINE_SSVEP_PREPARE_SEC = 0.5
ONLINE_SSVEP_FLICKER_SEC = ONLINE_SSVEP_EPOCH_SEC + SSVEP_VISUAL_DELAY_SEC + 0.10
ONLINE_EPOCH_BUFFER_WAIT_SEC = 0.40
ONLINE_ACTION_WAIT_SEC = 2.5
ONLINE_TAKEOFF_WAIT_SEC = 5.0
ONLINE_SSVEP_N_HARMONICS = 3
ONLINE_SSVEP_MIN_VALID_RATIO = 0.90
ONLINE_SSVEP_MIN_MARGIN = 0.0
ONLINE_TAKEOFF_CONFIRM_COUNT = 2
ONLINE_DIRECTION_PULSE_SEC = 0.3
ONLINE_DIRECTION_COOLDOWN_SEC = 0.9

# Saved epoch policy for MATLAB FBCCA offline validation.
SAVE_RESAMPLED_EPOCH_FOR_FBCCA = True
FBCCA_FS = 250.0
EPOCH_LEN_SEC = 3.0
FBCCA_TARGET_SAMPLES = 750
EPOCH_STRICT_MIN_SAMPLES = 735
EPOCH_STRICT_MAX_SAMPLES = 765
EPOCH_IDEAL_MIN_SAMPLES = 745
EPOCH_IDEAL_MAX_SAMPLES = 755
EPOCH_BUFFER_WAIT_SEC = 1.0


# ---------------- Real drone UDP SDK control ----------------
# 参考 bci_dual_mode_v3 / NDDrone 风格：UI 内部只负责 UDP sendto，不等待无人机回包。
# 原因：独立 drone_connection_test.py 能收到 ok/电量，但 Qt/BLE 主程序中 recv 等待持续超时。
# 因此真实回包校验放到独立测试脚本；正式 UI 采用 send-only 控制链路，避免主界面被回包等待卡死。
DRONE_DRY_RUN = False
DRONE_HOST = "192.168.10.1"
DRONE_PORT = 8889
DRONE_LOCAL_IP = "0.0.0.0"
# NDDrone 示例使用 1145；若被占用，drone_controller.py 会自动回退到随机端口 0。
DRONE_LOCAL_PORT = 1145
DRONE_TIMEOUT_SEC = 5.0
DRONE_RETRIES = 2

# Tello/RoboMaster TT SDK 离散移动指令距离范围通常为 20..500 cm。
# 比赛初测建议先用 30 cm，确认空间和安全后再放大。
DRONE_ACTION_DISTANCE_CM = 30
DRONE_ACTION_YAW_DEG = 30

# UI 控制模式：NDDrone send-only UDP。
# True  = UI 不等待 command/ok 和动作 ok；connect() 仅创建 socket 并发送 command。
# False = 使用严格握手模式。当前工程建议保持 True。
DRONE_SEND_ONLY_UI_MODE = True

# 桥接子进程方案保留但默认关闭；send-only 模式下不需要桥接。
DRONE_USE_BRIDGE_PROCESS = False
DRONE_BRIDGE_TIMEOUT_SEC = 8.0
DRONE_BRIDGE_CONNECT_TIMEOUT_SEC = 45.0
DRONE_BRIDGE_FALLBACK_DIRECT = False
