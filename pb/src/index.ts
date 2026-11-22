/**
 * 仿真状态层（PB）服务入口 —— ElysiaJS + Bun
 *
 * 职责（docs.md 第四章）：
 * - WebSocket 服务端：/ws/peer（PB↔SCB↔PB 对等体）与 /ws/pf（仿真渲染层）端点，
 *   对等体连接方向无关，行为差异仅由 hello 的身份标签（pb / scb）决定
 * - 组网：一个 PB 可接多个 PF/对端；PB_PEERS（src/config.ts）声明可直连对端并出站连接，
 *   设备状态变更以 origin 标记洪泛同步（去重防环），welcome 快照 tie-break 收敛
 * - 消息路由：对等体上行 hello/state_request/heartbeat/decode_status/device_command/peer_state_update；
 *   PF 上行 hello/state_request/ui_command
 * - 设备状态机：7 台设备、8 条 SSVEP 指令（CMD_01–CMD_08），PB 为状态唯一事实源
 * - 下行：welcome（client_id + 全量快照 + pb_id）、command_ack（仅指令发送方）、
 *   device_state_update（广播给 scb/pf 标签连接）、peer_state_update（pb 标签间洪泛）、
 *   state_snapshot、error（7.9 错误码表）
 * - 指令冷却：同一 device_id + cmd_id 3 秒，命中回 COOLDOWN；
 *   ui_command（手动控制 source=manual）不受冷却约束
 * - 附加：HTTP GET /api/state 返回当前快照（调试用）；SIGINT/SIGTERM 优雅关闭
 */
import { Elysia } from 'elysia'
import pino from 'pino'
import { PB_ID, PB_PEERS, PORT } from './config'
import {
	COMMAND_MAP,
	DecodeStatusPayloadSchema,
	DeviceCommandPayloadSchema,
	EnvelopeSchema,
	HeartbeatPayloadSchema,
	HelloPayloadSchema,
	PEER_PAYLOAD_SCHEMAS,
	PF_PAYLOAD_SCHEMAS,
	PeerStateUpdatePayloadSchema,
	PROTOCOL_VERSION,
	StateRequestPayloadSchema,
	UiCommandPayloadSchema,
	isAction,
	zodSummary,
} from './protocol'
import type {
	CommandAckPayload,
	CommandId,
	DeviceCommandPayload,
	DeviceId,
	DeviceState,
	DeviceStateUpdatePayload,
	AdminRestartingPayload,
	ErrorCode,
	ErrorPayload,
	HelloPayload,
	PeerStateUpdatePayload,
	Role,
	StateSnapshotPayload,
	TriggerInfo,
	UiCommandPayload,
} from './protocol'
import { AdminRestartPayloadSchema } from './protocol'
import { COOLDOWN_MS, applyAction, createInitialDevices } from './devices'

export const logger = pino({ level: process.env.LOG_LEVEL ?? 'info' })

// ---------- 全局状态（内存，PB 为 SSOT） ----------

const devices = new Map<string, DeviceState>(
	createInitialDevices().map((d) => [d.device_id, d]),
)
/** 设备状态广播 update_id：PB 全局单调递增 */
let updateId = 0
/** client_id 分配计数器 */
let clientCounter = 0
/** 指令冷却表：key = `${device_id}|${cmd_id}` → 上次受理时刻（epoch ms） */
const cooldowns = new Map<string, number>()

// ---------- 连接管理 ----------

/** PB 侧用到的 WebSocket 最小接口（与 ElysiaWS 结构兼容） */
interface WSLike {
	id: string
	send(data: string): unknown
	close(): unknown
}

interface Conn {
	ws: WSLike
	endpoint: 'pf' | 'peer' // 接入端点（/ws/pf 渲染通道 / /ws/peer 对等体通道）
	role: Role | 'peer' // hello 后确定：pf / scb / pb；握手前为 'peer'
	clientId: string | null // hello 通过后分配
	helloed: boolean
	outSeq: number // PB → 本连接的下行 seq，连接内单调递增
	acqConnected: boolean | null // SCB 心跳上报的 ND8 采集在线状态
}

