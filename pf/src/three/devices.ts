/**
 * 设备模型与状态动画：大门 / 主灯 / 窗帘（对应 pb_hw/esp32：servo / led / stepper）。
 *
 * 设计：buildDevices() 返回 DeviceRigs；PF 收到 device_state_update 后
 * 由 SceneManager.applyDeviceState() 调 apply(state, animate)，
 * 内部用 TweenSystem 启动过渡补间，动画由统一渲染循环驱动（update）。
 * 全部几何体为程序化生成，不加载外部模型文件。
 */
import * as THREE from 'three'
import type { DeviceState, LightState } from '../protocol/messages'
import { ROOM, WINDOW, type RoomRig } from './room'
import { TweenSystem } from './tween'

/** 主灯最大强度（candela；three r155+ 为物理光照单位） */
const MAX_LIGHT_INTENSITY = 90

/** 色温两端颜色：2700K 暖黄 ↔ 6500K 冷白（docs 3.2：Color.lerpColors 插值） */
const KELVIN_WARM = new THREE.Color(0xffb46b)
const KELVIN_COOL = new THREE.Color(0xeaf2ff)

const WHITE = new THREE.Color(0xffffff)

/** 2700–6500K 线性插值到颜色 */
function kelvinToColor(kelvin: number, out: THREE.Color): THREE.Color {
  const t = (kelvin - 2700) / (6500 - 2700)
  return out.lerpColors(KELVIN_WARM, KELVIN_COOL, Math.min(1, Math.max(0, t)))
}

export interface DeviceRigs {
  /** 应用设备状态（animate=false 时瞬时落位，用于全量快照首次同步） */
  apply(state: DeviceState, animate: boolean): void
  /** 每帧驱动：补间推进等 */
  update(dt: number, time: number): void
  /** 可交互对象（userData.interact 标签：door），供射线拾取 */
  interactables: THREE.Object3D[]
  dispose(): void
}

