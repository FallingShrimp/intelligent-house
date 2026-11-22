"""SCB 对端服务端：SCB 与 PB 为对等体，此服务端接受任意 PB/SCB 反向接入。

- 端点 /ws/peer：hello(role ∈ {pb, scb}) → welcome（client_id + server_ts；
  SCB 非状态事实源，不携带 snapshot/pb_id）
- 身份标签决定入站消息处理：
  - pb 对端：device_state_update / state_snapshot / error 记日志（调试显示）
  - scb 对端：heartbeat / decode_status 记日志（组网观测）
  - device_command / peer_state_update / ui_command 等越权消息：告警忽略
    （状态迁移仅 PB 受理，指令仅由本 SCB 决策产生）
- 协议校验失败回 error（7.9 错误码表）后关闭
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import time

from typing import Union

from aiohttp import WSMsgType, web

from scb.protocol import (
    CommandAckMsg,
    ConfigUpdateMsg,
    DecodeStatusMsg,
    DeviceCommandMsg,
    DeviceStateUpdateMsg,
    ErrorMsg,
    ErrorCode,
    ErrorPayload,
    HeartbeatMsg,
    HelloMsg,
    StateSnapshotMsg,
    TypeAdapter,
    WelcomeMsg,
    WelcomePayload,
)

logger = logging.getLogger("scb.server")

# 对等体入站联合：对端（PB/SCB）可能发来的所有消息类型
PeerInbound = TypeAdapter(
    Union[
        HelloMsg,
        HeartbeatMsg,
        DecodeStatusMsg,
        DeviceCommandMsg,
        DeviceStateUpdateMsg,
        StateSnapshotMsg,
        CommandAckMsg,
        ConfigUpdateMsg,
        ErrorMsg,
    ]
)

_inbound_adapter = PeerInbound
_client_counter = itertools.count(1)


def now_ms() -> int:
    """UTC epoch 毫秒"""
    return time.time_ns() // 1_000_000


async def _send_error(ws, message: str, ref_seq: int | None) -> None:
    """回协议级 error 后由调用方关闭连接"""
    msg = ErrorMsg(type="error", seq=0, ts=now_ms(),
                   payload=ErrorPayload(code=ErrorCode.INVALID_FORMAT,
                                        message=message, ref_seq=ref_seq))
    await ws.send_str(msg.model_dump_json())


async def _peer_handler(request: web.Request) -> web.WebSocketResponse:
    """对端连接入口：握手 → 按身份标签处理入站消息"""
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    peer_label: str | None = None
    client_id: str | None = None

    async for raw in ws:
        if raw.type != WSMsgType.TEXT:
            continue
        try:
            event = _inbound_adapter.validate_json(raw.data)
        except Exception as exc:
            await _send_error(ws, f"消息校验失败: {exc}", None)
            await ws.close()
            break
        if not client_id:
            if not isinstance(event, HelloMsg):
                await _send_error(ws, "首条消息必须为 hello", event.seq)
                await ws.close()
                break
            if event.payload.role not in ("pb", "scb"):
                await _send_error(ws, "对端通道仅接受 role ∈ {pb, scb}",
                                  event.seq)
                await ws.close()
                break
            peer_label = event.payload.role
            client_id = f"scb-peer-{next(_client_counter)}"
            welcome = WelcomeMsg(type="welcome", seq=0, ts=now_ms(),
                                 payload=WelcomePayload(client_id=client_id,
                                                        server_ts=now_ms()))
            await ws.send_str(welcome.model_dump_json())
            logger.info("← 对端接入 [%s] role=%s client_id=%s",
                        request.remote, peer_label, client_id)
            continue
        match event:
            case HelloMsg():
                await _send_error(ws, "重复 hello", event.seq)
                await ws.close()
                break
            case WelcomeMsg() | ErrorMsg():
                logger.info("↓ [%s] %s", client_id, type(event).__name__)
            case _ if peer_label == "pb" and type(event).__name__ in (
                    "DeviceStateUpdateMsg", "StateSnapshotMsg", "CommandAckMsg"):
                logger.debug("↓ [%s] %s", client_id, type(event).__name__)
            case _ if peer_label == "scb" and type(event).__name__ in (
                    "HeartbeatMsg", "DecodeStatusMsg"):
                logger.debug("↓ [%s] %s", client_id, type(event).__name__)
            case _:
                logger.warning("↓ [%s] role=%s 越权消息 %s，忽略",
                               client_id, peer_label, type(event).__name__)
    if client_id:
        logger.info("← 对端断开 [%s]", client_id)
    return ws


def create_peer_app() -> web.Application:
    """SCB 对端服务端应用（/ws/peer）"""
    app = web.Application()
    app.router.add_get("/ws/peer", _peer_handler)
    return app


async def run_peer_server(host: str, port: int) -> None:
    """运行对端服务端直至取消（由 main.py 作为任务托管）"""
    runner = web.AppRunner(create_peer_app())
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    logger.info("SCB 对端服务端已启动：%s:%d/ws/peer", host, port)
    try:
        await asyncio.Event().wait()  # 挂起直至任务被取消
    except asyncio.CancelledError:
        pass
    finally:
        await runner.cleanup()
        logger.info("SCB 对端服务端已关闭")