const conns = new Map<string, Conn>() // key = ws.id

/** 组网去重表：origin_pb_id → 已受理的 origin_update_id 集合（防洪泛回环，有界防膨胀） */
const SEEN_MAX_PER_ORIGIN = 1024
const seenPeerUpdates = new Map<string, Set<number>>()
const seenPeerOrder = new Map<string, number[]>() // 淘汰序

/** 标记某 origin 的一条更新已受理；返回 false 表示此前已见过（重复/回环） */
function markPeerSeen(originPbId: string, originUpdateId: number): boolean {
	let set = seenPeerUpdates.get(originPbId)
	let order = seenPeerOrder.get(originPbId)
	if (!set || !order) {
		set = new Set()
		order = []
		seenPeerUpdates.set(originPbId, set)
		seenPeerOrder.set(originPbId, order)
	}
	if (set.has(originUpdateId)) return false
	set.add(originUpdateId)
	order.push(originUpdateId)
	while (order.length > SEEN_MAX_PER_ORIGIN) {
		const oldest = order.shift()!
		set.delete(oldest)
	}
	return true
}

// ---------- 下行发送 ----------

function sendMessage(conn: Conn, type: string, payload: unknown): void {
	const msg = { v: PROTOCOL_VERSION, type, seq: ++conn.outSeq, ts: Date.now(), payload }
	try {
		conn.ws.send(JSON.stringify(msg))
	} catch (err) {
		logger.warn({ client_id: conn.clientId, type, err: String(err) }, '下行消息发送失败')
	}
}

/** 协议级错误（7.9 错误码表），ref_seq 关联出错消息的 seq */
function sendError(conn: Conn, code: ErrorCode, message: string, refSeq?: number): void {
	const payload: ErrorPayload = { code, message }
	if (refSeq !== undefined) payload.ref_seq = refSeq
	sendMessage(conn, 'error', payload)
}

function snapshotPayload(): StateSnapshotPayload {
	return { update_id: updateId, server_ts: Date.now(), devices: [...devices.values()] }
}

/**
 * 状态变更广播：本机 update_id 全局递增，发给所有已完成握手的 PF 与 SCB 连接，
 * 并以 peer_state_update（携带 origin 标记）洪泛给所有已握手的 PB 对端。
 * trigger 仅在 SCB 指令触发时携带 { cmd_id, cmd_seq }；
 * origin 默认为本机，接收侧中转时保留原始 origin（见 handlePeerStateUpdate）。
 */
function broadcastDeviceStateUpdate(
	deviceId: DeviceId,
	state: DeviceState,
	source: 'scb' | 'manual',
	trigger?: TriggerInfo,
	origin?: { pbId: string; updateId: number },
	excludeConn?: Conn,
): void {
	updateId += 1
	const payload: DeviceStateUpdatePayload = {
		update_id: updateId,
		device_id: deviceId,
		state,
		source,
		trigger,
	}
	const org = origin ?? { pbId: PB_ID, updateId: updateId }
	// 本机已产生 / 已受理该 origin 的这条变更：记录去重，拦截对端回传的回环副本
	markPeerSeen(org.pbId, org.updateId)
	const peerPayload: PeerStateUpdatePayload = {
		origin_pb_id: org.pbId,
		origin_update_id: org.updateId,
		device_id: deviceId,
		state: state as unknown as Record<string, unknown>,
		source,
		trigger,
	}
	for (const conn of conns.values()) {
		if (!conn.helloed || conn === excludeConn) continue
		if (conn.role === 'pb') {
			sendMessage(conn, 'peer_state_update', peerPayload)
		} else {
			sendMessage(conn, 'device_state_update', payload)
		}
	}
	// 出站对端连接（不在 conns 表）：仅向 PB 标签对端洪泛，排除来源链路
	for (const link of peerLinks.values()) {
		if (link.pseudo === excludeConn || link.peerRole !== 'pb') continue
		const ws = link.ws
		if (!ws || ws.readyState !== WebSocket.OPEN) continue
		try {
			ws.send(JSON.stringify({ v: PROTOCOL_VERSION, type: 'peer_state_update', seq: ++link.seq, ts: Date.now(), payload: peerPayload }))
		} catch (err) {
			logger.warn({ url: link.url, err: String(err) }, 'peer_state_update 发送失败')
		}
	}
	logger.info(
		{ update_id: updateId, device_id: deviceId, source, origin: org, trigger: trigger ?? null },
		'设备状态变更广播',
	)
}

