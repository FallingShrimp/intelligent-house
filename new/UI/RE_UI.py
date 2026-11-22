# -*- coding: utf-8 -*-
"""Standalone BLE EEG viewer. Run: python RE_UI.py."""
import csv
import queue
import sys
import time
from datetime import datetime

import numpy as np
from scipy.signal import welch
from PyQt5 import QtCore, QtWidgets
import pyqtgraph as pg

import config
from ble_receiver import BleEegReceiver
from eeg_buffer import EegRingBuffer
from eeg_preprocess import Downsampler, DisplayPreprocessor, reorder_channels


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, start_ble=True):
        super().__init__()
        self.setWindowTitle('BLE EEG 实时采集 · 时域与频谱')
        self.resize(1400, 950)
        self.samples = queue.Queue(maxsize=30000)
        self.messages = queue.Queue(maxsize=1000)
        self.raw_buffer = EegRingBuffer(fs=config.DEVICE_SEND_RATE_HZ, seconds=15)
        self.processed_buffer = EegRingBuffer(fs=config.TARGET_RATE_HZ, seconds=15)
        self.downsampler = Downsampler()
        self.preprocessor = DisplayPreprocessor()
        self.processed = False
        self.record = None
        self.writer = None
        self.dropped = 0
        self.received = 0
        self.last_flush = time.monotonic()
        self.ble = BleEegReceiver(self.on_sample, self.log)
        self._build_ui()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.update_data)
        self.timer.start(50)
        if start_ble:
            self.ble.start_thread()

    def _build_ui(self):
        root = QtWidgets.QWidget()
        self.setCentralWidget(root)
        layout = QtWidgets.QVBoxLayout(root)
        controls = QtWidgets.QHBoxLayout()
        self.subject = QtWidgets.QLineEdit('test')
        controls.addWidget(QtWidgets.QLabel('被试编号/姓名'))
        controls.addWidget(self.subject)
        self.start_button = QtWidgets.QPushButton('开始 BLE 采集')
        self.stop_button = QtWidgets.QPushButton('停止采集')
        self.stop_button.setEnabled(False)
        self.toggle_button = QtWidgets.QPushButton('切换为处理后数据')
        self.window_combo = QtWidgets.QComboBox()
        for seconds in (1, 2, 4, 8, 12):
            self.window_combo.addItem(f'{seconds} 秒', seconds)
        self.window_combo.setCurrentIndex(2)
        for widget in (self.start_button, self.stop_button, self.toggle_button,
                       QtWidgets.QLabel('显示窗口'), self.window_combo):
            controls.addWidget(widget)
        layout.addLayout(controls)
        self.mode_label = QtWidgets.QLabel()
        layout.addWidget(self.mode_label)
        self.status = QtWidgets.QLabel('等待采集')
        layout.addWidget(self.status)
        layout.addWidget(QtWidgets.QLabel(
            f'BLE：{config.BLE_DEVICE_NAME} | Notify：{config.BLE_NOTIFY_CHAR_UUID}'))
        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.graphs = pg.GraphicsLayoutWidget()
        self.graphs.setBackground('w')
        splitter.addWidget(self.graphs)
        analysis = QtWidgets.QWidget()
        analysis_layout = QtWidgets.QVBoxLayout(analysis)
        channel_row = QtWidgets.QHBoxLayout()
        channel_row.addWidget(QtWidgets.QLabel('分析通道'))
        self.channel_combo = QtWidgets.QComboBox()
        self.channel_combo.addItems(config.CHANNEL_NAMES)
        self.channel_combo.currentIndexChanged.connect(lambda _: self.draw_data())
        channel_row.addWidget(self.channel_combo)
        channel_row.addStretch()
        analysis_layout.addLayout(channel_row)
        self.spectrum_plot = pg.PlotWidget(title='实时频谱 · 功率谱密度')
        self.band_plot = pg.PlotWidget(title='频段功率')
        for plot in (self.spectrum_plot, self.band_plot):
            plot.setBackground('w')
            plot.showGrid(x=True, y=True, alpha=0.15)
            analysis_layout.addWidget(plot, 1)
        self.spectrum_plot.setLabel('left', 'PSD', units='µV²/Hz')
        self.spectrum_plot.setLabel('bottom', '频率', units='Hz')
        self.band_plot.setLabel('left', '功率', units='µV²')
        self.bands = [('Delta', 0.5, 4), ('Theta', 4, 8), ('Alpha', 8, 13), ('Beta', 13, 30), ('Gamma', 30, 80)]
        self.band_plot.getAxis('bottom').setTicks([[(i, band[0]) for i, band in enumerate(self.bands)]])
        self.band_bars = pg.BarGraphItem(x=np.arange(5), height=np.zeros(5), width=0.65,
                                       brushes=['#a0adba', '#edb120', '#14b8a6', '#2f80ed', '#7e2f8e'])
        self.band_plot.addItem(self.band_bars)
        splitter.addWidget(analysis)
        splitter.setSizes([850, 500])
        layout.addWidget(splitter, 1)
        self.time_curves, self.spectrum_curves = [], []
        self.time_plots, self.spectrum_plots = [], []
        colors = ['#0072BD', '#D95319', '#77AC30', '#A2142F', '#EDB120', '#7E2F8E', '#4DBEEE', '#FF6F61']
        for i, name in enumerate(config.CHANNEL_NAMES):
            left = self.graphs.addPlot(row=i, col=0)
            left.setLabel('left', name, units='µV')
            left.showGrid(x=True, y=True, alpha=0.15)
            if i == config.N_CHANNELS - 1:
                left.setLabel('bottom', '时间', units='s')
            else:
                left.getAxis('bottom').setStyle(showValues=False)
            self.time_plots.append(left)
            self.time_curves.append(left.plot(pen=pg.mkPen(colors[i % len(colors)], width=1.2)))
            self.spectrum_plots.append(self.spectrum_plot)
            self.spectrum_curves.append(self.spectrum_plot.plot(pen=pg.mkPen(colors[i % len(colors)], width=1.6)))
        self.log_box = QtWidgets.QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(85)
        self.log_box.document().setMaximumBlockCount(200)
        layout.addWidget(self.log_box)
        self.start_button.clicked.connect(self.start_capture)
        self.stop_button.clicked.connect(self.stop_capture)
        self.toggle_button.clicked.connect(self.toggle_mode)
        self.start_button.setProperty('variant', 'primary')
        self.stop_button.setProperty('variant', 'danger')
        self.toggle_button.setProperty('variant', 'accent')
        title = QtWidgets.QLabel('BLE EEG 实时采集')
        title.setObjectName('heroTitle')
        layout.insertWidget(0, title)
        self.status.setObjectName('statusMetric')
        self.mode_label.setObjectName('statusMetric')
        self._apply_theme()
        self.update_mode_label()

    def _apply_theme(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #f4f8fc; color: #16324f; }
            QFrame#controlCard, QFrame#chartShell {
                background: #ffffff; border: 1px solid #e3ebf5; border-radius: 8px;
            }
            QLabel#heroTitle { font-size: 22px; font-weight: 700; color: #163b66; }
            QLabel#sectionHint { color: #5f738c; font-size: 11px; }
            QLabel#statusMetric {
                background: #f9fbfe; border: 1px solid #dfe9f3; border-radius: 8px;
                padding: 5px 8px; color: #183b64; font-weight: 600;
            }
            QLineEdit, QComboBox, QTextEdit, QSpinBox {
                background: #f9fbfe; border: 1px solid #d9e5f2; border-radius: 6px;
                padding: 4px 8px; selection-background-color: #2f80ed; color: #173a63;
            }
            QPushButton {
                min-height: 30px; border-radius: 6px; padding: 0 12px;
                font-weight: 600; border: 1px solid transparent;
            }
            QPushButton[variant="primary"] { color: white; background: #2f80ed; }
            QPushButton[variant="danger"] { color: white; background: #ef4444; }
            QPushButton[variant="accent"] { color: white; background: #14b8a6; }
            QPushButton[variant="secondary"] { color: #173a63; background: #eef5fd; border-color: #d3e3f5; }
            QPushButton:disabled { background: #e9eef5; color: #a0adba; }
            QTextEdit#logPanel { font-family: Consolas; font-size: 10px; }
        """)

    def log(self, message, level='INFO'):
        try:
            self.messages.put_nowait(f'[{level}] {message}')
        except queue.Full:
            pass

    def on_sample(self, sample):
        try:
            self.samples.put_nowait(sample)
        except queue.Full:
            self.dropped += 1

    def start_capture(self):
        # Open output before enabling the stream; an I/O error leaves acquisition stopped.
        name = ''.join(c if c.isalnum() or c in '-_' else '_' for c in self.subject.text()).strip('_') or 'unknown'
        try:
            folder = config.DATA_DIR / name
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f'eeg_{datetime.now():%Y%m%d_%H%M%S_%f}.csv'
            self.record = path.open('w', newline='', encoding='utf-8')
            self.writer = csv.writer(self.record)
            self.writer.writerow(['pc_time', 'device_time'] +
                                    [f'{c}_raw_v' for c in config.CHANNEL_NAMES] +
                                    [f'{c}_processed_v' for c in config.CHANNEL_NAMES])
        except OSError as exc:
            if self.record:
                self.record.close()
            self.record = self.writer = None
            QtWidgets.QMessageBox.warning(self, '保存失败', str(exc))
            return
        self._clear_queue()
        self.raw_buffer.clear()
        self.processed_buffer.clear()
        self.downsampler.reset()
        self.preprocessor.reset()
        self.received = self.dropped = 0
        self.ble.reset_stats()
        self.ble.enable_capture()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.log(f'连续数据保存至 {path}（原始列为降采样后未滤波数据，单位 V）')

    def _clear_queue(self):
        while True:
            try:
                self.samples.get_nowait()
            except queue.Empty:
                break

    def stop_capture(self):
        self.ble.disable_capture()
        while not self.samples.empty():
            self.consume_samples()
        if self.record:
            self.record.close()
        self.record = self.writer = None
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.log('采集停止，CSV 已保存。')

    def consume_samples(self):
        deadline = time.monotonic() + 0.035
        while time.monotonic() < deadline:
            try:
                sample = self.samples.get_nowait()
            except queue.Empty:
                break
            try:
                raw = reorder_channels(sample['channels'])
                if not np.isfinite(raw).all():
                    self.dropped += 1
                    continue
                self.raw_buffer.append(sample['pc_time'], sample['device_time'], raw, raw)
                self.received += 1
                ds = self.downsampler.process_sample(dict(sample, channels=raw))
                if ds is not None:
                    filtered = self.preprocessor.process_sample(ds['channels'])
                    self.processed_buffer.append(ds['pc_time'], ds['device_time'], ds['channels'], filtered)
                    if self.writer:
                        self.writer.writerow([ds['pc_time'], ds['device_time'], *ds['channels'], *filtered])
            except Exception as exc:
                self.dropped += 1
                self.log(str(exc), 'ERROR')
        if self.record and time.monotonic() - self.last_flush >= 1:
            self.record.flush()
            self.last_flush = time.monotonic()

    def toggle_mode(self):
        self.processed = not self.processed
        self.update_mode_label()
        self.draw_data()

    def update_mode_label(self):
        self.toggle_button.setText('切换为原始数据' if self.processed else '切换为处理后数据')
        detail = (f'处理后：{config.TARGET_RATE_HZ:g} Hz，'
                  f'{"CAR + " if config.APPLY_DISPLAY_CAR else ""}'
                  f'{config.DISPLAY_FILTER_LOW_HZ:g}–{config.DISPLAY_FILTER_HIGH_HZ:g} Hz 带通 + '
                  f'{config.DISPLAY_NOTCH_HZ:g} Hz 陷波') if self.processed else (
                  f'原始：{config.DEVICE_SEND_RATE_HZ:g} Hz，设备采集值（未降采样、未滤波）')
        self.mode_label.setText(detail + '；左侧时域 / 右侧频谱同步切换')

    def draw_data(self):
        buffer = self.processed_buffer if self.processed else self.raw_buffer
        snap = buffer.snapshot()
        times = snap['device_times']
        if not times.size:
            for curve in self.time_curves + self.spectrum_curves:
                curve.clear()
            return
        seconds = self.window_combo.currentData()
        mask = times >= times[-1] - seconds
        x = times[mask] - times[-1]
        data = snap['display' if self.processed else 'raw'][mask] * 1e6
        fs = buffer.fs
        spectrum = None
        if len(data) >= 16:
            frequencies, spectrum = welch(data, fs=fs, nperseg=min(len(data), int(fs * 2)), axis=0)
        for ch in range(config.N_CHANNELS):
            self.time_curves[ch].setData(x, data[:, ch])
            self.time_plots[ch].setXRange(-seconds, 0, padding=0)
            self.spectrum_plots[ch].setXRange(0, fs / 2, padding=0)
            self.spectrum_curves[ch].setVisible(ch == self.channel_combo.currentIndex())
            if spectrum is not None:
                self.spectrum_curves[ch].setData(frequencies, spectrum[:, ch])
            else:
                self.spectrum_curves[ch].clear()

        if spectrum is not None:
            selected = spectrum[:, self.channel_combo.currentIndex()]
            df = frequencies[1] - frequencies[0]
            powers = [float(np.sum(selected[(frequencies >= lo) & (frequencies < hi)]) * df)
                      for _, lo, hi in self.bands]
            self.band_bars.setOpts(height=powers)
        else:
            self.band_bars.setOpts(height=np.zeros(5))

    def update_data(self):
        self.consume_samples()
        while not self.messages.empty():
            self.log_box.appendPlainText(self.messages.get_nowait())
        stats = self.ble.snapshot_stats()
        self.status.setText(
            f'连接：{"已连接" if self.ble.connected else "未连接/扫描中"} | '
            f'采集：{"进行中" if self.ble.capture_enabled.is_set() else "停止"} | '
            f'样本：{self.received} | 队列：{self.samples.qsize()} | 丢弃：{self.dropped} | '
            f'坏包：{stats.get("bad_packets", 0)} | 丢帧：{stats.get("lost_frames_total", 0)}')
        self.draw_data()

    def closeEvent(self, event):
        self.timer.stop()
        self.ble.stop()
        self.stop_capture()
        super().closeEvent(event)


class ReplayWindow(MainWindow):
    """Replay recorded microvolt CSV samples at their device timestamps."""
    def __init__(self, path):
        with open(path, newline='', encoding='utf-8-sig') as file:
            reader = csv.DictReader(file)
            channels = [key for key in reader.fieldnames if key.endswith('_raw_uv')]
            if len(channels) != config.N_CHANNELS:
                raise ValueError('回放文件必须包含 8 个 *_raw_uv 通道')
            rows = list(reader)
        self.replay_times = np.array([float(row['dev_ts_s']) for row in rows])
        self.replay_data = np.array([[float(row[key]) for key in channels] for row in rows]) * 1e-6
        differences = np.diff(self.replay_times)
        fs = 1.0 / np.median(differences[differences > 0])
        fs = float(round(fs))
        # Only this replay process uses recorded channel metadata and sample rate.
        config.CHANNEL_NAMES = [key[:-7] for key in channels]
        config.DEVICE_CHANNEL_ORDER = list(config.CHANNEL_NAMES)
        config.TARGET_CHANNEL_ORDER = list(config.CHANNEL_NAMES)
        config.DEVICE_SEND_RATE_HZ = fs
        config.TARGET_RATE_HZ = fs
        config.TARGET_SAMPLE_RATE = fs
        super().__init__(start_ble=False)
        self.setWindowTitle('BLE EEG · 历史数据实时回放')
        self.replay_index = 0
        self.replay_origin = None
        self.replay_paused = 0.0
        self.start_button.clicked.disconnect()
        self.stop_button.clicked.disconnect()
        self.start_button.setText('开始 / 继续回放')
        self.stop_button.setText('暂停回放')
        self.start_button.clicked.connect(self.start_replay)
        self.stop_button.clicked.connect(self.pause_replay)
        self.log(f'回放：{path} | {len(rows)} 样本 | {fs:g} Hz | 输入 µV 转换为 V')
        self.start_replay()

    def start_replay(self):
        if self.replay_index >= len(self.replay_times):
            self.replay_index = 0
            self.replay_paused = 0.0
            self.raw_buffer.clear()
            self.processed_buffer.clear()
            self.preprocessor.reset()
        self.replay_origin = time.monotonic() - self.replay_paused
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)

    def pause_replay(self):
        if self.replay_origin is not None:
            self.replay_paused = time.monotonic() - self.replay_origin
        self.replay_origin = None
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def update_data(self):
        if self.replay_origin is not None:
            elapsed = time.monotonic() - self.replay_origin
            end = int(np.searchsorted(self.replay_times, self.replay_times[0] + elapsed, side='right'))
            for i in range(self.replay_index, end):
                self.on_sample(dict(pc_time=self.replay_times[i], device_time=self.replay_times[i],
                                    channels=self.replay_data[i]))
            self.replay_index = end
            if end == len(self.replay_times):
                self.pause_replay()
        super().update_data()
        duration = self.replay_times[-1] - self.replay_times[0]
        current = self.replay_times[max(0, self.replay_index - 1)] - self.replay_times[0]
        self.status.setText(f'历史数据回放 | {current:.1f} / {duration:.1f} 秒 | '
                            f'样本 {self.replay_index}/{len(self.replay_times)} | 丢弃 {self.dropped}')


def main():
    app = QtWidgets.QApplication(sys.argv)
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--replay', help='回放 raw_eeg CSV 文件路径')
    args = parser.parse_args()
    window = ReplayWindow(args.replay) if args.replay else MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()

