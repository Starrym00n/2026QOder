<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { lineLength, type ImagePoint, type PixelRect, type ScaleLine } from '@/lib/quantify'

/**
 * 在图上拖线或框选矩形，返回原图像素坐标。
 *
 * 画布只负责指针交互；精确数值由旁边的数字输入维护，保证键盘可操作。
 */
const props = defineProps<{
  imageUrl: string
  imageSize: { width: number; height: number }
  mode: 'line' | 'roi'
  line?: ScaleLine | null
  roi?: PixelRect | null
  label: string
}>()

const emit = defineEmits<{
  'update:line': [line: ScaleLine]
  'update:roi': [roi: PixelRect]
}>()

const stageRef = ref<HTMLElement | null>(null)
const svgRef = ref<SVGSVGElement | null>(null)
const frame = ref({ width: 0, height: 0, scale: 0, offsetX: 0, offsetY: 0 })
const draftStart = ref<ImagePoint | null>(null)
const draftEnd = ref<ImagePoint | null>(null)
const dragging = ref(false)
let observer: ResizeObserver | null = null

function measure(): void {
  const stage = stageRef.value
  if (!stage) return
  const width = stage.clientWidth
  const height = stage.clientHeight
  if (width <= 0 || height <= 0) return
  const scale = Math.min(width / props.imageSize.width, height / props.imageSize.height)
  frame.value = {
    width,
    height,
    scale,
    offsetX: (width - props.imageSize.width * scale) / 2,
    offsetY: (height - props.imageSize.height * scale) / 2,
  }
}

function toDisplay(point: ImagePoint): ImagePoint {
  return {
    x: frame.value.offsetX + point.x * frame.value.scale,
    y: frame.value.offsetY + point.y * frame.value.scale,
  }
}

function toImage(event: PointerEvent): ImagePoint | null {
  const svg = svgRef.value
  if (!svg || frame.value.scale <= 0) return null
  const rect = svg.getBoundingClientRect()
  const x = (event.clientX - rect.left - frame.value.offsetX) / frame.value.scale
  const y = (event.clientY - rect.top - frame.value.offsetY) / frame.value.scale
  return {
    x: Math.max(0, Math.min(props.imageSize.width - 1, x)),
    y: Math.max(0, Math.min(props.imageSize.height - 1, y)),
  }
}

const activeLine = computed<ScaleLine | null>(() => {
  if (draftStart.value && draftEnd.value) {
    return { start: draftStart.value, end: draftEnd.value }
  }
  return props.line ?? null
})

const activeRoi = computed<PixelRect | null>(() => {
  if (draftStart.value && draftEnd.value) {
    const left = Math.min(draftStart.value.x, draftEnd.value.x)
    const top = Math.min(draftStart.value.y, draftEnd.value.y)
    return {
      x: left,
      y: top,
      width: Math.abs(draftEnd.value.x - draftStart.value.x),
      height: Math.abs(draftEnd.value.y - draftStart.value.y),
    }
  }
  return props.roi ?? null
})

const displayLine = computed(() => {
  const line = activeLine.value
  if (!line) return null
  return { start: toDisplay(line.start), end: toDisplay(line.end) }
})

const displayRoi = computed(() => {
  const roi = activeRoi.value
  if (!roi) return null
  const topLeft = toDisplay({ x: roi.x, y: roi.y })
  return {
    x: topLeft.x,
    y: topLeft.y,
    width: roi.width * frame.value.scale,
    height: roi.height * frame.value.scale,
  }
})

const pixelLength = computed(() => (activeLine.value ? lineLength(activeLine.value) : null))

function handlePointerDown(event: PointerEvent): void {
  if (event.button !== 0) return
  const point = toImage(event)
  if (!point) return
  event.preventDefault()
  try {
    svgRef.value?.setPointerCapture(event.pointerId)
  } catch {
    // 合成事件或浏览器不支持捕获时仍允许拖动，松开后由 pointerup 结束。
  }
  dragging.value = true
  draftStart.value = point
  draftEnd.value = point
}

function handlePointerMove(event: PointerEvent): void {
  if (!dragging.value) return
  const point = toImage(event)
  if (point) draftEnd.value = point
}

function handlePointerUp(event: PointerEvent): void {
  if (!dragging.value) return
  dragging.value = false
  const start = draftStart.value
  const end = draftEnd.value
  draftStart.value = null
  draftEnd.value = null
  if (start && end) commit(start, end)
  try {
    if (svgRef.value?.hasPointerCapture(event.pointerId)) {
      svgRef.value.releasePointerCapture(event.pointerId)
    }
  } catch {
    // 捕获可能已被浏览器释放，忽略即可。
  }
}

