/**
 * PB-HW ↔ SCB 通信协议定义（与 scb/protocol.py 的 Pydantic 模型逐字段对齐）
 *
 * 服务范围裁剪（相对 pb/src/protocol.ts）：
 * - 仅保留 SCB 对等体通道（/ws/peer）：无 /ws/pf，故移除 ui_command / admin_restart
 * - 不参与 PB↔PB 组网洪泛，故移除 peer_state_update
 * - 补齐 pb/ 未实现的 config_update（PB → SCB 解码参数下发，SCB 侧早已可接收）
 *
 * 通用约定（docs.md 7.3 / 7.6 / 7.9）：
 * - 消息信封 { v: 1, type, seq, ts, payload }，ts 为 UTC epoch 毫秒，单帧单 JSON
 * - zod .strict() 对齐 Pydantic extra=forbid
 * - device_id / cmd_id / action 在 schema 层放宽为 string，语义校验放业务层，
 *   以便按 7.9 错误码表产出 UNKNOWN_DEVICE / OUT_OF_RANGE 等错误
 */
import { z } from 'zod'

// ---------- 1. 枚举与常量 ----------

export const PROTOCOL_VERSION = 1

export type Role = 'scb' | 'pf' | 'pb'

export type DeviceType =
	| 'light'
	| 'curtain'
	| 'ac'
	| 'tv'
	| 'door_lock'
	| 'emergency'

export type DeviceId =
	| 'living_room_light'
	| 'bedroom_light'
	| 'living_room_curtain'
	| 'air_conditioner'
	| 'tv'
	| 'door_lock'
	| 'emergency'

export type CommandId =
	| 'CMD_01'
	| 'CMD_02'
	| 'CMD_03'
	| 'CMD_04'
	| 'CMD_05'
	| 'CMD_06'
	| 'CMD_07'
	| 'CMD_08'

export type Action =
	| 'toggle'
	| 'temp_up'
	| 'temp_down'
	| 'brightness_cycle'
	| 'emergency'
	| 'emergency_reset'

export type ErrorCode =
	| 'OK'
	| 'INVALID_FORMAT'
	| 'UNKNOWN_TYPE'
	| 'UNKNOWN_DEVICE'
	| 'OUT_OF_RANGE'
	| 'INVALID_TRANSITION'
	| 'COOLDOWN'
	| 'INTERNAL'

/** CMD_xx → (device_id, action) 映射（docs.md 7.4 迁移表 / 7.7 COMMAND_MAP） */
export const COMMAND_MAP: Record<CommandId, { device_id: DeviceId; action: Action }> = {
	CMD_01: { device_id: 'living_room_light', action: 'toggle' },
	CMD_02: { device_id: 'living_room_curtain', action: 'toggle' },
	CMD_03: { device_id: 'air_conditioner', action: 'temp_up' },
	CMD_04: { device_id: 'air_conditioner', action: 'temp_down' },
	CMD_05: { device_id: 'tv', action: 'toggle' },
	CMD_06: { device_id: 'emergency', action: 'emergency' },
	CMD_07: { device_id: 'bedroom_light', action: 'brightness_cycle' },
	CMD_08: { device_id: 'door_lock', action: 'toggle' },
}

// ---------- 2. 设备状态（PB-HW 为下游真实硬件的唯一事实源） ----------

export interface LightState {
	device_type: 'light'
	device_id: DeviceId
	on: boolean
	brightness: number // 0–100 %
	color_temp: number // 2700–6500 K
}

export interface CurtainState {
	device_type: 'curtain'
	device_id: DeviceId
	position: number // 0–100，0=全合 100=全开
}

export interface AcState {
	device_type: 'ac'
	device_id: DeviceId
	on: boolean
	target_temp: number // 16–30 ℃
	fan_swing: boolean
}

export interface TvState {
	device_type: 'tv'
	device_id: DeviceId
	on: boolean
	volume: number // 0–100
}

export interface DoorLockState {
	device_type: 'door_lock'
	device_id: DeviceId
	locked: boolean
}

export interface EmergencyState {
	device_type: 'emergency'
	device_id: DeviceId
	active: boolean
	triggered_at: number | null // epoch ms
}

export type DeviceState =
	| LightState
	| CurtainState
	| AcState
	| TvState
	| DoorLockState
	| EmergencyState

// ---------- 3. 上行 payload schema（SCB → PB-HW） ----------

/** 空调温度步长，默认 1 ℃ */
export const CommandParamsSchema = z
	.object({
		step: z.number().int().min(1).max(5),
	})
	.strict()
export type CommandParams = z.infer<typeof CommandParamsSchema>

/** 解码证据：freq_hz=FBCCA 识别的刺激频率，window_ms=解码窗口，confirm_count=连续一致轮数 */
export const EvidenceSchema = z
	.object({
		freq_hz: z.number(),
		window_ms: z.number().int(),
		confirm_count: z.number().int(),
	})
	.strict()
