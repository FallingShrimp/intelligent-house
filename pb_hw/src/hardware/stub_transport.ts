/**
 * 硬件传输层占位实现（stub）：不做任何真实 IO，仅记录日志与派发流水。
 *
 * 用途：
 * - 硬件通信协议文档到位前，让 PB-HW 的 SCB 通信、状态权威、指令受理全链路可联调；
 * - applied 流水保留最近的派发记录，供 smoke 测试断言“状态机 → 传输层”接线正确；
 * - 上报回调仅登记不触发：真实实现接入后，设备帧解析为 HardwareStateReport 再回调。
 *
 * 替换方式：新增实现 HardwareTransport 的类（如 SerialTransport），
 * 在 src/index.ts 按 config.HARDWARE_TRANSPORT 选择，本文件保留作测试桩。
 */
import type { Logger } from 'pino'
import type {
	ConnectionChangeHandler,
	HardwareDesiredState,
	HardwareStateReport,
	HardwareTransport,
	ReportHandler,
} from './types'

/** 内存中保留的派发流水上限（超出丢弃最旧记录，防无限增长） */
const APPLIED_HISTORY_MAX = 256

export class StubHardwareTransport implements HardwareTransport {
	readonly transportName = 'stub'

	private connected = false
	private reportHandler: ReportHandler | null = null
	private connectionHandler: ConnectionChangeHandler | null = null

	/** 最近派发给“硬件”的期望状态流水（测试 / 调试观测点） */
	readonly applied: HardwareDesiredState[] = []

	constructor(private readonly logger: Logger) {}

	isConnected(): boolean {
		return this.connected
	}

	async start(): Promise<void> {
		if (this.connected) return
		this.connected = true
		this.logger.warn(
			{ transport: this.transportName },
			'硬件传输层为 stub 占位：不连接真实设备，指令仅记录日志（等待硬件通信协议文档）',
		)
		this.connectionHandler?.(true)
	}

	async stop(): Promise<void> {
		if (!this.connected) return
		this.connected = false
		this.logger.info({ transport: this.transportName }, 'stub 硬件传输层已停止')
		this.connectionHandler?.(false)
	}

	async applyDesiredState(desired: HardwareDesiredState): Promise<void> {
		this.applied.push(desired)
		while (this.applied.length > APPLIED_HISTORY_MAX) {
			this.applied.shift()
		}
		this.logger.info(
			{
				transport: this.transportName,
				device_id: desired.deviceId,
				action: desired.action,
				cmd_id: desired.cmdId,
				state: desired.state,
			},
			'[stub] 期望状态派发（真实硬件链路待接入）',
		)
	}

	onReport(handler: ReportHandler): void {
		this.reportHandler = handler
	}

	onConnectionChange(handler: ConnectionChangeHandler): void {
		this.connectionHandler = handler
	}

	/** 测试 / 未来真实实现自测用：模拟一条硬件上报进入权威层（stub 正常运行时不调用） */
	emitTestReport(report: HardwareStateReport): void {
		this.reportHandler?.(report)
	}
}
