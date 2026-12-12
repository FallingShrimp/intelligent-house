/**
 * PB 权威设备状态 → ESP32 固件 RPC 帧映射（纯函数层）。
 *
 * 设备 ↔ 执行器一一对应（esp32/core/command.py）：
 * - front_door → doorState(s)：舵机 90°=开门(open=true) / 0°=闭合(open=false)
 * - main_light → light(r,g,b)：亮度/色温收敛为单颗 NeoPixel RGB
 * - curtain    → curtainState(s)：position>0 视为开
 * - lightloop（告警灯循环）当前无对应协议设备，保留在帧定义中备用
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
 * 无固件映射的设备返回空数组（调用方据此跳过并记日志）。
 */
export function mapStateToRpc(deviceId: DeviceId, state: DeviceState): FirmwareRpcCall[] {
	switch (deviceId) {
		case 'front_door': {
			if (state.device_type !== 'door') return []
			// 舵机角度语义：s=true→90° 开门，s=false→0° 闭合
			return [{ cmd: 'doorState', args: { s: state.open } }]
		}
		case 'main_light': {
			if (state.device_type !== 'light') return []
			const rgb = lightRgbFromState(state)
			return [{ cmd: 'light', args: rgb }]
		}
		case 'curtain': {
			if (state.device_type !== 'curtain') return []
			return [{ cmd: 'curtainState', args: { s: state.position > 0 } }]
		}
	}
}
