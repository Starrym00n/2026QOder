<script setup lang="ts">
import gsap from 'gsap'
import { computed, onMounted, onUnmounted, ref, shallowRef } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { ENDPOINTS } from '@/api/capabilities'
import { toMessage } from '@/api/errors'
import BlurText from '@/components/bits/BlurText.vue'
import ClickSpark from '@/components/bits/ClickSpark.vue'
import DecryptedText from '@/components/bits/DecryptedText.vue'
import GlareHover from '@/components/bits/GlareHover.vue'
import Magnet from '@/components/bits/Magnet.vue'
import StarBorder from '@/components/bits/StarBorder.vue'
import { prefersReducedMotion, useGsapScope } from '@/composables/useGsapScope'
import { useMotionPreference } from '@/composables/useMotionPreference'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()
const route = useRoute()
const { motionPaused } = useMotionPreference()

const tokenInput = shallowRef(session.token ?? '')
const projectInput = shallowRef(session.projectId)
const showToken = shallowRef(false)
const submitError = shallowRef<string | null>(null)

const rootRef = ref<HTMLElement | null>(null)
const stageRef = ref<HTMLElement | null>(null)
const loupeRef = ref<HTMLElement | null>(null)
const panelRef = ref<HTMLElement | null>(null)
const maskLayerRef = ref<HTMLElement | null>(null)
const bboxLayerRef = ref<HTMLElement | null>(null)
const scanLineRef = ref<HTMLElement | null>(null)

/** 标本真实尺寸与从掩膜 PNG 实算的外接框边界（用于精确对齐掩膜、BBox 与 3× 放大镜）。 */
const SPECIMEN_PHOTO_SRC = '/optical/concrete-specimen.webp'
const SPECIMEN_MASK_SRC = '/optical/concrete-crack-mask.png'
const SPECIMEN_W = 1920
const SPECIMEN_H = 1080
const BBOX_PCT = {
  left: 10.26,
  top: 25.833,
  width: 48.75,
  height: 50.463,
} as const
const WIDEST_PCT = { x: 33.23, y: 45.28 } as const
const MASK_PIXELS = '7,411'
const BBOX_PIXELS = '510,120'
const MASK_RATIO = '1.45%'
const REDUNDANT_RATIO = '98.55%'
const LOUPE_SIZE = 196
const LOUPE_ZOOM = 3

/** 归一化视差（保留 --mx/--my 契约）、视口尺寸、独立放大镜开关及实时指针坐标。 */
const mx = shallowRef(0)
const my = shallowRef(0)
const stageBox = shallowRef({ width: 1440, height: 900 })
const pointerX = shallowRef(520)
const pointerY = shallowRef(420)
const loupeEnabled = shallowRef(true)
const loupeHovering = shallowRef(false)
const overInteractiveUI = shallowRef(false)
const inspectMode = shallowRef<'mask' | 'bbox'>('mask')

let sweepTl: gsap.core.Timeline | null = null
let floatCtx: gsap.Context | null = null
let quickLoupeX: gsap.QuickToFunc | null = null
let quickLoupeY: gsap.QuickToFunc | null = null
let quickCardX: gsap.QuickToFunc | null = null
let quickCardY: gsap.QuickToFunc | null = null
let quickCardRotY: gsap.QuickToFunc | null = null
let quickCardRotX: gsap.QuickToFunc | null = null

const implementedCount = computed(
  () => ENDPOINTS.filter((item) => item.status === 'implemented').length,
)

/** 点阵/装饰动效受“暂停点阵”与减弱动态控制；放大镜由独立开关 loupeEnabled 控制。 */
const allowAmbientMotion = computed(() => !motionPaused.value && !prefersReducedMotion())

/** 放大镜是否当前可见：独立于“暂停点阵”开关，仅由放大镜开关与指针位置决定。 */
const showLoupe = computed(
  () => loupeEnabled.value && loupeHovering.value && !overInteractiveUI.value,
)

/**
 * 掩膜全屏浮现规则：
 * - 掩膜模式下关闭放大镜 -> 整幅像素掩膜直接浮现于全屏；
 * - 掩膜模式下开启放大镜 -> 全屏保持纯净银盐混凝土底图，仅在 3× 放大镜扫过裂缝时镜内实时显影掩膜。
 */
const showFullMaskOverlay = computed(() => inspectMode.value === 'mask' && !loupeEnabled.value)

/** 计算 cover 模式下 1920×1080 标本图在全屏视口中的精确像素摆放矩形。 */
const renderRect = computed(() => {
  const vw = Math.max(1, stageBox.value.width)
  const vh = Math.max(1, stageBox.value.height)
  const scale = Math.max(vw / SPECIMEN_W, vh / SPECIMEN_H)
  const width = SPECIMEN_W * scale
  const height = SPECIMEN_H * scale
  return {
    scale,
    width,
    height,
    left: (vw - width) / 2,
    top: (vh - height) / 2,
  }
})

const specimenPlaneStyle = computed(() => ({
  left: `${renderRect.value.left.toFixed(1)}px`,
  top: `${renderRect.value.top.toFixed(1)}px`,
  width: `${renderRect.value.width.toFixed(1)}px`,
  height: `${renderRect.value.height.toFixed(1)}px`,
}))