export type Evidence = z.infer<typeof EvidenceSchema>

export const HelloPayloadSchema = z
	.object({
		role: z.enum(['scb', 'pf', 'pb']),
		client_name: z.string(),
		client_version: z.string(),
	})
	.strict()
export type HelloPayload = z.infer<typeof HelloPayloadSchema>

/** SCB 周期心跳（建议 5s），兼报采集在线状态 */
export const HeartbeatPayloadSchema = z
	.object({
		acq_connected: z.boolean(),
		decode_rate_hz: z.number().nullish(),
	})
	.strict()
export type HeartbeatPayload = z.infer<typeof HeartbeatPayloadSchema>

/** 解码运行参数上报（连接后及参数变更时发送），PB-HW 仅记录日志 */
export const DecodeStatusPayloadSchema = z
	.object({
		acq_connected: z.boolean(),
		sample_rate: z.number().int().min(100),
		channels: z.array(z.string()),
		decode_window_s: z.number().gt(0),
		threshold: z.number().min(0).max(1),
	})
	.strict()
export type DecodeStatusPayload = z.infer<typeof DecodeStatusPayloadSchema>

/**
 * SSVEP 解码指令（SCB 核心上行，对应 SCBClient.publish_command 发出的线上帧）。
 * cmd_id / device_id / action 放宽为 string，语义校验在业务层。
 */
export const DeviceCommandPayloadSchema = z
	.object({
		cmd_id: z.string(),
		device_id: z.string(),
		action: z.string(),
		params: CommandParamsSchema.optional(),
		confidence: z.number().min(0).max(1),
		evidence: EvidenceSchema.nullish(),
	})
	.strict()
export type DeviceCommandPayload = z.infer<typeof DeviceCommandPayloadSchema>

/** 请求全量快照（重连 / 手动刷新），payload 为空对象 */
export const StateRequestPayloadSchema = z.object({}).strict()

// ---------- 4. 下行 payload schema（PB-HW → SCB） ----------

/**
 * 解码参数下发（仅携带需修改的字段，范围与 scb/protocol.py ConfigUpdatePayload 一致）。
 * SCB 收到后回调 apply_update 并重发 decode_status。
 */
export const ConfigUpdatePayloadSchema = z
	.object({
		threshold: z.number().min(0).max(1).optional(),
		confirm_count: z.number().int().min(1).max(10).optional(),
		cooldown_s: z.number().min(0).max(30).optional(),
		decode_window_s: z.number().gt(0).max(8).optional(),
	})
	.strict()
export type ConfigUpdatePayload = z.infer<typeof ConfigUpdatePayloadSchema>

export interface TriggerInfo {
	cmd_id: CommandId
	cmd_seq: number
}

export interface CommandAckPayload {
	ack_seq: number
	ok: boolean
	code: ErrorCode
	message: string
	state?: DeviceState
}

export interface DeviceStateUpdatePayload {
	update_id: number // PB-HW 全局单调递增
	device_id: DeviceId
	state: DeviceState
	source: 'scb' | 'manual'
	trigger?: TriggerInfo
}

export interface StateSnapshotPayload {
	update_id: number
	server_ts: number
	devices: DeviceState[]
}

export interface WelcomePayload {
	client_id: string
	server_ts: number
	/** PB 为状态事实源：welcome 必带全量快照，SCB 据此识别对端是 PB（peer_is_pb） */
	snapshot: StateSnapshotPayload
	/** 本机 PB 身份标签（SCB 日志 / 组网识别用） */
	pb_id: string
}

export interface ErrorPayload {
	code: ErrorCode
	message: string
	ref_seq?: number
}

// ---------- 5. 消息信封与通道集合 ----------

/** 统一信封校验：v 固定为 1，seq/ts 为非负整数，payload 再按 type 分发校验 */
export const EnvelopeSchema = z
	.object({
		v: z.literal(PROTOCOL_VERSION),
		type: z.string(),
		seq: z.number().int().min(0),
		ts: z.number().int().min(0),
		payload: z.unknown(),
	})
	.strict()

/**
 * /ws/peer 通道允许的 SCB 上行 type → payload schema。
 * 本服务下游为真实硬件、不接 PF / 不做 PB 组网，故通道集合仅含 SCB 四类能力 + 快照请求；
 * ui_command / peer_state_update / admin_restart 等落到此处即回 UNKNOWN_TYPE。
 */
export const PEER_PAYLOAD_SCHEMAS: Record<string, z.ZodTypeAny> = {
	hello: HelloPayloadSchema,
	state_request: StateRequestPayloadSchema,
	heartbeat: HeartbeatPayloadSchema,
	decode_status: DecodeStatusPayloadSchema,
	device_command: DeviceCommandPayloadSchema,
}

/** 提取 zod 校验失败摘要（记日志 / 回 error.message 用） */
export function zodSummary(err: z.ZodError): string {
	return err.issues.map((i) => `${i.path.join('.') || '<root>'}: ${i.message}`).join('; ')
}
