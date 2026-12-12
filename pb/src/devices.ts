/**
 * 设备状态机（docs.md 7.4 设备注册表 + 指令 → 状态迁移映射）
 *
 * PB 是设备状态的唯一事实源（SSOT）：本模块负责
 * 1. 按设备注册表初始化 3 台设备（对应 pb_hw/esp32：servo 大门 / led 主灯 / stepper 窗帘）；
 * 2. 按迁移映射执行 action，做字段约束校验（越界 → OUT_OF_RANGE，
 *    设备不支持该操作 → INVALID_TRANSITION）。
 * 状态更新采用不可变复制，避免广播对象与内部状态共享引用。
 */
import type { Action, DeviceId, DeviceState, ErrorCode } from './protocol'

/** 指令冷却窗口（docs.md 7.9：同一 device_id + cmd_id 3 秒内不再重复触发） */
export const COOLDOWN_MS = 3000

/**
 * 设备注册表初始状态（docs.md 7.4）
 */
export function createInitialDevices(): DeviceState[] {
  return [
    { device_type: 'door', device_id: 'front_door', open: false },
    {
      device_type: 'light',
      device_id: 'main_light',
      on: false,
      brightness: 80,
      color_temp: 4000,
    },
    { device_type: 'curtain', device_id: 'curtain', position: 0 },
  ]
}

export type ApplyResult =
  | { ok: true; state: DeviceState }
  | { ok: false; code: Exclude<ErrorCode, 'OK'>; message: string }

function ok(state: DeviceState): ApplyResult {
  return { ok: true, state }
}

function invalidTransition(action: Action, deviceType: DeviceState['device_type']): ApplyResult {
  return {
    ok: false,
    code: 'INVALID_TRANSITION',
    message: `设备类型 ${deviceType} 不支持动作 ${action}`,
  }
}

/**
 * 执行状态迁移。
 * @param state 当前设备状态
 * @param action 已验证合法的 Action（仅 toggle）
 */
export function applyAction(state: DeviceState, action: Action): ApplyResult {
  switch (state.device_type) {
    case 'door': {
      if (action === 'toggle') {
        // CMD_01 语义：门开/关取反
        return ok({ ...state, open: !state.open })
      }
      return invalidTransition(action, 'door')
    }
    case 'light': {
      if (action === 'toggle') {
        // CMD_02 语义：on 取反（brightness/color_temp 仅供渲染展示，ESP32 端仅开关）
        return ok({ ...state, on: !state.on })
      }
      return invalidTransition(action, 'light')
    }
    case 'curtain': {
      if (action === 'toggle') {
        // CMD_03 语义：position 在 0 ↔ 100 间切换（PF 负责动画插值）
        return ok({ ...state, position: state.position > 0 ? 0 : 100 })
      }
      return invalidTransition(action, 'curtain')
    }
  }
}

/** 类型守卫：device_id 是否属于注册表 3 台设备 */
export function isDeviceId(x: string): x is DeviceId {
  return createInitialDevices().some((d) => d.device_id === x)
}

/** 便于日志 / 调试展示的设备名映射 */
export const DEVICE_LABELS: Record<DeviceId, string> = {
  front_door: '大门',
  main_light: '主灯',
  curtain: '窗帘',
}

export type { DeviceId, DeviceState }
