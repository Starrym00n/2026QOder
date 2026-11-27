<script setup lang="ts">
import gsap from 'gsap'
import { onMounted, onUnmounted, ref, watch } from 'vue'

import { prefersReducedMotion } from '@/composables/useGsapScope'

/**
 * React Bits 风格“精密光学十字准星”（徕卡暗房克制降噪版）。
 *
 * 线条采用极淡 0.14 不透明度光学冰白丝线，避免抢夺中央裂缝主体焦点；
 * 坐标读数可按场景显示在悬浮框或静默同步至暗房底部固定标尺。
 */
const props = withDefaults(
  defineProps<{
    x: number
    y: number
    active: boolean
    readout?: string
    showFloatingReadout?: boolean
  }>(),
  {
    readout: '',
    showFloatingReadout: true,
  },
)

const hLineRef = ref<HTMLElement | null>(null)
const vLineRef = ref<HTMLElement | null>(null)
const ringRef = ref<HTMLElement | null>(null)

let quickX: gsap.QuickToFunc | null = null
let quickY: gsap.QuickToFunc | null = null
let quickRingX: gsap.QuickToFunc | null = null
let quickRingY: gsap.QuickToFunc | null = null
let ctx: gsap.Context | null = null

watch(
  () => [props.x, props.y] as const,
  ([nextX, nextY]) => {
    if (prefersReducedMotion()) {
      if (vLineRef.value) vLineRef.value.style.transform = `translate3d(${nextX}px, 0, 0)`
      if (hLineRef.value) hLineRef.value.style.transform = `translate3d(0, ${nextY}px, 0)`
      if (ringRef.value) ringRef.value.style.transform = `translate3d(${nextX}px, ${nextY}px, 0)`
      return
    }
    quickX?.(nextX)
    quickY?.(nextY)
    quickRingX?.(nextX)
    quickRingY?.(nextY)
  },
)

onMounted(() => {
  if (prefersReducedMotion()) return
  ctx = gsap.context(() => {
    if (vLineRef.value) {
      quickX = gsap.quickTo(vLineRef.value, 'x', { duration: 0.12, ease: 'power3.out' })
    }
    if (hLineRef.value) {
      quickY = gsap.quickTo(hLineRef.value, 'y', { duration: 0.12, ease: 'power3.out' })
    }
    if (ringRef.value) {
      quickRingX = gsap.quickTo(ringRef.value, 'x', { duration: 0.16, ease: 'power3.out' })
      quickRingY = gsap.quickTo(ringRef.value, 'y', { duration: 0.16, ease: 'power3.out' })
    }
  })
})

onUnmounted(() => {
  quickX = null
  quickY = null
  quickRingX = null
  quickRingY = null
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <div class="crosshair-layer" :class="{ 'is-active': active }" aria-hidden="true">
    <div ref="vLineRef" class="crosshair-v" />
    <div ref="hLineRef" class="crosshair-h" />
    <div ref="ringRef" class="crosshair-ring">
      <span class="ring-core" />
      <span v-if="showFloatingReadout && readout" class="ring-readout mono">{{ readout }}</span>
    </div>
  </div>
</template>

<style scoped>
.crosshair-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  opacity: 0;
  transition: opacity 0.24s ease;
  z-index: 6;
}

.crosshair-layer.is-active {
  opacity: 1;
}

.crosshair-v {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 1px;
  background: rgba(235, 242, 248, 0.14);
  will-change: transform;
}

.crosshair-h {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  height: 1px;
  background: rgba(235, 242, 248, 0.14);
  will-change: transform;
}

.crosshair-ring {
  position: absolute;
  top: 0;
  left: 0;
  width: 18px;
  height: 18px;
  margin-left: -9px;
  margin-top: -9px;
  border: 1px solid rgba(235, 242, 248, 0.36);
  border-radius: 50%;
  display: grid;
  place-items: center;
  will-change: transform;
}

.ring-core {
  width: 2px;
  height: 2px;
  background: #00d2eb;
  border-radius: 50%;
}

.ring-readout {
  position: absolute;
  left: 16px;
  top: -20px;
  padding: 2px 6px;
  background: rgba(10, 12, 16, 0.88);
  border: 1px solid rgba(235, 242, 248, 0.16);
  color: #cbd5e1;
  font-size: 10px;
  white-space: nowrap;
  letter-spacing: 0.12em;
}
</style>