// ---------- 消息处理器 ----------

/**
 * hello 接入注册：按端点校验身份标签（pf 通道仅 pf；对等体通道 scb/pb，不匹配回 error 并断开）
 * → 分配 client_id → welcome（全量快照；对等体附 pb_id 供组网识别与收敛）
 */
function handleHello(conn: Conn, data: HelloPayload): void {
	const expected: Role[] = conn.endpoint === 'pf' ? ['pf'] : ['scb', 'pb']
	if (!expected.includes(data.role)) {
		logger.warn(
			{ endpoint: `/ws/${conn.endpoint}`, hello_role: data.role },
			'hello 身份标签与端点不匹配，回 error 并断开',
		)
		sendError(conn, 'INVALID_FORMAT', `hello.role=${data.role} 与端点 /ws/${conn.endpoint} 不匹配`)
		conn.ws.close()
		return
	}
	if (conn.helloed) {
		sendError(conn, 'INVALID_FORMAT', '重复发送 hello，连接已完成注册')
		return
	}
	conn.role = data.role
	conn.helloed = true
	conn.clientId = `${conn.role}-${++clientCounter}`

	sendMessage(conn, 'welcome', {
		client_id: conn.clientId,
		server_ts: Date.now(),
		snapshot: snapshotPayload(),
		...(conn.endpoint === 'peer' ? { pb_id: PB_ID } : {}),
	})
	logger.info(
		{
			client_id: conn.clientId,
			client_name: data.client_name,
			client_version: data.client_version,
		},
		'客户端注册完成',
	)
}

/**
 * SCB 核心上行：SSVEP 解码指令。
 * 流程：schema 校验 → 设备存在性（UNKNOWN_DEVICE）→ COMMAND_MAP 路由与一致性
 * → 冷却检查（同一 device_id+cmd_id 3s，命中回 COOLDOWN）→ 状态机迁移 → 广播 → command_ack
 */
function handleDeviceCommand(conn: Conn, seq: number, data: DeviceCommandPayload): void {
	logger.info(
		{
			client_id: conn.clientId,
			cmd_id: data.cmd_id,
			device_id: data.device_id,
			action: data.action,
			confidence: data.confidence,
			evidence: data.evidence ?? null,
		},
		'收到 device_command',
	)

	// 1) 设备存在性 → UNKNOWN_DEVICE（7.9 错误码表）
	if (!devices.has(data.device_id)) {
		logger.warn({ client_id: conn.clientId, device_id: data.device_id }, '指令目标设备不在注册表')
		sendError(conn, 'UNKNOWN_DEVICE', `device_id 不在注册表: ${data.device_id}`, seq)
		return
	}
	// 2) cmd_id → COMMAND_MAP 路由（docs.md 7.7）
	const mapped = COMMAND_MAP[data.cmd_id as CommandId]
	if (!mapped) {
		sendError(conn, 'INVALID_FORMAT', `未知 cmd_id: ${data.cmd_id}`, seq)
		return
	}
	// 3) cmd_id 与 payload 中 device_id/action 的一致性
	if (mapped.device_id !== data.device_id || mapped.action !== data.action) {
		sendError(
			conn,
			'INVALID_FORMAT',
			`cmd_id=${data.cmd_id} 应作用于 ${mapped.device_id}/${mapped.action}，与 payload 不一致`,
			seq,
		)
		return
	}
	// 4) 冷却检查（docs.md 7.9：同一指令触发后 3 秒内不再重复触发）
	const key = `${data.device_id}|${data.cmd_id}`
	const last = cooldowns.get(key)
	const now = Date.now()
	if (last !== undefined && now - last < COOLDOWN_MS) {
		const remainS = ((COOLDOWN_MS - (now - last)) / 1000).toFixed(1)
		sendMessage(conn, 'command_ack', {
			ack_seq: seq,
			ok: false,
			code: 'COOLDOWN',
			message: `指令冷却中（${remainS}s 后可重试）`,
		} satisfies CommandAckPayload)
		logger.info({ client_id: conn.clientId, key }, '指令命中冷却窗口，拒绝')
		return
	}
	// 5) 状态机迁移（docs.md 7.4 指令 → 状态迁移映射）
	const result = applyAction(devices.get(data.device_id)!, mapped.action, data.params?.step ?? 1)
	if (!result.ok) {
		sendMessage(conn, 'command_ack', {
			ack_seq: seq,
			ok: false,
			code: result.code,
			message: result.message,
		} satisfies CommandAckPayload)
		logger.warn({ client_id: conn.clientId, code: result.code, message: result.message }, '指令状态迁移被拒绝')
		return
	}
	// 6) 提交状态 → 全局广播（携带 trigger）→ 点对点 ack（回显 ack_seq + 新状态）
	devices.set(data.device_id, result.state)
	cooldowns.set(key, now)
	broadcastDeviceStateUpdate(data.device_id as DeviceId, result.state, 'scb', {
		cmd_id: data.cmd_id as CommandId,
		cmd_seq: seq,
	})
	sendMessage(conn, 'command_ack', {
		ack_seq: seq,
		ok: true,
		code: 'OK',
		message: '',
		state: result.state,
	} satisfies CommandAckPayload)
}

