/**
 * ESP32 固件 RPC 帧定义（权威对齐 pb_hw/esp32/core/rpc.py + command.py）。
 *
 * 固件侧事实：
 * - 链路：TCP，固件 asyncio.start_server 监听 0.0.0.0:25565
 * - 分帧：单行 JSON + '\n'，形如 {"cmd": "<方法名>", "args": {...}}
 * - 方法（command.py，全部无返回值 → 固件不回写，主机侧按单向调用处理）：
 *     light(r, g, b)        NeoPixel 主灯 RGB，分量 0–255；lightloop 开启时固件内部忽略
 *     lightloop(s)          告警灯循环开关（黄/紫交替），s 为布尔
 *     doorState(s)          门舵机 goto(90 if s else 0)，s 为布尔
 *     curtainState(s)       窗帘步进电机 rotate(360 if s else -360)，s 为布尔
 * - server.py 仅在被调方法返回非 None 时回写一行 JSON；当前方法集均无返回值，
 *   传输层仍保留读循环以兼容未来新增的有返回值方法。
 */

/** 固件 command.py 注册的四个远程方法的判别联合（args 与 Python 关键字参数同名） */
export type FirmwareRpcCall =
	| { cmd: 'light'; args: { r: number; g: number; b: number } }
	| { cmd: 'lightloop'; args: { s: boolean } }
	| { cmd: 'doorState'; args: { s: boolean } }
	| { cmd: 'curtainState'; args: { s: boolean } }

/**
 * 序列化为固件 readline 可解析的单帧。
 * 键名 cmd/args 与固件 ujson.loads 后的 message["cmd"] / message["args"] 对齐；
 * 布尔与整数由 JSON.stringify 原样输出，MicroPython ujson 可直接解析。
 */
export function encodeRpcFrame(call: FirmwareRpcCall): string {
	return `${JSON.stringify({ cmd: call.cmd, args: call.args })}\n`
}

/** 钳制为 NeoPixel 合法分量：整数 0–255 */
export function clampColorChannel(value: number): number {
	if (value < 0) return 0
	if (value > 255) return 255
	return Math.round(value)
}
