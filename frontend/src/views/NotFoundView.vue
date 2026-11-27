<script setup lang="ts">
import { RouterLink } from 'vue-router'

import Magnet from '@/components/bits/Magnet.vue'
</script>

<template>
  <div class="not-found draft-frame">
    <p class="draft-section-label">HTTP 404 · 未匹配路由</p>
    <h1>页面不存在</h1>
    <p class="not-found-desc">
      该地址没有对应页面。任务详情与复核工作台需要具体的任务或预测标识。
    </p>
    <Magnet :strength="4" :max-offset="6">
      <RouterLink class="btn-primary back" to="/">返回项目概览</RouterLink>
    </Magnet>
  </div>
</template>

<style scoped>
.not-found {
  max-width: 520px;
  margin: 12vh auto 0;
  padding: 28px 32px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 14px;
}

.not-found h1 {
  width: 100%;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--rule-strong);
}

.not-found-desc {
  color: var(--ink-2);
  font-size: var(--text-sm);
}
</style>