/**
 * PF 手动控制：语义与 device_command 一致，但不受冷却约束（docs.md 7.9 约定 4），
 * source='manual'，广播不携带 trigger（无 cmd_id）。
 */
function handleUiCommand(conn: Conn, seq: number, data: UiCommandPayload): void {
	logger.info(
		{ client_id: conn.clientId, device_id: data.device_id, action: data.action },
		'收到 ui_command（手动控制，不走冷却）',
	)
	if (!devices.has(data.device_id)) {
		sendError(conn, 'UNKNOWN_DEVICE', `device_id 不在注册表: ${data.device_id}`, seq)
		return
	}
	if (!isAction(data.action)) {
		sendError(conn, 'INVALID_FORMAT', `未知 action: ${data.action}`, seq)
		return
	}
	const result = applyAction(devices.get(data.device_id)!, data.action, data.params?.step ?? 1)
	if (!result.ok) {
		sendMessage(conn, 'command_ack', {
			ack_seq: seq,
			ok: false,
			code: result.code,
			message: result.message,
		} satisfies CommandAckPayload)
		logger.warn({ client_id: conn.clientId, code: result.code, message: result.message }, '手动指令状态迁移被拒绝')
		return
	}
	devices.set(data.device_id, result.state)
	broadcastDeviceStateUpdate(data.device_id as DeviceId, result.state, 'manual')
	sendMessage(conn, 'command_ack', {
		ack_seq: seq,
		ok: true,
		code: 'OK',
		message: '',
		state: result.state,
	} satisfies CommandAckPayload)
}

// ---------- 上行消息路由 ----------

/**
 * PB↔PB 组网：接收对端洪泛的设备状态变更。
 * - 去重：按 (origin_pb_id, origin_update_id) 丢弃重复/回环消息
 * - 受理：直接落设备表（状态已由 origin PB 状态机算好，不再走冷却/迁移校验）
 * - 中转：保留原始 origin 广播（本机客户端收到 device_state_update，
 *   其它对端收到 peer_state_update；广播函数自动向来源以外的所有对端洪泛，
 *   来源连接的回环由去重表兜底）
 */
