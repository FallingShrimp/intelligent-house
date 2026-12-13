/**
 * PB 权威设备状态 → ESP32 固件 RPC 帧映射（纯函数层）。
 *
 * 设备 ↔ 执行器一一对应（esp32/core/command.py）：
 * - front_door → doorState(s)：舵机 90°=开门(open=true) / 0°=闭合(open=false)
 * - main_light → lightState(s)：主灯为 GPIO2 纯开关，on 映射为布尔
 * - curtain    → curtainState(s)：position>0 视为开
 */
import type { DeviceId, DeviceState } from '../protocol'
import type { FirmwareRpcCall } from './rpc_frames'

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
			return [{ cmd: 'lightState', args: { s: state.on } }]
		}
		case 'curtain': {
			if (state.device_type !== 'curtain') return []
			return [{ cmd: 'curtainState', args: { s: state.position > 0 } }]
		}
	}
}
