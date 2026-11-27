<script setup lang="ts">
import { ref } from 'vue'

/**
 * React Bits 风格“光学聚光结构面”（SpotlightCard 去圆角套路演进版）。
 *
 * 指针移动时仅更新局部 CSS 自定义变量，照亮 1px 建筑边界与微弱径向光场，
 * 不引入冗余圆角卡片嵌套，支持浅色图纸（paper）与黑曜石暗室（dark）双极材质。
 */
withDefaults(
  defineProps<{
    tone?: 'paper' | 'dark'
    spotlightColor?: string
  }>(),
  {
    tone: 'paper',
    spotlightColor: 'rgba(0, 163, 196, 0.14)',
  },
)

const surfaceRef = ref<HTMLElement | null>(null)
const isActive = ref(false)

function onPointerMove(event: PointerEvent): void {
  const el = surfaceRef.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return

  const x = event.clientX - rect.left
  const y = event.clientY - rect.top
  el.style.setProperty('--spot-x', `${x.toFixed(1)}px`)
  el.style.setProperty('--spot-y', `${y.toFixed(1)}px`)
  isActive.value = true
}

function onPointerLeave(): void {
  isActive.value = false
}
</script>

<template>
  <div
    ref="surfaceRef"
    class="spotlight-surface"
    :class="[`tone-${tone}`, { 'is-active': isActive }]"
    :style="{ '--spot-color': spotlightColor }"
    @pointermove="onPointerMove"
    @pointerleave="onPointerLeave"
  >
    <div class="spotlight-beam" aria-hidden="true" />
    <div class="spotlight-body">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.spotlight-surface {
  position: relative;
  border: 1px solid var(--rule);
  border-radius: var(--radius);
  background: var(--paper);
  overflow: hidden;
  transition: border-color 0.24s var(--ease-out-expo);
}

.spotlight-surface.tone-dark {
  background: var(--obsidian);
  border-color: var(--obsidian-rule);
  color: var(--obsidian-ink);
}

.spotlight-surface.is-active {
  border-color: var(--rule-strong);
}

.spotlight-surface.tone-dark.is-active {
  border-color: rgba(0, 194, 224, 0.45);
}

.spotlight-beam {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0;
  transition: opacity 0.28s ease;
  background: radial-gradient(
    280px circle at var(--spot-x, 50%) var(--spot-y, 50%),
    var(--spot-color),
    transparent 70%
  );
  z-index: 0;
}

.spotlight-surface.is-active .spotlight-beam {
  opacity: 1;
}

.spotlight-body {
  position: relative;
  z-index: 1;
  height: 100%;
}
</style>