const imageCoord = computed(() => {
  const r = renderRect.value
  const ix = Math.round((pointerX.value - r.left) / r.scale)
  const iy = Math.round((pointerY.value - r.top) / r.scale)
  return {
    x: Math.max(0, Math.min(SPECIMEN_W, ix)),
    y: Math.max(0, Math.min(SPECIMEN_H, iy)),
  }
})

const coordText = computed(
  () =>
    `${String(imageCoord.value.x).padStart(4, '0')} × ${String(imageCoord.value.y).padStart(4, '0')}`,
)

/** 3× 光学显微镜放大镜内部同步放大画布样式。 */
const loupeInnerStyle = computed(() => {
  const r = renderRect.value
  const relX = pointerX.value - r.left
  const relY = pointerY.value - r.top
  const half = LOUPE_SIZE / 2
  const tx = half - relX * LOUPE_ZOOM
  const ty = half - relY * LOUPE_ZOOM
  return {
    width: `${(r.width * LOUPE_ZOOM).toFixed(1)}px`,
    height: `${(r.height * LOUPE_ZOOM).toFixed(1)}px`,
    transform: `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0)`,
  }
})

function syncStageSize(): void {
  const el = stageRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  stageBox.value = {
    width: rect.width || window.innerWidth || 1440,
    height: rect.height || window.innerHeight || 900,
  }
}

function runScanWipe(targetEl: HTMLElement | null): void {
  const scanLine = scanLineRef.value
  if (!targetEl || !scanLine) return

  sweepTl?.kill()
  if (prefersReducedMotion()) {
    gsap.set(targetEl, { clipPath: 'inset(0 0% 0 0)' })
    gsap.set(scanLine, { opacity: 0 })
    return
  }

  const proxy = { progress: 0 }
  sweepTl = gsap.timeline()
  sweepTl
    .set(scanLine, { left: '0%', opacity: 0.95 })
    .set(targetEl, { clipPath: 'inset(0 100% 0 0)' })
    .to(
      proxy,
      {
        progress: 100,
        duration: 0.66,
        ease: 'power3.inOut',
        onUpdate: () => {
          const remain = Math.max(0, 100 - proxy.progress)
          targetEl.style.clipPath = `inset(0 ${remain.toFixed(2)}% 0 0)`
          scanLine.style.left = `${proxy.progress.toFixed(2)}%`
        },
      },
      0,
    )
    .to(scanLine, { opacity: 0, duration: 0.2, ease: 'power2.out' }, 0.54)
}

function switchInspectMode(next: 'mask' | 'bbox'): void {
  if (inspectMode.value === next) return
  inspectMode.value = next

  if (next === 'bbox') {
    runScanWipe(bboxLayerRef.value)
  } else if (!loupeEnabled.value) {
    runScanWipe(maskLayerRef.value)
  }
}

function toggleLoupe(): void {
  loupeEnabled.value = !loupeEnabled.value
  if (inspectMode.value === 'mask' && !loupeEnabled.value) {
    runScanWipe(maskLayerRef.value)
  }
}

function updateFloatingCard(normX: number, normY: number, stabilized: boolean): void {
  if (!allowAmbientMotion.value) {
    quickCardX?.(0)
    quickCardY?.(0)
    quickCardRotY?.(0)
    quickCardRotX?.(0)
    return
  }
  const factor = stabilized ? 0.28 : 1
  quickCardX?.(normX * 12 * factor)
  quickCardY?.(normY * 9 * factor)
  quickCardRotY?.(stabilized ? 0 : normX * 2.2)
  quickCardRotX?.(stabilized ? 0 : -normY * 1.8)
}

function onMouseMove(event: MouseEvent): void {
  const w = window.innerWidth || 1280
  const h = window.innerHeight || 800
  const nx = Number(((event.clientX / w - 0.5) * 2).toFixed(3))
  const ny = Number(((event.clientY / h - 0.5) * 2).toFixed(3))
  mx.value = nx
  my.value = ny
  updateFloatingCard(nx, ny, overInteractiveUI.value)
}

function onMouseLeave(): void {
  mx.value = 0
  my.value = 0
  loupeHovering.value = false
  updateFloatingCard(0, 0, true)
}

function onStagePointerMove(event: PointerEvent): void {
  const el = stageRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  const px = event.clientX - rect.left
  const py = event.clientY - rect.top
  pointerX.value = px
  pointerY.value = py
  loupeHovering.value = true

  if (!prefersReducedMotion() && quickLoupeX && quickLoupeY) {
    quickLoupeX(px)
    quickLoupeY(py)
  } else if (loupeRef.value) {
    loupeRef.value.style.transform = `translate3d(${px}px, ${py}px, 0)`
  }
}

function onStagePointerLeave(): void {
  loupeHovering.value = false
}

function onEnterInteractiveUI(): void {
  overInteractiveUI.value = true
  updateFloatingCard(mx.value, my.value, true)
}

function onLeaveInteractiveUI(): void {
  overInteractiveUI.value = false
  updateFloatingCard(mx.value, my.value, false)
}

const parallaxStyle = computed(() => ({
  '--mx': String(mx.value),
  '--my': String(my.value),
}))

