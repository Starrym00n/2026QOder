<script setup lang="ts">
import * as THREE from 'three'
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'

import {
  type InstrumentConnectivity,
  useWorkspaceState,
} from '@/composables/useWorkspaceState'

/**
 * Three.js 正交斜拉箱梁桥光学视口。
 *
 * 正交投影、展台软阴影、按需零功耗渲染；支持在视口工具栏独立开启「点位标注」，
 * 点击结构标点可平滑阻尼聚焦局部，不劫持页面垂直滚动。
 */
const props = withDefaults(
  defineProps<{
    mode: InstrumentConnectivity
    darkroom: boolean
    initialShowPins?: boolean
  }>(),
  {
    initialShowPins: false,
  },
)

type DefectKey = 'crack' | 'spall' | 'joint'

interface DefectSpec {
  key: DefectKey
  tag: string
  nominal: boolean
  label: string
  anchor: readonly [number, number, number]
  xTrigger: number
  lookAt: readonly [number, number, number]
  az: number
  el: number
  zoom: number
}

const DEFECT_SPECS: readonly DefectSpec[] = [
  {
    key: 'crack',
    tag: 'CRACK-01',
    nominal: false,
    label: 'CRACK-01 · 主跨梁面区域（X = -13.5m）',
    anchor: [-1.35, 0.18, 0.42],
    xTrigger: -1.35,
    lookAt: [-1.35, -0.15, 0.35],
    az: 0.44,
    el: 0.48,
    zoom: 1.72,
  },
  {
    key: 'spall',
    tag: 'SPALL-02',
    nominal: false,
    label: 'SPALL-02 · 箱梁腹板区域（X = +18.5m）',
    anchor: [1.85, -0.25, 0.52],
    xTrigger: 1.85,
    lookAt: [1.85, -0.45, 0.45],
    az: 0.72,
    el: 0.32,
    zoom: 1.68,
  },
  {
    key: 'joint',
    tag: 'PIER-B',
    nominal: true,
    label: 'PIER-B · 东塔支座锚固区（X = +32.0m）',
    anchor: [3.2, -0.75, 0.92],
    xTrigger: 3.2,
    lookAt: [3.2, -0.75, 0.4],
    az: 0.85,
    el: 0.35,
    zoom: 1.58,
  },
] as const

const DEFAULT_AZ = 0.59
const DEFAULT_EL = 0.42
const DEFAULT_ZOOM = 1.0
const FRUSTUM_SIZE = 6.9

const { showToast } = useWorkspaceState()

const stageRef = ref<HTMLElement | null>(null)
const canvasWrapRef = ref<HTMLElement | null>(null)

const webglUnavailable = ref(false)
const showEdges = ref(true)
const showPins = ref(props.initialShowPins || props.mode === 'full')
const focusedDefect = ref<DefectKey | null>(null)
const anglesText = ref('AZ 34° / EL 24°')
const scanPct = ref(50)
const scanCoordText = ref('0.0 m')

const pinPositions = reactive<Record<DefectKey, { left: number; top: number; ping: boolean }>>({
  crack: { left: 36, top: 48, ping: false },
  spall: { left: 62, top: 56, ping: false },
  joint: { left: 74, top: 64, ping: false },
})

const pinLastPing: Record<DefectKey, number> = {
  crack: 0,
  spall: 0,
  joint: 0,
}

const pinPingTimers: Partial<Record<DefectKey, ReturnType<typeof setTimeout>>> = {}

const scanStatusText = computed(() => {
  if (props.mode === 'offline') return 'STANDBY'
  return showPins.value ? 'SCAN · MARKERS' : 'SCANNING'
})

const footerSummaryText = computed(() => {
  if (focusedDefect.value) {
    const found = DEFECT_SPECS.find((item) => item.key === focusedDefect.value)
    if (found) return found.label
  }
  if (showPins.value) return '点击桥梁标点可平滑聚焦对应结构部位'
  return '拖拽旋转视角 · 开启点位可聚焦局部结构'
})

const ledClass = computed(() => (props.mode === 'offline' ? 'offline' : 'online'))
const cursorColor = computed(() =>
  props.mode === 'online' && !showPins.value ? 'var(--signal-jade)' : 'var(--signal-orange)',
)

interface ViewportRuntime {
  initialized: boolean
  scene: THREE.Scene | null
  camera: THREE.OrthographicCamera | null
  renderer: THREE.WebGLRenderer | null
  bridgeGroup: THREE.Group | null
  edgeMeshes: THREE.LineSegments[]
  edgeMaterial: THREE.LineBasicMaterial | null
  clayMaterials: THREE.MeshStandardMaterial[]
  cableMaterial: THREE.LineBasicMaterial | null
  gridHelper: THREE.GridHelper | null
  shadowMaterial: THREE.ShadowMaterial | null
  scanGroup: THREE.Group | null
  scanPlaneMaterial: THREE.MeshBasicMaterial | null
  scanLineMaterial: THREE.LineBasicMaterial | null
  disposables: {
    geometries: THREE.BufferGeometry[]
    materials: THREE.Material[]
  }
  scanX: number
  scanDir: number
  az: number
  el: number
  targetAz: number
  targetEl: number
  zoom: number
  targetZoom: number
  lookAt: THREE.Vector3
  targetLookAt: THREE.Vector3
  isDragging: boolean
  lastX: number
  lastY: number
  rafId: number | null
  lastFrameTime: number
  resizeObserver: ResizeObserver | null
}

