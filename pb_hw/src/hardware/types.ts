/**
 * 真实硬件传输层抽象。
 *
 * PB-HW 的数据流：
 *   SCB —WS→ DeviceAuthority（状态权威，状态机 + 冷却）→ HardwareTransport → 真实硬件
 *   真实硬件 → HardwareTransport 上报 → DeviceAuthority 收敛 → WS 广播回 SCB
 *
 * 硬件通信协议文档到位前，业务层（index.ts / DeviceAuthority）只依赖本接口，
 * 不感知具体链路（串口 / TCP / BLE / MQTT …）。新协议落地时新增一个实现类并在
 * config.HARDWARE_TRANSPORT 切换即可，WS 协议层与状态权威代码无需改动。
 */
import type { Action, CommandId, DeviceId, DeviceState } from '../protocol'

/** 下行到硬件的一次期望状态派发（状态机已完成迁移，传输层负责把结果送达设备） */
export interface HardwareDesiredState {
	deviceId: DeviceId
	/** 触发本次派发的指令动作；全量 resync 等无指令上下文的场景为 null */
	action: Action | null
	/** 触发本次派发的 SSVEP 指令编码（手动/硬件上报/resync 来源时为空） */
	cmdId: CommandId | null
	/** 迁移后的完整期望设备状态 */
	state: DeviceState
	/** 派发时刻 epoch ms */
	ts: number
}

/** 硬件主动上报的设备状态（字段补丁语义，由权威层做存在性与约束校验后收敛） */
export interface HardwareStateReport {
	deviceId: string
	patch: Record<string, unknown>
	/** 硬件侧上报时刻 epoch ms（无时钟则由传输层填充接收时刻） */
	reportedAt: number
}

/** 硬件链路连接状态变化回调 */
export type ConnectionChangeHandler = (connected: boolean) => void

/** 硬件状态上报回调 */
export type ReportHandler = (report: HardwareStateReport) => void

export interface HardwareTransport {
	/** 实现标识（stub / 未来的 serial、tcp、ble、mqtt …） */
	readonly transportName: string
	/** 链路是否在线（stub 在 start 后恒为 true） */
	isConnected(): boolean
	/** 建立链路、分配资源（幂等） */
	start(): Promise<void>
	/** 关闭链路、释放资源（幂等） */
	stop(): Promise<void>
	/**
	 * 把权威层算出的期望状态派发给真实设备。
	 * 约定：传输层内部消化链路异常并记日志，不向权威层抛异常，
	 * 避免硬件侧故障反向打断 SCB 指令受理与状态广播。
	 */
	applyDesiredState(desired: HardwareDesiredState): Promise<void>
	/** 注册设备上报回调（真实实现收到设备帧时触发；stub 永不触发） */
	onReport(handler: ReportHandler): void
	/** 注册链路连接状态回调 */
	onConnectionChange(handler: ConnectionChangeHandler): void
}
