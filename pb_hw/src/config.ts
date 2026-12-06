/**
 * PB-HW 配置模块：运行参数以模块变量声明，环境变量可覆盖。
 *
 * 与 pb/ 的差异：
 * - 默认端口 3100（pb/ 占用 3000），两个服务可同机并行，SCB 按需切换 peer_url
 * - 下游不是 pf/ 网页端而是真实硬件，硬件接入方式由 HARDWARE_TRANSPORT 选择，
 *   当前仅内置 stub 日志桩，待硬件通信协议文档到位后新增实现并在此切换
 */

/** WebSocket 监听端口（/ws/peer、/api/state、/api/config-update） */
export const PORT = Number(process.env.PORT ?? 3100)

/** 本机 PB-HW 身份标签（welcome.pb_id / 日志） */
export const PB_ID = process.env.PB_ID ?? `pb-hw-${crypto.randomUUID().slice(0, 8)}`

/** 硬件传输层实现标识：stub = 日志桩占位（协议文档到位前的默认值） */
export const HARDWARE_TRANSPORT = process.env.HARDWARE_TRANSPORT ?? 'stub'