const rt: ViewportRuntime = {
  initialized: false,
  scene: null,
  camera: null,
  renderer: null,
  bridgeGroup: null,
  edgeMeshes: [],
  edgeMaterial: null,
  clayMaterials: [],
  cableMaterial: null,
  gridHelper: null,
  shadowMaterial: null,
  scanGroup: null,
  scanPlaneMaterial: null,
  scanLineMaterial: null,
  disposables: { geometries: [], materials: [] },
  scanX: 0,
  scanDir: 1,
  az: DEFAULT_AZ,
  el: DEFAULT_EL,
  targetAz: DEFAULT_AZ,
  targetEl: DEFAULT_EL,
  zoom: DEFAULT_ZOOM,
  targetZoom: DEFAULT_ZOOM,
  lookAt: new THREE.Vector3(0, 0.12, 0),
  targetLookAt: new THREE.Vector3(0, 0.12, 0),
  isDragging: false,
  lastX: 0,
  lastY: 0,
  rafId: null,
  lastFrameTime: 0,
  resizeObserver: null,
}

function setGridOpacity(grid: THREE.GridHelper, opacity: number): void {
  const mats = Array.isArray(grid.material) ? grid.material : [grid.material]
  for (const mat of mats) {
    mat.transparent = true
    mat.opacity = opacity
  }
}

function updateCameraPosition(): void {
  if (!rt.initialized || !rt.camera) return
  const radius = 18
  const cosEl = Math.cos(rt.el)
  rt.camera.position.set(
    rt.lookAt.x + radius * cosEl * Math.sin(rt.az),
    rt.lookAt.y + radius * Math.sin(rt.el),
    rt.lookAt.z + radius * cosEl * Math.cos(rt.az),
  )
  rt.camera.lookAt(rt.lookAt)
  rt.camera.zoom = rt.zoom
  rt.camera.updateProjectionMatrix()

  const azDeg = Math.round(((rt.az * 180) / Math.PI + 360) % 360)
  const elDeg = Math.round((rt.el * 180) / Math.PI)
  anglesText.value = `AZ ${azDeg}° / EL ${elDeg}°`
}

function triggerPinPing(key: DefectKey): void {
  pinPositions[key].ping = false
  if (pinPingTimers[key]) clearTimeout(pinPingTimers[key])
  pinPingTimers[key] = setTimeout(() => {
    pinPositions[key].ping = true
    pinPingTimers[key] = setTimeout(() => {
      pinPositions[key].ping = false
    }, 760)
  }, 16)
}

function updateProjectedPins(now: number): void {
  if (!rt.initialized || !rt.camera || !rt.bridgeGroup || !canvasWrapRef.value) return
  if (!showPins.value) return

  const width = canvasWrapRef.value.clientWidth || 1
  const height = canvasWrapRef.value.clientHeight || 1

  for (const spec of DEFECT_SPECS) {
    const worldPos = new THREE.Vector3(
      spec.anchor[0],
      spec.anchor[1] + rt.bridgeGroup.position.y,
      spec.anchor[2],
    )
    worldPos.project(rt.camera)
    pinPositions[spec.key].left = (worldPos.x * 0.5 + 0.5) * width
    pinPositions[spec.key].top = (-worldPos.y * 0.5 + 0.5) * height

    if (now && Math.abs(rt.scanX - spec.xTrigger) < 0.28 && now - pinLastPing[spec.key] > 1800) {
      pinLastPing[spec.key] = now
      triggerPinPing(spec.key)
    }
  }
}

function syncMaterialsAndMode(): void {
  if (!rt.initialized) return

  const isDark = props.darkroom
  if (rt.clayMaterials[0]) rt.clayMaterials[0].color.setHex(isDark ? 0x353942 : 0xf4f2eb)
  if (rt.clayMaterials[1]) rt.clayMaterials[1].color.setHex(isDark ? 0x2c3038 : 0xeae7de)
  if (rt.shadowMaterial) rt.shadowMaterial.opacity = isDark ? 0.24 : 0.11

  if (rt.edgeMaterial) {
    rt.edgeMaterial.color.setHex(isDark ? 0xd0d4dc : 0x26282c)
    rt.edgeMaterial.opacity = isDark ? 0.28 : 0.34
  }
  for (const line of rt.edgeMeshes) {
    line.visible = showEdges.value
  }
  if (rt.cableMaterial) rt.cableMaterial.color.setHex(isDark ? 0x9aa0ac : 0x45484f)
  if (rt.gridHelper) setGridOpacity(rt.gridHelper, isDark ? 0.15 : 0.25)

  if (rt.scanPlaneMaterial && rt.scanLineMaterial) {
    if (props.mode === 'offline') {
      rt.scanPlaneMaterial.color.setHex(0xd9481e)
      rt.scanLineMaterial.color.setHex(0xd9481e)
      rt.scanPlaneMaterial.opacity = 0.07
      rt.scanLineMaterial.opacity = 0.55
    } else if (showPins.value) {
      rt.scanPlaneMaterial.color.setHex(0xd9481e)
      rt.scanLineMaterial.color.setHex(0xd9481e)
      rt.scanPlaneMaterial.opacity = 0.13
      rt.scanLineMaterial.opacity = 0.9
    } else {
      rt.scanPlaneMaterial.color.setHex(0x1f7a5c)
      rt.scanLineMaterial.color.setHex(0x1f7a5c)
      rt.scanPlaneMaterial.opacity = 0.11
      rt.scanLineMaterial.opacity = 0.82
    }
  }

  requestRender()
}

