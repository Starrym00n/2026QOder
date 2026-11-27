<script setup lang="ts">
import gsap from 'gsap'
import { computed, ref } from 'vue'

import { ENDPOINTS } from '@/api/capabilities'
import PageHeader from '@/components/PageHeader.vue'
import { useGsapScope } from '@/composables/useGsapScope'

const rootRef = ref<HTMLElement | null>(null)
const implemented = computed(() => ENDPOINTS.filter((item) => item.status === 'implemented'))
const pending = computed(() => ENDPOINTS.filter((item) => item.status === 'pending'))
const coveragePct = computed(() =>
  ENDPOINTS.length ? `${((implemented.value.length / ENDPOINTS.length) * 100).toFixed(1)}%` : '0%',
)

useGsapScope(rootRef, ({ reducedMotion }) => {
  if (reducedMotion) return
  gsap.from('.ruler-cell', {
    scaleY: 0,
    transformOrigin: 'bottom center',
    stagger: 0.03,
    duration: 0.42,
    ease: 'expo.out',
  })
})
</script>

<template>
  <section ref="rootRef" class="endpoints">
    <PageHeader
      title="接口状态"
      summary="前端维护的跨端接口登记清单，如实反映后端当前落地进度。"
    />

    <!-- 瑞士等分 KPI 刻度尺：四列均衡分布，无右半区大面积空洞 -->
    <div class="ruler-strip instrument-surface">
      <div class="ruler-summary">
        <div class="metric">
          <span class="micro-label">IMPLEMENTED · 已实现</span>
          <strong class="mono metric-value is-ok">{{ implemented.length }}</strong>
        </div>
        <div class="metric">
          <span class="micro-label">PENDING · 待实现</span>
          <strong class="mono metric-value is-pending">{{ pending.length }}</strong>
        </div>
        <div class="metric">
          <span class="micro-label">TOTAL · 登记总数</span>
          <strong class="mono metric-value">{{ ENDPOINTS.length }}</strong>
        </div>
        <div class="metric metric-last">
          <span class="micro-label">COVERAGE · 落地占比</span>
          <strong class="mono metric-value">{{ coveragePct }}</strong>
        </div>
      </div>

      <div class="ruler-bars" aria-hidden="true">
        <span
          v-for="item in ENDPOINTS"
          :key="item.id"
          class="ruler-cell"
          :class="item.status === 'implemented' ? 'is-done' : 'is-pending'"
        />
      </div>
    </div>

    <!-- 通栏契约台账 -->
    <div class="ledger instrument-surface">
      <div class="table-wrap">
        <table class="inventory">
          <thead>
            <tr>
              <th scope="col" class="col-status">状态</th>
              <th scope="col" class="col-method">方法</th>
              <th scope="col" class="col-path">路径</th>
              <th scope="col" class="col-summary">用途</th>
              <th scope="col" class="col-stage">所属阶段</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in ENDPOINTS" :key="item.id">
              <td>
                <span
                  class="chip mono"
                  :class="item.status === 'implemented' ? 'is-done' : 'is-pending'"
                >
                  {{ item.status === 'implemented' ? '已实现' : '待实现' }}
                </span>
              </td>
              <td>
                <span class="method-pill mono" :class="`is-${item.method.toLowerCase()}`">
                  {{ item.method }}
                </span>
              </td>
              <td class="mono path">{{ item.path }}</td>
              <td class="summary-cell">{{ item.summary }}</td>
              <td class="stage">{{ item.stage ?? '基础阶段' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="foot">
        接口未实现前，对应页面不会展示业务数据，也不会用示例数据代替。实施顺序见
        <code>spec.md</code> 第 10 节。
      </p>
    </div>
  </section>
</template>

<style scoped>
.endpoints {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.ruler-strip {
  padding: 15px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ruler-summary {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-right: 14px;
  border-right: 1px solid var(--hairline);
}

.metric-last {
  border-right: none;
  padding-right: 0;
}

.metric-value {
  font-size: 22px;
  font-weight: 600;
  color: var(--ink-primary);
  line-height: 1.15;
}

.metric-value.is-ok {
  color: var(--signal-jade);
}

.metric-value.is-pending {
  color: var(--signal-orange);
}

.ruler-bars {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(14px, 1fr));
  gap: 5px;
  padding: 7px 8px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-recessed);
}

.ruler-cell {
  height: 10px;
  border-radius: 1.5px;
  display: block;
}

.ruler-cell.is-done {
  background: var(--signal-jade);
}

.ruler-cell.is-pending {
  background: rgba(22, 23, 25, 0.16);
}

.ledger {
  overflow: hidden;
}

.table-wrap {
  overflow-x: auto;
}

.inventory th,
.inventory td {
  padding: 10px 14px;
}

.col-status {
  width: 84px;
}

.col-method {
  width: 76px;
}

.col-path {
  width: 44%;
}

.col-stage {
  width: 150px;
}

.chip {
  display: inline-flex;
  align-items: center;
  padding: 2px 7px;
  border-radius: var(--radius-xs);
  font-size: 11px;
  font-weight: 500;
  white-space: nowrap;
}

.chip.is-done {
  color: var(--signal-jade);
  background: var(--signal-jade-soft);
  border: 1px solid var(--signal-jade-border);
}

.chip.is-pending {
  color: var(--ink-secondary);
  background: var(--bg-paper);
  border: 1px solid var(--hairline-strong);
}

.method-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 44px;
  padding: 1.5px 6px;
  border-radius: var(--radius-xs);
  font-size: 11px;
  font-weight: 600;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  color: var(--ink-primary);
}

.method-pill.is-post {
  color: var(--signal-orange);
  background: var(--signal-orange-soft);
  border-color: var(--signal-orange-border);
}

.path {
  font-size: 12px;
  color: var(--ink-primary);
  white-space: nowrap;
}

.summary-cell {
  font-size: 13px;
  color: var(--ink-primary);
}

.stage {
  font-size: 12px;
  color: var(--ink-secondary);
  white-space: nowrap;
}

.foot {
  padding: 11px 16px;
  font-size: 12px;
  color: var(--ink-secondary);
  background: var(--bg-paper);
  border-top: 1px solid var(--hairline);
}

@media (max-width: 720px) {
  .ruler-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .metric {
    border-right: none;
    padding-right: 0;
  }
}
</style>