const canSubmit = computed(
  () => tokenInput.value.trim().length > 0 && projectInput.value.trim().length > 0,
)

const redirectTarget = computed(() => {
  const target = route.query.redirect
  if (typeof target !== 'string' || !target.startsWith('/') || target.startsWith('//')) {
    return '/'
  }
  const resolved = router.resolve(target)
  if (!resolved.name || resolved.name === 'setup' || resolved.name === 'not-found') return '/'
  return resolved.fullPath
})

function submit(): void {
  if (!canSubmit.value) return
  submitError.value = null
  try {
    session.connect(tokenInput.value, projectInput.value)
    void router.replace(redirectTarget.value)
  } catch (error) {
    submitError.value = toMessage(error)
  }
}

useGsapScope(rootRef, ({ reducedMotion }) => {
  if (reducedMotion) return
  const tl = gsap.timeline({ defaults: { ease: 'expo.out', duration: 0.85 } })
  tl.from('.specimen-photo', { scale: 1.035, opacity: 0.4, duration: 1.1 }, 0)
    .from('.optical-dock', { opacity: 0, y: 14, duration: 0.6 }, 0.24)
    .from('.floating-panel', { opacity: 0, y: 18, duration: 0.68 }, 0.16)
})

onMounted(() => {
  syncStageSize()
  window.addEventListener('resize', syncStageSize)

  if (!prefersReducedMotion()) {
    floatCtx = gsap.context(() => {
      if (loupeRef.value) {
        gsap.set(loupeRef.value, { x: pointerX.value, y: pointerY.value })
        quickLoupeX = gsap.quickTo(loupeRef.value, 'x', { duration: 0.11, ease: 'power3.out' })
        quickLoupeY = gsap.quickTo(loupeRef.value, 'y', { duration: 0.11, ease: 'power3.out' })
      }
      if (panelRef.value) {
        quickCardX = gsap.quickTo(panelRef.value, 'x', { duration: 0.65, ease: 'power3.out' })
        quickCardY = gsap.quickTo(panelRef.value, 'y', { duration: 0.65, ease: 'power3.out' })
        quickCardRotY = gsap.quickTo(panelRef.value, 'rotationY', {
          duration: 0.72,
          ease: 'power3.out',
        })
        quickCardRotX = gsap.quickTo(panelRef.value, 'rotationX', {
          duration: 0.72,
          ease: 'power3.out',
        })
      }
    })
  }
})

onUnmounted(() => {
  window.removeEventListener('resize', syncStageSize)
  sweepTl?.kill()
  sweepTl = null
  quickLoupeX = null
  quickLoupeY = null
  quickCardX = null
  quickCardY = null
  quickCardRotY = null
  quickCardRotX = null
  floatCtx?.revert()
  floatCtx = null
})
</script>