function requestRender(): void {
  if (!rt.initialized || rt.rafId !== null) return
  rt.lastFrameTime = performance.now()
  rt.rafId = requestAnimationFrame(renderStep)
}

function renderStep(now: number): void {
  rt.rafId = null
  if (!rt.initialized || !rt.renderer || !rt.scene || !rt.camera || !rt.scanGroup) return
  if (document.hidden) return

  const dt = Math.min((now - rt.lastFrameTime) / 1000, 0.05)
  rt.lastFrameTime = now

  const damp = 1 - Math.exp(-9.5 * dt)
  const camSettling =
    Math.abs(rt.targetAz - rt.az) > 0.0005 ||
    Math.abs(rt.targetEl - rt.el) > 0.0005 ||
    Math.abs(rt.targetZoom - rt.zoom) > 0.0005 ||
    rt.lookAt.distanceTo(rt.targetLookAt) > 0.001

  if (camSettling) {
    rt.az += (rt.targetAz - rt.az) * damp
    rt.el += (rt.targetEl - rt.el) * damp
    rt.zoom += (rt.targetZoom - rt.zoom) * damp
    rt.lookAt.lerp(rt.targetLookAt, damp)
    updateCameraPosition()
  }

  const isScanning = props.mode === 'online' || props.mode === 'full'
  let scanSettling = false

  if (isScanning) {
    const speed = showPins.value ? 2.1 : 1.25
    rt.scanX += rt.scanDir * speed * dt
    if (rt.scanX > 6.3) {
      rt.scanX = 6.3
      rt.scanDir = -1
    } else if (rt.scanX < -6.3) {
      rt.scanX = -6.3
      rt.scanDir = 1
    }
  } else if (Math.abs(rt.scanX) > 0.005) {
    rt.scanX += (0 - rt.scanX) * damp
    scanSettling = true
  } else {
    rt.scanX = 0
  }

  rt.scanGroup.position.x = rt.scanX
  const pct = ((rt.scanX + 6.3) / 12.6) * 100
  scanPct.value = Math.max(8, Math.min(92, pct))
  scanCoordText.value = `${(rt.scanX * 10).toFixed(1)} m`

  updateProjectedPins(now)
  rt.renderer.render(rt.scene, rt.camera)

  if (isScanning || rt.isDragging || camSettling || scanSettling) {
    rt.rafId = requestAnimationFrame(renderStep)
  }
}

function handleViewportResize(): void {
  if (!rt.initialized || !rt.camera || !rt.renderer || !canvasWrapRef.value) return
  const width = canvasWrapRef.value.clientWidth
  const height = canvasWrapRef.value.clientHeight
  if (!width || !height) return
  const aspect = width / height
  rt.camera.left = (-FRUSTUM_SIZE * aspect) / 2
  rt.camera.right = (FRUSTUM_SIZE * aspect) / 2
  rt.camera.top = FRUSTUM_SIZE / 2
  rt.camera.bottom = -FRUSTUM_SIZE / 2
  rt.camera.updateProjectionMatrix()
  rt.renderer.setSize(width, height)
  requestRender()
}

