/** PB-HW：与 SCB 使用 PB 的 /ws/peer 协议，状态变更经抽象硬件传输层派发。 */
import { Elysia } from 'elysia'
import pino from 'pino'
import { HARDWARE_HOST, HARDWARE_PORT, HARDWARE_TRANSPORT, PB_ID, PORT } from './config'
import { DeviceAuthority } from './device_authority'
import type { StateChangeEvent } from './device_authority'
import { StubHardwareTransport } from './hardware/stub_transport'
import { TcpHardwareTransport } from './hardware/tcp_transport'
import type { HardwareDesiredState, HardwareTransport } from './hardware/types'
import {
	DecodeStatusPayloadSchema,
	DeviceCommandPayloadSchema,
	EnvelopeSchema,
	HeartbeatPayloadSchema,
	HelloPayloadSchema,
	PEER_PAYLOAD_SCHEMAS,
	PROTOCOL_VERSION,
	StateRequestPayloadSchema,
	zodSummary,
} from './protocol'
import type { ErrorCode, Role } from './protocol'

export const logger = pino({ level: process.env.LOG_LEVEL ?? 'info' })
export const authority = new DeviceAuthority()

/** 按配置注入 HardwareTransport：tcp 直连 ESP32（默认），stub 为无硬件联调/测试桩。 */
export function createHardwareTransport(name = HARDWARE_TRANSPORT): HardwareTransport {
	if (name === 'tcp') return new TcpHardwareTransport(logger, HARDWARE_HOST, HARDWARE_PORT)
	if (name === 'stub') return new StubHardwareTransport(logger)
	throw new Error(`未知硬件传输层 ${name}（可选：tcp / stub）`)
}

export const hardware = createHardwareTransport()
let clientCounter = 0

interface WSLike { id: string; send(data: string): unknown; close(): unknown }
interface Conn {
	ws: WSLike
	role: Role | null
	clientId: string | null
	helloed: boolean
	outSeq: number
}
const conns = new Map<string, Conn>()

function sendMessage(conn: Conn, type: string, payload: unknown): void {
	try {
		conn.ws.send(JSON.stringify({ v: PROTOCOL_VERSION, type, seq: ++conn.outSeq, ts: Date.now(), payload }))
	} catch (err) {
		logger.warn({ client_id: conn.clientId, type, err: String(err) }, '下行消息发送失败')
	}
}
function sendError(conn: Conn, code: ErrorCode, message: string, refSeq?: number): void {
	sendMessage(conn, 'error', { code, message, ...(refSeq === undefined ? {} : { ref_seq: refSeq }) })
}
function broadcastChange(event: StateChangeEvent): void {
	const source = event.origin === 'hardware' ? 'manual' : event.origin
	for (const conn of conns.values()) {
		if (conn.helloed && conn.role === 'scb') sendMessage(conn, 'device_state_update', {
			update_id: event.updateId, device_id: event.deviceId, state: event.state, source,
			...(event.trigger ? { trigger: event.trigger } : {}),
		})
	}
}
authority.onChange(broadcastChange)

function dispatchHardware(event: { deviceId: HardwareDesiredState['deviceId']; action?: HardwareDesiredState['action']; cmdId?: HardwareDesiredState['cmdId']; state: HardwareDesiredState['state'] }): void {
	void hardware
		.applyDesiredState({ deviceId: event.deviceId, action: event.action ?? null, cmdId: event.cmdId ?? null, state: event.state, ts: Date.now() })
		.catch((err) => logger.error({ device_id: event.deviceId, err: String(err) }, '硬件状态派发失败'))
}

/** 启动/重连 resync 时跳过窗帘：不自动复位窗帘位置，仅由指令驱动 */
const RESYNC_SKIP_DEVICES: ReadonlySet<string> = new Set(['curtain'])

/**
 * 硬件链路（重）连就绪后的全量 resync：把权威快照逐台重新派发，
 * 使离线期间丢失的指令 / 重启后的单片机收敛到 PB-HW 权威状态。
 * 窗帘跳过复位；无固件映射的设备由传输层自行跳过，不影响 WS 侧状态语义。
 */
function resyncHardware(): void {
	const snapshot = authority.snapshot()
	const targets = snapshot.devices.filter((state) => !RESYNC_SKIP_DEVICES.has(state.device_id))
	for (const state of targets) {
		void hardware
			.applyDesiredState({ deviceId: state.device_id, action: null, cmdId: null, state, ts: Date.now() })
			.catch((err) => logger.error({ device_id: state.device_id, err: String(err) }, '硬件 resync 派发失败'))
	}
	logger.info({ devices: targets.length, transport: hardware.transportName }, '硬件链路就绪，全量状态 resync（跳过窗帘）')
}

