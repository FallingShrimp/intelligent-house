/**
 * ESP32 真实硬件 TCP 传输层。
 *
 * 与 pb_hw/esp32/core/client.py 的 RpcClient 调用语义保持一致：
 * TCP 长连接 + 逐行 JSON 帧（{"cmd","args"}\n），单向调用、不等应答。
 * 相比示例客户端补齐了服务化运行所需的工程能力：
 * - 自动重连：连接失败 / 链路断开按 1s→2s→5s→10s 指数退避，进程内永不放弃
 * - 写队列：离线期间帧入有界队列（上限 128，溢出丢最旧并告警），drain 后续传
 * - 读循环：兼容固件 server.py「有返回值才回写一行 JSON」的未来扩展，坏帧只记日志
 * - 告警恢复：emergency 解除时固件 lightloop 关闭后灯停留循环末色，自动补一帧最近主灯状态
 * - 异常内消：链路故障不向上抛，不打断 SCB 指令受理与状态广播（HardwareTransport 契约）
 *
 * 重连后的状态收敛由 index.ts 监听 onConnectionChange(true) 触发全量 resync 完成，
 * 本类不反向依赖 DeviceAuthority，保持「权威层 → 传输层」的单向依赖。
 */
import type { Logger } from 'pino'
import { mapStateToRpc } from './device_mapping'
import { encodeRpcFrame, type FirmwareRpcCall } from './rpc_frames'
import type {
	ConnectionChangeHandler,
	HardwareDesiredState,
	HardwareStateReport,
	HardwareTransport,
	ReportHandler,
} from './types'

/** 重连退避序列（ms），取到末档后恒定 10s */
const RECONNECT_DELAYS_MS = [1000, 2000, 5000, 10000]

/** 离线写队列上限：超出丢弃最旧帧，防止硬件长时间离线时内存膨胀 */
const WRITE_QUEUE_MAX = 128

export class TcpHardwareTransport implements HardwareTransport {
	readonly transportName = 'tcp'

	private socket: Bun.Socket | null = null
	private running = false
	private connected = false
	private reconnectAttempts = 0
	private reconnectTimer: ReturnType<typeof setTimeout> | null = null
	private readonly writeQueue: Uint8Array[] = []
	private rxBuffer = ''
	private reportHandler: ReportHandler | null = null
	private connectionHandler: ConnectionChangeHandler | null = null

	/** 最近一次主灯 light 帧：emergency 解除后补帧恢复灯光 */
	private lastLightFrame: FirmwareRpcCall = { cmd: 'light', args: { r: 0, g: 0, b: 0 } }

	constructor(
		private readonly logger: Logger,
		private readonly hostname: string,
		private readonly port: number,
	) {}

	isConnected(): boolean {
		return this.connected
	}

	async start(): Promise<void> {
		if (this.running) return
		this.running = true
		this.logger.info({ transport: this.transportName, host: this.hostname, port: this.port }, '启动硬件 TCP 链路')
		this.connect()
	}

	async stop(): Promise<void> {
		if (!this.running) return
		this.running = false
		if (this.reconnectTimer !== null) {
			clearTimeout(this.reconnectTimer)
			this.reconnectTimer = null
		}
		try {
			this.socket?.end()
		} catch (err) {
			this.logger.warn({ err: String(err) }, '关闭硬件 TCP socket 异常')
		}
		this.socket = null
		if (this.connected) {
			this.connected = false
			this.connectionHandler?.(false)
		}
		this.logger.info({ transport: this.transportName }, '硬件 TCP 链路已停止')
	}

	async applyDesiredState(desired: HardwareDesiredState): Promise<void> {
		const frames = mapStateToRpc(desired.deviceId, desired.state)
		if (frames.length === 0) {
			this.logger.debug(
				{ device_id: desired.deviceId },
				'设备无固件执行器映射，跳过硬件派发（权威状态仍由 PB-HW 维护）',
			)
			return
		}
		for (const frame of frames) {
			if (frame.cmd === 'light') this.lastLightFrame = frame
			this.enqueue(frame)
		}
		// emergency 解除：先关 lightloop 再重发主灯，否则 light 调用被固件忽略
		if (desired.deviceId === 'emergency' && desired.state.device_type === 'emergency' && !desired.state.active) {
			this.enqueue(this.lastLightFrame)
		}
		this.logger.info(
			{
				device_id: desired.deviceId,
				action: desired.action,
				cmd_id: desired.cmdId,
				frames: frames.map((f) => f.cmd),
				online: this.connected,
			},
			'期望状态已组帧派发硬件',
		)
	}

