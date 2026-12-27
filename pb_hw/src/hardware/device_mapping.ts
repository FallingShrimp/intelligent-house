/**
 * PB 权威设备状态 → ESP32 固件 RPC 帧映射（纯函数层）。
 *
 * 设备 ↔ 执行器一一对应（esp32/core/command.py）：
 * - bed        → bedAngle(angle)：床舵机角度（140° 放下 / 160° 抬起）直接下发
 * - main_light → lightState(s)：主灯为 GPIO2 纯开关，on 映射为布尔
 * - curtain    → curtainRotate(angle)：position>0 开(+720°) / 全合(-720°)，720° 为完整行程
 */
import type { DeviceId, DeviceState } from '../protocol'
import type { FirmwareRpcCall } from './rpc_frames'

/** 窗帘完整收/放一次行程所需的电机旋转角度（度） */
export const CURTAIN_TRAVEL_DEG = 720

/**
 * 单台设备的权威状态 → 0..n 条固件 RPC 帧。
 * 无固件映射的设备返回空数组（调用方据此跳过并记日志）。
 */
export function mapStateToRpc(deviceId: DeviceId, state: DeviceState): FirmwareRpcCall[] {
	switch (deviceId) {
		case 'bed': {
			if (state.device_type !== 'bed') return []
			return [{ cmd: 'bedAngle', args: { angle: state.angle } }]
		}
		case 'main_light': {
			if (state.device_type !== 'light') return []
			return [{ cmd: 'lightState', args: { s: state.on } }]
		}
		case 'curtain': {
			if (state.device_type !== 'curtain') return []
			const opened = state.position > 0
			return [{ cmd: 'curtainRotate', args: { angle: opened ? CURTAIN_TRAVEL_DEG : -CURTAIN_TRAVEL_DEG } }]
		}
	}
}
