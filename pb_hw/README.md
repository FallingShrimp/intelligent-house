# PB-HW

PB-HW exposes the SCB peer WebSocket protocol used by `pb` at `/ws/peer`, plus
`/api/state` and `/api/health`. It owns the seven-device state snapshot and
dispatches accepted state changes through `HardwareTransport`.

## Hardware boundary

`src/hardware/types.ts` defines the adapter contract for startup/shutdown,
desired-state commands, connection status, and device reports. Two adapters are
built in, selected by `HARDWARE_TRANSPORT`:

- `tcp` (default) — real ESP32 link. `src/hardware/tcp_transport.ts` mirrors the
  RPC connection style of `esp32/core/client.py`: a TCP connection to the board
  with newline-delimited JSON frames `{"cmd", "args"}`. Frame types live in
  `src/hardware/rpc_frames.ts` (matches `esp32/core/rpc.py`), and
  `src/hardware/device_mapping.ts` maps the seven PB devices onto the four
  firmware RPCs (`light`, `lightloop`, `doorState`, `curtainState`); devices
  without firmware actuators are logged and skipped. On (re)connect the adapter
  receives a full state resync; while offline, frames queue (bounded) and
  reconnects follow an exponential backoff.
- `stub` — no device I/O, logs dispatched states (CI / no-hardware debugging).

Default ESP32 endpoint: `192.168.43.251:25565` (matches `esp32/core/client.py`);
override with `HARDWARE_HOST` / `HARDWARE_PORT`.

## Run

Requires Bun. From this directory, install the declared dependencies, then run
`bun run dev` or `bun run start`. The default port is `3100` (override with
`PORT`); `PB_ID`, `HARDWARE_TRANSPORT`, `HARDWARE_HOST`, and `HARDWARE_PORT`
can also be set through the environment.

`bun run smoke` covers both layers: SCB WebSocket protocol compatibility
(handshake, command ack, broadcast, cooldown, snapshot) against the stub
adapter, and RPC framing, device mapping, emergency-recovery re-light, and
automatic reconnect against a mock firmware TCP server.
