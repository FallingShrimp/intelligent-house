"""
SCB ↔ PB WebSocket 协议 Schema（SCB 侧，Pydantic v2，Python >= 3.10）

- SCBOutbound：SCB → PB 上行消息集合
- SCBInbound ：PB → SCB 下行消息集合
序列化：msg.model_dump_json()
解析：TypeAdapter(SCBInbound).validate_json(raw)（按 type 自动分发到具体模型）
与 PB/PF 侧的 TypeScript 定义（见 7.7）字段一一对应，修改需双端同步。

来源：docs.md 7.6「SCB ↔ PB：Pydantic Schema」完整复制，不得改动字段。
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

PROTOCOL_VERSION = 1


class StrictModel(BaseModel):
    """所有模型禁止未知字段，尽早暴露双端协议不一致"""
    model_config = ConfigDict(extra="forbid")


# ---------------- 1. 枚举 ----------------

class Role(str, Enum):
    """连接身份标签（PB/SCB 为对等体，PF 由 PB 渲染通道受理）"""
    PB = "pb"
    SCB = "scb"
    PF = "pf"


class DeviceType(str, Enum):
    LIGHT = "light"
    CURTAIN = "curtain"
    BED = "bed"


class DeviceId(str, Enum):
    BED = "bed"                                  # 床（esp32 servo，140° 放下 / 160° 抬起）
    MAIN_LIGHT = "main_light"                    # 主灯（esp32 led）
    CURTAIN = "curtain"                          # 窗帘（esp32 stepper）


class CommandId(str, Enum):
    """SSVEP 解码输出的 4 个固定指令（对应 7.2 指令集）"""
    CMD_01 = "CMD_01"  # 床 抬起 @ 9.0Hz
    CMD_02 = "CMD_02"  # 床 放下 @ 11.0Hz
    CMD_03 = "CMD_03"  # 主灯 开/关 @ 13.0Hz
    CMD_04 = "CMD_04"  # 窗帘 开/合 @ 15.0Hz


class Action(str, Enum):
    TOGGLE = "toggle"                      # 开关 / 开合切换
    RAISE = "raise"                        # 床抬起（160°）
    LOWER = "lower"                        # 床放下（140°）


class ErrorCode(str, Enum):
    OK = "OK"
    INVALID_FORMAT = "INVALID_FORMAT"          # JSON 非法 / 字段校验失败
    UNKNOWN_TYPE = "UNKNOWN_TYPE"              # 未知的 type
    UNKNOWN_DEVICE = "UNKNOWN_DEVICE"          # device_id 不在注册表
    OUT_OF_RANGE = "OUT_OF_RANGE"              # 参数越界（如温度超 16–30）
    INVALID_TRANSITION = "INVALID_TRANSITION"  # 非法状态迁移
    COOLDOWN = "COOLDOWN"                      # 指令冷却中被拒绝
    INTERNAL = "INTERNAL"                      # 服务端内部错误


# ---------------- 2. 设备状态（PB 为唯一事实源） ----------------

class LightState(StrictModel):
    device_type: Literal[DeviceType.LIGHT]
    device_id: DeviceId
    on: bool
    brightness: int = Field(ge=0, le=100)      # %
    color_temp: int = Field(ge=2700, le=6500)  # K


class CurtainState(StrictModel):
    device_type: Literal[DeviceType.CURTAIN]
    device_id: DeviceId
    position: int = Field(ge=0, le=100)  # % 0=全合 100=全开


class BedState(StrictModel):
    device_type: Literal[DeviceType.BED]
    device_id: DeviceId
    angle: int = Field(ge=140, le=160)  # 床舵机角度（°，140=放下 160=抬起）


DeviceState = Annotated[
    Union[LightState, CurtainState, BedState],
    Field(discriminator="device_type"),
]


# ---------------- 3. Payload ----------------

class HelloPayload(StrictModel):
    role: Role
    client_name: str     # 如 "scb"
    client_version: str  # 如 "0.1.0"


class HeartbeatPayload(StrictModel):
    """SCB 周期心跳（建议 5s），兼报采集在线状态"""
    acq_connected: bool                     # ND8 TCP 是否在线
    decode_rate_hz: Optional[float] = None  # 实际解码频率


class DecodeStatusPayload(StrictModel):
    """解码运行参数上报（连接后及参数变更时发送）"""
    acq_connected: bool
    sample_rate: int = Field(ge=100)  # Hz
    channels: list[str]               # ["Oz", "O1", "O2", "POz"]
    decode_window_s: float = Field(gt=0)
    threshold: float = Field(ge=0, le=1)


class Evidence(StrictModel):
    """解码证据（PB 仅记录日志，不参与路由）"""
    freq_hz: float      # FBCCA 识别出的刺激频率
    window_ms: int
    confirm_count: int  # 连续一致试验轮数


class DeviceCommandPayload(StrictModel):
    """SSVEP 解码指令（SCB 核心上行消息）"""
    cmd_id: CommandId
    device_id: DeviceId
    action: Action
    confidence: float = Field(ge=0, le=1)  # 相关系数 ρ
    evidence: Optional[Evidence] = None


class StateRequestPayload(StrictModel):
    """请求全量快照（重连 / 手动刷新），payload 为空对象"""
    pass


class UiCommandPayload(StrictModel):
    """PF 手动控制（调试 / 无 BCI 演示降级），语义与 device_command 一致"""
    device_id: DeviceId
    action: Action


class TriggerInfo(StrictModel):
    cmd_id: CommandId  # 触发本次变更的指令
    cmd_seq: int       # 该指令在发送端连接内的 seq


class CommandAckPayload(StrictModel):
    """指令受理结果（仅回给指令发送方）"""
    ack_seq: int                         # 被确认消息的 seq
    ok: bool
    code: ErrorCode = ErrorCode.OK
    message: str = ""
    state: Optional[DeviceState] = None  # 受理成功时返回新状态


class DeviceStateUpdatePayload(StrictModel):
    """设备状态变更广播（PB → 全部 PF 与 SCB）"""
    update_id: int      # PB 全局单调递增，接收方用于乱序 / 丢包检测
    device_id: DeviceId
    state: DeviceState  # 变更后的完整状态
    source: Literal["scb", "manual"]
    trigger: Optional[TriggerInfo] = None


class StateSnapshotPayload(StrictModel):
    """全量状态快照（welcome 携带 / state_request 应答）"""
    update_id: int
    server_ts: int
    devices: list[DeviceState]


class ConfigUpdatePayload(StrictModel):
    """PB → SCB 下发解码参数（仅携带需修改的字段）"""
    threshold: Optional[float] = Field(default=None, ge=0, le=1)
    confirm_count: Optional[int] = Field(default=None, ge=1, le=10)
    cooldown_s: Optional[float] = Field(default=None, ge=0, le=30)
    decode_window_s: Optional[float] = Field(default=None, gt=0, le=8)


class WelcomePayload(StrictModel):
    """hello 应答，携带分配的 client_id；PB 对端附全量快照与 pb_id，SCB 对端无快照"""
    client_id: str
    server_ts: int
    snapshot: Optional[StateSnapshotPayload] = None  # 仅 PB（状态事实源）携带
    pb_id: Optional[str] = None  # 仅 PB 对端携带（身份标签 + 组网收敛）


class ErrorPayload(StrictModel):
    """协议级错误（校验失败 / 无法路由时回给发送方）"""
    code: ErrorCode
    message: str
    ref_seq: Optional[int] = None  # 关联的出错消息 seq


# ---------------- 4. 消息信封 ----------------

class MessageBase(StrictModel):
    v: Literal[PROTOCOL_VERSION] = PROTOCOL_VERSION
    seq: int = Field(ge=0, description="发送端连接内单调递增")
    ts: int = Field(ge=0, description="发送时刻 epoch 毫秒")


# ---- SCB → PB ----

class HelloMsg(MessageBase):
    type: Literal["hello"]
    payload: HelloPayload


class HeartbeatMsg(MessageBase):
    type: Literal["heartbeat"]
    payload: HeartbeatPayload


class DeviceCommandMsg(MessageBase):
    type: Literal["device_command"]
    payload: DeviceCommandPayload


class DecodeStatusMsg(MessageBase):
    type: Literal["decode_status"]
    payload: DecodeStatusPayload


# ---- PB → SCB（welcome / state_update / snapshot / ack / error 与 PF 通道复用）----

class WelcomeMsg(MessageBase):
    type: Literal["welcome"]
    payload: WelcomePayload


class CommandAckMsg(MessageBase):
    type: Literal["command_ack"]
    payload: CommandAckPayload


class DeviceStateUpdateMsg(MessageBase):
    type: Literal["device_state_update"]
    payload: DeviceStateUpdatePayload


class StateSnapshotMsg(MessageBase):
    type: Literal["state_snapshot"]
    payload: StateSnapshotPayload


class ConfigUpdateMsg(MessageBase):
    type: Literal["config_update"]
    payload: ConfigUpdatePayload


class ErrorMsg(MessageBase):
    type: Literal["error"]
    payload: ErrorPayload


# ---------------- 5. 通道消息集合（判别联合） ----------------

SCBOutbound = Annotated[  # SCB → PB
    Union[HelloMsg, HeartbeatMsg, DeviceCommandMsg, DecodeStatusMsg],
    Field(discriminator="type"),
]

SCBInbound = Annotated[  # PB → SCB
    Union[WelcomeMsg, CommandAckMsg, DeviceStateUpdateMsg,
          StateSnapshotMsg, ConfigUpdateMsg, ErrorMsg],
    Field(discriminator="type"),
]
