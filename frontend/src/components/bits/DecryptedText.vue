<script setup lang="ts">
import { onMounted, onUnmounted, shallowRef, watch } from 'vue'

import { prefersReducedMotion } from '@/composables/useGsapScope'

/**
 * React Bits 风格“序列解码文字”（Vue 3 原生移植版）。
 *
 * 挂载或悬停时以精密测绘符号逐字解码至目标文案；
 * 对屏幕阅读器通过 aria-label 保持稳定原文，在减弱动态模式下直接显示终态。
 */
const props = withDefaults(
  defineProps<{
    text: string
    /** 触发方式：view（挂载即解码）或 hover（指针移入时解码）。 */
    animateOn?: 'view' | 'hover'
    /** 单步解码刷新间隔（毫秒）。 */
    speed?: number
    /** 每次推进字符前的乱码迭代次数。 */
    maxIterations?: number
    /** 乱码候选字符集。 */
    characters?: string
  }>(),
  {
    animateOn: 'view',
    speed: 28,
    maxIterations: 2,
    characters: '0123456789/+-=∆×#',
  },
)

const displayText = shallowRef(props.text)
let timer: ReturnType<typeof setInterval> | null = null

function clearTimer(): void {
  if (timer === null) return
  clearInterval(timer)
  timer = null
}

function randomGlyph(): string {
  const pool = props.characters
  return pool[Math.floor(Math.random() * pool.length)] ?? '#'
}

function runDecrypt(): void {
  clearTimer()
  const target = props.text
  if (!target || prefersReducedMotion()) {
    displayText.value = target
    return
  }

  let revealed = 0
  let ticks = 0
  const maxIter = Math.max(1, props.maxIterations)

  timer = setInterval(() => {
    ticks += 1
    if (ticks >= maxIter) {
      ticks = 0
      revealed += 1
    }

    if (revealed >= target.length) {
      displayText.value = target
      clearTimer()
      return
    }

    let next = ''
    for (let i = 0; i < target.length; i += 1) {
      const ch = target[i] ?? ''
      if (i < revealed || ch === ' ' || ch === '\n') {
        next += ch
      } else {
        next += randomGlyph()
      }
    }
    displayText.value = next
  }, props.speed)
}

function onPointerEnter(): void {
  if (props.animateOn === 'hover') {
    runDecrypt()
  }
}

watch(
  () => props.text,
  (next) => {
    clearTimer()
    displayText.value = next
    if (props.animateOn === 'view') {
      runDecrypt()
    }
  },
)

onMounted(() => {
  if (props.animateOn === 'view') {
    runDecrypt()
  }
})

onUnmounted(() => {
  clearTimer()
})
</script>

<template>
  <span class="decrypted-text" :aria-label="text" @pointerenter="onPointerEnter">
    <span aria-hidden="true">{{ displayText }}</span>
  </span>
</template>

<style scoped>
.decrypted-text {
  display: inline-block;
  font-variant-numeric: tabular-nums;
}
</style>
