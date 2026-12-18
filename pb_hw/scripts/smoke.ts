/**
 * PB-HW 冒烟测试（bun scripts/smoke.ts）
 *
 * A. SCB↔PB-HW WebSocket 协议兼容（强制 stub 传输层，无硬件依赖）：
 *    hello/welcome 快照、device_command 受理与 command_ack、状态广播、
 *    3s 冷却 COOLDOWN、UNKNOWN_DEVICE 错误帧、state_request、/api/health
 * B. 真实硬件 TCP 传输层（Bun.listen 模拟 esp32/core/server.py）：
 *    逐行 JSON RPC 帧格式、3 设备 → 3 RPC 映射、断线自动重连、优雅停止
 */
// 必须在动态 import src/index 前设置：模块装配时按该变量选择传输层
process.env.HARDWARE_TRANSPORT = 'stub'
const { app, logger, hardware } = await import('../src/index')
logger.level = 'silent'

import pino from 'pino'
import { applyAction, createInitialDevices } from '../src/devices'
import type { DeviceState, LightState } from '../src/protocol'
import { TcpHardwareTransport } from '../src/hardware/tcp_transport'
import type { HardwareDesiredState } from '../src/hardware/types'

// ---------- 通用基建 ----------

type AnyMsg = Record<string, any>
interface Waiter {
	pred: (m: AnyMsg) => boolean
	resolve: (m: AnyMsg) => void
	timer: ReturnType<typeof setTimeout>
}
interface TestConn {
	ws: WebSocket
	inbox: AnyMsg[]
	waiters: Waiter[]
	closed: boolean
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

function assert(cond: unknown, msg: string): asserts cond {
	if (!cond) throw new Error(`断言失败: ${msg}`)
}

async function waitFor(predicate: () => boolean, timeoutMs = 3000, intervalMs = 20): Promise<void> {
	const deadline = Date.now() + timeoutMs
	while (Date.now() < deadline) {
		if (predicate()) return
		await sleep(intervalMs)
	}
	throw new Error(`waitFor 超时（${timeoutMs}ms）`)
}

let passed = 0
async function step(name: string, fn: () => Promise<void> | void): Promise<boolean> {
	try {
		await fn()
		passed++
		console.log(`  ✓ ${name}`)
		return true
	} catch (err) {
		console.error(`  ✗ ${name}`)
		console.error(err instanceof Error ? err.message : err)
		return false
	}
}

function connect(path: string): Promise<TestConn> {
	return new Promise((resolve, reject) => {
		const ws = new WebSocket(`ws://127.0.0.1:${port}${path}`)
		const conn: TestConn = { ws, inbox: [], waiters: [], closed: false }
		ws.onopen = () => resolve(conn)
		ws.onerror = () => reject(new Error(`WS 连接失败: ${path}`))
		ws.onclose = () => { conn.closed = true }
		ws.onmessage = (ev) => {
			const msg = JSON.parse(String(ev.data)) as AnyMsg
			conn.inbox.push(msg)
			const i = conn.waiters.findIndex((w) => w.pred(msg))
			if (i >= 0) {
				const [w] = conn.waiters.splice(i, 1)
				const idx = conn.inbox.indexOf(msg)
				if (idx >= 0) conn.inbox.splice(idx, 1)
				clearTimeout(w.timer)
				w.resolve(msg)
			}
		}
	})
}

function recv(conn: TestConn, type: string, timeoutMs = 3000): Promise<AnyMsg> {
	const i = conn.inbox.findIndex((m) => m.type === type)
	if (i >= 0) return Promise.resolve(conn.inbox.splice(i, 1)[0]!)
	return new Promise((resolve, reject) => {
		const w: Waiter = {
			pred: (m) => m.type === type,
			resolve,
			timer: setTimeout(() => {
				const idx = conn.waiters.indexOf(w)
				if (idx >= 0) conn.waiters.splice(idx, 1)
				reject(new Error(`等待 ${type} 超时（${timeoutMs}ms）`))
			}, timeoutMs),
		}
		conn.waiters.push(w)
	})
}

function send(conn: TestConn, type: string, seq: number, payload: AnyMsg): void {
	conn.ws.send(JSON.stringify({ v: 1, type, seq, ts: Date.now(), payload }))
}

// ---------- mock ESP32 固件（对齐 server.py：readline + JSON 帧） ----------

interface MockFirmware {
	server: Bun.TCPSocketListener
	port: number
	lines: string[]
	openCount: number
	stop(): void
}

function createMockFirmware(fixedPort?: number): MockFirmware {
	const mock: MockFirmware = {
		server: null as unknown as Bun.TCPSocketListener,
		port: fixedPort ?? 0,
		lines: [],
		openCount: 0,
		stop() { this.server.stop(true) },
	}
	let rxBuffer = ''
	const server = Bun.listen({
		hostname: '127.0.0.1',
		port: fixedPort ?? 0,
		socket: {
			open() { mock.openCount += 1 },
			data(_socket, data) {
				rxBuffer += Buffer.from(data).toString('utf8')
				let nl = rxBuffer.indexOf('\n')
				while (nl >= 0) {
					const line = rxBuffer.slice(0, nl).trim()
					rxBuffer = rxBuffer.slice(nl + 1)
					if (line.length > 0) mock.lines.push(line)
					nl = rxBuffer.indexOf('\n')
				}
			},
			error() {},
		},
	})
	mock.server = server
	mock.port = server.port
	return mock
}

function parseFrames(lines: string[]): Array<{ cmd: string; args: Record<string, unknown> }> {
	return lines.map((line) => {
		const frame = JSON.parse(line) as { cmd?: unknown; args?: unknown }
		assert(typeof frame.cmd === 'string' && typeof frame.args === 'object' && frame.args !== null, '帧含 cmd/args')
		return frame as { cmd: string; args: Record<string, unknown> }
	})
}

function desired(deviceId: string, state: DeviceState, action: HardwareDesiredState['action'] = null, cmdId: HardwareDesiredState['cmdId'] = null): HardwareDesiredState {
	return { deviceId: state.device_id, action, cmdId, state, ts: Date.now() }
}

// ---------- 启动 WS 服务（随机端口） ----------

app.listen(0)
const port = app.server!.port
const initialDevices = createInitialDevices()
const stateOf = (id: string): DeviceState => initialDevices.find((d) => d.device_id === id)!

let ok = true

async function main(): Promise<void> {
	console.log(`▶ PB-HW 冒烟测试（WS 端口 ${port}）`)

	// ===== A. SCB ↔ PB-HW WebSocket 协议 =====
	console.log('A. SCB WebSocket 协议兼容（stub 传输层）')

	let scb!: TestConn
	ok = (await step('SCB hello → welcome（client_id + pb_id + 3 台设备快照，update_id=0）', async () => {
		scb = await connect('/ws/peer')
		send(scb, 'hello', 1, { role: 'scb', client_name: 'smoke-scb', client_version: '0.1.0' })
		const welcome = await recv(scb, 'welcome')
		assert(welcome.payload.client_id?.startsWith('scb-'), 'client_id 已分配')
		assert(typeof welcome.payload.pb_id === 'string', 'welcome 附 pb_id（SCB 据此识别 PB 事实源）')
		assert(welcome.payload.snapshot.devices.length === 3, '快照 3 台设备')
		assert(welcome.payload.snapshot.update_id === 0, '初始 update_id=0')
	})) && ok

	ok = (await step('CMD_01 床角度 increase → command_ack ok=true + device_state_update 广播（含 trigger/evidence 兼容）', async () => {
		send(scb, 'device_command', 2, {
			cmd_id: 'CMD_01',
			device_id: 'bed',
			action: 'increase',
			confidence: 0.92,
			evidence: { freq_hz: 9.0, window_ms: 3000, confirm_count: 1 },
		})
		const ack = await recv(scb, 'command_ack')
		assert(ack.payload.ack_seq === 2 && ack.payload.ok === true && ack.payload.code === 'OK', 'ack 回显 seq 且 OK')
		assert(ack.payload.state.angle === 145, 'ack 携带新角度 145°')
		const upd = await recv(scb, 'device_state_update')
		assert(upd.payload.device_id === 'bed' && upd.payload.state.angle === 145, '广播床角度状态')
		assert(upd.payload.source === 'scb', 'source=scb')
		assert(upd.payload.trigger?.cmd_id === 'CMD_01' && upd.payload.trigger?.cmd_seq === 2, 'trigger 携带指令溯源')
		assert(upd.payload.update_id === 1, 'update_id=1')
	})) && ok

	ok = (await step('3s 冷却窗口：同 device+cmd 重复触发 → command_ack ok=false / COOLDOWN', async () => {
		send(scb, 'device_command', 3, {
			cmd_id: 'CMD_01',
			device_id: 'bed',
			action: 'increase',
			confidence: 0.9,
		})
		const ack = await recv(scb, 'command_ack')
		assert(ack.payload.ack_seq === 3 && ack.payload.ok === false && ack.payload.code === 'COOLDOWN', 'COOLDOWN 拒绝')
	})) && ok

	ok = (await step('床角度范围 130–160° 严格限制（越界 → OUT_OF_RANGE，状态不变）', async () => {
		const bedLow: DeviceState = { device_type: 'bed', device_id: 'bed', angle: 130 }
		const bedHigh: DeviceState = { device_type: 'bed', device_id: 'bed', angle: 160 }
		const dec = applyAction(bedLow, 'decrease')
		assert(!dec.ok && dec.code === 'OUT_OF_RANGE', '130° 再 -5° → OUT_OF_RANGE')
		const inc = applyAction(bedHigh, 'increase')
		assert(!inc.ok && inc.code === 'OUT_OF_RANGE', '160° 再 +5° → OUT_OF_RANGE')
		const mid = applyAction(bedLow, 'increase')
		assert(mid.ok && mid.state.device_type === 'bed' && mid.state.angle === 135, '130° +5° → 135°')
	})) && ok

	ok = (await step('未知设备 → error 帧 UNKNOWN_DEVICE 且 ref_seq 回显', async () => {
		send(scb, 'device_command', 4, {
			cmd_id: 'CMD_01',
			device_id: 'ghost_device',
			action: 'toggle',
			confidence: 0.9,
		})
		const err = await recv(scb, 'error')
		assert(err.payload.code === 'UNKNOWN_DEVICE' && err.payload.ref_seq === 4, 'UNKNOWN_DEVICE + ref_seq=4')
	})) && ok

	ok = (await step('state_request → state_snapshot 反映最新状态', async () => {
		send(scb, 'state_request', 5, {})
		const snap = await recv(scb, 'state_snapshot')
		assert(snap.payload.devices.length === 3, '3 台设备')
		assert(snap.payload.devices.find((d: AnyMsg) => d.device_id === 'bed').angle === 145, '床为最新状态 angle=145')
	})) && ok

	ok = (await step('HTTP /api/health 与 /api/state 调试接口', async () => {
		await hardware.start()
		const health = await (await fetch(`http://127.0.0.1:${port}/api/health`)).json() as AnyMsg
		assert(health.ok === true && health.transport === 'stub' && health.hardware_connected === true, 'health 反映 stub 已就绪')
		const state = await (await fetch(`http://127.0.0.1:${port}/api/state`)).json() as AnyMsg
		assert(state.devices.length === 3 && state.update_id === 1, 'state 快照与 update_id 一致')
	})) && ok

	ok = (await step('stub 传输层收到床派发流水（状态机 → 硬件抽象接线正确）', async () => {
		assert(hardware.transportName === 'stub', '当前装配为 stub')
		const applied = (hardware as unknown as { applied: HardwareDesiredState[] }).applied
		assert(applied.some((d) => d.deviceId === 'bed' && d.action === 'increase'), 'applied 含 CMD_01 床派发')
	})) && ok

	// ===== B. TCP 硬件传输层（mock 固件） =====
	console.log('B. TCP 硬件传输层（mock ESP32，逐行 JSON RPC）')

	const silent = pino({ level: 'silent' })
	let mock = createMockFirmware()
	const events: boolean[] = []
	const transport = new TcpHardwareTransport(silent, '127.0.0.1', mock.port)
	transport.onConnectionChange((connected) => events.push(connected))

	ok = (await step('start() 建立 TCP 连接并回调 connected=true', async () => {
		await transport.start()
		assert(transport.isConnected() === false, '连接建立前 isConnected=false')
		await waitFor(() => transport.isConnected())
		assert(events[0] === true, '连接回调 true')
		assert(mock.openCount === 1, '固件侧接受 1 个连接')
	})) && ok

	ok = (await step('启动 resync：只复位灯与床 → 2 条 RPC 帧（窗帘不复位）', async () => {
		for (const state of initialDevices.filter((d) => d.device_id !== 'curtain')) {
			await transport.applyDesiredState(desired(state.device_id, state))
		}
		await waitFor(() => mock.lines.length >= 2)
		assert(mock.lines.length === 2, `恰好 2 帧（实际 ${mock.lines.length}）`)
		const frames = parseFrames(mock.lines)
		assert(frames[0]!.cmd === 'bedAngle' && frames[0]!.args.angle === 140, '床复位 140° → bedAngle(140)')
		assert(frames[1]!.cmd === 'lightState' && frames[1]!.args.s === false, '主灯复位熄灭 → lightState(false)')
		assert(!frames.some((f) => f.cmd === 'curtainRotate'), '窗帘不发送复位指令')
		assert(mock.lines.every((l) => l.endsWith('}') && !l.endsWith('\n')), 'mock 按 \\n 分帧收到完整单行')
	})) && ok

	ok = (await step('开灯 → lightState(true) 布尔开关语义', async () => {
		mock.lines.length = 0
		const lightOn: LightState = {
			device_type: 'light',
			device_id: 'main_light',
			on: true,
			brightness: 80,
			color_temp: 4000,
		}
		await transport.applyDesiredState(desired('main_light', lightOn, 'toggle', 'CMD_03'))
		await waitFor(() => mock.lines.length === 1)
		const [frame] = parseFrames(mock.lines)
		assert(frame!.cmd === 'lightState', 'cmd=lightState')
		assert(frame!.args.s === true, '开灯 → s=true')
	})) && ok

	ok = (await step('床角度 / 窗帘打开 角度语义正确', async () => {
		mock.lines.length = 0
		const bed = stateOf('bed')
		assert(bed.device_type === 'bed', '床设备类型正确')
		await transport.applyDesiredState(desired('bed', { ...bed, angle: 155 }, 'increase', 'CMD_01'))
		await transport.applyDesiredState(desired('curtain', { ...stateOf('curtain'), position: 100 } as DeviceState, 'toggle', 'CMD_04'))
		await waitFor(() => mock.lines.length === 2)
		const frames = parseFrames(mock.lines)
		assert(frames[0]!.cmd === 'bedAngle' && frames[0]!.args.angle === 155, '床角度 → bedAngle(155)')
		assert(frames[1]!.cmd === 'curtainRotate' && frames[1]!.args.angle === 720, '窗帘打开 → curtainRotate(720)')
	})) && ok

	ok = (await step('断线后自动重连：固件重启同端口，传输层恢复 connected 并再次建链', async () => {
		const fixedPort = mock.port
		mock.stop()
		await waitFor(() => events[events.length - 1] === false, 5000)
		mock = createMockFirmware(fixedPort)
		await waitFor(() => transport.isConnected() && mock.openCount >= 1, 8000)
		assert(events.includes(true) && events.includes(false), '经历 true→false→true 回调')
	})) && ok

	ok = (await step('stop() 幂等关闭并回调 connected=false', async () => {
		await transport.stop()
		await transport.stop()
		assert(transport.isConnected() === false, '关闭后离线')
		assert(events[events.length - 1] === false, '末位回调 false')
		mock.stop()
	})) && ok

	// ---------- 清理 ----------
	for (const conn of [scb]) {
		try { conn.ws.close() } catch { /* 忽略 */ }
	}
	await hardware.stop()
	app.server?.stop(true)

	if (!ok) {
		console.error(`\n❌ SMOKE FAIL — ${passed} 项通过，存在失败项`)
		process.exit(1)
	}
	console.log(`\n✅ SMOKE PASS — ${passed}/${passed} 项场景全部通过`)
	process.exit(0)
}

main()
