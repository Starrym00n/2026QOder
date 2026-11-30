<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { InferenceInstance } from '@/api/types'
import { bboxToDisplay, fitViewport, type Viewport } from '@/lib/geometry'
import {
  classColor,
  layoutBoxLabels,
  maskPlacement,
  maskTint,
  type LabelBoxInput,
} from '@/lib/inferenceOverlay'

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
  layer.fillStyle = maskTint(instance.class_id, 255, 0.38)
  layer.fillRect(0, 0, width, height)
  context.drawImage(offscreen, placement.left, placement.top, placement.width, placement.height)
  context.strokeStyle = color
  context.lineWidth = 1
  context.strokeRect(placement.left, placement.top, placement.width, placement.height)
}

interface BoxDraw {
  readonly box: { left: number; top: number; width: number; height: number }
  readonly color: string
  readonly label: string
  readonly labelWidth: number
}

/** 标签统一在框线之后绘制，先由纯函数避让重叠，再逐框描边与贴标签。 */
function drawBoxes(
  context: CanvasRenderingContext2D,
  instances: readonly InferenceInstance[],
  view: Viewport,
): void {
  const labelHeight = 16
  context.font = '11px Consolas, monospace'
  const draws: BoxDraw[] = []
  for (const instance of instances) {
    const box = bboxToDisplay(instance.bbox, view, props.imageSize)
    if (!box) continue
    const label = `${instance.class_name} ${instance.score.toFixed(2)}`
    draws.push({
      box,
      color: classColor(instance.class_id),
      label,
      labelWidth: context.measureText(label).width + 12,
    })
  }

  for (const draw of draws) {
    context.strokeStyle = draw.color
    context.lineWidth = 1.5
    context.strokeRect(draw.box.left, draw.box.top, draw.box.width, draw.box.height)
  }

  const inputs: LabelBoxInput[] = draws.map((draw) => ({
    ...draw.box,
    labelWidth: draw.labelWidth,
    labelHeight,
  }))
  const positions = layoutBoxLabels(inputs, size.value)
  draws.forEach((draw, index) => {
    const position = positions[index]!
    context.fillStyle = 'rgba(8, 10, 14, 0.86)'
    context.fillRect(position.x, position.y, draw.labelWidth, labelHeight)
    context.fillStyle = draw.color
    context.fillRect(position.x, position.y, 2.5, labelHeight)
    context.fillStyle = '#f8fafc'
    context.fillText(draw.label, position.x + 7, position.y + 11)
  })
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
    drawBoxes(context, props.instances, view)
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

.shell-darkroom .overlay-stage {
  background:
    linear-gradient(45deg, rgba(255, 255, 255, 0.025) 25%, transparent 25%) 0 0 / 16px 16px,
    linear-gradient(-45deg, rgba(255, 255, 255, 0.025) 25%, transparent 25%) 0 0 / 16px 16px,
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