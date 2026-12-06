"""实验记录模块：SCB 每次确认发出 CMD_0x 后，把本次试验期间的真实 EEG 数据
渲染为多通道波形图保存为一次实验记录（PNG），默认存放于 <项目根>/experiments。
"""
from __future__ import annotations

import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from scb.config import PROJECT_ROOT

plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

EXPERIMENTS_DIR = PROJECT_ROOT / "experiments"


def save_experiment(epoch: np.ndarray, srate: int, channels: list[str],
                    cmd_id: str, freq_hz: float, rho: float, trial_no: int,
                    out_dir: Path | None = None) -> Path:
    """把一次确认试验的 EEG epoch（通道 × 采样点，µV）渲染为波形图并保存为 PNG。

    文件名：exp_YYYYmmdd_HHMMSS_trialN_CMD_xx.png，目录不存在自动创建，
    返回生成的 PNG 路径。
    """
    data = np.asarray(epoch, dtype=float)
    t = np.arange(data.shape[1]) / float(srate)
    out_dir = out_dir if out_dir is not None else EXPERIMENTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = out_dir / f"exp_{stamp}_trial{trial_no}_{cmd_id}.png"

    fig, axes = plt.subplots(len(channels), 1, sharex=True,
                             figsize=(10, 0.9 * len(channels) + 1.5), dpi=120)
    axes = np.atleast_1d(axes)
    span = float(np.abs(data).max()) * 1.1 + 1e-6
    for ax, ch, sig in zip(axes, channels, data):
        ax.plot(t, sig, linewidth=0.6)
        ax.set_ylim(-span, span)
        ax.set_ylabel(ch, rotation=0, ha="right", va="center")
        ax.tick_params(labelleft=False)
    axes[0].set_title(f"trial#{trial_no} {cmd_id}  {freq_hz:.1f}Hz  rho={rho:.3f}")
    axes[-1].set_xlabel("时间 (s)")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path