<template>
  <ClickSpark dark-color="#7ef2ff" light-color="#e03e2d">
    <div
      ref="rootRef"
      class="setup"
      :style="parallaxStyle"
      @mousemove="onMouseMove"
      @mouseleave="onMouseLeave"
    >
      <!-- 全屏 100% 沉浸式银盐黑白桥梁混凝土光学暗房视窗 -->
      <section
        ref="stageRef"
        class="holo-stage"
        :class="{ 'is-loupe-cursor': loupeEnabled && !overInteractiveUI }"
        aria-label="桥梁混凝土裂缝银盐光学扫描视窗"
        @pointermove="onStagePointerMove"
        @pointerleave="onStagePointerLeave"
      >
        <!-- 精确像素锁定的 1920×1080 摄影标本与真实像素掩膜层 -->
        <div class="specimen-plane" :style="specimenPlaneStyle">
          <img
            class="specimen-photo"
            :src="SPECIMEN_PHOTO_SRC"
            alt="桥梁预制混凝土箱梁裂缝银盐黑白微距摄影标本"
            draggable="false"
          />

          <!-- 模式 A（关闭放大镜时全屏浮现）：逐像素精确贴合裂缝本体的高对比电光青分割掩膜 -->
          <div
            ref="maskLayerRef"
            class="overlay-layer mask-overlay"
            :class="{ 'is-active': showFullMaskOverlay }"
          >
            <img
              class="mask-img"
              :src="SPECIMEN_MASK_SRC"
              alt=""
              aria-hidden="true"
              draggable="false"
            />
            <div
              class="crack-callout mono"
              :style="{ left: `${WIDEST_PCT.x}%`, top: `${WIDEST_PCT.y}%` }"
              aria-hidden="true"
            >
              <span class="callout-dot" />
              <span class="callout-stem" />
              <span class="callout-tag">0.38 mm · {{ MASK_PIXELS }} px</span>
            </div>
          </div>

          <!-- 模式 B（高对比强化）：朱红斜线外接框对比层，一眼凸显 98.55% 冗余面积 -->
          <div
            ref="bboxLayerRef"
            class="overlay-layer bbox-overlay"
            :class="{ 'is-active': inspectMode === 'bbox' }"
          >
            <img
              class="mask-img is-contrast-crack"
              :src="SPECIMEN_MASK_SRC"
              alt=""
              aria-hidden="true"
              draggable="false"
            />
            <div
              class="bbox-rect"
              :style="{
                left: `${BBOX_PCT.left}%`,
                top: `${BBOX_PCT.top}%`,
                width: `${BBOX_PCT.width}%`,
                height: `${BBOX_PCT.height}%`,
              }"
            >
              <span class="bbox-corner c-tl" />
              <span class="bbox-corner c-tr" />
              <span class="bbox-corner c-bl" />
              <span class="bbox-corner c-br" />
              <span class="bbox-caption mono">
                外接框 {{ BBOX_PIXELS }} px · 冗余面积 {{ REDUNDANT_RATIO }}（裂隙仅 {{ MASK_RATIO }}）
              </span>
              <span class="bbox-size-tag mono">935 × 544 px</span>
            </div>
          </div>
        </div>

        <!-- 暗房边缘自然压暗 -->
        <div class="darkroom-vignette" aria-hidden="true" />

        <!-- 模式/全屏掩膜切换 1px 激光扫描线 -->
        <div
          ref="scanLineRef"
          class="laser-scanline"
          :class="inspectMode === 'mask' ? 'is-cyan' : 'is-red'"
          aria-hidden="true"
        />

        <!-- 独立的 3.0× 实时光学显微镜放大镜（掩膜模式下移至裂缝即在镜片内显影高亮青色掩膜） -->
        <div
          ref="loupeRef"
          class="optical-loupe"
          :class="{ 'is-active': showLoupe }"
          aria-hidden="true"
        >
          <div class="loupe-lens">
            <div class="loupe-zoom-stage" :style="loupeInnerStyle">
              <img class="loupe-img" :src="SPECIMEN_PHOTO_SRC" alt="" draggable="false" />
              <img
                class="loupe-img"
                :class="{ 'is-dim': inspectMode === 'bbox' }"
                :src="SPECIMEN_MASK_SRC"
                alt=""
                draggable="false"
              />
              <div
                v-if="inspectMode === 'bbox'"
                class="loupe-bbox"
                :style="{
                  left: `${BBOX_PCT.left}%`,
                  top: `${BBOX_PCT.top}%`,
                  width: `${BBOX_PCT.width}%`,
                  height: `${BBOX_PCT.height}%`,
                }"
              />
            </div>

            <div class="loupe-pixel-grid" />
            <div class="loupe-reticle" />
            <div class="loupe-glass-sheen" />
          </div>

          <span class="loupe-rim-tag mono">
            3.0× {{ inspectMode === 'mask' ? 'MASK' : 'BBOX' }} · {{ coordText }}
          </span>
        </div>

        <!-- 极简左上品牌标 -->
        <header
          class="stage-topbar"
          @pointerenter="onEnterInteractiveUI"
          @pointerleave="onLeaveInteractiveUI"
        >
          <div class="brand-lockup">
            <span class="brand-mark" aria-hidden="true" />
            <strong class="brand-title">桥智巡</strong>
            <span class="brand-sub">桥梁病害光学巡检</span>
          </div>
        </header>

        <!-- 显眼悬浮光学控制坞：紧邻裂缝视窗下方，聚合“像素掩膜 / 外接框对比”与独立“放大镜 3×”开关 -->
        <div
          class="optical-dock"
          role="toolbar"
          aria-label="光学检测视图与放大镜控制"
          @pointerenter="onEnterInteractiveUI"
          @pointerleave="onLeaveInteractiveUI"
        >
          <div class="mode-switch" role="group" aria-label="切换像素掩膜与外接框对比">
            <button
              type="button"
              class="mode-btn"
              :class="{ 'is-on is-mask': inspectMode === 'mask' }"
              :aria-pressed="inspectMode === 'mask'"
              @click="switchInspectMode('mask')"
            >
              <span class="mode-dot" aria-hidden="true" />
              <span>像素掩膜</span>
            </button>
            <button
              type="button"
              class="mode-btn"
              :class="{ 'is-on is-bbox': inspectMode === 'bbox' }"
              :aria-pressed="inspectMode === 'bbox'"
              @click="switchInspectMode('bbox')"
            >
              <span class="mode-dot is-bbox" aria-hidden="true" />
              <span>外接框对比</span>
            </button>
          </div>

          <span class="dock-divider" aria-hidden="true" />

          <button
            type="button"
            class="loupe-toggle-btn"
            :class="{ 'is-enabled': loupeEnabled }"
            :aria-pressed="loupeEnabled"
            @click="toggleLoupe"
          >
            <span class="loupe-icon" aria-hidden="true" />
            <span>{{ loupeEnabled ? '放大镜 3×：开' : '放大镜 3×：关' }}</span>
          </button>

          <span class="dock-hint">
            {{
              inspectMode === 'mask'
                ? loupeEnabled
                  ? '移至裂缝局部显影掩膜'
                  : '全屏像素掩膜已浮现'
                : '外接框冗余 98.55%'
            }}
          </span>
        </div>

        <!-- 右侧随鼠标轻微浮动的锐利磨砂暗色登录卡片 -->
        <main class="floating-shell">
          <div
            ref="panelRef"
            class="floating-panel"
            @pointerenter="onEnterInteractiveUI"
            @pointerleave="onLeaveInteractiveUI"
          >
            <div class="panel-head">
              <h1 class="panel-title">
                <DecryptedText text="连接后端" :speed="22" :max-iterations="2" />
              </h1>
              <p class="panel-lead">
                <BlurText text="输入本地令牌与项目标识，进入光学巡检工作台。" />
              </p>
            </div>

            <form class="form" @submit.prevent="submit">
              <label class="field" for="token">
                <span class="field-top">
                  <span class="field-label">操作员令牌</span>
                  <span class="field-env mono">XUNZHENG_API_TOKEN</span>
                </span>
                <div class="input-shell">
                  <input
                    id="token"
                    v-model="tokenInput"
                    :type="showToken ? 'text' : 'password'"
                    autocomplete="off"
                    spellcheck="false"
                    placeholder="输入本地操作员令牌"
                    required
                  />
                  <button
                    type="button"
                    class="toggle-secret mono"
                    :aria-label="showToken ? '隐藏令牌' : '显示令牌'"
                    @click="showToken = !showToken"
                  >
                    {{ showToken ? '隐藏' : '显示' }}
                  </button>
                </div>
              </label>

              <label class="field" for="project">
                <span class="field-top">
                  <span class="field-label">项目标识</span>
                  <span class="field-env mono">XUNZHENG_PROJECTS</span>
                </span>
                <input
                  id="project"
                  v-model="projectInput"
                  type="text"
                  autocomplete="off"
                  spellcheck="false"
                  placeholder="例如 project-1"
                  required
                />
              </label>

              <p v-if="submitError" class="error" role="alert">{{ submitError }}</p>

              <div class="submit-row">
                <Magnet block :disabled="!canSubmit" :strength="10" :max-offset="4">
                  <StarBorder
                    :active="canSubmit && allowAmbientMotion"
                    color="#e03e2d"
                    radius="4px"
                    block
                  >
                    <GlareHover glare-color="#ffffff" :glare-opacity="0.22" radius="4px" block>
                      <button class="submit-btn" type="submit" :disabled="!canSubmit">
                        <span>进入平台</span>
                        <span class="submit-arrow mono" aria-hidden="true">→</span>
                      </button>
                    </GlareHover>
                  </StarBorder>
                </Magnet>
              </div>
            </form>

            <p class="panel-note">凭证仅保存在当前标签页会话存储中</p>
          </div>
        </main>

        <!-- 极简底栏 -->
        <footer
          class="stage-bottom"
          @pointerenter="onEnterInteractiveUI"
          @pointerleave="onLeaveInteractiveUI"
        >
          <div class="bottom-fact">
            <span class="fact-coord mono">{{ coordText }} px</span>
            <span class="fact-sep" aria-hidden="true">·</span>
            <span class="fact-text">掩膜面积仅占外接框 {{ MASK_RATIO }}，框面积不等于病害面积</span>
          </div>

          <RouterLink class="status-pill" to="/endpoints">
            <span class="pill-dot" aria-hidden="true" />
            <span>接口状态</span>
            <span class="pill-count mono">{{ implementedCount }}/{{ ENDPOINTS.length }}</span>
          </RouterLink>
        </footer>
      </section>
    </div>
  </ClickSpark>