function initBridgeViewport(): void {
  const wrap = canvasWrapRef.value
  if (!wrap) return

  let renderer: THREE.WebGLRenderer
  try {
    if (typeof window === 'undefined' || !('WebGLRenderingContext' in window)) {
      webglUnavailable.value = true
      return
    }
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  } catch {
    webglUnavailable.value = true
    return
  }

  const width = wrap.clientWidth || 720
  const height = wrap.clientHeight || 264
  const aspect = width / height

  const scene = new THREE.Scene()
  const camera = new THREE.OrthographicCamera(
    (-FRUSTUM_SIZE * aspect) / 2,
    (FRUSTUM_SIZE * aspect) / 2,
    FRUSTUM_SIZE / 2,
    -FRUSTUM_SIZE / 2,
    0.1,
    100,
  )

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.setSize(width, height)
  renderer.setClearColor(0x000000, 0)
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  wrap.appendChild(renderer.domElement)

  const hemi = new THREE.HemisphereLight(0xffffff, 0xd8d5cc, 0.88)
  hemi.position.set(0, 12, 0)
  scene.add(hemi)

  const keyLight = new THREE.DirectionalLight(0xfffdf8, 0.78)
  keyLight.position.set(7.5, 13.5, 8.5)
  keyLight.castShadow = true
  keyLight.shadow.mapSize.width = 1024
  keyLight.shadow.mapSize.height = 1024
  keyLight.shadow.camera.near = 2
  keyLight.shadow.camera.far = 34
  keyLight.shadow.camera.left = -9
  keyLight.shadow.camera.right = 9
  keyLight.shadow.camera.top = 7
  keyLight.shadow.camera.bottom = -7
  keyLight.shadow.bias = -0.0005
  scene.add(keyLight)

  const rimLight = new THREE.DirectionalLight(0xdce2ea, 0.3)
  rimLight.position.set(-10, 6, -8)
  scene.add(rimLight)

  const bridgeGroup = new THREE.Group()
  bridgeGroup.position.y = -0.35
  scene.add(bridgeGroup)

  const trackGeo = <T extends THREE.BufferGeometry>(geo: T): T => {
    rt.disposables.geometries.push(geo)
    return geo
  }
  const trackMat = <T extends THREE.Material>(mat: T): T => {
    rt.disposables.materials.push(mat)
    return mat
  }

  const shadowPlaneGeo = trackGeo(new THREE.PlaneGeometry(22, 14))
  shadowPlaneGeo.rotateX(-Math.PI / 2)
  const shadowMat = trackMat(new THREE.ShadowMaterial({ opacity: 0.11 }))
  const shadowFloor = new THREE.Mesh(shadowPlaneGeo, shadowMat)
  shadowFloor.position.y = -1.545
  shadowFloor.receiveShadow = true
  bridgeGroup.add(shadowFloor)

  const clayMat = trackMat(
    new THREE.MeshStandardMaterial({ color: 0xf4f2eb, roughness: 0.92, metalness: 0.02 }),
  )
  const deckTopMat = trackMat(
    new THREE.MeshStandardMaterial({ color: 0xeae7de, roughness: 0.95, metalness: 0.01 }),
  )
  const edgeMat = trackMat(
    new THREE.LineBasicMaterial({ color: 0x26282c, transparent: true, opacity: 0.34 }),
  )

  const addArchitecturalBox = (
    w: number,
    h: number,
    depth: number,
    x: number,
    y: number,
    z: number,
    mat: THREE.MeshStandardMaterial = clayMat,
  ): void => {
    const geo = trackGeo(new THREE.BoxGeometry(w, h, depth))
    const mesh = new THREE.Mesh(geo, mat)
    mesh.position.set(x, y, z)
    mesh.castShadow = true
    mesh.receiveShadow = true
    bridgeGroup.add(mesh)

    const edgesGeo = trackGeo(new THREE.EdgesGeometry(geo, 18))
    const line = new THREE.LineSegments(edgesGeo, edgeMat)
    line.position.set(x, y, z)
    bridgeGroup.add(line)
    rt.edgeMeshes.push(line)
  }

  const gridHelper = new THREE.GridHelper(18, 36, 0x8a8c92, 0xc9c6bc)
  gridHelper.position.y = -1.55
  setGridOpacity(gridHelper, 0.25)
  bridgeGroup.add(gridHelper)

  // 主跨箱梁桥面与防撞护栏
  addArchitecturalBox(13.6, 0.28, 1.55, 0, 0, 0, deckTopMat)
  addArchitecturalBox(13.4, 0.22, 0.96, 0, -0.24, 0, clayMat)
  addArchitecturalBox(13.6, 0.14, 0.08, 0, 0.21, 0.74, clayMat)
  addArchitecturalBox(13.6, 0.14, 0.08, 0, 0.21, -0.74, clayMat)

  // 双索塔 + 承台桥墩 + 斜拉索
  const pylonXs = [-3.2, 3.2]
  const cablePositions: number[] = []
  for (const px of pylonXs) {
    addArchitecturalBox(0.95, 0.26, 2.25, px, -1.42, 0)
    addArchitecturalBox(0.46, 1.25, 1.75, px, -0.72, 0)
    addArchitecturalBox(0.28, 2.75, 0.28, px, 1.42, 0.72)
    addArchitecturalBox(0.28, 2.75, 0.28, px, 1.42, -0.72)
    addArchitecturalBox(0.22, 0.2, 1.44, px, 2.52, 0)
    addArchitecturalBox(0.2, 0.16, 1.44, px, 1.25, 0)

    const offsets = [0.75, 1.35, 1.95, 2.55, 3.1]
    offsets.forEach((off, idx) => {
      const topY = 2.45 - idx * 0.18
      for (const zSide of [-0.72, 0.72]) {
        if (px + off <= 6.5) cablePositions.push(px, topY, zSide, px + off, 0.14, zSide)
        if (px - off >= -6.5) cablePositions.push(px, topY, zSide, px - off, 0.14, zSide)
      }
    })
  }

  for (const ex of [-6.1, 6.1]) {
    addArchitecturalBox(0.65, 0.22, 1.85, ex, -1.44, 0)
    addArchitecturalBox(0.36, 1.15, 1.35, ex, -0.82, 0)
  }

  const cableGeo = trackGeo(new THREE.BufferGeometry())
  cableGeo.setAttribute('position', new THREE.Float32BufferAttribute(cablePositions, 3))
  const cableMat = trackMat(
    new THREE.LineBasicMaterial({ color: 0x45484f, transparent: true, opacity: 0.48 }),
  )
  bridgeGroup.add(new THREE.LineSegments(cableGeo, cableMat))

  // 光学激光扫描面
  const scanGroup = new THREE.Group()
  const scanPlaneGeo = trackGeo(new THREE.PlaneGeometry(2.7, 4.4))
  scanPlaneGeo.rotateY(Math.PI / 2)
  const scanPlaneMat = trackMat(
    new THREE.MeshBasicMaterial({
      color: 0xd9481e,
      transparent: true,
      opacity: 0.12,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
  )
  const scanPlane = new THREE.Mesh(scanPlaneGeo, scanPlaneMat)
  scanPlane.position.y = 0.65
  scanGroup.add(scanPlane)

  const framePts = [
    new THREE.Vector3(0, -1.55, -1.35),
    new THREE.Vector3(0, 2.85, -1.35),
    new THREE.Vector3(0, 2.85, 1.35),
    new THREE.Vector3(0, -1.55, 1.35),
    new THREE.Vector3(0, -1.55, -1.35),
  ]
  const scanLineMat = trackMat(
    new THREE.LineBasicMaterial({ color: 0xd9481e, transparent: true, opacity: 0.85 }),
  )
  scanGroup.add(new THREE.Line(trackGeo(new THREE.BufferGeometry().setFromPoints(framePts)), scanLineMat))

  const deckLaserGeo = trackGeo(
    new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(0, 0.16, -0.82),
      new THREE.Vector3(0, 0.16, 0.82),
    ]),
  )
  scanGroup.add(new THREE.Line(deckLaserGeo, scanLineMat))
  bridgeGroup.add(scanGroup)

  rt.scene = scene
  rt.camera = camera
  rt.renderer = renderer
  rt.bridgeGroup = bridgeGroup
  rt.edgeMaterial = edgeMat
  rt.clayMaterials = [clayMat, deckTopMat]
  rt.cableMaterial = cableMat
  rt.gridHelper = gridHelper
  rt.shadowMaterial = shadowMat
  rt.scanGroup = scanGroup
  rt.scanPlaneMaterial = scanPlaneMat
  rt.scanLineMaterial = scanLineMat
  rt.initialized = true

  updateCameraPosition()
  syncMaterialsAndMode()

  if (typeof ResizeObserver !== 'undefined') {
    rt.resizeObserver = new ResizeObserver(() => handleViewportResize())
    rt.resizeObserver.observe(wrap)
  } else {
    window.addEventListener('resize', handleViewportResize)
  }
}