export function buildDevices(
  scene: THREE.Scene,
  room: RoomRig,
  tweens: TweenSystem,
): DeviceRigs {
  const disposables: Array<THREE.BufferGeometry | THREE.Material | THREE.Texture> = []
  const track = <T extends THREE.BufferGeometry | THREE.Material | THREE.Texture>(x: T): T => {
    disposables.push(x)
    return x
  }
  const mat = (params: THREE.MeshStandardMaterialParameters) => track(new THREE.MeshStandardMaterial(params))
  const box = (w: number, h: number, d: number, m: THREE.Material) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m)
    mesh.castShadow = true
    mesh.receiveShadow = true
    return mesh
  }

  // ============================================================
  // main_light：吸顶灯（灯座 + 半球灯罩 + PointLight）
  // ============================================================
  const { W, D, H } = ROOM
  const lampGroup = new THREE.Group()
  lampGroup.position.set(0, H, 0)
  const baseMat = mat({ color: 0xf0f0f0, roughness: 0.4, metalness: 0.3 })
  const lampBase = new THREE.Mesh(track(new THREE.CylinderGeometry(0.34, 0.36, 0.05, 32)), baseMat)
  lampBase.position.y = -0.025
  const shadeMat = mat({
    color: 0xfdfdf6,
    roughness: 0.6,
    emissive: 0xffffff,
    emissiveIntensity: 0.03,
  })
  // 下半球灯罩（θ 从 π/2 到 π）
  const shade = new THREE.Mesh(
    track(new THREE.SphereGeometry(0.28, 32, 16, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2)),
    shadeMat,
  )
  shade.position.y = -0.05
  lampGroup.add(lampBase, shade)
  scene.add(lampGroup)

  const point = new THREE.PointLight(0xffffff, 0, 14, 2)
  point.position.set(0, H - 0.55, 0)
  point.castShadow = true
  point.shadow.mapSize.set(1024, 1024)
  point.shadow.bias = -0.004
  scene.add(point)

  /** 环境光增量（0–0.35），随主灯亮度变化，update 中与基础值合成 */
  let ambientBoost = 0

  function targetIntensity(s: LightState): number {
    return s.on ? MAX_LIGHT_INTENSITY * (s.brightness / 100) ** 0.8 : 0
  }

  function applyLight(s: LightState, animate: boolean) {
    const fromColor = point.color.clone()
    const toColor = kelvinToColor(s.color_temp, new THREE.Color())
    // 亮度渐变（0.5s，docs 3.2）
    tweens.start('light.intensity', point.intensity, targetIntensity(s), animate ? 0.5 : 0, (v) => {
      point.intensity = v
      const ratio = v / MAX_LIGHT_INTENSITY
      shadeMat.emissiveIntensity = 0.03 + 1.5 * ratio
      ambientBoost = 0.35 * ratio // 照度随主灯状态叠加
    })
    // 色温插值（0.5s）
    tweens.start('light.color', 0, 1, animate ? 0.5 : 0, (k) => {
      point.color.lerpColors(fromColor, toColor, k)
      shadeMat.emissive.copy(point.color)
    }, (t) => t) // 线性即可
  }

  // ============================================================
  // curtain：轨道 + 两片褶皱帘（2.5s 缓动开合）
  // ============================================================
  const railY = WINDOW.y1 + 0.12
  const railZ = -D / 2 + 0.18 // 窗内侧
  const railHalf = 1.9        // 轨道半长
  const curtainW = 1.2        // 单片帘宽
  const closedOff = 0.62      // 全合（position=0）时片中心偏移
  const openOff = 1.3         // 全开（position=100）时片中心偏移

  const curtainGroup = new THREE.Group()
  const railMat = mat({ color: 0x9a9a9a, roughness: 0.35, metalness: 0.7 })
  const rail = new THREE.Mesh(track(new THREE.CylinderGeometry(0.02, 0.02, railHalf * 2, 12)), railMat)
  rail.rotation.z = Math.PI / 2
  rail.position.set(WINDOW.cx, railY, railZ)
  curtainGroup.add(rail)

  const curtainMat = mat({ color: 0xd9cfbc, roughness: 1, side: THREE.DoubleSide })
  const curtainGeo = track(new THREE.PlaneGeometry(curtainW, 1.52, 28, 1))
  // 顶点做正弦褶皱
  const posAttr = curtainGeo.attributes.position
  for (let i = 0; i < posAttr.count; i++) {
    const x = posAttr.getX(i)
    posAttr.setZ(i, Math.sin(x * Math.PI * 9) * 0.035)
  }
  posAttr.needsUpdate = true
  curtainGeo.computeVertexNormals()

  const curtainL = new THREE.Mesh(curtainGeo, curtainMat)
  const curtainR = new THREE.Mesh(curtainGeo, curtainMat)
  for (const c of [curtainL, curtainR]) {
    c.castShadow = true
    c.receiveShadow = true
    c.position.set(WINDOW.cx, railY - 0.76, railZ)
    curtainGroup.add(c)
  }
  scene.add(curtainGroup)

  let displayedPos = 0 // 当前显示的 position（0–100）
  function placeCurtain(p: number) {
    const off = closedOff + (openOff - closedOff) * (p / 100)
    curtainL.position.x = WINDOW.cx - off
    curtainR.position.x = WINDOW.cx + off
  }
  placeCurtain(0)

  // ============================================================
  // front_door：门体（铰链枢组，可摆动开合）+ 开/关指示灯
  // ============================================================
  const doorGroup = new THREE.Group()
  doorGroup.userData.interact = 'door'
  // 门轴枢组：铰链在门板南缘（z=1.45），绕 y 轴旋转实现开合（向屋内 +x 摆动）
  const doorPivot = new THREE.Group()
  doorPivot.position.set(-W / 2 + 0.04, 1.01, 1.45)
  const doorMat = mat({ color: 0x8a5a33, roughness: 0.55 })
  const door = box(0.05, 2.02, 0.9, doorMat)
  door.position.set(0, 0, 0.45)
  const handle = new THREE.Mesh(
    track(new THREE.CylinderGeometry(0.018, 0.018, 0.14, 12)),
    mat({ color: 0xc8b070, roughness: 0.3, metalness: 0.8 }),
  )
  handle.rotation.x = Math.PI / 2
  handle.position.set(0.045, 0.04, 0.71)
  doorPivot.add(door, handle)

  // 开/关状态指示灯（法线 +x 的小圆片）：红=关 绿=开
  const ledMat = mat({ color: 0x220000, emissive: 0xff2020, emissiveIntensity: 1.6 })
  const led = new THREE.Mesh(track(new THREE.CircleGeometry(0.03, 16)), ledMat)
  led.rotation.y = Math.PI / 2
  led.position.set(0.032, 0.49, 0.45)
  doorPivot.add(led)
  doorGroup.add(doorPivot)
  scene.add(doorGroup)

  function setDoorOpen(open: boolean, animate = true) {
    // 门板向屋内摆动 109°（1.9 rad）
    tweens.start('door.swing', doorPivot.rotation.y, open ? 1.9 : 0, animate ? 1.2 : 0, (v) => {
      doorPivot.rotation.y = v
    })
    // 指示灯红（关闭）/ 绿（打开）渐变
    const fromC = ledMat.emissive.clone()
    const toC = open ? new THREE.Color(0x30ff70) : new THREE.Color(0xff2020)
    tweens.start('door.led', 0, 1, animate ? 0.3 : 0, (k) => {
      ledMat.emissive.lerpColors(fromC, toC, k)
    }, (t) => t)
  }

  // ============================================================
  // 状态应用入口
  // ============================================================
  function apply(state: DeviceState, animate: boolean) {
    switch (state.device_type) {
      case 'light': {
        applyLight(state, animate)
        break
      }
      case 'curtain': {
        // 开合滑动 2.5s 缓动（docs 3.2）
        tweens.start(
          'curtain.position',
          displayedPos,
          state.position,
          animate ? 2.5 : 0,
          (v) => {
            displayedPos = v
            placeCurtain(v)
          },
        )
        break
      }
      case 'door': {
        setDoorOpen(state.open, animate)
        break
      }
    }
  }

  // ============================================================
  // 每帧驱动
  // ============================================================
  function update(dt: number, _time: number) {
    tweens.update(dt)

    // 环境光 = 基础 0.35 + 主灯亮度增量
    room.ambient.intensity = 0.35 + ambientBoost
    room.ambient.color.copy(WHITE)
  }

  function dispose() {
    scene.remove(lampGroup, curtainGroup, doorGroup, point)
    for (const d of disposables) d.dispose()
  }

  const interactables: THREE.Object3D[] = [doorGroup]
  return { apply, update, dispose, interactables }
}