</template>

<style scoped>
.setup {
  min-height: 100svh;
  background: #080a0e;
}

.holo-stage {
  position: relative;
  width: 100%;
  min-height: 100svh;
  overflow: hidden;
  background: #080a0e;
  cursor: default;
}

.holo-stage.is-loupe-cursor {
  cursor: crosshair;
}

/* ==================== 1920×1080 银盐混凝土摄影与精准掩膜层 ==================== */
.specimen-plane {
  position: absolute;
  z-index: 1;
  user-select: none;
  pointer-events: none;
}

.specimen-photo {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  filter: contrast(1.06) brightness(0.96);
}

.overlay-layer {
  position: absolute;
  inset: 0;
  opacity: 0;
  transition: opacity 0.28s ease;
}

.overlay-layer.is-active {
  opacity: 1;
}

.mask-img {
  display: block;
  width: 100%;
  height: 100%;
}

.mask-img.is-contrast-crack {
  opacity: 0.72;
}

/* 裂宽微引线标注（全屏掩膜浮现时展示） */
.crack-callout {
  position: absolute;
  transform: translate(0, -100%);
  display: inline-flex;
  align-items: flex-end;
  gap: 6px;
}

.callout-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--signal);
  box-shadow: 0 0 0 3px rgba(224, 62, 45, 0.34);
  transform: translate(-3px, 3px);
}

.callout-stem {
  width: 28px;
  height: 1px;
  background: rgba(241, 245, 249, 0.58);
  transform: rotate(-36deg) translate(-2px, -9px);
  transform-origin: left center;
}

.callout-tag {
  transform: translate(-10px, -20px);
  padding: 3px 9px;
  border-radius: 3px;
  background: rgba(9, 12, 17, 0.88);
  border: 1px solid rgba(34, 232, 255, 0.36);
  color: #e2f9ff;
  font-size: 11px;
  letter-spacing: 0.06em;
  white-space: nowrap;
}

