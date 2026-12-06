import { app } from '../src/index'

type Msg = { v: number; type: string; seq: number; payload: any }
function assert(ok: unknown, message: string): asserts ok { if (!ok) throw new Error(message) }
function envelope(type: string, seq: number, payload: unknown) { return JSON.stringify({ v: 1, type, seq, ts: Date.now(), payload }) }

app.listen(0)
const port = app.server!.port
const socket = new WebSocket(`ws://127.0.0.1:${port}/ws/peer`)
const queue: Msg[] = []
const waiters: Array<{ type: string; resolve: (m: Msg) => void; reject: (e: Error) => void }> = []
socket.addEventListener('message', (event) => {
	const msg = JSON.parse(String(event.data)) as Msg
	const i = waiters.findIndex((w) => w.type === msg.type)
	if (i >= 0) waiters.splice(i, 1)[0].resolve(msg)
	else queue.push(msg)
})
function recv(type: string): Promise<Msg> {
	const i = queue.findIndex((m) => m.type === type)
	if (i >= 0) return Promise.resolve(queue.splice(i, 1)[0])
	return new Promise((resolve, reject) => {
		const waiter = { type, resolve, reject }
		waiters.push(waiter)
		setTimeout(() => { const at = waiters.indexOf(waiter); if (at >= 0) { waiters.splice(at, 1); reject(new Error(`等待 ${type} 超时`)) } }, 2500)
	})
}
async function main() {
	try {
		await new Promise<void>((resolve, reject) => { socket.addEventListener('open', () => resolve(), { once: true }); socket.addEventListener('error', () => reject(new Error('WebSocket 连接失败')), { once: true }) })
		socket.send(envelope('hello', 1, { role: 'scb', client_name: 'pb-hw-smoke', client_version: '0.1.0' }))
		const welcome = await recv('welcome')
		assert(welcome.payload.snapshot.devices.length === 7, 'welcome 必须包含 7 台设备快照')
		socket.send(envelope('device_command', 2, { cmd_id: 'CMD_01', device_id: 'living_room_light', action: 'toggle', confidence: 0.9 }))
		const [ack, update] = await Promise.all([recv('command_ack'), recv('device_state_update')])
		assert(ack.payload.ok && ack.payload.ack_seq === 2 && ack.payload.state.on, 'CMD_01 应确认并切换灯状态')
		assert(update.payload.source === 'scb' && update.payload.state.on, 'SCB 应收到设备状态广播')
		socket.send(envelope('state_request', 3, {}))
		const snapshot = await recv('state_snapshot')
		assert(snapshot.payload.update_id === 1 && snapshot.payload.devices.find((d: any) => d.device_id === 'living_room_light').on, '快照应反映变更')
		console.log('PB-HW smoke passed')
	} finally { socket.close(); app.stop(true) }
}
await main()
