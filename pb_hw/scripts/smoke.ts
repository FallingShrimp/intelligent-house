/**
 * PB-HW 冒烟测试（bun scripts/smoke.ts）
 *
 * A. SCB↔PB-HW WebSocket 协议兼容（强制 stub 传输层，无硬件依赖）：
 *    hello/welcome 快照、device_command 受理与 command_ack、状态广播、
 *    3s 冷却 COOLDOWN、UNKNOWN_DEVICE 错误帧、state_request、/api/health
 * B. 真实硬件 TCP 传输层（Bun.listen 模拟 esp32/core/server.py）：
 *    逐行 JSON RPC 帧格式、7 设备 → 4 RPC 映射、emergency 解除补帧、
 *    无映射设备跳过、断线自动重连、优雅停止
 */
// 必须在动态 import src/index 前设置：模块装配时按该变量选择传输层
process.env.HARDWARE_TRANSPORT = 'stub'
const { app, logger, hardware } = await import('../src/index')
logger.level = 'silent'

import pino from 'pino'
import { createInitialDevices } from '../src/devices'
import type {
	DeviceState,
	EmergencyState,
	LightState,
} from '../src/protocol'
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
	ok = (await step('SCB hello → welcome（client_id + pb_id + 7 台设备快照，update_id=0）', async () => {
		scb = await connect('/ws/peer')
		send(scb, 'hello', 1, { role: 'scb', client_name: 'smoke-scb', client_version: '0.1.0' })
		const welcome = await recv(scb, 'welcome')
		assert(welcome.payload.client_id?.startsWith('scb-'), 'client_id 已分配')
		assert(typeof welcome.payload.pb_id === 'string', 'welcome 附 pb_id（SCB 据此识别 PB 事实源）')
		assert(welcome.payload.snapshot.devices.length === 7, '快照 7 台设备')
		assert(welcome.payload.snapshot.update_id === 0, '初始 update_id=0')
	})) && ok

	ok = (await step('CMD_01 客厅灯 toggle → command_ack ok=true + device_state_update 广播（含 trigger/evidence 兼容）', async () => {
		send(scb, 'device_command', 2, {
			cmd_id: 'CMD_01',
			device_id: 'living_room_light',
			action: 'toggle',
			confidence: 0.92,
			evidence: { freq_hz: 11.0, window_ms: 3000, confirm_count: 3 },
		})
		const ack = await recv(scb, 'command_ack')
		assert(ack.payload.ack_seq === 2 && ack.payload.ok === true && ack.payload.code === 'OK', 'ack 回显 seq 且 OK')
		assert(ack.payload.state.on === true, 'ack 携带新状态 on=true')
		const upd = await recv(scb, 'device_state_update')
		assert(upd.payload.device_id === 'living_room_light' && upd.payload.state.on === true, '广播灯状态')
		assert(upd.payload.source === 'scb', 'source=scb')
		assert(upd.payload.trigger?.cmd_id === 'CMD_01' && upd.payload.trigger?.cmd_seq === 2, 'trigger 携带指令溯源')
		assert(upd.payload.update_id === 1, 'update_id=1')
	})) && ok

	ok = (await step('3s 冷却窗口：同 device+cmd 重复触发 → command_ack ok=false / COOLDOWN', async () => {
		send(scb, 'device_command', 3, {
			cmd_id: 'CMD_01',
			device_id: 'living_room_light',
			action: 'toggle',
			confidence: 0.9,
		})
		const ack = await recv(scb, 'command_ack')
		assert(ack.payload.ack_seq === 3 && ack.payload.ok === false && ack.payload.code === 'COOLDOWN', 'COOLDOWN 拒绝')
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
		assert(snap.payload.devices.length === 7, '7 台设备')
		assert(snap.payload.devices.find((d: AnyMsg) => d.device_id === 'living_room_light').on === true, '灯为最新状态 on=true')
	})) && ok

	ok = (await step('HTTP /api/health 与 /api/state 调试接口', async () => {
		await hardware.start()
		const health = await (await fetch(`http://127.0.0.1:${port}/api/health`)).json() as AnyMsg
		assert(health.ok === true && health.transport === 'stub' && health.hardware_connected === true, 'health 反映 stub 已就绪')
		const state = await (await fetch(`http://127.0.0.1:${port}/api/state`)).json() as AnyMsg
		assert(state.devices.length === 7 && state.update_id === 1, 'state 快照与 update_id 一致')
	})) && ok

	ok = (await step('stub 传输层收到灯派发流水（状态机 → 硬件抽象接线正确）', async () => {
		assert(hardware.transportName === 'stub', '当前装配为 stub')
		const applied = (hardware as unknown as { applied: HardwareDesiredState[] }).applied
		assert(applied.some((d) => d.deviceId === 'living_room_light' && d.action === 'toggle'), 'applied 含 CMD_01 灯派发')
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

	ok = (await step('全量 resync：7 台设备 → 5 条 RPC 帧（4 类方法，未映射设备跳过）', async () => {
		for (const state of initialDevices) {
			await transport.applyDesiredState(desired(state.device_id, state))
		}
		await waitFor(() => mock.lines.length >= 5)
		assert(mock.lines.length === 5, `恰好 5 帧（实际 ${mock.lines.length}）：bedroom_light/ac/tv 无硬件跳过`)
		const frames = parseFrames(mock.lines)
		assert(frames[0]!.cmd === 'light' && JSON.stringify(frames[0]!.args) === JSON.stringify({ r: 0, g: 0, b: 0 }), '初始关灯 → light(0,0,0)')
		assert(frames[1]!.cmd === 'curtainState' && frames[1]!.args.s === false, '窗帘闭合 → curtainState(false)')
		assert(frames[2]!.cmd === 'doorState' && frames[2]!.args.s === false, '门锁 locked=true → doorState(false)（0° 闭合）')
		assert(frames[3]!.cmd === 'lightloop' && frames[3]!.args.s === false, '紧急未激活 → lightloop(false)')
		assert(frames[4]!.cmd === 'light', 'emergency 解除自动补主灯恢复帧')
		assert(mock.lines.every((l) => l.endsWith('}') && !l.endsWith('\n')), 'mock 按 \\n 分帧收到完整单行')
	})) && ok

	ok = (await step('开灯（亮度 80 / 色温 4000K）→ light 帧 RGB 分量均为 0–255 整数且非零', async () => {
		mock.lines.length = 0
		const lightOn: LightState = {
			device_type: 'light',
			device_id: 'living_room_light',
			on: true,
			brightness: 80,
			color_temp: 4000,
		}
		await transport.applyDesiredState(desired('living_room_light', lightOn, 'toggle', 'CMD_01'))
		await waitFor(() => mock.lines.length === 1)
		const [frame] = parseFrames(mock.lines)
		assert(frame!.cmd === 'light', 'cmd=light')
		const { r, g, b } = frame!.args as { r: number; g: number; b: number }
		for (const v of [r, g, b]) assert(Number.isInteger(v) && v >= 0 && v <= 255, `RGB 合法分量: ${v}`)
		assert(r + g + b > 0, '开灯 RGB 非零')
	})) && ok

	ok = (await step('门锁/窗帘/紧急指令映射布尔语义正确', async () => {
		mock.lines.length = 0
		await transport.applyDesiredState(desired('door_lock', { ...stateOf('door_lock'), locked: false } as DeviceState, 'toggle', 'CMD_08'))
		await transport.applyDesiredState(desired('living_room_curtain', { ...stateOf('living_room_curtain'), position: 100 } as DeviceState, 'toggle', 'CMD_02'))
		const emergencyOn: EmergencyState = { device_type: 'emergency', device_id: 'emergency', active: true, triggered_at: Date.now() }
		await transport.applyDesiredState(desired('emergency', emergencyOn, 'emergency', 'CMD_06'))
		await waitFor(() => mock.lines.length === 3)
		const frames = parseFrames(mock.lines)
		assert(frames[0]!.cmd === 'doorState' && frames[0]!.args.s === true, '解锁 → doorState(true)（90° 开门）')
		assert(frames[1]!.cmd === 'curtainState' && frames[1]!.args.s === true, '窗帘打开 → curtainState(true)')
		assert(frames[2]!.cmd === 'lightloop' && frames[2]!.args.s === true, '紧急激活 → lightloop(true)')
	})) && ok

	ok = (await step('emergency 解除 → lightloop(false) 后紧跟主灯恢复帧（循环期间 light 被固件忽略）', async () => {
		mock.lines.length = 0
		const emergencyOff: EmergencyState = { device_type: 'emergency', device_id: 'emergency', active: false, triggered_at: null }
		await transport.applyDesiredState(desired('emergency', emergencyOff, 'emergency_reset', null))
		await waitFor(() => mock.lines.length === 2)
		const frames = parseFrames(mock.lines)
		assert(frames[0]!.cmd === 'lightloop' && frames[0]!.args.s === false, '先关 lightloop')
		assert(frames[1]!.cmd === 'light', '再补 light 恢复主灯')
	})) && ok

	ok = (await step('无硬件映射设备（tv）派发不产生任何帧', async () => {
		mock.lines.length = 0
		await transport.applyDesiredState(desired('tv', { ...stateOf('tv'), on: true } as DeviceState, 'toggle', 'CMD_05'))
		await sleep(100)
		assert(mock.lines.length === 0, 'tv 无帧')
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
