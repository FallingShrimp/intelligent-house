/**
 * PB-HW 配置模块：运行参数以模块变量声明，环境变量可覆盖。
 *
 * 与 pb/ 的差异：
 * - 默认端口 3100（pb/ 占用 3000），两个服务可同机并行，SCB 按需切换 peer_url
 * - 下游是真实 ESP32 硬件（TCP + 逐行 JSON RPC），由 HARDWARE_TRANSPORT 选择适配器：
 *   tcp  = 直连单片机（默认，对齐 esp32/core/client.py 的连接方式）
 *   stub = 日志桩，无硬件环境下的联调 / 冒烟测试用
 */

/** WebSocket 监听端口（/ws/peer、/api/state、/api/health） */
export const PORT = Number(process.env.PORT ?? 3100)

/** 本机 PB-HW 身份标签（welcome.pb_id / 日志） */
export const PB_ID = process.env.PB_ID ?? `pb-hw-${crypto.randomUUID().slice(0, 8)}`

/** 硬件传输层实现标识：tcp = 直连 ESP32（默认）；stub = 无 IO 日志桩 */
export const HARDWARE_TRANSPORT = process.env.HARDWARE_TRANSPORT ?? 'tcp'

/** ESP32 TCP 地址（默认值与 esp32/core/client.py 示例一致） */
export const HARDWARE_HOST = process.env.HARDWARE_HOST ?? '192.168.43.251'

/** ESP32 TCP 端口（固件 server.py 固定监听 25565） */
export const HARDWARE_PORT = Number(process.env.HARDWARE_PORT ?? 25565)
