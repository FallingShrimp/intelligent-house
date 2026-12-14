"""SCB 异步入口：试验制解码管线——等待 SCF 空格触发的闪烁轮次，采集本次
解调数据，闪烁完成后 FBCCA 解码 → 决策 → 上报 PB；
--smoke 仅发出 3 条确认指令后退出（联调用）。

启动方式（在 scb 目录下）：python -m scb.main [--smoke]
也兼容直接运行：python scb/main.py [--smoke]
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path

# 允许在 scb 目录下直接 python main.py 运行（此时把项目根加入 sys.path）
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from scb.acquisition import build_acquisition
from scb.client import SCBClient
from scb.config import SCBConfig, load_config, load_scf_sync, write_scf_result
from scb.decision import CMD_ACTIONS, DecisionEngine, cmd_id_of, freq_of
from scb.decoder import SSVEPDecoder
from scb.experiment_recorder import save_experiment
from scb.protocol import ConfigUpdatePayload, DecodeStatusPayload, Evidence
from scb.server import run_peer_server

# Windows 控制台统一 UTF-8，避免中文日志乱码
for _stream in (sys.stdout, sys.stderr):
    if _stream.encoding and _stream.encoding.lower() not in ("utf-8", "utf8"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

logger = logging.getLogger("scb.main")

# 管线常量
SYNC_POLL_S = 0.1        # SCF 同步文件轮询周期
SMOKE_COMMANDS = 3       # --smoke 需发出的确认指令数
SMOKE_TOTAL_TIMEOUT = 90  # smoke 总超时（秒）


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("aiohttp").setLevel(logging.WARNING)


def log_scf_sync() -> None:
    """SCF 刺激同步（仅日志与离线分析标记，不影响主流程）"""
    sync = load_scf_sync()
    if sync is None:
        logger.info("SCF 同步文件不存在（../scf/stimulus_sync.json），跳过")
        return
    logger.info("SCF 刺激同步：freqs=%s start=%s end=%s trials=%d",
                sync.get("frequencies"), sync.get("started_at_ms"),
                sync.get("ended_at_ms"), len(sync.get("trials") or []))


def make_status_provider(cfg: SCBConfig, acq):
    """decode_status / heartbeat 的采集状态来源"""
    def provider() -> DecodeStatusPayload:
        return DecodeStatusPayload(
            acq_connected=acq.connected,
            sample_rate=cfg.srate,
            channels=cfg.channels,
            decode_window_s=cfg.decode_window_s,
            threshold=cfg.threshold,
        )
    return provider


async def run_pipeline(cfg: SCBConfig, smoke: bool) -> int:
    """解码管线主循环；返回 smoke 退出码（非 smoke 恒 0，Ctrl+C 结束）"""
    acq = build_acquisition(cfg)
    decoder = SSVEPDecoder(cfg.frequencies, srate=cfg.srate,
                           window_s=cfg.decode_window_s)
    decision = DecisionEngine(threshold=cfg.threshold,
                              confirm_count=cfg.confirm_count,
                              cooldown_s=cfg.cooldown_s)

    async def on_config_update(payload: ConfigUpdatePayload) -> None:
        # PB 下发解码参数：更新本地 threshold / confirm_count / cooldown_s / decode_window_s
        cfg.apply_update(payload.threshold, payload.confirm_count,
                         payload.cooldown_s, payload.decode_window_s)
        decision.apply_update(payload.threshold, payload.confirm_count,
                              payload.cooldown_s)
        if payload.decode_window_s is not None:
            decoder.set_window_s(cfg.decode_window_s)  # 重建 FBCCA 参考信号
        logger.info("已应用 PB 下发参数：threshold=%.2f confirm=%d cooldown=%.1fs "
                    "window=%.1fs", cfg.threshold, cfg.confirm_count,
                    cfg.cooldown_s, cfg.decode_window_s)

    # smoke 模式：最多尝试 2 次连接（无对端时快速失败退出）
    client = SCBClient(cfg,
                       status_provider=make_status_provider(cfg, acq),
                       on_config_update=on_config_update,
                       max_connect_attempts=2 if smoke else None)
    client_task = asyncio.create_task(client.run())

    # 对端服务端（listen_port 配置后启用）：接受其它 PB/SCB 反向接入
    server_task: asyncio.Task | None = None
    if cfg.listen_port is not None:
        server_task = asyncio.create_task(
            run_peer_server(cfg.listen_host, cfg.listen_port))

    try:
        got_welcome = await client.wait_welcome(timeout=10.0)
        if not got_welcome:
            logger.error("等待对端 welcome 超时，退出")
            return 1

        log_scf_sync()
        logger.info("解码参数：mode=%s freqs=%s threshold=%.2f confirm=%d "
                    "cooldown=%.1fs window=%.1fs（试验制：SCF 空格触发）",
                    cfg.mode, cfg.frequencies, cfg.threshold, cfg.confirm_count,
                    cfg.cooldown_s, cfg.decode_window_s)

        # 启动时忽略同步文件中的历史轮次，只解调 SCB 运行期间的新试验
        history = (load_scf_sync() or {}).get("trials") or []
        last_trial_start: int | None = int(history[-1]["start_ms"]) if history else None
        if last_trial_start is not None:
            logger.info("忽略历史刺激轮次（最后一条 start_ms=%s），等待新一轮闪烁",
                        last_trial_start)
        # lag 前置段（ms）：predict 内部截取 [lag, lag+winLEN)，故读取起点前推 lag，
        # 使解码窗恰好对齐闪烁起点
        lag_ms = int(round(decoder.lag / decoder.srate * 1000))
        sent_via_pb = 0
        offline_confirms = 0
        trial_count = 0
        deadline = time.monotonic() + SMOKE_TOTAL_TIMEOUT

        while True:
            # 轮询 SCF 同步文件：新一轮闪烁（空格触发）在结束后写入 trials
            trial: dict | None = None
            while True:
                trials = (load_scf_sync() or {}).get("trials") or []
                if trials and int(trials[-1]["start_ms"]) != last_trial_start:
                    trial = trials[-1]
                    last_trial_start = int(trial["start_ms"])
                    break
                if smoke and time.monotonic() > deadline:
                    break
                await asyncio.sleep(SYNC_POLL_S)
            if trial is None:
                logger.error("smoke 总超时（%ds），未等到新的刺激轮次，已发 %d 条",
                             SMOKE_TOTAL_TIMEOUT, sent_via_pb)
                break

            trial_count += 1
            logger.info("第 %d 轮闪烁 %d–%d ms（时长 %.1fs，%s 帧），开始解调",
                        trial["trial"], trial["start_ms"], trial["end_ms"],
                        trial["duration_ms"] / 1000.0,
                        trial.get("frames_played", "?"))

            # 采集本试验数据（SDK 同步接口放线程池，避免阻塞事件循环）：
            # 读取 [start-lag, start+window]，predict 截取后解码窗恰为闪烁期
            read_ms = int(trial["start_ms"]) - lag_ms
            if acq.connected:
                epoch = await asyncio.to_thread(acq.read_epoch, read_ms,
                                                decoder.epoch_length_s)
                t0 = time.perf_counter()
                class_idx, rho = decoder.predict(epoch)
                decode_ms = (time.perf_counter() - t0) * 1000
                confidences = None
                simulated = False
            else:
                # 未连接 EEG：改用随机置信度仿真，避免读数据报错并让流程可跑通
                confidences = np.random.uniform(0.0, 1.0, len(cfg.frequencies))
                class_idx = int(np.argmax(confidences))
                rho = float(confidences[class_idx])
                epoch = None
                decode_ms = 0.0
                simulated = True
                logger.info("trial#%d 未连接 EEG，使用随机置信度仿真：%s",
                            trial_count, np.round(confidences, 3).tolist())
            logger.info("trial#%d 识别 %.1fHz (%s) ρ=%.3f 阈值=%.2f 解码耗时 %.1fms",
                        trial_count, freq_of(class_idx, cfg.frequencies),
                        cmd_id_of(class_idx).value, rho, cfg.threshold, decode_ms)
            confirmed = decision.update(class_idx, rho)
            if confirmed is None:
                logger.info("trial#%d 未确认，不下发指令（ρ=%.3f 阈值=%.2f，"
                            "需 ≥阈值且过连续确认/冷却）", trial_count, rho,
                            decision.threshold)

            if confirmed is not None:
                device_id, action = CMD_ACTIONS[cmd_id_of(confirmed).value]
                evidence = Evidence(freq_hz=freq_of(confirmed, cfg.frequencies),
                                    window_ms=int(decoder.window_s * 1000),
                                    confirm_count=decision.confirm_count)
                seq = await client.publish_command(
                    cmd_id_of(confirmed), device_id, action, confidence=rho,
                    evidence=evidence)
                if seq is not None:
                    sent_via_pb += 1
                else:
                    offline_confirms += 1

                # 实验记录：截取本次试验的解码窗（闪烁期）真实 EEG 渲染为波形图保存
                if epoch is not None:
                    try:
                        png = await asyncio.to_thread(
                            save_experiment,
                            epoch[:, decoder.lag:decoder.lag + decoder.win_len_points],
                            cfg.srate, cfg.channels, cmd_id_of(confirmed).value,
                            freq_of(confirmed, cfg.frequencies), rho, trial_count)
                        logger.info("实验记录已保存：%s", png)
                    except Exception:
                        logger.exception("实验记录保存失败")

            # 写回本轮识别结果，供 SCF 高亮本轮置信度最高的目标（绿=已下发，红=未下发）
            write_scf_result({
                "trial": trial["trial"],
                "start_ms": int(trial["start_ms"]),
                "class_idx": class_idx,
                "cmd_id": cmd_id_of(class_idx).value,
                "freq_hz": freq_of(class_idx, cfg.frequencies),
                "rho": rho,
                "threshold": cfg.threshold,
                "fired": confirmed is not None,
                "confidences": (confidences.tolist()
                                if confidences is not None else None),
                "simulated": simulated,
                "updated_at_ms": int(time.time() * 1000),
            })

            if smoke and (sent_via_pb >= SMOKE_COMMANDS):
                break

        if not smoke:
            return 0

        # ---- smoke 收尾：等待最后一条指令的 ack ----
        await asyncio.sleep(2.0)
        device_count = len(client.snapshot.devices) if client.snapshot else -1
        ok = (got_welcome and device_count == 3
              and client.command_sent_count >= 1 and client.ack_ok_count >= 1)
        logger.info("======== SMOKE %s ========", "PASS" if ok else "FAIL")
        logger.info("welcome=%s 设备数=%d device_command=%d ack_ok=%d/%d",
                    got_welcome, device_count, client.command_sent_count,
                    client.ack_ok_count, len(client.ack_results))
        return 0 if ok else 1
    finally:
        client.stop()
        client_task.cancel()
        acq.close()


async def _amain(smoke: bool) -> int:
    cfg = load_config()
    logger.info("SCB 启动：mode=%s peer_urls=%s listen=%s",
                cfg.mode, cfg.peer_urls,
                f"{cfg.listen_host}:{cfg.listen_port}" if cfg.listen_port else "关闭")
    return await run_pipeline(cfg, smoke)


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="SSVEP SCB（意图抽象层）")
    parser.add_argument("--smoke", action="store_true",
                        help="联调模式：仅发出 3 条确认指令后退出")
    args = parser.parse_args()
    try:
        code = asyncio.run(_amain(args.smoke))
    except KeyboardInterrupt:
        logger.info("收到 Ctrl+C，退出")
        code = 0
    sys.exit(code)


if __name__ == "__main__":
    main()
