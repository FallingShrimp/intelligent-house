/**
 * PB 配置模块：以模块变量方式声明运行参数，环境变量可覆盖（部署/联调灵活性）。
 *
 * PB 与 SCB 为对等体：PB_PEERS 声明所有可直连对端（PB 或 SCB 均可），
 * PB 同时常驻对端服务端 /ws/peer 供其它 PB/SCB 反向接入。
 */

/** WebSocket 监听端口（/ws/pf、/ws/peer、/api/state） */
export const PORT = Number(process.env.PORT ?? 3000)

/** 本机 PB 身份标签（组网去重 / 收敛 tie-break / 日志） */
export const PB_ID = process.env.PB_ID ?? `pb-${crypto.randomUUID().slice(0, 8)}`

/** 可直连对端（PB 或 SCB）URL 列表，逗号分隔 */
export const PB_PEERS: string[] = (process.env.PB_PEERS ?? '')
	.split(',')
	.map((s) => s.trim())
	.filter(Boolean)
