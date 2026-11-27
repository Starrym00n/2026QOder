<script setup lang="ts">
import gsap from 'gsap'
import { computed, ref } from 'vue'

import { useGsapScope } from '@/composables/useGsapScope'

/**
 * React Bits 风格“光学拉焦文字”（BlurText，Vue 3 + GSAP 实现）。
 *
 * 使用行内流式布局（inline）避免中文长句出现生硬孤行断句，
 * 模拟徕卡镜头平滑拉焦至锐利清晰；减弱动态模式下立即呈现终态。
 */
const props = withDefaults(
  defineProps<{
    text: string
    stagger?: number
    duration?: number
  }>(),
  {
    stagger: 0.04,
    duration: 0.52,
  },
)

const rootRef = ref<HTMLElement | null>(null)

const segments = computed(() =>
  props.text.split(/(?<=[，。；：、\s])/).filter((chunk) => chunk.length > 0),
)

useGsapScope(rootRef, ({ reducedMotion }) => {
  if (reducedMotion || !rootRef.value) return
  const nodes = rootRef.value.querySelectorAll('.blur-seg')
  if (nodes.length === 0) return
  gsap.from(nodes, {
    opacity: 0,
    filter: 'blur(5px)',
    duration: props.duration,
    stagger: props.stagger,
    ease: 'power3.out',
    clearProps: 'filter',
  })
})
</script>

<template>
  <span ref="rootRef" class="blur-text" :aria-label="text">
    <span v-for="(seg, idx) in segments" :key="idx" class="blur-seg" aria-hidden="true">{{
      seg
    }}</span>
  </span>
</template>

<style scoped>
.blur-text {
  display: inline;
}

.blur-seg {
  display: inline;
  will-change: opacity, filter;
}
</style>
