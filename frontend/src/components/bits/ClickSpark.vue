<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'

import { prefersReducedMotion } from '@/composables/useGsapScope'

/**
 * React Bits 风格“点击微激光火花”（ClickSpark，Vue 3 + Canvas 2D 原生移植版）。
 *
 * 点击容器内任意位置时，绽放 8 条精密放射状短激光刻度并在 320ms 内指数衰减；
 * 自动识别点击区域处于暗房区或浅色纸面区以切换对应色系，静息时零 rAF 开销。
 */
const props = withDefaults(
  defineProps<{
    sparkCount?: number
    sparkRadius?: number
    sparkLength?: number
    durationMs?: number
    darkColor?: string
    lightColor?: string
  }>(),
  {
    sparkCount: 8,
    sparkRadius: 22,
    sparkLength: 8,
    durationMs: 320,
    darkColor: '#00d2eb',
    lightColor: '#e03e2d',
  },
)

interface SparkItem {
  x: number
  y: number
  angle: number
  startTime: number
  color: string
}

const hostRef = ref<HTMLElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)

let ctx2d: CanvasRenderingContext2D | null = null
let rafId: number | null = null
let sparks: SparkItem[] = []
let dpr = 1

function syncCanvasSize(): void {
  const host = hostRef.value
  const canvas = canvasRef.value
  if (!host || !canvas || !ctx2d) return
  const rect = host.getBoundingClientRect()
  const width = Math.max(1, Math.round(rect.width || window.innerWidth || 1280))
  const height = Math.max(1, Math.round(rect.height || window.innerHeight || 800))
  dpr = Math.min(window.devicePixelRatio || 1, 1.5)
  canvas.width = Math.floor(width * dpr)
  canvas.height = Math.floor(height * dpr)
  canvas.style.width = `${width}px`
  canvas.style.height = `${height}px`
  ctx2d.setTransform(dpr, 0, 0, dpr, 0, 0)
}

function easeOutCubic(t: number): number {
  return 1 - (1 - t) ** 3
}

function renderFrame(now: number): void {
  if (!ctx2d || !canvasRef.value) {
    rafId = null
    return
  }

  const width = canvasRef.value.width / dpr
  const height = canvasRef.value.height / dpr
  ctx2d.clearRect(0, 0, width, height)

  const alive: SparkItem[] = []
  for (const item of sparks) {
    const elapsed = now - item.startTime
    if (elapsed >= props.durationMs) continue
    alive.push(item)

    const progress = elapsed / props.durationMs
    const eased = easeOutCubic(progress)
    const distance = eased * props.sparkRadius
    const length = props.sparkLength * (1 - eased)
    const cos = Math.cos(item.angle)
    const sin = Math.sin(item.angle)

    const x1 = item.x + cos * distance
    const y1 = item.y + sin * distance
    const x2 = item.x + cos * (distance + length)
    const y2 = item.y + sin * (distance + length)

    ctx2d.strokeStyle = item.color
    ctx2d.globalAlpha = Math.max(0, 1 - progress)
    ctx2d.lineWidth = 1.25
    ctx2d.beginPath()
    ctx2d.moveTo(x1, y1)
    ctx2d.lineTo(x2, y2)
    ctx2d.stroke()
  }
  ctx2d.globalAlpha = 1
  sparks = alive

  if (sparks.length > 0) {
    rafId = requestAnimationFrame(renderFrame)
  } else {
    rafId = null
  }
}

function onHostClick(event: MouseEvent): void {
  if (prefersReducedMotion() || !ctx2d || !hostRef.value) return
  const rect = hostRef.value.getBoundingClientRect()
  const x = event.clientX - rect.left
  const y = event.clientY - rect.top
  const target = event.target as HTMLElement | null
  const inDarkChamber = Boolean(target?.closest('.holo-stage'))
  const color = inDarkChamber ? props.darkColor : props.lightColor
  const now = performance.now()

  for (let i = 0; i < props.sparkCount; i += 1) {
    sparks.push({
      x,
      y,
      angle: (Math.PI * 2 * i) / props.sparkCount,
      startTime: now,
      color,
    })
  }

  if (rafId === null) {
    rafId = requestAnimationFrame(renderFrame)
  }
}

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas || typeof canvas.getContext !== 'function') return
  ctx2d = canvas.getContext('2d')
  if (!ctx2d) return
  syncCanvasSize()
  window.addEventListener('resize', syncCanvasSize)
})

onUnmounted(() => {
  if (rafId !== null) {
    cancelAnimationFrame(rafId)
    rafId = null
  }
  sparks = []
  window.removeEventListener('resize', syncCanvasSize)
  ctx2d = null
})
</script>

<template>
  <div ref="hostRef" class="click-spark-host" @click="onHostClick">
    <slot />
    <canvas ref="canvasRef" class="click-spark-canvas" aria-hidden="true" />
  </div>
</template>

<style scoped>
.click-spark-host {
  position: relative;
  width: 100%;
  min-height: 100%;
}

.click-spark-canvas {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 50;
}
</style>
