/**
 * 设备状态权威（SSOT 骨架）。
 *
 * 集中持有 7 台设备的权威状态、全局 update_id 与指令冷却表，对上层 WS 路由提供
 * 与 pb/ 完全等价的受理语义（设备存在性 → COMMAND_MAP 一致性 → 冷却 → 状态迁移），
 * 对下层硬件传输层提供期望状态派发事件与硬件上报收敛入口。
 *
 * 与 pb/ 的区别：本类不直接碰 WebSocket，受理结果以判别联合返回，状态变更通过
 * onChange 事件外抛，由 index.ts 决定广播 / 硬件派发，数据逻辑与通信逻辑解耦。
 */
import { COOLDOWN_MS, applyAction, createInitialDevices } from './devices'
import type {
	Action,
	CommandId,
	DeviceCommandPayload,
	DeviceId,
	DeviceState,
	ErrorCode,
	StateSnapshotPayload,
	TriggerInfo,
} from './protocol'
import { COMMAND_MAP } from './protocol'
import type { HardwareStateReport } from './hardware/types'

/** 指令受理结果：error 走协议错误帧；ack 走点对点 command_ack */
export type CommandOutcome =
	| { kind: 'error'; code: ErrorCode; message: string }
	| { kind: 'ack'; ok: false; code: ErrorCode; message: string }
	| { kind: 'ack'; ok: true; state: DeviceState }

/** 权威状态变更事件（index.ts 据此广播 SCB 并派发硬件传输层） */
export interface StateChangeEvent {
	updateId: number
	deviceId: DeviceId
	state: DeviceState
	/** scb=解码指令触发；manual 预留；hardware=真实硬件上报收敛（本期 stub 不会产生） */
	origin: 'scb' | 'manual' | 'hardware'
	/** 仅 SCB 指令触发时携带，广播给 SCB 的 trigger 字段 */
	trigger?: TriggerInfo
	/** 触发变更的指令 / 动作（硬件传输层组帧用，硬件上报来源为空） */
	cmdId?: CommandId
	action?: Action
}

export type StateChangeListener = (event: StateChangeEvent) => void

export class DeviceAuthority {
	private readonly devices = new Map<string, DeviceState>(
		createInitialDevices().map((d) => [d.device_id, d]),
	)
	/** 设备状态广播 update_id：全局单调递增 */
	private updateId = 0
	/** 指令冷却表：key = `${device_id}|${cmd_id}` → 上次受理时刻（epoch ms） */
	private readonly cooldowns = new Map<string, number>()
	private listener: StateChangeListener | null = null

	onChange(listener: StateChangeListener): void {
		this.listener = listener
	}

	snapshot(): StateSnapshotPayload {
		return { update_id: this.updateId, server_ts: Date.now(), devices: [...this.devices.values()] }
	}

	getState(deviceId: string): DeviceState | undefined {
		return this.devices.get(deviceId)
	}

	/**
	 * 受理一条 SCB device_command，语义与 pb/src/index.ts handleDeviceCommand 逐步对齐：
	 * 设备存在性（error 帧）→ 指令映射（error 帧）→ 一致性（error 帧）
	 * → 冷却（ack 失败 COOLDOWN）→ 状态迁移（ack 失败带错误码）→ 提交并外抛变更事件。
	 */
	handleDeviceCommand(data: DeviceCommandPayload, seq: number): CommandOutcome {
		if (!this.devices.has(data.device_id)) {
			return { kind: 'error', code: 'UNKNOWN_DEVICE', message: `device_id 不在注册表: ${data.device_id}` }
		}
		const mapped = COMMAND_MAP[data.cmd_id as CommandId]
		if (!mapped) {
			return { kind: 'error', code: 'INVALID_FORMAT', message: `未知 cmd_id: ${data.cmd_id}` }
		}
		if (mapped.device_id !== data.device_id || mapped.action !== data.action) {
			return {
				kind: 'error',
				code: 'INVALID_FORMAT',
				message: `cmd_id=${data.cmd_id} 应作用于 ${mapped.device_id}/${mapped.action}，与 payload 不一致`,
			}
		}
		const key = `${data.device_id}|${data.cmd_id}`
		const now = Date.now()
		const last = this.cooldowns.get(key)
		if (last !== undefined && now - last < COOLDOWN_MS) {
			const remainS = ((COOLDOWN_MS - (now - last)) / 1000).toFixed(1)
			return {
				kind: 'ack',
				ok: false,
				code: 'COOLDOWN',
				message: `指令冷却中（${remainS}s 后可重试）`,
			}
		}
		const result = applyAction(this.devices.get(data.device_id)!, mapped.action, data.params?.step ?? 1)
		if (!result.ok) {
			return { kind: 'ack', ok: false, code: result.code, message: result.message }
		}
		this.devices.set(data.device_id, result.state)
		this.cooldowns.set(key, now)
		const event = this.commitChange(data.device_id as DeviceId, result.state, 'scb', {
			cmd_id: data.cmd_id as CommandId,
			cmd_seq: seq,
		})
		event.cmdId = data.cmd_id as CommandId
		event.action = mapped.action
		return { kind: 'ack', ok: true, state: result.state }
	}

	/**
	 * 硬件上报收敛入口（骨架预留）：真实设备主动状态变化经传输层解析后进入此处，
	 * 校验设备存在性后合并补丁、推进 update_id 并外抛 origin='hardware' 事件。
	 * 本期 stub 传输层不会产生上报；字段级约束校验待硬件协议文档到位后补齐。
	 * @returns 是否受理（设备不在注册表返回 false）
	 */
	applyHardwareReport(report: HardwareStateReport): boolean {
		const current = this.devices.get(report.deviceId)
		if (!current) {
			return false
		}
		const patch = { ...report.patch }
		delete patch.device_type
		delete patch.device_id
		const next = { ...current, ...patch } as DeviceState
		this.devices.set(report.deviceId, next)
		this.commitChange(report.deviceId as DeviceId, next, 'hardware')
		return true
	}

	private commitChange(
		deviceId: DeviceId,
		state: DeviceState,
		origin: StateChangeEvent['origin'],
		trigger?: TriggerInfo,
	): StateChangeEvent {
		this.updateId += 1
		const event: StateChangeEvent = {
			updateId: this.updateId,
			deviceId,
			state,
			origin,
			...(trigger ? { trigger } : {}),
		}
		this.listener?.(event)
		return event
	}
}