function handleMessage(conn: Conn, raw: unknown): void {
	let parsed: unknown
	if (typeof raw === 'string') {
		try { parsed = JSON.parse(raw) } catch { sendError(conn, 'INVALID_FORMAT', 'JSON 解析失败（单帧须为单条 JSON 消息）'); return }
	} else if (raw !== null && typeof raw === 'object') parsed = raw
	else { sendError(conn, 'INVALID_FORMAT', `不支持的帧格式: ${typeof raw}`); return }
	const env = EnvelopeSchema.safeParse(parsed)
	if (!env.success) {
		const seq = (parsed as { seq?: unknown } | null)?.seq
		sendError(conn, 'INVALID_FORMAT', `消息信封校验失败: ${zodSummary(env.error)}`, typeof seq === 'number' ? seq : undefined)
		return
	}
	const { type, seq, payload } = env.data
	if (!(type in PEER_PAYLOAD_SCHEMAS)) { sendError(conn, 'UNKNOWN_TYPE', `未知或本通道不支持的消息 type: ${type}`, seq); return }
	if (!conn.helloed && type !== 'hello') { sendError(conn, 'INVALID_FORMAT', '须先发送 hello 完成注册', seq); return }
	switch (type) {
		case 'hello': {
			const p = HelloPayloadSchema.safeParse(payload)
			if (!p.success) { sendError(conn, 'INVALID_FORMAT', `hello payload 校验失败: ${zodSummary(p.error)}`, seq); return }
			if (p.data.role !== 'scb') { sendError(conn, 'INVALID_FORMAT', `PB-HW 仅接受 SCB 身份，收到 ${p.data.role}`, seq); conn.ws.close(); return }
			if (conn.helloed) { sendError(conn, 'INVALID_FORMAT', '重复发送 hello', seq); return }
			conn.role = p.data.role; conn.helloed = true; conn.clientId = `scb-${++clientCounter}`
			sendMessage(conn, 'welcome', { client_id: conn.clientId, server_ts: Date.now(), snapshot: authority.snapshot(), pb_id: PB_ID })
			logger.info({ client_id: conn.clientId, client_name: p.data.client_name, client_version: p.data.client_version }, 'SCB 注册完成')
			return
		}
		case 'state_request': {
			const p = StateRequestPayloadSchema.safeParse(payload)
			if (!p.success) { sendError(conn, 'INVALID_FORMAT', `state_request payload 校验失败: ${zodSummary(p.error)}`, seq); return }
			sendMessage(conn, 'state_snapshot', authority.snapshot()); return
		}
		case 'heartbeat': {
			const p = HeartbeatPayloadSchema.safeParse(payload)
			if (!p.success) { sendError(conn, 'INVALID_FORMAT', `heartbeat payload 校验失败: ${zodSummary(p.error)}`, seq); return }
			logger.debug({ client_id: conn.clientId, ...p.data }, 'SCB 心跳'); return
		}
		case 'decode_status': {
			const p = DecodeStatusPayloadSchema.safeParse(payload)
			if (!p.success) { sendError(conn, 'INVALID_FORMAT', `decode_status payload 校验失败: ${zodSummary(p.error)}`, seq); return }
			logger.info({ client_id: conn.clientId, ...p.data }, 'SCB 解码参数上报'); return
		}
		case 'device_command': {
			const p = DeviceCommandPayloadSchema.safeParse(payload)
			if (!p.success) { sendError(conn, 'INVALID_FORMAT', `device_command payload 校验失败: ${zodSummary(p.error)}`, seq); return }
			logger.info({ client_id: conn.clientId, ...p.data }, '收到 device_command')
			const outcome = authority.handleDeviceCommand(p.data, seq)
			if (outcome.kind === 'error') { sendError(conn, outcome.code, outcome.message, seq); return }
			if (!outcome.ok) { sendMessage(conn, 'command_ack', { ack_seq: seq, ok: false, code: outcome.code, message: outcome.message }); return }
			const state = outcome.state
			const event = { deviceId: state.device_id, state, action: p.data.action as HardwareDesiredState['action'], cmdId: p.data.cmd_id as HardwareDesiredState['cmdId'] }
			dispatchHardware(event)
			sendMessage(conn, 'command_ack', { ack_seq: seq, ok: true, code: 'OK', message: '', state })
			return
		}
	}
}

export const app = new Elysia()
	.get('/api/state', () => authority.snapshot())
	.get('/api/health', () => ({ ok: true, pb_id: PB_ID, transport: hardware.transportName, hardware_connected: hardware.isConnected() }))
	.ws('/ws/peer', {
		open(ws) { const conn: Conn = { ws: ws as unknown as WSLike, role: null, clientId: null, helloed: false, outSeq: 0 }; conns.set(ws.id, conn) },
		message(ws, message) { const conn = conns.get(ws.id); if (conn) handleMessage(conn, message) },
		close(ws) { const conn = conns.get(ws.id); if (conn) logger.info({ client_id: conn.clientId }, 'SCB 断开'); conns.delete(ws.id) },
	})

export async function start(): Promise<void> {
	hardware.onReport((report) => { if (!authority.applyHardwareReport(report)) logger.warn({ device_id: report.deviceId }, '忽略未知硬件上报设备') })
	hardware.onConnectionChange((connected) => {
		logger.info({ connected, transport: hardware.transportName }, '硬件链路状态变更')
		if (connected) resyncHardware()
	})
	await hardware.start()
	app.listen(PORT)
	logger.info({ port: PORT, pb_id: PB_ID, transport: hardware.transportName }, 'PB-HW 已启动')
}

if (import.meta.main) {
	await start()
	let stopping = false
	const stop = async () => { if (stopping) return; stopping = true; logger.info('PB-HW 正在关闭'); await hardware.stop(); app.stop(true); process.exit(0) }
	process.on('SIGINT', () => void stop())
	process.on('SIGTERM', () => void stop())
}
