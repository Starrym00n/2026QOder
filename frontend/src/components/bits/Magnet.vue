<script setup lang="ts">
import gsap from 'gsap'
import { onMounted, onUnmounted, ref } from 'vue'

import { prefersReducedMotion } from '@/composables/useGsapScope'

/**
 * React Bits 风格“磁吸交互容器”（Vue 3 + GSAP quickTo 原生实现）。
 *
 * 支持行内模式与 100% 等宽块级模式（block），在指针移入时提供克制的精密吸附阻尼。
 */
const props = withDefaults(
  defineProps<{
    strength?: number
    maxOffset?: number
    disabled?: boolean
    /** 启用后磁吸容器占满父容器 100% 宽度，适配等宽主按钮。 */
    block?: boolean
  }>(),
  {
    strength: 3.6,
    maxOffset: 10,
    disabled: false,
    block: false,
  },
)

const outerRef = ref<HTMLElement | null>(null)
const innerRef = ref<HTMLElement | null>(null)

let quickX: gsap.QuickToFunc | null = null
let quickY: gsap.QuickToFunc | null = null
let ctx: gsap.Context | null = null

function clamp(value: number, limit: number): number {
  return Math.max(-limit, Math.min(limit, value))
}

function onPointerMove(event: PointerEvent): void {
  if (props.disabled || prefersReducedMotion() || !outerRef.value || !quickX || !quickY) return
  const rect = outerRef.value.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return

  const dx = (event.clientX - (rect.left + rect.width / 2)) / props.strength
  const dy = (event.clientY - (rect.top + rect.height / 2)) / props.strength
  quickX(clamp(dx, props.maxOffset))
  quickY(clamp(dy, props.maxOffset))
}

function onPointerLeave(): void {
  if (!quickX || !quickY) return
  quickX(0)
  quickY(0)
}

onMounted(() => {
  if (!innerRef.value || prefersReducedMotion()) return
  ctx = gsap.context(() => {
    if (!innerRef.value) return
    quickX = gsap.quickTo(innerRef.value, 'x', { duration: 0.34, ease: 'power3.out' })
    quickY = gsap.quickTo(innerRef.value, 'y', { duration: 0.34, ease: 'power3.out' })
  }, innerRef.value)
})

onUnmounted(() => {
  quickX = null
  quickY = null
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <div
    ref="outerRef"
    class="magnet-outer"
    :class="{ 'is-block': block }"
    @pointermove="onPointerMove"
    @pointerleave="onPointerLeave"
  >
    <div ref="innerRef" class="magnet-inner" :class="{ 'is-block': block }">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.magnet-outer {
  display: inline-flex;
  position: relative;
}

.magnet-inner {
  display: inline-flex;
  will-change: transform;
}

.magnet-outer.is-block,
.magnet-inner.is-block {
  display: flex;
  width: 100%;
}
</style>