function handlePeerStateUpdate(conn: Conn, data: PeerStateUpdatePayload): void {
	if (!markPeerSeen(data.origin_pb_id, data.origin_update_id)) {
		logger.debug(
			{ origin_pb_id: data.origin_pb_id, origin_update_id: data.origin_update_id },
			'peer_state_update 命中去重表，丢弃',
		)
		return
	}
	if (!devices.has(data.device_id)) {
		logger.warn({ device_id: data.device_id, origin_pb_id: data.origin_pb_id }, 'peer 更新的设备不在注册表，忽略')
		return
	}
	const state = data.state as unknown as DeviceState
	if (!state || (state as { device_id?: string }).device_id !== data.device_id) {
		logger.warn({ device_id: data.device_id, origin_pb_id: data.origin_pb_id }, 'peer 更新 state.device_id 不一致，忽略')
		return
	}
	logger.info(
		{ origin_pb_id: data.origin_pb_id, origin_update_id: data.origin_update_id, device_id: data.device_id },
		'受理对端 PB 状态同步',
	)
	devices.set(data.device_id, state)
	broadcastDeviceStateUpdate(
		data.device_id as DeviceId,
		state,
		data.source,
		data.trigger as TriggerInfo | undefined,
		{ pbId: data.origin_pb_id, updateId: data.origin_update_id },
		conn,
	)
}