function handlePointerDown(event: PointerEvent): void {
  if ((event.target as HTMLElement | null)?.closest('button')) return
  rt.isDragging = true
  rt.lastX = event.clientX
  rt.lastY = event.clientY
  stageRef.value?.setPointerCapture?.(event.pointerId)
  requestRender()
}

function handlePointerMove(event: PointerEvent): void {
  if (!rt.isDragging) return
  const dx = event.clientX - rt.lastX
  const dy = event.clientY - rt.lastY
  rt.lastX = event.clientX
  rt.lastY = event.clientY
  rt.targetAz -= dx * 0.008
  rt.targetEl = Math.max(0.18, Math.min(1.12, rt.targetEl + dy * 0.007))
  requestRender()
}

function handlePointerEnd(): void {
  rt.isDragging = false
}

function togglePins(): void {
  showPins.value = !showPins.value
  if (!showPins.value && focusedDefect.value) {
    resetCamera()
  }
  syncMaterialsAndMode()
}

function toggleEdges(): void {
  showEdges.value = !showEdges.value
  syncMaterialsAndMode()
}

function zoomIn(): void {
  rt.targetZoom = Math.min(2.1, rt.targetZoom + 0.22)
  requestRender()
}

function zoomOut(): void {
  rt.targetZoom = Math.max(0.65, rt.targetZoom - 0.22)
  requestRender()
}

function resetCamera(): void {
  focusedDefect.value = null
  rt.targetAz = DEFAULT_AZ
  rt.targetEl = DEFAULT_EL
  rt.targetZoom = DEFAULT_ZOOM
  rt.targetLookAt.set(0, 0.12, 0)
  requestRender()
}

