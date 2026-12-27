/**
 * ESP32 固件 RPC 帧定义（权威对齐 pb_hw/esp32/core/rpc.py + command.py）。
 *
 * 固件侧事实：
 * - 链路：TCP，固件 asyncio.start_server 监听 0.0.0.0:25565
 * - 分帧：单行 JSON + '\n'，形如 {"cmd": "<方法名>", "args": {...}}
 * - 方法（command.py，全部无返回值 → 固件不回写，主机侧按单向调用处理）：
 *     lightState(s)         主灯开关（GPIO2 纯数字输出），s 为布尔
 *     bedAngle(angle)       床舵机 goto(angle)，PB 侧下发 140°（放下）/ 160°（抬起）
 *     curtainRotate(angle)  窗帘步进电机 rotate(angle)，±720° 为完整收放行程
 * - server.py 仅在被调方法返回非 None 时回写一行 JSON；当前方法集均无返回值，
 *   传输层仍保留读循环以兼容未来新增的有返回值方法。
 */

/** 固件 command.py 注册的三个远程方法的判别联合（args 与 Python 关键字参数同名） */
export type FirmwareRpcCall =
	| { cmd: 'lightState'; args: { s: boolean } }
	| { cmd: 'bedAngle'; args: { angle: number } }
	| { cmd: 'curtainRotate'; args: { angle: number } }

/**
 * 序列化为固件 readline 可解析的单帧。
 * 键名 cmd/args 与固件 ujson.loads 后的 message["cmd"] / message["args"] 对齐；
 * 布尔与数值由 JSON.stringify 原样输出，MicroPython ujson 可直接解析。
 */
export function encodeRpcFrame(call: FirmwareRpcCall): string {
	return `${JSON.stringify({ cmd: call.cmd, args: call.args })}\n`
}
