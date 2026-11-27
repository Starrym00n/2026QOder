<script setup lang="ts">
/**
 * React Bits 风格“光学 AR 镀膜扫光容器”（GlareHover，Vue 3 纯 GPU 合成实现）。
 *
 * 指针移入时以 45° 斜向极淡镀膜光带平滑掠过容器表面，零布局重排，不干扰内部交互。
 */
withDefaults(
  defineProps<{
    glareColor?: string
    glareOpacity?: number
    radius?: string
    block?: boolean
  }>(),
  {
    glareColor: '#ffffff',
    glareOpacity: 0.14,
    radius: '4px',
    block: false,
  },
)
</script>

<template>
  <div
    class="glare-hover"
    :class="{ 'is-block': block }"
    :style="{
      '--glare-color': glareColor,
      '--glare-opacity': String(glareOpacity),
      '--glare-radius': radius,
    }"
  >
    <slot />
    <span class="glare-sheen" aria-hidden="true" />
  </div>
</template>

<style scoped>
.glare-hover {
  position: relative;
  display: inline-flex;
  border-radius: var(--glare-radius);
  overflow: hidden;
}

.glare-hover.is-block {
  display: flex;
  width: 100%;
}

.glare-sheen {
  position: absolute;
  inset: -40%;
  pointer-events: none;
  z-index: 12;
  background: linear-gradient(
    115deg,
    transparent 38%,
    color-mix(in srgb, var(--glare-color) 100%, transparent) 50%,
    transparent 62%
  );
  opacity: 0;
  transform: translate3d(-115%, 0, 0);
  transition:
    transform 0.72s var(--ease-out-expo),
    opacity 0.35s ease;
}

.glare-hover:hover .glare-sheen {
  opacity: var(--glare-opacity);
  transform: translate3d(115%, 0, 0);
}

@media (prefers-reduced-motion: reduce) {
  .glare-sheen {
    display: none;
  }
}
</style>