function routeMessage(conn: Conn, raw: unknown): void {
	// 1) JSON 解析（单帧单消息）。
	//    Elysia 1.4 的 ws 会将 JSON 文本帧自动解析为对象传入，此处兼容 object / string 两种形态
	let parsed: unknown
	if (typeof raw === 'string') {
		try {
			parsed = JSON.parse(raw)
		} catch {
			sendError(conn, 'INVALID_FORMAT', 'JSON 解析失败（单帧须为单条 JSON 消息）')
			return
		}
	} else if (raw !== null && typeof raw === 'object') {
		parsed = raw
	} else {
		sendError(conn, 'INVALID_FORMAT', `不支持的帧格式: ${typeof raw}`)
		return
	}
	// 2) 统一信封校验（v/seq/ts 结构）
	const env = EnvelopeSchema.safeParse(parsed)
	if (!env.success) {
		const maybeSeq = (parsed as { seq?: unknown } | null)?.seq
		const refSeq = typeof maybeSeq === 'number' ? maybeSeq : undefined
		sendError(conn, 'INVALID_FORMAT', `消息信封校验失败: ${zodSummary(env.error)}`, refSeq)
		return
	}
	const { type, seq, payload } = env.data

	// 3) 通道归属：type 必须属于当前连接允许的上行集合（PF 渲染通道 / 对等体通道）
	const allowed = conn.role === 'pf' ? PF_PAYLOAD_SCHEMAS : PEER_PAYLOAD_SCHEMAS
	if (!(type in allowed)) {
		sendError(conn, 'UNKNOWN_TYPE', `未知或本通道不支持的消息 type: ${type}`, seq)
		return
	}
	// 4) 握手前置：未注册前仅接受 hello
	if (!conn.helloed && type !== 'hello') {
		sendError(conn, 'INVALID_FORMAT', '须先发送 hello 完成注册', seq)
		return
	}

	// 5) 按 type 分发（payload 逐类型 zod 校验，strict 对齐 Pydantic extra=forbid）
	switch (type) {
		case 'hello': {
			const p = HelloPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `hello payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			handleHello(conn, p.data)
			return
		}
		case 'heartbeat': {
			// 心跳：记录采集在线状态与解码频率（建议 5s 周期）
			const p = HeartbeatPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `heartbeat payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			conn.acqConnected = p.data.acq_connected
			logger.info(
				{ client_id: conn.clientId, acq_connected: p.data.acq_connected, decode_rate_hz: p.data.decode_rate_hz ?? null },
				'SCB 心跳',
			)
			return
		}
		case 'decode_status': {
			// 解码参数上报：仅记录日志（协议约定 PB 不参与解码参数路由）
			const p = DecodeStatusPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `decode_status payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			logger.info({ client_id: conn.clientId, ...p.data }, 'SCB 解码参数上报')
			return
		}
		case 'device_command': {
			const p = DeviceCommandPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `device_command payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			handleDeviceCommand(conn, seq, p.data)
			return
		}
		case 'state_request': {
			// 请求全量快照（payload 为空对象）
			const p = StateRequestPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `state_request payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			sendMessage(conn, 'state_snapshot', snapshotPayload())
			return
		}
		case 'ui_command': {
			const p = UiCommandPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `ui_command payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			handleUiCommand(conn, seq, p.data)
			return
		}
		case 'peer_state_update': {
			// 对等体组网：设备状态洪泛变更仅 pb 身份标签可发（SCB 无状态事实源资格）
			if (conn.role !== 'pb') {
				sendError(conn, 'INVALID_FORMAT', `身份标签 ${conn.role} 不可发送 peer_state_update（仅 PB 为状态事实源）`, seq)
				return
			}
			const p = PeerStateUpdatePayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `peer_state_update payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			handlePeerStateUpdate(conn, p.data)
			return
		}
		case 'admin_restart': {
			const p = AdminRestartPayloadSchema.safeParse(payload)
			if (!p.success) {
				sendError(conn, 'INVALID_FORMAT', `admin_restart payload 校验失败: ${zodSummary(p.error)}`, seq)
				return
			}
			handleAdminRestart(conn)
			return
		}
		default:
			sendError(conn, 'UNKNOWN_TYPE', `未知消息 type: ${type}`, seq)
	}
}

/**
 * 重启 PB（自接管）：广播 admin_restarting → 300ms 后 spawn 新 PB 进程
 * （携带 PB_TAKEOVER_PORT，新实例 listen 失败自动重试）→ 本进程退出。
 * 已知影响：设备状态机随进程重置回初始快照，SCB 重连后按其实际状态重新同步。
 */
let restarting = false
function handleAdminRestart(conn: Conn): void {
	if (restarting) return // 幂等：重启流程进行中忽略重复请求
	restarting = true
	logger.warn({ client_id: conn.clientId }, '收到 admin_restart：PB 自接管重启')
	const payload: AdminRestartingPayload = { delay_ms: 300 }
	for (const c of conns.values()) {
		if (!c.helloed) continue
		sendMessage(c, 'admin_restarting', payload)
	}
	setTimeout(() => {
		try {
			const child = Bun.spawn([process.execPath, 'src/index.ts'], {
				env: { ...process.env, PB_TAKEOVER_PORT: String(PORT) },
				stdio: ['ignore', 'inherit', 'inherit'],
			})
			logger.warn({ child_pid: child.pid, port: PORT }, '新 PB 进程已拉起，本进程退出')
		} catch (err) {
			logger.error({ err: String(err) }, 'PB 自接管重启：spawn 失败')
		}
		process.exit(0)
	}, 300)
}

// ---------- PB↔PB 组网：出站对端连接 ----------

/** 收敛 tie-break：对端快照「更新」（update_id 更大，或相等但 pb_id 字典序更大）时采纳 */
function adoptSnapshotIfNewer(peerPbId: string, snap: StateSnapshotPayload): void {
	const peerNewer =
		snap.update_id > updateId || (snap.update_id === updateId && peerPbId > PB_ID)
	if (!peerNewer) {
		logger.info({ self: PB_ID, peer: peerPbId, peer_update_id: snap.update_id, local_update_id: updateId }, '对端快照不比本机新，保留本机状态')
		return
	}
	devices.clear()
	for (const d of snap.devices) devices.set(d.device_id, d)
	updateId = Math.max(updateId, snap.update_id)
	// 本地客户端重同步：全量快照推送（PF/SCB 均可处理 state_snapshot）
	for (const conn of conns.values()) {
		if (conn.helloed && conn.role !== 'pb') sendMessage(conn, 'state_snapshot', snapshotPayload())
	}
	logger.warn({ self: PB_ID, peer: peerPbId, adopted_update_id: snap.update_id }, '采纳对端快照（组网收敛）')
}

interface PeerLink {
	url: string
	ws: WebSocket | null
	pseudo: Conn // 供 handlePeerStateUpdate 排除来源连接（不在 conns 表中）
	/** 对端身份标签：welcome 携带 pb_id → 'pb'（参与洪泛与收敛），否则 'scb' */
	peerRole: 'pb' | 'scb'
	seq: number
	reconnectTimer: ReturnType<typeof setTimeout> | null
	stopped: boolean
}

const peerLinks = new Map<string, PeerLink>()
let peerSocketCounter = 0

const PEER_RECONNECT_MS = 2000

function connectPeer(link: PeerLink): void {
	if (link.stopped) return
	logger.info({ self: PB_ID, url: link.url }, '连接对端...')
	let ws: WebSocket
	try {
		ws = new WebSocket(link.url)
	} catch (err) {
		logger.warn({ url: link.url, err: String(err) }, '对端连接创建失败')
		schedulePeerReconnect(link)
		return
	}
	link.ws = ws
	ws.onopen = () => {
		const msg = {
			v: PROTOCOL_VERSION,
			type: 'hello',
			seq: ++link.seq,
			ts: Date.now(),
			payload: { role: 'pb', client_name: 'pb', client_version: '0.1.0' },
		}
		ws.send(JSON.stringify(msg))
	}
	ws.onmessage = (ev) => {
		handlePeerMessage(link, String(ev.data))
	}
	ws.onclose = () => {
		if (link.ws === ws) link.ws = null
		schedulePeerReconnect(link)
	}
	ws.onerror = () => {
		// onclose 会随后触发，由其统一安排重连
	}
}

function schedulePeerReconnect(link: PeerLink): void {
	if (link.stopped || link.reconnectTimer !== null) return
	link.reconnectTimer = setTimeout(() => {
		link.reconnectTimer = null
		connectPeer(link)
	}, PEER_RECONNECT_MS)
}

/** 处理对端下行：welcome（收敛判定）/ peer_state_update（洪泛受理）/ error */
function handlePeerMessage(link: PeerLink, raw: string): void {
	let env: { type?: string; payload?: unknown }
	try {
		env = JSON.parse(raw) as { type?: string; payload?: unknown }
	} catch {
		logger.warn({ url: link.url }, '对端消息 JSON 解析失败，忽略')
		return
	}
	if (env.type === 'welcome') {
		const p = env.payload as { client_id?: string; pb_id?: string; snapshot?: StateSnapshotPayload } | undefined
		if (!p) {
			logger.warn({ url: link.url }, '对端 welcome 缺少 payload')
			return
		}
		link.pseudo.clientId = p.client_id ?? null
		if (p.pb_id && p.snapshot) {
			// PB 对端：参与状态洪泛与快照收敛
			link.peerRole = 'pb'
			logger.info({ self: PB_ID, peer_pb_id: p.pb_id, url: link.url }, '对端 PB 握手完成')
			adoptSnapshotIfNewer(p.pb_id, p.snapshot)
		} else {
			// SCB 对端：仅握手（无状态事实源，不参与洪泛）
			link.peerRole = 'scb'
			logger.info({ self: PB_ID, url: link.url }, '对端 SCB 握手完成')
		}
		return
	}
	if (env.type === 'peer_state_update') {
		const p = PeerStateUpdatePayloadSchema.safeParse(env.payload)
		if (!p.success) {
			logger.warn({ url: link.url, err: zodSummary(p.error) }, '对端 peer_state_update 校验失败，忽略')
			return
		}
		handlePeerStateUpdate(link.pseudo, p.data)
		return
	}
	if (env.type === 'error') {
		logger.warn({ url: link.url, payload: env.payload }, '对端回 error')
		return
	}
}

/** 启动出站对端连接（PB_PEERS），进程退出时停止重连并关闭 */
function startPeerLinks(): void {
	for (const url of PB_PEERS) {
		const link: PeerLink = {
			url,
			ws: null,
			pseudo: {
				ws: { id: `peer-out-${++peerSocketCounter}`, send: () => {}, close: () => {} },
				endpoint: 'peer',
				role: 'pb',
				clientId: null,
				helloed: true,
				outSeq: 0,
				acqConnected: null,
			},
			peerRole: 'scb', // welcome 后按 pb_id 修正
			seq: 0,
			reconnectTimer: null,
			stopped: false,
		}
		peerLinks.set(url, link)
		connectPeer(link)
	}
}

function stopPeerLinks(): void {
	for (const link of peerLinks.values()) {
		link.stopped = true
		if (link.reconnectTimer !== null) {
			clearTimeout(link.reconnectTimer)
			link.reconnectTimer = null
		}
		try {
			link.ws?.close()
		} catch {
			// 已关闭，忽略
		}
	}
	peerLinks.clear()
}

// ---------- Elysia 应用 ----------

export const app = new Elysia()
	// 调试接口：返回当前全量快照（与 StateSnapshotPayload 同构）
	.get('/api/state', () => snapshotPayload())
	// 对等体通道：PB/SCB 互为对等体，连接方向无关，身份由 hello 标签决定
	.ws('/ws/peer', {
		open(ws) {
			onOpen(ws as unknown as WSLike, 'peer')
		},
		message(ws, message) {
			onMessage(ws as unknown as WSLike, message)
		},
		close(ws) {
			onClose(ws as unknown as WSLike)
		},
	})
	// 渲染通道：PF 为瘦客户端，固定连接单个 PB
	.ws('/ws/pf', {
		open(ws) {
			onOpen(ws as unknown as WSLike, 'pf')
		},
		message(ws, message) {
			onMessage(ws as unknown as WSLike, message)
		},
		close(ws) {
			onClose(ws as unknown as WSLike)
		},
	})

function onOpen(ws: WSLike, endpoint: 'pf' | 'peer'): void {
	conns.set(ws.id, {
		ws,
		endpoint,
		role: 'peer',
		clientId: null,
		helloed: false,
		outSeq: 0,
		acqConnected: null,
	})
	logger.info({ endpoint: `/ws/${endpoint}`, ws_id: ws.id }, '连接建立，等待 hello')
}

function onMessage(ws: WSLike, message: unknown): void {
	const conn = conns.get(ws.id)
	if (!conn) return
	try {
		routeMessage(conn, message)
	} catch (err) {
		// 兜底：单条消息处理异常不拖垮连接，按 7.9 回 INTERNAL
		logger.error({ client_id: conn.clientId, err: String(err) }, '消息处理异常')
		sendError(conn, 'INTERNAL', '服务端内部错误')
	}
}

function onClose(ws: WSLike): void {
	const conn = conns.get(ws.id)
	conns.delete(ws.id)
	logger.info({ client_id: conn?.clientId ?? null, ws_id: ws.id }, '连接关闭')
}

// ---------- 启动与优雅关闭 ----------

if (import.meta.main) {
	// 显式绑定全网卡：局域网设备的 PF 客户端需要经内网 IP 访问 WS
	// 自接管重启（PB_TAKEOVER_PORT）：旧进程退出端口释放有延迟 → listen 失败重试（200ms × 60）
	const takeover = Boolean(process.env.PB_TAKEOVER_PORT)
	for (let attempt = 0; ; attempt++) {
		try {
			app.listen({ port: PORT, hostname: '0.0.0.0' })
			break
		} catch (err) {
			if (!takeover || attempt >= 60) throw err
			logger.warn({ port: PORT, attempt: attempt + 1, err: String(err) }, 'listen 失败（接管重启），200ms 后重试')
			await Bun.sleep(200)
		}
	}
	logger.info(
		{ port: app.server?.port, pb_id: PB_ID, peer: `/ws/peer`, pf: `/ws/pf`, peers: PB_PEERS, http: `/api/state` },
		'PB 仿真状态层已启动',
	)
	startPeerLinks()

	const shutdown = (signal: string) => {
		logger.info({ signal }, '收到退出信号，优雅关闭中')
		stopPeerLinks()
		for (const conn of conns.values()) {
			try {
				conn.ws.close()
			} catch {
				// 连接可能已关闭，忽略
			}
		}
		conns.clear()
		app.server?.stop(true)
		logger.info('PB 已停止')
		process.exit(0)
	}
	process.on('SIGINT', () => shutdown('SIGINT'))
	process.on('SIGTERM', () => shutdown('SIGTERM'))
}