function commit(start: ImagePoint, end: ImagePoint): void {
  if (props.mode === 'line') {
    if (lineLength({ start, end }) >= 3) emit('update:line', { start, end })
    return
  }
  const x = Math.round(Math.min(start.x, end.x))
  const y = Math.round(Math.min(start.y, end.y))
  const width = Math.round(Math.abs(end.x - start.x))
  const height = Math.round(Math.abs(end.y - start.y))
  if (width >= 3 && height >= 3) emit('update:roi', { x, y, width, height })
}

watch(
  () => [props.imageUrl, props.imageSize.width, props.imageSize.height],
  () => measure(),
)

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
})
</script>

<template>
  <figure class="measure">
    <div
      ref="stageRef"
      class="measure-stage"
      :style="{ aspectRatio: `${imageSize.width} / ${imageSize.height}` }"
    >
      <img
        class="measure-image"
        :src="imageUrl"
        :alt="`${label}底图`"
        :width="imageSize.width"
        :height="imageSize.height"
        draggable="false"
      />
      <svg
        ref="svgRef"
        class="measure-overlay"
        :viewBox="`0 0 ${Math.max(frame.width, 1)} ${Math.max(frame.height, 1)}`"
        role="img"
        :aria-label="mode === 'line' ? '在图上拖动绘制比例尺线段' : '在图上拖动框选面积统计区域'"
        @pointerdown="handlePointerDown"
        @pointermove="handlePointerMove"
        @pointerup="handlePointerUp"
        @pointercancel="handlePointerUp"
      >
        <line
          v-if="mode === 'line' && displayLine"
          class="measure-line"
          :x1="displayLine.start.x"
          :y1="displayLine.start.y"
          :x2="displayLine.end.x"
          :y2="displayLine.end.y"
        />
        <circle
          v-if="mode === 'line' && displayLine"
          class="measure-handle"
          :cx="displayLine.start.x"
          :cy="displayLine.start.y"
          r="4"
        />
        <circle
          v-if="mode === 'line' && displayLine"
          class="measure-handle"
          :cx="displayLine.end.x"
          :cy="displayLine.end.y"
          r="4"
        />
        <rect
          v-if="mode === 'roi' && displayRoi"
          class="measure-roi"
          :x="displayRoi.x"
          :y="displayRoi.y"
          :width="displayRoi.width"
          :height="displayRoi.height"
        />
      </svg>
      <p v-if="mode === 'line' && !displayLine" class="measure-hint">在图上拖一条线段</p>
      <p v-if="mode === 'roi' && !displayRoi" class="measure-hint">在图上拖出矩形 ROI</p>
    </div>
    <figcaption class="measure-caption">
      <span>{{ label }}</span>
      <span v-if="mode === 'line' && pixelLength !== null" class="mono">
        {{ pixelLength.toFixed(1) }} px
      </span>
      <span v-else-if="mode === 'roi' && displayRoi" class="mono">
        {{ Math.round((activeRoi?.width ?? 0)) }}×{{ Math.round((activeRoi?.height ?? 0)) }} px
      </span>
    </figcaption>
  </figure>
</template>

<style scoped>
.measure {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.measure-stage {
  position: relative;
  width: 100%;
  height: auto;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-recessed);
}

.measure-image {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  user-select: none;
}

.measure-stage > .measure-image {
  position: absolute;
  inset: 0;
}

.measure-overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  touch-action: none;
  cursor: crosshair;
}

.measure-line {
  stroke: var(--signal-orange);
  stroke-width: 2;
  stroke-dasharray: 6 4;
}

.measure-handle {
  fill: var(--signal-orange);
  stroke: #ffffff;
  stroke-width: 1.5;
}

.measure-roi {
  fill: rgba(217, 72, 30, 0.14);
  stroke: var(--signal-orange);
  stroke-width: 1.5;
  stroke-dasharray: 5 3;
}

.measure-hint {
  position: absolute;
  left: 50%;
  bottom: 9px;
  transform: translateX(-50%);
  padding: 3px 8px;
  border-radius: var(--radius-xs);
  background: rgba(22, 23, 25, 0.72);
  color: #f9f8f4;
  font-size: 11px;
  pointer-events: none;
}

.measure-caption {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 10.5px;
  color: var(--ink-muted);
}
</style>