function focusDefect(spec: DefectSpec): void {
  focusedDefect.value = spec.key
  rt.targetAz = spec.az
  rt.targetEl = spec.el
  rt.targetZoom = spec.zoom
  rt.targetLookAt.set(spec.lookAt[0], spec.lookAt[1], spec.lookAt[2])
  showToast(`已聚焦：${spec.tag}`)
  requestRender()
}

function handleVisibilityChange(): void {
  if (!document.hidden && (props.mode === 'online' || props.mode === 'full')) {
    requestRender()
  }
}

watch(
  () => [props.mode, props.darkroom],
  () => {
    if (props.mode === 'full') showPins.value = true
    syncMaterialsAndMode()
  },
)

onMounted(() => {
  initBridgeViewport()
  document.addEventListener('visibilitychange', handleVisibilityChange)
})

onUnmounted(() => {
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  window.removeEventListener('resize', handleViewportResize)
  rt.resizeObserver?.disconnect()
  rt.resizeObserver = null

  if (rt.rafId !== null) {
    cancelAnimationFrame(rt.rafId)
    rt.rafId = null
  }
  for (const key of Object.keys(pinPingTimers) as DefectKey[]) {
    const timer = pinPingTimers[key]
    if (timer) clearTimeout(timer)
  }

  for (const geo of rt.disposables.geometries) geo.dispose()
  for (const mat of rt.disposables.materials) mat.dispose()
  rt.disposables.geometries = []
  rt.disposables.materials = []

  if (rt.gridHelper) {
    rt.gridHelper.geometry.dispose()
    const mats = Array.isArray(rt.gridHelper.material)
      ? rt.gridHelper.material
      : [rt.gridHelper.material]
    mats.forEach((m) => m.dispose())
    rt.gridHelper = null
  }

  if (rt.renderer) {
    rt.renderer.dispose()
    rt.renderer.domElement.remove()
    rt.renderer = null
  }
  rt.initialized = false
})
</script>

<template>
  <article
    class="optical-viewport-card"
    :class="{ 'is-darkroom': darkroom }"
    aria-label="桥梁光学数字孪生视口"
  >
    <div
      ref="stageRef"
      class="viewport-stage"
      :class="{ darkroom }"
      @pointerdown="handlePointerDown"
      @pointermove="handlePointerMove"
      @pointerup="handlePointerEnd"
      @pointercancel="handlePointerEnd"
    >
      <div ref="canvasWrapRef" class="bridge-canvas-wrap" />

      <div v-if="webglUnavailable" class="webgl-fallback" role="img" aria-label="桥梁正交线框示意">
        <svg viewBox="0 0 420 180" fill="none" class="fallback-svg">
          <line x1="24" y1="138" x2="396" y2="138" stroke="currentColor" stroke-opacity="0.22" />
          <rect x="40" y="102" width="340" height="12" stroke="currentColor" stroke-width="1.2" />
          <rect x="120" y="38" width="10" height="100" stroke="currentColor" stroke-width="1.2" />
          <rect x="290" y="38" width="10" height="100" stroke="currentColor" stroke-width="1.2" />
          <path
            d="M125 46L66 102M125 56L88 102M125 66L106 102M125 46L184 102M125 56L162 102M295 46L236 102M295 56L258 102M295 46L354 102M295 56L332 102"
            stroke="currentColor"
            stroke-opacity="0.55"
            stroke-width="1"
          />
          <line
            x1="210"
            y1="26"
            x2="210"
            y2="144"
            stroke="#D9481E"
            stroke-width="1.4"
            stroke-dasharray="4 3"
          />
        </svg>
      </div>

      <!-- 四角精密取景框 -->
      <span class="reticle-corner rc-tl" aria-hidden="true" />
      <span class="reticle-corner rc-tr" aria-hidden="true" />
      <span class="reticle-corner rc-bl" aria-hidden="true" />
      <span class="reticle-corner rc-br" aria-hidden="true" />

      <!-- 极简顶部 HUD：左 2 枚状态/角度芯片 + 右 5 枚视口微控 -->
      <div class="vp-hud-top">
        <div class="vp-hud-group">
          <span class="vp-chip">
            <span class="led-dot" :class="ledClass" />
            <span>{{ scanStatusText }}</span>
          </span>
          <span class="vp-chip mono">{{ anglesText }}</span>
        </div>

        <div class="vp-hud-group">
          <button
            class="vp-btn"
            :class="{ 'active-toggle': showPins }"
            type="button"
            :aria-pressed="showPins"
            @click="togglePins"
          >
            点位标注
          </button>
          <button
            class="vp-btn"
            :class="{ 'active-toggle': showEdges }"
            type="button"
            :aria-pressed="showEdges"
            @click="toggleEdges"
          >
            轮廓线
          </button>
          <button class="vp-btn mono" type="button" aria-label="放大视角" @click="zoomIn">
            ＋
          </button>
          <button class="vp-btn mono" type="button" aria-label="缩小视角" @click="zoomOut">
            －
          </button>
          <button class="vp-btn" type="button" @click="resetCamera">重置视角</button>
        </div>
      </div>

      <!-- 3D 投影可点击结构标点 -->
      <div class="pin-layer">
        <button
          v-for="spec in DEFECT_SPECS"
          :key="spec.key"
          class="defect-pin"
          :class="{
            visible: showPins,
            focused: focusedDefect === spec.key,
            ping: pinPositions[spec.key].ping,
          }"
          :style="
            webglUnavailable
              ? { left: `${pinPositions[spec.key].left}%`, top: `${pinPositions[spec.key].top}%` }
              : {
                  left: `${pinPositions[spec.key].left}px`,
                  top: `${pinPositions[spec.key].top}px`,
                }
          "
          type="button"
          :data-defect="spec.key"
          @click.stop="focusDefect(spec)"
        >
          <span class="pin-cross" :class="{ nominal: spec.nominal }" />
          <span class="pin-tag mono">{{ spec.tag }}</span>
        </button>
      </div>
    </div>

    <div class="viewport-footer">
      <div class="footer-summary-wrap">
        <span class="footer-summary">{{ footerSummaryText }}</span>
        <button v-if="focusedDefect" class="reset-inline-btn" type="button" @click="resetCamera">
          恢复全景
        </button>
      </div>

      <div class="scan-meter">
        <span>SCAN X</span>
        <div class="scan-bar-mini">
          <div class="scan-bar-cursor" :style="{ left: `${scanPct}%`, background: cursorColor }" />
        </div>
        <span class="mono">{{ scanCoordText }}</span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.optical-viewport-card {
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-md);
  box-shadow:
    var(--surface-highlight),
    0 1px 3px rgba(22, 23, 25, 0.03);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  position: relative;
}