/* 高对比强化的外接检测框对比层（醒目朱红斜线 + 外光晕 + 尺寸标牌） */
.bbox-rect {
  position: absolute;
  border: 2px dashed #ff4d3d;
  background:
    repeating-linear-gradient(
      -45deg,
      rgba(255, 77, 61, 0.26) 0px,
      rgba(255, 77, 61, 0.26) 2px,
      transparent 2px,
      transparent 11px
    ),
    rgba(224, 62, 45, 0.17);
  box-shadow:
    inset 0 0 36px rgba(224, 62, 45, 0.22),
    0 0 28px rgba(224, 62, 45, 0.26);
}

.bbox-corner {
  position: absolute;
  width: 16px;
  height: 16px;
  border-color: #ff6b5b;
  border-style: solid;
  filter: drop-shadow(0 0 6px rgba(255, 77, 61, 0.7));
}

.c-tl {
  top: -2px;
  left: -2px;
  border-width: 3px 0 0 3px;
}
.c-tr {
  top: -2px;
  right: -2px;
  border-width: 3px 3px 0 0;
}
.c-bl {
  bottom: -2px;
  left: -2px;
  border-width: 0 0 3px 3px;
}
.c-br {
  bottom: -2px;
  right: -2px;
  border-width: 0 3px 3px 0;
}

.bbox-caption {
  position: absolute;
  top: -34px;
  left: 0;
  padding: 4px 11px;
  border-radius: 4px;
  background: rgba(24, 9, 10, 0.92);
  border: 1px solid rgba(255, 94, 78, 0.72);
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.45);
  color: #ffd0ca;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.bbox-size-tag {
  position: absolute;
  right: 8px;
  bottom: 8px;
  padding: 2px 8px;
  border-radius: 3px;
  background: rgba(24, 9, 10, 0.86);
  border: 1px solid rgba(255, 94, 78, 0.5);
  color: #ffb3aa;
  font-size: 10.5px;
  letter-spacing: 0.08em;
}

.darkroom-vignette {
  position: absolute;
  inset: 0;
  z-index: 4;
  pointer-events: none;
  background:
    linear-gradient(90deg, rgba(6, 8, 12, 0.2) 0%, transparent 32%, rgba(6, 8, 12, 0.62) 100%),
    radial-gradient(ellipse 74% 72% at 38% 50%, transparent 45%, rgba(5, 7, 10, 0.72) 100%);
}

.laser-scanline {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 2px;
  opacity: 0;
  z-index: 12;
  pointer-events: none;
}

.laser-scanline.is-cyan {
  background: #67f3ff;
  box-shadow: 0 0 20px 2px rgba(0, 224, 248, 0.8);
}

.laser-scanline.is-red {
  background: #ff5e4e;
  box-shadow: 0 0 20px 2px rgba(224, 62, 45, 0.85);
}

/* ==================== 3.0× 实时光学显微镜放大镜（Loupe） ==================== */
.optical-loupe {
  position: absolute;
  top: 0;
  left: 0;
  width: 196px;
  height: 196px;
  margin-left: -98px;
  margin-top: -98px;
  z-index: 14;
  pointer-events: none;
  opacity: 0;
  transition: opacity 0.2s ease;
  will-change: transform;
}

.optical-loupe.is-active {
  opacity: 1;
}

.loupe-lens {
  position: relative;
  width: 100%;
  height: 100%;
  border-radius: 50%;
  overflow: hidden;
  background: #080a0e;
  border: 1.5px solid rgba(255, 255, 255, 0.34);
  box-shadow:
    0 22px 54px rgba(0, 0, 0, 0.72),
    0 0 0 1px rgba(0, 0, 0, 0.65),
    inset 0 0 24px rgba(0, 0, 0, 0.48);
}

.loupe-zoom-stage {
  position: absolute;
  top: 0;
  left: 0;
  will-change: transform;
}

.loupe-img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.loupe-img.is-dim {
  opacity: 0.48;
}

.loupe-bbox {
  position: absolute;
  border: 2.5px dashed #ff4d3d;
  background: rgba(224, 62, 45, 0.2);
}

.loupe-pixel-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(to right, rgba(255, 255, 255, 0.11) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255, 255, 255, 0.11) 1px, transparent 1px);
  background-size: 9px 9px;
}

.loupe-reticle {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 18px;
  height: 18px;
  transform: translate(-50%, -50%);
}

.loupe-reticle::before,
.loupe-reticle::after {
  content: '';
  position: absolute;
  background: rgba(224, 62, 45, 0.92);
}

.loupe-reticle::before {
  left: 0;
  right: 0;
  top: 50%;
  height: 1px;
}

.loupe-reticle::after {
  top: 0;
  bottom: 0;
  left: 50%;
  width: 1px;
}

.loupe-glass-sheen {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  background: radial-gradient(
    circle at 30% 24%,
    rgba(255, 255, 255, 0.16) 0%,
    transparent 45%,
    rgba(0, 0, 0, 0.32) 100%
  );
}

.loupe-rim-tag {
  position: absolute;
  bottom: -24px;
  left: 50%;
  transform: translateX(-50%);
  padding: 2px 8px;
  border-radius: 3px;
  background: rgba(8, 10, 14, 0.9);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #e2e8f0;
  font-size: 10px;
  letter-spacing: 0.08em;
  white-space: nowrap;
}

