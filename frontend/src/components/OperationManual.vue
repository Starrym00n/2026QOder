<script setup lang="ts">
import Magnet from '@/components/bits/Magnet.vue'

/**
 * 右上角“操作文档”独立网页入口组件。
 *
 * 支持 default（工作台顶栏博朗精微按钮）、minimal（浅色图纸极细浮控）与 dark-glass（暗房磨砂玻璃浮控）。
 */
withDefaults(
  defineProps<{
    variant?: 'default' | 'minimal' | 'dark-glass'
  }>(),
  {
    variant: 'default',
  },
)
</script>

<template>
  <div class="manual-anchor">
    <Magnet :strength="4" :max-offset="4">
      <a
        class="manual-trigger"
        :class="`variant-${variant}`"
        href="/manual"
        target="_blank"
        rel="noopener noreferrer"
        aria-label="在新窗口打开桥智巡操作文档"
      >
        <span class="trigger-mark" aria-hidden="true" />
        <span class="trigger-text">操作文档</span>
        <span class="trigger-arrow mono" aria-hidden="true">↗</span>
      </a>
    </Magnet>
  </div>
</template>

<style scoped>
.manual-anchor {
  position: relative;
  z-index: 40;
}

.manual-trigger {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 28px;
  padding: 0 10px;
  border-radius: var(--radius-xs);
  font-size: 12px;
  font-weight: 500;
  text-decoration: none;
  cursor: pointer;
  white-space: nowrap;
  transition:
    background-color 0.16s var(--ease-instrument),
    border-color 0.16s var(--ease-instrument),
    color 0.16s ease;
}

.variant-default {
  border: 1px solid var(--hairline-strong);
  background: var(--bg-surface);
  color: var(--ink-primary);
  box-shadow: var(--surface-highlight);
}

.variant-default:hover {
  border-color: rgba(22, 23, 25, 0.34);
  background: #ffffff;
  color: var(--ink-primary);
}

.variant-minimal {
  min-height: 34px;
  padding: 0 13px;
  border-radius: var(--radius-precision);
  border: 1px solid rgba(20, 21, 24, 0.13);
  background: rgba(255, 255, 255, 0.64);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(6px);
  color: var(--ink);
}

.variant-minimal:hover {
  border-color: rgba(20, 21, 24, 0.42);
  background: var(--paper-pure);
  color: var(--ink);
}

.variant-dark-glass {
  min-height: 34px;
  padding: 0 13px;
  border-radius: var(--radius-precision);
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(11, 13, 18, 0.56);
  backdrop-filter: blur(12px);
  color: #edf2f7;
}

.variant-dark-glass:hover {
  border-color: rgba(255, 255, 255, 0.34);
  background: rgba(18, 22, 30, 0.82);
  color: #ffffff;
}

.trigger-mark {
  width: 5px;
  height: 5px;
  border-radius: 1px;
  background: var(--signal-orange);
  display: inline-block;
}

.trigger-arrow {
  font-size: 11px;
  color: var(--ink-muted);
  transition:
    transform 0.18s var(--ease-instrument),
    color 0.16s ease;
}

.variant-dark-glass .trigger-arrow {
  color: rgba(226, 232, 240, 0.62);
}

.manual-trigger:hover .trigger-arrow {
  transform: translate(1.5px, -1.5px);
  color: var(--signal-orange);
}
</style>
