/**
 * 设备状态机（真实硬件 3 设备注册表：servo 床 / led 主灯 / stepper 窗帘）
 *
 * PB-HW 是其下游真实硬件设备状态的唯一事实源（SSOT），迁移规则与 SCB 指令语义一致：
 * 1. 按设备注册表初始化 3 台设备；
 * 2. 按迁移映射执行 action（toggle / 床角度 increase、decrease），非法迁移 → INVALID_TRANSITION，
 *    床角度超出 130–160° → OUT_OF_RANGE。
 * 状态更新采用不可变复制，避免广播对象与内部状态共享引用。
 */
import type { Action, DeviceId, DeviceState, ErrorCode } from './protocol'

/** 指令冷却窗口（docs.md 7.9：同一 device_id + cmd_id 3 秒内不再重复触发） */
export const COOLDOWN_MS = 3000

/** 床舵机角度范围与单次步进 */
export const BED_ANGLE_MIN = 130
export const BED_ANGLE_MAX = 160
export const BED_ANGLE_STEP = 5

/** 设备注册表初始状态（床 140° / 主灯熄灭 / 窗帘全合） */
export function createInitialDevices(): DeviceState[] {
	return [
		{ device_type: 'bed', device_id: 'bed', angle: 140 },
		{
			device_type: 'light',
			device_id: 'main_light',
			on: false,
			brightness: 80,
			color_temp: 4000,
		},
		{ device_type: 'curtain', device_id: 'curtain', position: 0 },
	]
}

export type ApplyResult =
	| { ok: true; state: DeviceState }
	| { ok: false; code: Exclude<ErrorCode, 'OK'>; message: string }

function ok(state: DeviceState): ApplyResult {
	return { ok: true, state }
}

function invalidTransition(action: Action, deviceType: DeviceState['device_type']): ApplyResult {
	return {
		ok: false,
		code: 'INVALID_TRANSITION',
		message: `设备类型 ${deviceType} 不支持动作 ${action}`,
	}
}

/** 执行状态迁移 */
export function applyAction(state: DeviceState, action: Action): ApplyResult {
	switch (state.device_type) {
		case 'bed': {
			let next: number
			if (action === 'increase') {
				next = state.angle + BED_ANGLE_STEP
			} else if (action === 'decrease') {
				next = state.angle - BED_ANGLE_STEP
			} else {
				return invalidTransition(action, 'bed')
			}
			if (next < BED_ANGLE_MIN || next > BED_ANGLE_MAX) {
				return {
					ok: false,
					code: 'OUT_OF_RANGE',
					message: `床角度 ${next}° 超出范围 ${BED_ANGLE_MIN}–${BED_ANGLE_MAX}°`,
				}
			}
			return ok({ ...state, angle: next })
		}
		case 'light': {
			if (action === 'toggle') {
				return ok({ ...state, on: !state.on })
			}
			return invalidTransition(action, 'light')
		}
		case 'curtain': {
			if (action === 'toggle') {
				return ok({ ...state, position: state.position > 0 ? 0 : 100 })
			}
			return invalidTransition(action, 'curtain')
		}
	}
}

/** 类型守卫：device_id 是否属于注册表 3 台设备 */
export function isDeviceId(x: string): x is DeviceId {
	return createInitialDevices().some((d) => d.device_id === x)
}

/** 便于日志 / 调试展示的设备名映射 */
export const DEVICE_LABELS: Record<DeviceId, string> = {
	bed: '床',
	main_light: '主灯',
	curtain: '窗帘',
}

export type { DeviceId, DeviceState }
