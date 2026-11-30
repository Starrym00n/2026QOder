<script setup lang="ts">
import gsap from 'gsap'
import { ref } from 'vue'

import DecryptedText from '@/components/bits/DecryptedText.vue'
import { useGsapScope } from '@/composables/useGsapScope'

/**
 * 统一页面精密报头：单行紧凑结构、博朗发丝底线、序列解码标题与右侧动作槽。
 */
defineProps<{
  title: string
  summary?: string
}>()

const headerRef = ref<HTMLElement | null>(null)

useGsapScope(headerRef, ({ reducedMotion }) => {
  if (reducedMotion || !headerRef.value) return
  const tl = gsap.timeline({ defaults: { ease: 'expo.out', duration: 0.52 } })
  const rule = headerRef.value.querySelector('.page-head-rule')
  const summaryEl = headerRef.value.querySelector('.page-head-summary')
  const actionsEl = headerRef.value.querySelector('.page-head-actions')
  if (rule) {
    tl.from(rule, { scaleX: 0, transformOrigin: 'left center' }, 0)
  }
  if (summaryEl) {
    tl.from(summaryEl, { y: 6, opacity: 0, duration: 0.4 }, 0.08)
  }
  if (actionsEl) {
    tl.from(actionsEl, { y: 6, opacity: 0, duration: 0.4 }, 0.1)
  }
})
</script>

<template>
  <header ref="headerRef" class="page-head">
    <div class="page-head-main">
      <div class="page-head-text">
        <h1 class="page-head-title" :aria-label="title">
          <DecryptedText :text="title" :speed="22" :max-iterations="2" />
        </h1>
        <p v-if="summary" class="page-head-summary">{{ summary }}</p>
      </div>
      <div v-if="$slots.actions" class="page-head-actions">
        <slot name="actions" />
      </div>
    </div>
    <div class="page-head-rule" aria-hidden="true" />
  </header>
</template>

<style scoped>
.page-head {
  margin-bottom: 16px;
}

.page-head-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 24px;
  padding-bottom: 12px;
}

.page-head-text {
  max-width: 74ch;
}

.page-head-title {
  font-size: 21px;
  font-weight: 600;
  letter-spacing: -0.025em;
  color: var(--ink-primary);
  line-height: 1.2;
}

.page-head-summary {
  margin-top: 4px;
  color: var(--ink-secondary);
  font-size: 12.5px;
  line-height: 1.55;
}

.page-head-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.page-head-rule {
  height: 1px;
  background: var(--hairline);
}

/* 暗房演示沿用 /setup 的衬线展示标题 */
.shell-darkroom .page-head {
  margin-bottom: 10px;
}

.shell-darkroom .page-head-main {
  padding-bottom: 8px;
}

.shell-darkroom .page-head-title {
  font-family: var(--font-serif);
  font-size: clamp(24px, 2.4vw, 30px);
  letter-spacing: -0.02em;
}
</style>
