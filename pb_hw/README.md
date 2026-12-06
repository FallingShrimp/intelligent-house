# PB-HW

PB-HW exposes the SCB peer WebSocket protocol used by `pb` at `/ws/peer`, plus
`/api/state` and `/api/health`. It owns the seven-device state snapshot and
dispatches accepted state changes through `HardwareTransport`.

## Hardware boundary

`src/hardware/types.ts` defines the adapter contract for startup/shutdown,
desired-state commands, connection status, and device reports. The default
`stub` adapter performs no device I/O and only logs dispatched states. The
device-specific wire protocol is intentionally not implemented yet. Once
provided, implement `HardwareTransport` and register it in
`src/index.ts:createHardwareTransport`.

## Run

Requires Bun. From this directory, install the declared dependencies, then run
`bun run dev` or `bun run start`. The default port is `3100` (override with
`PORT`); `PB_ID` and `HARDWARE_TRANSPORT` can also be set through the environment.

`bun run smoke` exercises the SCB handshake, command acknowledgement, state
broadcast, and snapshot request against the local server.
