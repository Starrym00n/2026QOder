<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { InferenceInstance } from '@/api/types'
import { bboxToDisplay, fitViewport, type Viewport } from '@/lib/geometry'
import { classColor, maskPlacement } from '@/lib/inferenceOverlay'

/**
 * 原图与实例叠加层：掩膜按类别着色，框与标签始终绘制在掩膜之上。
 *
 * 画布只做显示，不参与坐标写回；`viewport` 与后端“适应容器”语义一致。
 */
const props = defineProps<{
  imageUrl: string
  imageSize: { width: number; height: number }
  instances: readonly InferenceInstance[]
  showMasks: boolean
  showBoxes: boolean
}>()

const stageRef = ref<HTMLElement | null>(null)
const canvasRef = ref<HTMLCanvasElement | null>(null)
const size = ref({ width: 0, height: 0 })

const viewport = computed<Viewport>(() => {
  try {
    return fitViewport(props.imageSize, size.value)
  } catch {
    return { scale: 0, offsetX: 0, offsetY: 0 }
  }
})

const maskCache = new Map<InferenceInstance, HTMLImageElement>()
let observer: ResizeObserver | null = null

/** 测量容器尺寸并同步画布像素，避免高分屏模糊。 */
function measure(): void {
  const stage = stageRef.value
  const canvas = canvasRef.value
  if (!stage || !canvas) return
  const width = stage.clientWidth
  const height = stage.clientHeight
  if (width <= 0 || height <= 0) return
  const ratio = window.devicePixelRatio || 1
  const pixelWidth = Math.round(width * ratio)
  const pixelHeight = Math.round(height * ratio)
  if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
    canvas.width = pixelWidth
    canvas.height = pixelHeight
  }
  if (size.value.width !== width || size.value.height !== height) {
    size.value = { width, height }
  }
  draw()
}

/** 读取已解码的掩膜；首次加载完成后自动重绘。 */
function maskImage(instance: InferenceInstance): HTMLImageElement {
  const cached = maskCache.get(instance)
  if (cached) return cached
  const image = new Image()
  image.onload = () => draw()
  image.src = `data:image/png;base64,${instance.mask.data}`
  maskCache.set(instance, image)
  return image
}

function drawMask(
  context: CanvasRenderingContext2D,
  instance: InferenceInstance,
  view: Viewport,
  color: string,
): void {
  const placement = maskPlacement(instance.mask, view)
  if (!placement) return
  const image = maskImage(instance)
  if (!image.complete || image.naturalWidth === 0) return
  const width = Math.max(1, Math.round(placement.width))
  const height = Math.max(1, Math.round(placement.height))
  const offscreen = document.createElement('canvas')
  offscreen.width = width
  offscreen.height = height
  const layer = offscreen.getContext('2d')
  if (!layer) return
  layer.drawImage(image, 0, 0, width, height)
  layer.globalCompositeOperation = 'source-in'
  layer.fillStyle = color
  layer.fillRect(0, 0, width, height)
  context.globalAlpha = 0.38
  context.drawImage(offscreen, placement.left, placement.top, placement.width, placement.height)
  context.globalAlpha = 1
  context.strokeStyle = color
  context.lineWidth = 1
  context.strokeRect(placement.left, placement.top, placement.width, placement.height)
}

function drawBox(
  context: CanvasRenderingContext2D,
  instance: InferenceInstance,
  view: Viewport,
  color: string,
): void {
  const box = bboxToDisplay(instance.bbox, view, props.imageSize)
  if (!box) return
  context.strokeStyle = color
  context.lineWidth = 1.5
  context.strokeRect(box.left, box.top, box.width, box.height)
  const label = `${instance.class_name} ${instance.score.toFixed(2)}`
  context.font = '11px Consolas, monospace'
  const labelWidth = context.measureText(label).width + 10
  const labelHeight = 16
  const labelX = Math.max(0, box.left)
  const labelY = Math.max(0, box.top - labelHeight)
  context.fillStyle = 'rgba(22, 23, 25, 0.82)'
  context.fillRect(labelX, labelY, labelWidth, labelHeight)
  context.fillStyle = '#f9f8f4'
  context.fillText(label, labelX + 5, labelY + 11)
}

/** 清空画布后先绘掩膜、再绘框，保证标签不被半透明色覆盖。 */
function draw(): void {
  const canvas = canvasRef.value
  if (!canvas) return
  const context = canvas.getContext('2d')
  if (!context) return
  const ratio = window.devicePixelRatio || 1
  context.setTransform(ratio, 0, 0, ratio, 0, 0)
  context.clearRect(0, 0, canvas.width / ratio, canvas.height / ratio)
  const view = viewport.value
  if (view.scale <= 0) return
  if (props.showMasks) {
    for (const instance of props.instances) {
      drawMask(context, instance, view, classColor(instance.class_id))
    }
  }
  if (props.showBoxes) {
    for (const instance of props.instances) {
      drawBox(context, instance, view, classColor(instance.class_id))
    }
  }
}

watch(
  () => props.instances,
  () => {
    maskCache.clear()
    draw()
  },
)
watch([() => props.showMasks, () => props.showBoxes, viewport], draw)

onMounted(() => {
  measure()
  if (typeof ResizeObserver !== 'undefined' && stageRef.value) {
    observer = new ResizeObserver(measure)
    observer.observe(stageRef.value)
  }
  window.addEventListener('resize', measure)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
  window.removeEventListener('resize', measure)
  maskCache.clear()
})
</script>

<template>
  <div ref="stageRef" class="overlay-stage">
    <img
      class="overlay-image"
      :src="imageUrl"
      alt="桥检原图与病害掩膜叠加"
      @load="measure"
    />
    <canvas ref="canvasRef" class="overlay-canvas" aria-hidden="true" />
  </div>
</template>

<style scoped>
.overlay-stage {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 320px;
  overflow: hidden;
  background:
    linear-gradient(45deg, rgba(22, 23, 25, 0.035) 25%, transparent 25%) 0 0 / 16px 16px,
    linear-gradient(-45deg, rgba(22, 23, 25, 0.035) 25%, transparent 25%) 0 0 / 16px 16px,
    var(--bg-recessed);
}

.overlay-image {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  user-select: none;
}

.overlay-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
</style>