.viewport-stage {
  position: relative;
  width: 100%;
  flex: 1;
  min-height: 268px;
  background: radial-gradient(
    circle at 50% 42%,
    rgba(255, 255, 255, 0.8) 0%,
    rgba(235, 233, 225, 0.62) 100%
  );
  color: var(--ink-primary);
  overflow: hidden;
  cursor: grab;
  user-select: none;
  -webkit-user-select: none;
  touch-action: none;
  transition: background 0.28s ease;
}

.viewport-stage:active {
  cursor: grabbing;
}

.viewport-stage.darkroom {
  background: radial-gradient(circle at 50% 42%, #24272e 0%, #17191d 100%);
  color: #e6e8ec;
}

.bridge-canvas-wrap {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.bridge-canvas-wrap :deep(canvas) {
  display: block;
  width: 100% !important;
  height: 100% !important;
}

.webgl-fallback {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  pointer-events: none;
}

.fallback-svg {
  width: min(86%, 400px);
  height: auto;
  color: currentColor;
}

.reticle-corner {
  position: absolute;
  width: 12px;
  height: 12px;
  pointer-events: none;
  z-index: 4;
  border-color: rgba(22, 23, 25, 0.22);
  border-style: solid;
  border-width: 0;
}

.viewport-stage.darkroom .reticle-corner {
  border-color: rgba(255, 255, 255, 0.24);
}

.rc-tl {
  top: 10px;
  left: 10px;
  border-top-width: 1.5px;
  border-left-width: 1.5px;
}

.rc-tr {
  top: 10px;
  right: 10px;
  border-top-width: 1.5px;
  border-right-width: 1.5px;
}

.rc-bl {
  bottom: 10px;
  left: 10px;
  border-bottom-width: 1.5px;
  border-left-width: 1.5px;
}

.rc-br {
  bottom: 10px;
  right: 10px;
  border-bottom-width: 1.5px;
  border-right-width: 1.5px;
}

.vp-hud-top {
  position: absolute;
  top: 12px;
  left: 14px;
  right: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  z-index: 6;
  pointer-events: none;
}

.vp-hud-group {
  display: flex;
  align-items: center;
  gap: 5px;
  pointer-events: auto;
  flex-wrap: wrap;
}

.vp-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0 7px;
  border-radius: var(--radius-xs);
  background: rgba(252, 251, 248, 0.86);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  border: 1px solid var(--hairline);
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--ink-secondary);
  letter-spacing: 0.04em;
}

.viewport-stage.darkroom .vp-chip {
  background: rgba(27, 29, 33, 0.86);
  border-color: rgba(255, 255, 255, 0.12);
  color: #c4c8d0;
}

.vp-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 22px;
  padding: 0 7px;
  border-radius: var(--radius-xs);
  background: rgba(252, 251, 248, 0.88);
  backdrop-filter: blur(6px);
  border: 1px solid var(--hairline-strong);
  font-size: 10.5px;
  font-weight: 500;
  color: var(--ink-primary);
  cursor: pointer;
  transition: all 0.15s ease;
}

.vp-btn:hover {
  background: #ffffff;
  border-color: rgba(22, 23, 25, 0.32);
}

.vp-btn.active-toggle {
  background: var(--ink-primary);
  color: #f9f8f4;
  border-color: var(--ink-primary);
}

.viewport-stage.darkroom .vp-btn {
  background: rgba(35, 38, 44, 0.86);
  border-color: rgba(255, 255, 255, 0.15);
  color: #e6e8ec;
}

