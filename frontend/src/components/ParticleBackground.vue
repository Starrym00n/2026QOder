<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'

import { prefersReducedMotion } from '@/composables/useGsapScope'

/**
 * React Bits 风格“弹性波纹测绘点阵场”（DotGrid，保留 ParticleBackground 文件与类名兼容）。
 *
 * 支持浅色图纸（light）与暗房光学叠加（dark）双主题：
 * 指针划过时，半径 156px 内的坐标微点产生平滑弹性排斥涟漪与光学提亮，
 * 离开后经阻尼回弹归位并自动停止 rAF 循环（静息零 CPU 开销）；
 * 在页面隐藏、暂停开关启用、减弱动态或无 2D 上下文环境（happy-dom）下安全降级。
 */
const props = withDefaults(
  defineProps<{
    paused?: boolean
    theme?: 'light' | 'dark'
  }>(),
  {
    paused: false,
    theme: 'light',
  },
)

interface DotNode {
  baseX: number
  baseY: number
  offsetX: number
  offsetY: number
}

const canvasRef = ref<HTMLCanvasElement | null>(null)
let ctx2d: CanvasRenderingContext2D | null = null
let rafId: number | null = null
let width = 0
let height = 0
let dpr = 1
let dots: DotNode[] = []
const pointer = { x: -9999, y: -9999, active: false }

const SPACING = 34
const INFLUENCE_RADIUS = 156
const MAX_PUSH = 13

function stopLoop(): void {
  if (rafId === null) return
  cancelAnimationFrame(rafId)
  rafId = null
}

function buildGrid(): void {
  dots = []
  const cols = Math.ceil(width / SPACING) + 1
  const rows = Math.ceil(height / SPACING) + 1
  for (let row = 0; row < rows; row += 1) {
    const baseY = row * SPACING + 16
    for (let col = 0; col < cols; col += 1) {
      const baseX = col * SPACING + 16
      dots.push({ baseX, baseY, offsetX: 0, offsetY: 0 })
    }
  }
}

function stepFrame(interactive: boolean): boolean {
  if (!ctx2d) return false
  ctx2d.clearRect(0, 0, width, height)

  const isDark = props.theme === 'dark'
  let needsMoreFrames = false

  for (let i = 0; i < dots.length; i += 1) {
    const dot = dots[i]!
    let targetX = 0
    let targetY = 0
    let ratio = 0

    if (interactive && pointer.active) {
      const dx = dot.baseX - pointer.x
      const dy = dot.baseY - pointer.y
      const dist = Math.hypot(dx, dy)
      if (dist > 0 && dist < INFLUENCE_RADIUS) {
        ratio = 1 - dist / INFLUENCE_RADIUS
        const ease = ratio * ratio
        targetX = (dx / dist) * ease * MAX_PUSH
        targetY = (dy / dist) * ease * MAX_PUSH
      }
    }

    dot.offsetX += (targetX - dot.offsetX) * 0.18
    dot.offsetY += (targetY - dot.offsetY) * 0.18

    if (Math.abs(targetX - dot.offsetX) > 0.08 || Math.abs(targetY - dot.offsetY) > 0.08) {
      needsMoreFrames = true
    } else {
      dot.offsetX = targetX
      dot.offsetY = targetY
    }

    const drawX = dot.baseX + dot.offsetX
    const drawY = dot.baseY + dot.offsetY
    const intensity = Math.min(1, ratio * 1.15)
    const radius = isDark ? 0.95 + intensity * 1.45 : 1 + intensity * 1.35

    let fill: string
    if (isDark) {
      fill =
        intensity > 0.04
          ? `rgba(130, 238, 255, ${(0.22 + intensity * 0.68).toFixed(3)})`
          : 'rgba(226, 232, 240, 0.14)'
    } else {
      fill =
        intensity > 0.04
          ? `rgba(217, 72, 30, ${(0.18 + intensity * 0.48).toFixed(3)})`
          : 'rgba(22, 23, 25, 0.075)'
    }

    ctx2d.beginPath()
    ctx2d.arc(drawX, drawY, radius, 0, Math.PI * 2)
    ctx2d.fillStyle = fill
    ctx2d.fill()
  }

  return needsMoreFrames
}

function runLoop(): void {
  rafId = null
  const interactive = !props.paused && !prefersReducedMotion() && !document.hidden
  const keepGoing = stepFrame(interactive)
  if (keepGoing && interactive) {
    rafId = requestAnimationFrame(runLoop)
  }
}

function scheduleRender(): void {
  if (!ctx2d) return
  if (props.paused || prefersReducedMotion() || document.hidden) {
    stopLoop()
    for (const dot of dots) {
      dot.offsetX = 0
      dot.offsetY = 0
    }
    stepFrame(false)
    return
  }
  if (rafId !== null) return
  rafId = requestAnimationFrame(runLoop)
}

function syncSize(): void {
  const canvas = canvasRef.value
  if (!canvas || !ctx2d) return
  width = window.innerWidth || 1280
  height = window.innerHeight || 800
  dpr = Math.min(window.devicePixelRatio || 1, 1.5)
  canvas.width = Math.floor(width * dpr)
  canvas.height = Math.floor(height * dpr)
  canvas.style.width = `${width}px`
  canvas.style.height = `${height}px`
  ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0)
  buildGrid()
  stepFrame(!props.paused && !prefersReducedMotion())
}

function onPointerMove(event: PointerEvent): void {
  pointer.x = event.clientX
  pointer.y = event.clientY
  pointer.active = true
  scheduleRender()
}

function onPointerLeave(): void {
  pointer.active = false
  pointer.x = -9999
  pointer.y = -9999
  scheduleRender()
}

function onVisibilityChange(): void {
  if (document.hidden) {
    stopLoop()
  } else {
    scheduleRender()
  }
}

watch(
  () => [props.paused, props.theme] as const,
  () => {
    scheduleRender()
  },
)

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas || typeof canvas.getContext !== 'function') return
  ctx2d = canvas.getContext('2d')
  if (!ctx2d) return

  syncSize()
  window.addEventListener('resize', syncSize)
  window.addEventListener('pointermove', onPointerMove, { passive: true })
  window.addEventListener('pointerleave', onPointerLeave)
  document.addEventListener('visibilitychange', onVisibilityChange)
})

onUnmounted(() => {
  stopLoop()
  window.removeEventListener('resize', syncSize)
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerleave', onPointerLeave)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  ctx2d = null
  dots = []
})
</script>

<template>
  <canvas
    ref="canvasRef"
    class="particle-canvas"
    :class="{ 'is-dark-overlay': theme === 'dark' }"
    aria-hidden="true"
  />
</template>

<style scoped>
.particle-canvas {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  pointer-events: none;
  z-index: 0;
}

/* 暗房全屏沉浸页叠加于混凝土摄影层之上、悬浮玻璃登录面板之下，确保鼠标涟漪清晰可见 */
.particle-canvas.is-dark-overlay {
  z-index: 8;
}
</style>