/* ==================== 极简左上品牌标 ==================== */
.stage-topbar {
  position: fixed;
  top: 0;
  left: 0;
  height: var(--setup-top-rail);
  padding: 0 32px;
  display: flex;
  align-items: center;
  z-index: 30;
  cursor: default;
}

.brand-lockup {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 8px;
  height: 8px;
  border-radius: 1px;
  background: var(--signal);
}

.brand-title {
  font-family: var(--font-serif);
  font-size: 16px;
  font-weight: 700;
  color: #f8fafc;
  letter-spacing: 0.02em;
}

.brand-sub {
  font-size: 12px;
  color: rgba(226, 232, 240, 0.58);
  padding-left: 8px;
  border-left: 1px solid rgba(255, 255, 255, 0.16);
}

/* ==================== 显眼悬浮光学控制坞（裂缝正下方核心操作区） ==================== */
.optical-dock {
  position: fixed;
  left: clamp(28px, 6vw, 88px);
  bottom: 74px;
  z-index: 30;
  cursor: default;
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 8px 14px 8px 10px;
  border-radius: 8px;
  background: rgba(11, 14, 20, 0.84);
  backdrop-filter: blur(22px) saturate(140%);
  -webkit-backdrop-filter: blur(22px) saturate(140%);
  border: 1px solid rgba(255, 255, 255, 0.18);
  box-shadow:
    0 20px 52px rgba(0, 0, 0, 0.65),
    inset 0 1px 0 rgba(255, 255, 255, 0.14);
}

.mode-switch {
  display: inline-flex;
  padding: 2px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.mode-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 36px;
  padding: 0 15px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: rgba(226, 232, 240, 0.72);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color 0.2s ease,
    border-color 0.2s ease,
    color 0.2s ease,
    box-shadow 0.2s ease;
}

.mode-btn:hover:not(.is-on) {
  color: #ffffff;
}

.mode-btn.is-on.is-mask {
  background: rgba(0, 210, 235, 0.18);
  border-color: rgba(34, 232, 255, 0.55);
  color: #e8fcff;
  box-shadow: 0 0 18px rgba(0, 210, 235, 0.18);
}

.mode-btn.is-on.is-bbox {
  background: rgba(224, 62, 45, 0.24);
  border-color: rgba(255, 94, 78, 0.68);
  color: #ffe7e4;
  box-shadow: 0 0 18px rgba(224, 62, 45, 0.24);
}

.mode-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(226, 232, 240, 0.35);
}

.mode-btn.is-on.is-mask .mode-dot {
  background: #22e8ff;
  box-shadow: 0 0 8px rgba(34, 232, 255, 0.9);
}

.mode-btn.is-on.is-bbox .mode-dot.is-bbox {
  background: #ff5e4e;
  box-shadow: 0 0 8px rgba(255, 94, 78, 0.95);
}

.dock-divider {
  width: 1px;
  height: 22px;
  background: rgba(255, 255, 255, 0.14);
}

.loupe-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  padding: 0 13px;
  border-radius: 5px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(255, 255, 255, 0.05);
  color: rgba(203, 213, 225, 0.78);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    background-color 0.2s ease,
    color 0.2s ease;
}

.loupe-toggle-btn:hover {
  border-color: rgba(255, 255, 255, 0.36);
  color: #ffffff;
}

.loupe-toggle-btn.is-enabled {
  border-color: rgba(244, 245, 247, 0.42);
  background: rgba(244, 245, 247, 0.12);
  color: #ffffff;
}

.loupe-icon {
  position: relative;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  border: 1.5px solid currentColor;
  display: inline-block;
}

.loupe-icon::after {
  content: '';
  position: absolute;
  right: -3px;
  bottom: -3px;
  width: 4px;
  height: 1.5px;
  background: currentColor;
  transform: rotate(45deg);
}

.dock-hint {
  font-size: 11px;
  color: rgba(148, 163, 184, 0.82);
  padding-left: 2px;
}

/* ==================== 右侧随鼠标轻微浮动的锐利磨砂暗色登录卡片 ==================== */
.floating-shell {
  position: relative;
  z-index: 20;
  min-height: 100svh;
  padding: calc(var(--setup-top-rail) + 20px) clamp(24px, 5vw, 72px)
    calc(var(--setup-bottom-rail) + 20px);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  perspective: 1100px;
  pointer-events: none;
}

.floating-panel {
  pointer-events: auto;
  cursor: default;
  width: 100%;
  max-width: 376px;
  padding: 36px 32px 30px;
  border-radius: 6px;
  background: rgba(11, 13, 18, 0.74);
  backdrop-filter: blur(26px) saturate(135%);
  -webkit-backdrop-filter: blur(26px) saturate(135%);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow:
    0 38px 94px rgba(0, 0, 0, 0.74),
    0 12px 28px rgba(0, 0, 0, 0.45),
    inset 0 1px 0 rgba(255, 255, 255, 0.12);
  display: flex;
  flex-direction: column;
  gap: 24px;
  transform-style: preserve-3d;
  will-change: transform;
}

