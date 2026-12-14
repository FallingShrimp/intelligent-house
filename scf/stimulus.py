"""
SCF SSVEP 刺激呈现主程序（PsychoPy 全屏，借鉴 NDDrone-SDK SimulationWindow）。

运行步骤：
  1) pip install -r scf/requirements.txt（psychopy / pillow / numpy）
  2) python scf/gen_frames.py --count 60        # 先生成预渲染帧图
  3) python scf/stimulus.py                     # 运行刺激呈现
     （亦可 `python -m scf.stimulus`；`--config` 可指定配置文件）

呈现方式：
  · 全屏黑底 Window：waitBlanking=True 垂直同步锁定刷新率、units='pix'
  · 加载 scf/frames 下全部预渲染帧为 ImageStim，按配置网格排布
    （块尺寸与位置按实际窗口分辨率自适应缩放）
  · 提示阶段呈现各块的静态帧（scf/frames/static），位置与尺寸与闪烁帧
    完全相同，刺激块在提示时与闪烁时逐像素对齐；按 空格 开始本轮闪烁，
    持续 stimulus_duration_s 秒后自动停止闪烁（供 SCB 分析注视目标并下发
    指令），再按 空格 开始下一轮；运行中按 ESC 退出
  · 逐帧播放：每帧 draw 全部刺激块对应帧图 + flip；帧序按周期
    （frames_per_cycle 帧）循环；帧计时由帧计数驱动，依赖垂直同步
    保证刺激频率准确

与 SCB 同步：
  每轮闪烁的开始/结束毫秒时间戳写入 scf/stimulus_sync.json 的 "trials"
  数组（trial / start_ms / end_ms / duration_ms），首轮开始时间同时写入
  "started_at_ms"；按 ESC 退出后追加 "ended_at_ms"，供 SCB 采集/解码
  做同步标记与离线分析。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

try:
    from .common import (
        DEFAULT_CONFIG_PATH,
        FRAMES_DIR,
        SYNC_PATH,
        compute_layout,
        load_config,
        load_result,
    )
except ImportError:  # 兼容 `python scf/stimulus.py` 直接运行
    from common import (
        DEFAULT_CONFIG_PATH,
        FRAMES_DIR,
        SYNC_PATH,
        compute_layout,
        load_config,
        load_result,
    )


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="SCF SSVEP 刺激呈现（PsychoPy）")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="配置文件路径")
    parser.add_argument("--frames-dir", default=FRAMES_DIR,
                        help="预渲染帧目录，默认 scf/frames")
    return parser.parse_args(argv)


def write_sync(path: str, config: dict, started_at_ms: int | None,
               actual_fps: float | None, window_size, ended_at_ms: int | None = None,
               trials: list | None = None) -> None:
    """写入 / 更新刺激同步文件 stimulus_sync.json（SCB 读取）。"""
    data = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            data = {}
    if started_at_ms is not None:
        data.update({
            "started_at_ms": started_at_ms,                       # 刺激开始时刻（UTC epoch ms）
            "refresh_rate": float(config["refresh_rate"]),        # 标称刷新率
            "frequencies": [float(c["freq_hz"]) for c in config["commands"]],
            "frame_count": int(config["frames_per_cycle"]),       # 一个周期的帧数
            "window_size": list(window_size),
            "actual_frame_rate": round(actual_fps, 4) if actual_fps else None,
        })
    if trials is not None:
        data["trials"] = trials                                   # 各轮闪烁起止时间戳
    if ended_at_ms is not None:
        data["ended_at_ms"] = ended_at_ms                         # 刺激结束时刻（UTC epoch ms）
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[SCF] 同步文件已更新 -> {path}")


def block_pos(layout: dict, index: int) -> tuple[float, float]:
    """第 index（0 起）个刺激块在 PsychoPy 中心像素坐标系下的位置。

    x 向右、y 向上、原点在屏幕中心；闪烁帧与静态提示帧共用本函数，
    保证两阶段刺激块位置完全一致。
    """
    block_w, block_h = layout["block_w"], layout["block_h"]
    win_w, win_h = layout["window_size"]
    x0, y0 = layout["positions"][index]
    return (x0 + block_w / 2 - win_w / 2, win_h / 2 - (y0 + block_h / 2))


def load_block_stims(win, config: dict, layout: dict, frames_dir: str):
    """
    加载全部预渲染帧为 ImageStim。

    返回 frame_stims：frame_stims[n] 为第 n 帧的各刺激块 ImageStim 列表
    （顺序与 config["commands"] 一致），运行时逐帧 draw 全部块后 flip。
    """
    from psychopy import visual

    frame_count = int(config["frames_per_cycle"])
    block_w, block_h = layout["block_w"], layout["block_h"]

    frame_stims = []
    for n in range(frame_count):
        row = []
        for i, _cmd in enumerate(config["commands"], start=1):
            path = os.path.join(frames_dir, f"{i:02d}", f"{n}.png")
            if not os.path.exists(path):
                raise FileNotFoundError(
                    f"缺少帧图 {path}，请先运行 python scf/gen_frames.py --count {frame_count}")
            stim = visual.ImageStim(win, image=path, pos=block_pos(layout, i - 1),
                                    size=(block_w, block_h), units="pix",
                                    flipVert=False)
            row.append(stim)
        frame_stims.append(row)
    return frame_stims


def load_static_stims(win, config: dict, layout: dict, frames_dir: str):
    """
    加载各刺激块的静态提示帧（scf/frames/static/{i:02d}.png，带块上文字），
    位置与尺寸和闪烁帧完全一致，保证提示阶段与闪烁阶段刺激块逐像素对齐。
    """
    from psychopy import visual

    block_w, block_h = layout["block_w"], layout["block_h"]

    stims = []
    for i, _cmd in enumerate(config["commands"], start=1):
        path = os.path.join(frames_dir, "static", f"{i:02d}.png")
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"缺少静态提示帧 {path}，请先运行 python scf/gen_frames.py")
        stims.append(visual.ImageStim(win, image=path, pos=block_pos(layout, i - 1),
                                      size=(block_w, block_h), units="pix",
                                      flipVert=False))
    return stims


def run(config: dict, frames_dir: str) -> None:
    # psychopy 延迟导入：未安装时仅影响本函数，preview/gen_frames 不受影响
    from psychopy import event, visual

    # 全屏黑底窗口，waitBlanking 垂直同步锁定刷新率（与 NDDrone-SDK 一致）
    win = visual.Window(
        size=tuple(config["window_size"]),
        fullscr=True,
        monitor="testMonitor",
        units="pix",
        color=(0, 0, 0),
        colorSpace="rgb255",
        waitBlanking=True,
        screen=0,
        allowGUI=False,
        useFBO=False,
    )
    try:
        actual_fps = win.getActualFrameRate() or 0.0
        print(f"[SCF] 实际刷新率 getActualFrameRate = {actual_fps:.3f} Hz"
              f"（标称 {float(config['refresh_rate']):.0f} Hz）")

        # 布局按实际窗口分辨率自适应（全屏可能返回不同于配置的分辨率）
        layout = compute_layout(config, win.size)
        print(f"[SCF] 布局：{config['layout']['rows']}x{config['layout']['cols']} 网格，"
              f"块尺寸 {layout['block_w']}x{layout['block_h']}，窗口 {layout['window_size']}")

        frame_stims = load_block_stims(win, config, layout, frames_dir)
        static_stims = load_static_stims(win, config, layout, frames_dir)
        # 半透明高亮矩形：轮次结束后覆盖在“本轮置信度最高”的目标块上
        overlay = visual.Rect(win, width=layout["block_w"], height=layout["block_h"],
                              pos=(0, 0), fillColor=(1, 1, 1),
                              lineColor=(0, 0, 0), lineWidth=0,
                              opacity=0.0, units="pix", colorSpace="rgb")

        def prompt_and_wait() -> bool:
            """提示阶段：绘制静态块 + 上一轮识别结果高亮；空格继续、ESC 退出。"""
            last_start = int(trials[-1]["start_ms"]) if trials else None
            result = None
            frame_no = 0
            while True:
                frame_no += 1
                if frame_no % 12 == 1:  # 约每 0.2 s 重新读取一次结果文件
                    result = load_result()
                for stim in static_stims:
                    stim.draw()
                idx = int(result.get("class_idx", -1)) if result else -1
                if (last_start is not None and result is not None
                        and int(result.get("start_ms", -1)) == last_start
                        and 0 <= idx < len(config["commands"])):
                    # 绿色=达到阈值并已下发指令；红色=置信度不足未下发
                    overlay.setPos(block_pos(layout, idx))
                    overlay.setFillColor((0.10, 0.80, 0.20) if result.get("fired")
                                         else (0.85, 0.15, 0.15))
                    overlay.opacity = 0.35
                    overlay.draw()
                win.flip()
                keys = event.getKeys(keyList=["space", "escape"])
                if "space" in keys:
                    return True
                if "escape" in keys:
                    return False

        # 分轮次主循环：提示阶段呈现静态帧（与闪烁同布局），空格开始 →
        # 闪烁 stimulus_duration_s 秒 → 自动停止 → 分析窗口（SCB 持续滚动
        # 解码）→ 空格开始下一轮；ESC 随时退出
        frame_count = int(config["frames_per_cycle"])
        stim_s = float(config.get("stimulus_duration_s", 3.0))
        total_frames = int(round(stim_s * float(config["refresh_rate"])))
        trials: list = []
        trial_no = 0
        n_frames_played = 0
        while True:
            if not prompt_and_wait():
                print("[SCF] 在提示阶段退出")
                break
            trial_no += 1
            start_ms = int(time.time() * 1000)
            print(f"[SCF] 第 {trial_no} 轮闪烁开始（{stim_s:.1f} s），按 ESC 中止")
            played = 0
            aborted = False
            for n in range(total_frames):
                for key in event.getKeys(keyList=["escape"]):
                    aborted = True
                    break
                if aborted:
                    break
                for stim in frame_stims[n % frame_count]:
                    stim.draw()
                win.flip()  # waitBlanking 在此阻塞至垂直消隐，锁定刷新率
                played += 1
            end_ms = int(time.time() * 1000)
            n_frames_played += played
            trials.append({
                "trial": trial_no,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "duration_ms": end_ms - start_ms,
                "frames_played": played,
            })
            write_sync(SYNC_PATH, config, trials[0]["start_ms"], actual_fps,
                       layout["window_size"], trials=trials)
            print(f"[SCF] 第 {trial_no} 轮闪烁结束（{played}/{total_frames} 帧），"
                  f"等待 SCB 分析下发指令；按 空格 开始下一轮")
            if aborted:
                break
        print(f"[SCF] 刺激结束，共 {trial_no} 轮 {n_frames_played} 帧")
    finally:
        # 更新同步文件：追加结束时间戳
        ended_at_ms = int(time.time() * 1000)
        write_sync(SYNC_PATH, config, None, None, None, ended_at_ms=ended_at_ms)
        win.close()


def main(argv=None) -> int:
    args = parse_args(argv)
    config = load_config(args.config)
    try:
        run(config, args.frames_dir)
    except ImportError:
        print("[错误] 未安装 psychopy，无法运行刺激呈现。请先："
              "pip install -r scf/requirements.txt"
              "（无 PsychoPy 时可用 python scf/preview.py 核对布局）")
        return 1
    except FileNotFoundError as exc:
        print(f"[错误] {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
