"""SCB → 对端组网（PB/SCB 对等体）的 aiohttp WebSocket 客户端：

- 按配置连接多个对端（cfg.peer_urls，PB 或 SCB 均可），每条连接独立收发、
  心跳与指数退避重连；连接方向无关，角色由 hello 身份标签决定
- 连接内 seq 自增；hello(role=scb) → welcome（PB 对端附快照，SCB 对端仅握手）
- 每 5s heartbeat（acq_connected 按采集模式上报，仅发 PB 对端），decode_status 连接后上报
- device_command 广播到所有在线 PB 对端（每条连接独立 seq），command_ack 聚合判定：
  全部在线 PB 对端都 ack ok 才算成功，任一失败/超时则记 error 并注明对端
- 下行处理：welcome / command_ack / device_state_update / state_snapshot /
  config_update（更新本地解码参数）/ error
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

import aiohttp

from scb.config import SCBConfig
from scb.protocol import (
    CommandAckMsg,
    CommandAckPayload,
    CommandParams,
    ConfigUpdateMsg,
    ConfigUpdatePayload,
    DecodeStatusMsg,
    DecodeStatusPayload,
    DeviceCommandMsg,
    DeviceCommandPayload,
    DeviceId,
    DeviceStateUpdateMsg,
    ErrorMsg,
    Evidence,
    HelloMsg,
    HelloPayload,
    HeartbeatMsg,
    HeartbeatPayload,
    SCBInbound,
    StateSnapshotMsg,
    WelcomeMsg,
    Action,
    CommandId,
    TypeAdapter,
)

logger = logging.getLogger("scb.client")

ACK_AGGREGATE_TIMEOUT_S = 5.0  # 组网 ack 聚合等待窗口（超时按未应答处理）


def now_ms() -> int:
    """UTC epoch 毫秒"""
    return time.time_ns() // 1_000_000


@dataclass
class _PendingCommand:
    """一条已广播指令的组网 ack 聚合状态"""
    uid: int                                          # SCB 内全局指令序号
    cmd_id: CommandId
    expected: set[str] = field(default_factory=set)   # 待应答的 PB url
    results: dict[str, CommandAckPayload] = field(default_factory=dict)


class _PBConnection:
    """到单个对端（PB 或 SCB）的 WebSocket 连接（收发 + 心跳 + 重连），由 SCBClient 持有"""

    def __init__(self, client: "SCBClient", url: str):
        self.client = client
        self.url = url
        self.peer_is_pb = False           # welcome 后置位：对端是否为 PB（状态事实源）
        self._seq = 0                     # 连接内单调递增序号
        self._ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self._send_queue: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._stop_event = asyncio.Event()
        self._inbound_adapter = client._inbound_adapter
        # 本连接在途指令：seq → 组网聚合条目（用于 command_ack 关联）
        self._pending_acks: dict[int, _PendingCommand] = {}

    # ---------- 序号与信封 ----------

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    @property
    def connected(self) -> bool:
        return self._ws is not None and not self._ws.closed

    # ---------- 发送 ----------

    async def _enqueue(self, msg) -> int:
        await self._send_queue.put(msg)
        return msg.seq

    async def send_command(self, pending: _PendingCommand,
                           cmd_id: CommandId, device_id: DeviceId, action: Action,
                           confidence: float, evidence: Optional[Evidence]) -> Optional[int]:
        """发送 device_command 并登记 ack 关联；未连接返回 None"""
        if not self.connected:
            return None
        payload = DeviceCommandPayload(
            cmd_id=cmd_id, device_id=device_id, action=action,
            params=CommandParams(), confidence=confidence, evidence=evidence,
        )
        msg = DeviceCommandMsg(type="device_command", seq=self._next_seq(),
                               ts=now_ms(), payload=payload)
        self._pending_acks[msg.seq] = pending
        seq = await self._enqueue(msg)
        logger.info("[%s] ↑ device_command %s → %s/%s conf=%.3f seq=%d",
                    self.url, cmd_id.value, device_id.value, action.value, confidence, seq)
        return seq

    async def _sender_loop(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        while True:
            msg = await self._send_queue.get()
            await ws.send_str(msg.model_dump_json())

    async def _heartbeat_loop(self) -> None:
        """每 5s 心跳，兼报采集在线状态（按采集模式）；仅发往 PB 对端"""
        try:
            while True:
                await asyncio.sleep(self.client.cfg.heartbeat_interval_s)
                if not self.connected or not self.peer_is_pb:
                    continue
                status = (self.client._status_provider() if self.client._status_provider
                          else None)
                acq_connected = status.acq_connected if status else True
                msg = HeartbeatMsg(
                    type="heartbeat", seq=self._next_seq(), ts=now_ms(),
                    payload=HeartbeatPayload(acq_connected=acq_connected,
                                             decode_rate_hz=self.client.decode_rate_hz),
                )
                await self._ws.send_str(msg.model_dump_json())
                logger.debug("[%s] ↑ heartbeat acq_connected=%s", self.url, acq_connected)
        except asyncio.CancelledError:
            pass

    async def _send_status(self) -> None:
        """发送 decode_status（连接后 / 参数变更时）；仅发往 PB 对端"""
        if not self.connected or not self.peer_is_pb:
            return
        if self.client._status_provider is None:
            return
        msg = DecodeStatusMsg(type="decode_status", seq=self._next_seq(),
                              ts=now_ms(), payload=self.client._status_provider())
        await self._ws.send_str(msg.model_dump_json())
        logger.info("[%s] ↑ decode_status threshold=%.2f window=%.1fs sr=%d ch=%d",
                    self.url, msg.payload.threshold, msg.payload.decode_window_s,
                    msg.payload.sample_rate, len(msg.payload.channels))

    # ---------- 连接生命周期 ----------

    async def run(self) -> None:
        """单连接主循环：连接 → 握手 → 收发，断线指数退避重连"""
        backoff = 1.0
        attempts = 0
        while not self._stop_event.is_set():
            attempts += 1
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(self.url) as ws:
                        self._ws = ws
                        self._seq = 0  # seq 为连接内序号，重连后重新自增
                        backoff = 1.0
                        sender = asyncio.create_task(self._sender_loop(ws))
                        heartbeat = asyncio.create_task(self._heartbeat_loop())
                        try:
                            await self._on_connected(ws)
                            async for raw in ws:
                                if raw.type == aiohttp.WSMsgType.TEXT:
                                    self._handle_inbound(raw.data)
                                elif raw.type in (aiohttp.WSMsgType.CLOSED,
                                                  aiohttp.WSMsgType.ERROR):
                                    break
                        finally:
                            heartbeat.cancel()
                            sender.cancel()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # 连接失败 / 断线
                logger.warning("[%s] PB 连接异常：%s", self.url, exc)
            finally:
                self._ws = None
                # 在途指令的聚合等待中移除本连接（由聚合超时兜底结算）
                self._pending_acks.clear()
                self.client._on_conn_down(self)
            if self._stop_event.is_set():
                break
            if (self.client._max_attempts is not None
                    and attempts >= self.client._max_attempts):
                logger.error("[%s] 连接尝试 %d 次失败，停止重连", self.url, attempts)
                break
            logger.info("[%s] %.1fs 后重连（指数退避）...", self.url, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    async def _on_connected(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        """握手：hello(role=scb, client_name, client_version) + decode_status"""
        hello = HelloMsg(
            type="hello", seq=self._next_seq(), ts=now_ms(),
            payload=HelloPayload(role="scb", client_name=self.client.cfg.client_name,
                                 client_version=self.client.cfg.client_version),
        )
        await ws.send_str(hello.model_dump_json())
        logger.info("[%s] ↑ hello role=scb v=%s", self.url, self.client.cfg.client_version)
        await self._send_status()

    def stop(self) -> None:
        self._stop_event.set()

    # ---------- 下行处理 ----------

    def _handle_inbound(self, raw: str) -> None:
        try:
            event = self._inbound_adapter.validate_json(raw)
        except Exception as exc:
            logger.error("[%s] 下行消息解析失败：%s | raw=%s", self.url, exc, raw[:200])
            return
        match event:
            case WelcomeMsg():
                self.client._on_welcome(self, event.payload)
            case CommandAckMsg():
                self.client._on_ack(self, event.payload)
            case DeviceStateUpdateMsg():
                # 调试打印：PB 状态广播（SCB 复用显示）
                logger.info("[%s] ↓ device_state_update %s → %s (update_id=%d)",
                            self.url, event.payload.device_id.value,
                            self.client._brief_state(event.payload.state),
                            event.payload.update_id)
            case StateSnapshotMsg():
                logger.info("[%s] ↓ state_snapshot update_id=%d 设备数=%d",
                            self.url, event.payload.update_id,
                            len(event.payload.devices))
            case ConfigUpdateMsg():
                logger.info("[%s] ↓ config_update threshold=%s confirm_count=%s "
                            "cooldown_s=%s decode_window_s=%s",
                            self.url, event.payload.threshold, event.payload.confirm_count,
                            event.payload.cooldown_s, event.payload.decode_window_s)
                self.client._on_config_update(event.payload)
            case ErrorMsg():
                logger.error("[%s] ↓ error code=%s message=%s ref_seq=%s",
                             self.url, event.payload.code.value, event.payload.message,
                             event.payload.ref_seq)
            case _:
                logger.warning("[%s] ↓ 未处理的消息类型：%s", self.url,
                               type(event).__name__)


class SCBClient:
    """多 PB 组网客户端：持有若干 _PBConnection，广播指令并聚合 ack"""

    def __init__(self, cfg: SCBConfig,
                 status_provider: Optional[Callable[[], DecodeStatusPayload]] = None,
                 on_config_update: Optional[
                     Callable[[ConfigUpdatePayload], Awaitable[None]]] = None,
                 max_connect_attempts: Optional[int] = None):
        self.cfg = cfg
        self._status_provider = status_provider
        self._on_config_update_cb = on_config_update
        self._max_attempts = max_connect_attempts
        self._inbound_adapter = TypeAdapter(SCBInbound)

        # 组网连接（每条独立重连循环）：对端可为 PB 或 SCB
        self.conns = [_PBConnection(self, url) for url in cfg.peer_urls]

        # 运行状态 / 统计（smoke 断言使用）
        self.client_id: Optional[str] = None       # 首个完成握手的 PB 分配的 id
        self.snapshot = None                       # 最近一次 welcome 的 StateSnapshotPayload
        self.welcome_event = asyncio.Event()       # 任一 PB 握手完成即置位
        self.welcomed_urls: set[str] = set()
        self.command_sent_count = 0
        self.ack_results: list[CommandAckPayload] = []
        self.decode_rate_hz: Optional[float] = None  # 管线实测解码频率（各连接共享）

        # 组网 ack 聚合：cmd_uid → 聚合条目
        self._cmd_uid = 0
        self._pending_commands: dict[int, _PendingCommand] = {}

    # ---------- 生命周期 ----------

    async def run(self) -> None:
        """并发运行所有对端连接的重连循环"""
        if not self.conns:
            logger.error("未配置任何对端地址（peer_urls），退出")
            return
        await asyncio.gather(*(conn.run() for conn in self.conns))

    def stop(self) -> None:
        for conn in self.conns:
            conn.stop()

    async def wait_welcome(self, timeout: float) -> bool:
        try:
            await asyncio.wait_for(self.welcome_event.wait(), timeout)
            return True
        except asyncio.TimeoutError:
            return False

    # ---------- 指令广播与 ack 聚合 ----------

    async def publish_command(self, cmd_id: CommandId, device_id: DeviceId,
                              action: Action, confidence: float,
                              evidence: Optional[Evidence] = None) -> Optional[int]:
        """把 device_command 广播到所有在线 PB 对端（SCB 对端不受理状态迁移）；返回首个连接的 seq"""
        self._cmd_uid += 1
        self.command_sent_count += 1
        pending = _PendingCommand(uid=self._cmd_uid, cmd_id=cmd_id)
        first_seq: Optional[int] = None
        for conn in self.conns:
            if not conn.peer_is_pb:
                continue
            seq = await conn.send_command(pending, cmd_id, device_id, action,
                                          confidence, evidence)
            if seq is not None:
                pending.expected.add(conn.url)
                if first_seq is None:
                    first_seq = seq
        if first_seq is None:
            logger.warning("无在线 PB 对端，丢弃指令 %s", cmd_id.value)
            return None
        self._pending_commands[pending.uid] = pending
        asyncio.create_task(self._aggregate_timeout(pending.uid, pending))
        return first_seq

    async def _aggregate_timeout(self, cmd_uid: int, pending: _PendingCommand) -> None:
        """聚合等待窗口：超时仍未集齐应答则按失败结算"""
        await asyncio.sleep(ACK_AGGREGATE_TIMEOUT_S)
        if self._pending_commands.get(cmd_uid) is not pending:
            return  # 已集齐并结算
        self._pending_commands.pop(cmd_uid, None)
        missing = pending.expected - pending.results.keys()
        logger.error("指令 %s 组网 ack 不完整（%.0fs 超时）：未应答 %s",
                     pending.cmd_id.value, ACK_AGGREGATE_TIMEOUT_S,
                     sorted(missing) or "无")

    def _on_ack(self, conn: _PBConnection, payload: CommandAckPayload) -> None:
        """单连接 ack 到达：日志 + 关联在途聚合条目"""
        self.ack_results.append(payload)
        pending = conn._pending_acks.pop(payload.ack_seq, None)
        logger.info("[%s] ↓ command_ack ack_seq=%d ok=%s code=%s message=%s",
                    conn.url, payload.ack_seq, payload.ok,
                    payload.code.value, payload.message)
        if pending is None or self._pending_commands.get(pending.uid) is not pending:
            return
        pending.results[conn.url] = payload
        if pending.expected - pending.results.keys():
            return  # 尚未集齐
        # 全部在线 PB 已应答：全部成功才算成功
        self._pending_commands.pop(pending.uid, None)
        failed = {url: r for url, r in pending.results.items() if not r.ok}
        if not failed:
            logger.info("指令 %s 组网受理成功（%d/%d PB ok）",
                        pending.cmd_id.value, len(pending.results),
                        len(pending.expected))
        else:
            detail = "; ".join(f"{url}→{r.code}: {r.message}" for url, r in failed.items())
            logger.error("指令 %s 组网受理失败（%d/%d 成功）：%s",
                         pending.cmd_id.value,
                         len(pending.results) - len(failed),
                         len(pending.expected), detail)

    def _on_conn_down(self, conn: _PBConnection) -> None:
        """连接断开：其在途聚合条目的 expected 自然因超时结算，这里仅记日志"""
        logger.info("[%s] 连接断开（组网在途指令由聚合超时兜底）", conn.url)

    # ---------- 握手与参数 ----------

    def _on_welcome(self, conn: _PBConnection, payload) -> None:
        """welcome：PB 对端携带快照与 pb_id；SCB 对端仅握手（对等体，方向无关）"""
        conn.peer_is_pb = payload.pb_id is not None or payload.snapshot is not None
        self.client_id = self.client_id or payload.client_id
        self.welcomed_urls.add(conn.url)
        if payload.snapshot is not None:
            self.snapshot = payload.snapshot
            logger.info("[%s] ↓ welcome client_id=%s server_ts=%d 设备数=%d "
                        "（PB 对端，组网 %d/%d 已握手）",
                        conn.url, payload.client_id, payload.server_ts,
                        len(payload.snapshot.devices), len(self.welcomed_urls),
                        len(self.conns))
            self._print_snapshot(payload.snapshot)
        else:
            logger.info("[%s] ↓ welcome client_id=%s（SCB 对端，无快照；组网 %d/%d 已握手）",
                        conn.url, payload.client_id, len(self.welcomed_urls),
                        len(self.conns))
        self.welcome_event.set()

    def _on_config_update(self, payload: ConfigUpdatePayload) -> None:
        """应用参数回调 + 各连接重发 decode_status（协议约定变更时发送）"""
        if self._on_config_update_cb is None:
            return
        asyncio.create_task(self._apply_config_update(payload))

    async def _apply_config_update(self, payload: ConfigUpdatePayload) -> None:
        try:
            await self._on_config_update_cb(payload)
        except Exception as exc:  # 回调异常不应中断收发循环
            logger.error("应用 config_update 失败：%s", exc)
            return
        for conn in self.conns:
            try:
                await conn._send_status()
            except Exception as exc:  # 连接可能已断开
                logger.debug("[%s] config_update 后重发 decode_status 失败：%s",
                             conn.url, exc)

    # ---------- 展示辅助 ----------

    @staticmethod
    def _brief_state(state) -> str:
        return ", ".join(f"{k}={v}" for k, v in state.model_dump().items()
                         if k not in ("device_type", "device_id"))

    @staticmethod
    def _print_snapshot(snapshot) -> None:
        """打印 welcome 快照摘要（设备清单与关键状态）"""
        for dev in snapshot.devices:
            logger.info("  · %-20s [%s] %s", dev.device_id.value,
                        dev.device_type.value, SCBClient._brief_state(dev))

    # ---------- smoke 断言辅助 ----------

    @property
    def ack_ok_count(self) -> int:
        return sum(1 for ack in self.ack_results if ack.ok)
