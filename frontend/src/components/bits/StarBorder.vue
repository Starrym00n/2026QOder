<script setup lang="ts">
/**
 * React Bits 风格“精密流光微轨边框”（StarBorder，Vue 3 原生实现）。
 *
 * 默认保持沉稳静默；仅当 active 为 true（如表单凭证校验就绪）时，
 * 沿 4px 精密倒角外缘低速流转一缕克制的国际橙红/暖银微光，提示操作就绪。
 */
withDefaults(
  defineProps<{
    active?: boolean
    color?: string
    radius?: string
    speed?: string
    block?: boolean
  }>(),
  {
    active: false,
    color: '#e03e2d',
    radius: '4px',
    speed: '5.5s',
    block: false,
  },
)
</script>

<template>
  <div
    class="star-border"
    :class="{ 'is-active': active, 'is-block': block }"
    :style="{
      '--star-color': color,
      '--star-radius': radius,
      '--star-speed': speed,
    }"
  >
    <span class="star-track" aria-hidden="true" />
    <div class="star-inner">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.star-border {
  position: relative;
  display: inline-flex;
  padding: 1px;
  border-radius: calc(var(--star-radius) + 1px);
  overflow: hidden;
  background: transparent;
}

.star-border.is-block {
  display: flex;
  width: 100%;
}

.star-track {
  position: absolute;
  inset: -140%;
  opacity: 0;
  pointer-events: none;
  background: conic-gradient(
    from 0deg,
    transparent 0deg,
    transparent 285deg,
    var(--star-color) 330deg,
    rgba(255, 255, 255, 0.7) 352deg,
    transparent 360deg
  );
  transition: opacity 0.35s ease;
}

.star-border.is-active .star-track {
  opacity: 0.92;
  animation: starOrbit var(--star-speed) linear infinite;
}

.star-inner {
  position: relative;
  z-index: 1;
  width: 100%;
  border-radius: var(--star-radius);
  overflow: hidden;
}

@keyframes starOrbit {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .star-track {
    animation: none !important;
    opacity: 0 !important;
  }
}
</style>
