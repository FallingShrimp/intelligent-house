"""
SCF SSVEP 预渲染帧图生成器（PIL 实现，借鉴 NDDrone-SDK 预渲染帧方案）。

运行步骤：
  1) 确认 scf/config.json 中的 refresh_rate / window_size / frames_per_cycle
     与目标显示器一致（建议显示器刷新率 ≥ 120 Hz，最低 60 Hz）
  2) python scf/gen_frames.py              # 按配置的 frames_per_cycle 生成
     python scf/gen_frames.py --count 60   # 或用 --count 覆盖周期帧数
  3) 生成后运行 python scf/preview.py 核对布局，或直接 python scf/stimulus.py

参数说明（命令行）：
  --config   配置文件路径，默认 scf/config.json
  --count    覆盖一个刺激周期的帧数（frames_per_cycle），
             需满足 f × count / refresh_rate 为整数（否则打印警告）
  --outdir   帧图输出目录，默认 scf/frames

输出结构：
  scf/frames/{cmd_index:02d}/{frame_no}.png   各指令块的逐帧闪烁图（frame_no: 0..count-1，
                                              cmd_index: 1..len(commands)，对应 CMD_01..）
  scf/frames/static/{cmd_index:02d}.png       各指令块的静态提示帧（中等亮度，带块上文字），
                                              stimulus.py 在提示阶段按闪烁布局原位呈现

帧序列设计：每个刺激块按其 freq_hz 与 refresh_rate 计算正弦亮度包络
（白色块亮度在 30%～100% 灰度间变化），块中心恒定绘制红色注视十字；
指令文字仅在静态提示帧上绘制。屏幕上除刺激块及块上内容外不绘制任何文字。
"""
from __future__ import annotations

import argparse
import os
import sys

try:
    from .common import (
        DEFAULT_CONFIG_PATH,
        FRAMES_DIR,
        compute_layout,
        cycle_is_consistent,
        brightness_env,
        draw_block_image,
        load_config,
    )
except ImportError:  # 兼容 `python scf/gen_frames.py` 直接运行
    from common import (
        DEFAULT_CONFIG_PATH,
        FRAMES_DIR,
        compute_layout,
        cycle_is_consistent,
        brightness_env,
        draw_block_image,
        load_config,
    )


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="SCF SSVEP 预渲染帧图生成器")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="配置文件路径")
    parser.add_argument("--count", type=int, default=None,
                        help="覆盖一个刺激周期的帧数（frames_per_cycle）")
    parser.add_argument("--outdir", default=FRAMES_DIR, help="帧图输出目录")
    return parser.parse_args(argv)


def generate_static_blocks(config: dict, layout: dict, outdir: str) -> str:
    """
    生成各刺激块的静态提示帧（env=0.65 中等亮度，flicker=False 带块上文字），
    保存为 outdir/static/{cmd_index:02d}.png。stimulus.py 在提示阶段按与闪烁
    完全相同的布局位置呈现这些帧，保证刺激块在提示时与闪烁时位置逐像素一致。
    """
    static_dir = os.path.join(outdir, "static")
    os.makedirs(static_dir, exist_ok=True)
    for i, cmd in enumerate(config["commands"], start=1):
        block = draw_block_image(cmd, config, frame_no=0,
                                 block_w=layout["block_w"],
                                 block_h=layout["block_h"],
                                 env=0.65, flicker=False)
        path = os.path.join(static_dir, f"{i:02d}.png")
        block.save(path)
        print(f"[SCF] {cmd['id']} 静态提示帧已生成 -> {path}")
    return static_dir


def generate(config: dict, frames_per_cycle: int, outdir: str) -> None:
    """按配置逐块逐帧渲染 PNG 并输出静态提示帧。"""
    os.makedirs(outdir, exist_ok=True)

    # 周期一致性校验：不满足时仅警告（帧序循环会出现相位跳变）
    if not cycle_is_consistent(config, frames_per_cycle):
        rr = float(config["refresh_rate"])
        bad = [c["id"] for c in config["commands"]
               if abs(float(c["freq_hz"]) * frames_per_cycle / rr
                      - round(float(c["freq_hz"]) * frames_per_cycle / rr)) > 1e-6]
        print(f"[警告] frames_per_cycle={frames_per_cycle} 下以下频率无法整周期循环，"
              f"帧序回绕时会出现相位跳变：{', '.join(bad)}")

    layout = compute_layout(config)
    block_w, block_h = layout["block_w"], layout["block_h"]
    rr = float(config["refresh_rate"])
    total = len(config["commands"]) * frames_per_cycle
    done = 0

    for i, cmd in enumerate(config["commands"], start=1):
        cmd_dir = os.path.join(outdir, f"{i:02d}")
        os.makedirs(cmd_dir, exist_ok=True)
        freq = float(cmd["freq_hz"])
        for frame_no in range(frames_per_cycle):
            env = brightness_env(frame_no, freq, rr)
            img = draw_block_image(cmd, config, frame_no,
                                   block_w, block_h, env=env)
            img.save(os.path.join(cmd_dir, f"{frame_no}.png"))
            done += 1
        print(f"[SCF] {cmd['id']}（{cmd['label']}，{freq:.1f} Hz）"
              f"已生成 {frames_per_cycle} 帧 -> {cmd_dir}")

    generate_static_blocks(config, layout, outdir)
    print(f"[SCF] 完成：{done} 帧闪烁图 + {len(config['commands'])} 张静态提示帧"
          f"（块尺寸 {block_w}x{block_h}，白色块 + 红色注视十字，文字仅静态帧绘制）")


def main(argv=None) -> int:
    args = parse_args(argv)
    config = load_config(args.config)
    frames_per_cycle = args.count or int(config["frames_per_cycle"])
    if frames_per_cycle <= 0:
        print("[错误] --count / frames_per_cycle 必须为正整数")
        return 1
    generate(config, frames_per_cycle, args.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