.panel-head {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.panel-title {
  font-family: var(--font-serif);
  font-size: 32px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #f8fafc;
}

.panel-lead {
  font-size: 13px;
  color: rgba(203, 213, 225, 0.74);
  line-height: 1.6;
}

.form {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.field-label {
  font-size: 12px;
  font-weight: 600;
  color: rgba(241, 245, 249, 0.9);
}

.field-env {
  font-size: 9.5px;
  color: rgba(148, 163, 184, 0.62);
  letter-spacing: 0.08em;
}

.input-shell {
  position: relative;
  display: flex;
  align-items: center;
}

.field input {
  width: 100%;
  height: 45px;
  padding: 0 14px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: var(--radius-precision);
  background: rgba(255, 255, 255, 0.05);
  color: #f8fafc;
  font-family: var(--font-mono);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  outline: none;
  transition:
    border-color 0.2s ease,
    background-color 0.2s ease,
    box-shadow 0.2s ease;
}

.input-shell input {
  padding-right: 58px;
}

.field input::placeholder {
  color: rgba(148, 163, 184, 0.45);
}

.field input:focus {
  border-color: rgba(255, 255, 255, 0.55);
  background: rgba(255, 255, 255, 0.08);
  box-shadow: inset 3px 0 0 var(--signal);
}

.field input:-webkit-autofill,
.field input:-webkit-autofill:hover,
.field input:-webkit-autofill:focus,
.field input:-webkit-autofill:active {
  -webkit-box-shadow: 0 0 0 1000px #121620 inset !important;
  -webkit-text-fill-color: #f8fafc !important;
  caret-color: #f8fafc;
  transition: background-color 99999s ease-in-out 0s;
}

.toggle-secret {
  position: absolute;
  right: 8px;
  height: 26px;
  padding: 0 8px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(226, 232, 240, 0.72);
  font-size: 11px;
  cursor: pointer;
  transition:
    border-color 0.18s ease,
    color 0.18s ease;
}

.toggle-secret:hover {
  border-color: rgba(255, 255, 255, 0.4);
  color: #ffffff;
}

.error {
  padding: 10px 12px;
  border-radius: var(--radius-precision);
  border-left: 3px solid var(--signal);
  background: rgba(224, 62, 45, 0.14);
  color: #fda4af;
  font-size: 12px;
  line-height: 1.5;
}

.submit-row {
  padding-top: 4px;
  width: 100%;
}

.submit-btn {
  width: 100%;
  height: 46px;
  padding: 0 20px;
  border: 1px solid #f4f5f7;
  border-radius: var(--radius-precision);
  background: #f4f5f7;
  color: #0b0e13;
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.02em;
  cursor: pointer;
  transition:
    background-color 0.2s var(--ease-out-expo),
    border-color 0.2s ease,
    color 0.2s ease;
}

.submit-btn:hover:not(:disabled) {
  background: #ffffff;
  border-color: #ffffff;
}

.submit-btn:disabled {
  background: rgba(255, 255, 255, 0.09);
  border-color: rgba(255, 255, 255, 0.16);
  color: rgba(203, 213, 225, 0.56);
  cursor: not-allowed;
}

.submit-arrow {
  font-size: 16px;
  color: var(--signal);
  transition: transform 0.22s var(--ease-out-expo);
}

.submit-btn:disabled .submit-arrow {
  color: rgba(203, 213, 225, 0.42);
}

.submit-btn:hover:not(:disabled) .submit-arrow {
  transform: translateX(4px);
}

.panel-note {
  font-size: 11px;
  color: rgba(148, 163, 184, 0.62);
  text-align: center;
}

/* ==================== 极简底栏 ==================== */
.stage-bottom {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  height: var(--setup-bottom-rail);
  padding: 0 32px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  z-index: 30;
  cursor: default;
}

.bottom-fact {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: rgba(226, 232, 240, 0.68);
}

.fact-coord {
  color: #f1f5f9;
  letter-spacing: 0.08em;
}

.fact-sep {
  opacity: 0.4;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(11, 13, 18, 0.62);
  backdrop-filter: blur(12px);
  color: rgba(241, 245, 249, 0.88);
  font-size: 11px;
  font-weight: 600;
  text-decoration: none;
  transition:
    border-color 0.18s ease,
    background-color 0.18s ease,
    color 0.18s ease;
}

.status-pill:hover {
  border-color: rgba(255, 255, 255, 0.36);
  background: rgba(18, 22, 30, 0.85);
  color: #ffffff;
}

.pill-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--signal);
}

.pill-count {
  color: rgba(148, 163, 184, 0.8);
}

@media (max-width: 1040px) {
  .optical-dock {
    position: relative;
    left: auto;
    bottom: auto;
    margin: 12px 18px 0;
  }

  .dock-hint,
  .brand-sub,
  .fact-text,
  .fact-sep,
  .optical-loupe {
    display: none;
  }

  .stage-topbar {
    position: relative;
    padding: 0 18px;
  }

  .floating-shell {
    min-height: auto;
    padding: 20px 18px 80px;
    justify-content: center;
  }

  .stage-bottom {
    padding: 0 18px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .optical-loupe {
    display: none;
  }
}
</style>