	onReport(handler: ReportHandler): void {
		this.reportHandler = handler
	}

	onConnectionChange(handler: ConnectionChangeHandler): void {
		this.connectionHandler = handler
	}

	// ---------- 连接管理 ----------

	private connect(): void {
		if (!this.running) return
		Bun.connect({
			hostname: this.hostname,
			port: this.port,
			socket: {
				open: (socket) => this.handleOpen(socket),
				data: (_socket, data) => this.handleData(data),
				close: () => this.handleClose(),
				error: (_socket, err) => this.handleError(err),
				drain: () => this.flushQueue(),
			},
		}).catch((err: unknown) => {
			this.logger.warn({ host: this.hostname, port: this.port, err: String(err) }, '硬件 TCP 连接失败，安排重连')
			this.socket = null
			this.scheduleReconnect()
		})
	}

	private handleOpen(socket: Bun.Socket): void {
		this.socket = socket
		this.connected = true
		this.reconnectAttempts = 0
		this.logger.info({ host: this.hostname, port: this.port }, '硬件 TCP 已连接')
		this.connectionHandler?.(true)
		this.flushQueue()
	}

	private handleClose(): void {
		if (!this.connected && this.socket === null) return
		this.socket = null
		if (this.connected) {
			this.connected = false
			this.logger.warn('硬件 TCP 链路断开')
			this.connectionHandler?.(false)
		}
		this.scheduleReconnect()
	}

	private handleError(err: Error): void {
		this.logger.warn({ err: String(err) }, '硬件 TCP socket 错误（close 回调将统一安排重连）')
	}

	private scheduleReconnect(): void {
		if (!this.running || this.reconnectTimer !== null) return
		const delay = RECONNECT_DELAYS_MS[Math.min(this.reconnectAttempts, RECONNECT_DELAYS_MS.length - 1)]
		this.reconnectAttempts += 1
		this.reconnectTimer = setTimeout(() => {
			this.reconnectTimer = null
			this.connect()
		}, delay)
	}

	// ---------- 写路径 ----------

	private enqueue(frame: FirmwareRpcCall): void {
		if (this.writeQueue.length >= WRITE_QUEUE_MAX) {
			const dropped = this.writeQueue.shift()
			this.logger.warn({ queue_size: this.writeQueue.length, dropped: dropped?.length ?? 0 }, '硬件写队列已满，丢弃最旧帧')
		}
		this.writeQueue.push(Buffer.from(encodeRpcFrame(frame), 'utf8'))
		this.flushQueue()
	}

	/** 尽可能排空队列；socket 缓冲吃不下时保留剩余字节，等 drain 回调续传 */
	private flushQueue(): void {
		const socket = this.socket
		if (!socket || !this.connected) return
		while (this.writeQueue.length > 0) {
			const head = this.writeQueue[0]!
			const written = socket.write(head)
			if (written < head.byteLength) {
				this.writeQueue[0] = head.subarray(written)
				return
			}
			this.writeQueue.shift()
		}
	}

	// ---------- 读路径（固件当前无回帧；为未来有返回值 RPC 与设备上报预留） ----------

	private handleData(data: Uint8Array): void {
		this.rxBuffer += Buffer.from(data).toString('utf8')
		let newlineIndex = this.rxBuffer.indexOf('\n')
		while (newlineIndex >= 0) {
			const line = this.rxBuffer.slice(0, newlineIndex).trim()
			this.rxBuffer = this.rxBuffer.slice(newlineIndex + 1)
			if (line.length > 0) this.handleLine(line)
			newlineIndex = this.rxBuffer.indexOf('\n')
		}
	}

	private handleLine(line: string): void {
		try {
			const parsed = JSON.parse(line) as unknown
			this.logger.debug({ frame: parsed }, '收到固件回帧（当前固件 RPC 无返回值，仅记录）')
			// 未来固件若支持主动上报，在此解析为 HardwareStateReport 并转交 reportHandler
			const report = this.tryParseReport(parsed)
			if (report) this.reportHandler?.(report)
		} catch (err) {
			this.logger.warn({ line, err: String(err) }, '固件回帧 JSON 解析失败，丢弃该行')
		}
	}

	/** 上报解析预留：当前固件协议未定义主动上报，任何帧都不构成 HardwareStateReport */
	private tryParseReport(_parsed: unknown): HardwareStateReport | null {
		return null
	}
}