.viewport-stage.darkroom .vp-btn:hover {
  background: rgba(52, 56, 65, 0.95);
}

.viewport-stage.darkroom .vp-btn.active-toggle {
  background: #f4f3ee;
  color: #161719;
  border-color: #f4f3ee;
}

.pin-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 5;
  overflow: hidden;
}

.defect-pin {
  position: absolute;
  transform: translate(-50%, -50%);
  display: inline-flex;
  align-items: center;
  gap: 5px;
  opacity: 0;
  pointer-events: none;
  background: none;
  border: none;
  padding: 2px;
  cursor: pointer;
  transition:
    opacity 0.24s ease,
    transform 0.2s var(--ease-instrument);
}

.defect-pin.visible {
  opacity: 1;
  pointer-events: auto;
}

.pin-cross {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1.25px solid var(--signal-orange);
  background: rgba(217, 72, 30, 0.14);
  position: relative;
  flex-shrink: 0;
}

.pin-cross::after {
  content: '';
  position: absolute;
  left: 50%;
  top: 50%;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--signal-orange);
  transform: translate(-50%, -50%);
}

.pin-cross.nominal {
  border-color: var(--signal-jade);
  background: rgba(31, 122, 92, 0.14);
}

.pin-cross.nominal::after {
  background: var(--signal-jade);
}

@keyframes radarPing {
  0% {
    transform: translate(-50%, -50%) scale(0.9);
    opacity: 0.9;
  }
  100% {
    transform: translate(-50%, -50%) scale(2.8);
    opacity: 0;
  }
}

.pin-cross::before {
  content: '';
  position: absolute;
  left: 50%;
  top: 50%;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  border: 1.5px solid var(--signal-orange);
  transform: translate(-50%, -50%) scale(0.9);
  opacity: 0;
  pointer-events: none;
}

.pin-cross.nominal::before {
  border-color: var(--signal-jade);
}

.defect-pin.ping .pin-cross::before {
  animation: radarPing 0.75s cubic-bezier(0.16, 1, 0.3, 1);
}

.pin-tag {
  font-size: 9.5px;
  font-weight: 500;
  padding: 2px 6px;
  border-radius: var(--radius-xs);
  background: rgba(252, 251, 248, 0.94);
  border: 1px solid var(--hairline-strong);
  color: var(--ink-primary);
  white-space: nowrap;
  box-shadow: 0 2px 6px rgba(22, 23, 25, 0.08);
  transition: all 0.15s ease;
}

.defect-pin:hover .pin-tag,
.defect-pin.focused .pin-tag {
  border-color: var(--signal-orange);
  background: #ffffff;
  box-shadow: 0 4px 12px rgba(217, 72, 30, 0.18);
}

.viewport-stage.darkroom .pin-tag {
  background: rgba(24, 26, 30, 0.92);
  border-color: rgba(255, 255, 255, 0.18);
  color: #f2f3f5;
}

.viewport-stage.darkroom .defect-pin:hover .pin-tag,
.viewport-stage.darkroom .defect-pin.focused .pin-tag {
  background: #1b1d21;
  border-color: var(--signal-orange);
}

.viewport-footer {
  min-height: 34px;
  padding: 6px 14px;
  background: var(--bg-surface);
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 11.5px;
  color: var(--ink-secondary);
  flex-wrap: wrap;
  transition:
    background-color 0.25s ease,
    border-color 0.25s ease,
    color 0.25s ease;
}

.optical-viewport-card.is-darkroom {
  border-color: rgba(255, 255, 255, 0.1);
}

.optical-viewport-card.is-darkroom .viewport-footer {
  background: #1f2228;
  border-top-color: rgba(255, 255, 255, 0.08);
  color: #b6bcc8;
}

.optical-viewport-card.is-darkroom .reset-inline-btn {
  background: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.16);
  color: #e6e8ec;
}

.optical-viewport-card.is-darkroom .reset-inline-btn:hover {
  border-color: var(--signal-orange);
  color: #ff8e6b;
}

.optical-viewport-card.is-darkroom .scan-meter {
  color: #8f96a3;
}

.optical-viewport-card.is-darkroom .scan-bar-mini {
  background: rgba(255, 255, 255, 0.1);
}

.footer-summary-wrap {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.footer-summary {
  overflow: hidden;
  text-overflow: ellipsis;
}

.reset-inline-btn {
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-primary);
  font-size: 10.5px;
  padding: 1px 6px;
  cursor: pointer;
  flex-shrink: 0;
}

.reset-inline-btn:hover {
  border-color: var(--signal-orange);
  color: var(--signal-orange);
}

.scan-meter {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--ink-muted);
  flex-shrink: 0;
}

.scan-bar-mini {
  width: 68px;
  height: 4px;
  background: var(--bg-recessed);
  border-radius: 1px;
  overflow: hidden;
  position: relative;
}

.scan-bar-cursor {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 12px;
  border-radius: 1px;
  transform: translateX(-50%);
}
</style>
