/**
 * PB 权威设备状态 → ESP32 固件 RPC 帧映射（纯函数层）。
 *
 * 硬件能力边界（固件仅 1 路 NeoPixel + 1 舵机 + 1 步进电机）：
 * - living_room_light → light(r,g,b)：亮度/色温收敛为单颗 RGB
 * - emergency        → lightloop(s)：active 用固件告警灯循环表达
 * - door_lock        → doorState(s)：舵机 90°=开门(unlock) / 0°=闭合(lock)
 * - living_room_curtain → curtainState(s)：position>0 视为开
 * - bedroom_light / air_conditioner / tv 无对应硬件：返回空帧列表，
 *   权威状态照常维护、SCB 协议语义不变，传输层仅记日志跳过
 *
 * emergency 解除（lightloop(false)）后主灯需重发一帧 light 才能恢复，
 * 因为循环期间固件会忽略 light 调用且灯停留在循环末色；该恢复帧由
 * TcpHardwareTransport 缓存最近一次主灯帧补齐，本模块只负责单设备纯映射。
 */
import type { DeviceId, DeviceState, LightState } from '../protocol'
import { clampColorChannel, type FirmwareRpcCall } from './rpc_frames'

/** 色温区间端点（K）：暖白 2700K → 冷白 6500K */
const COLOR_TEMP_MIN = 2700
const COLOR_TEMP_MAX = 6500

/** 端点 RGB（经验白光点，线性插值用） */
const WARM_RGB = { r: 255, g: 180, b: 107 }
const COOL_RGB = { r: 201, g: 226, b: 255 }

function lerp(a: number, b: number, t: number): number {
	return a + (b - a) * t
}

/**
 * 灯光状态 → NeoPixel RGB 分量。
 * 关灯恒为 (0,0,0)；开灯先按 color_temp 在暖/冷白点间插值，再按 brightness 缩放。
 */
export function lightRgbFromState(state: LightState): { r: number; g: number; b: number } {
	if (!state.on) return { r: 0, g: 0, b: 0 }
	const t = Math.min(1, Math.max(0, (state.color_temp - COLOR_TEMP_MIN) / (COLOR_TEMP_MAX - COLOR_TEMP_MIN)))
	const scale = state.brightness / 100
	return {
		r: clampColorChannel(lerp(WARM_RGB.r, COOL_RGB.r, t) * scale),
		g: clampColorChannel(lerp(WARM_RGB.g, COOL_RGB.g, t) * scale),
		b: clampColorChannel(lerp(WARM_RGB.b, COOL_RGB.b, t) * scale),
	}
}

/**
 * 单台设备的权威状态 → 0..n 条固件 RPC 帧。
 * 无硬件映射的设备返回空数组（调用方据此跳过并记日志）。
 */
export function mapStateToRpc(deviceId: DeviceId, state: DeviceState): FirmwareRpcCall[] {
	switch (deviceId) {
		case 'living_room_light': {
			if (state.device_type !== 'light') return []
			const rgb = lightRgbFromState(state)
			return [{ cmd: 'light', args: rgb }]
		}
		case 'emergency': {
			if (state.device_type !== 'emergency') return []
			return [{ cmd: 'lightloop', args: { s: state.active } }]
		}
		case 'door_lock': {
			if (state.device_type !== 'door_lock') return []
			// 舵机角度语义：s=true→90° 视为开门（未锁），s=false→0° 视为闭合（已锁）
			return [{ cmd: 'doorState', args: { s: !state.locked } }]
		}
		case 'living_room_curtain': {
			if (state.device_type !== 'curtain') return []
			return [{ cmd: 'curtainState', args: { s: state.position > 0 } }]
		}
		default:
			// bedroom_light / air_conditioner / tv：固件无对应执行器
			return []
	}
}
