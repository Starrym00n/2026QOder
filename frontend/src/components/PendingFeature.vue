<script setup lang="ts">
import { computed } from 'vue'

import { ENDPOINTS } from '@/api/capabilities'
import AsyncPanel from '@/components/AsyncPanel.vue'
import PageHeader from '@/components/PageHeader.vue'
import type { AsyncState } from '@/composables/useAsync'

/**
 * 尚未由后端实现的页面规格说明书骨架。
 *
 * 以博朗精密契约表呈现依赖接口与落地后计划展示的字段，
 * 严禁渲染空白或伪造业务数据。
 */
const props = defineProps<{
  title: string
  summary: string
  endpointIds: readonly string[]
  plannedFields: readonly { label: string; note: string }[]
}>()

const dependencies = computed(() =>
  props.endpointIds.map((id) => {
    const record = ENDPOINTS.find((item) => item.id === id)
    return {
      id,
      method: record?.method ?? 'GET',
      path: record?.path ?? '未登记',
      summary: record?.summary ?? '未登记接口',
      stage: record?.stage ?? '待排期',
    }
  }),
)

const panelState = computed<AsyncState>(() => 'unavailable')
</script>

<template>
  <section class="pending-page">
    <PageHeader :title="title" :summary="summary" />

    <AsyncPanel
      :state="panelState"
      :unavailable-text="`本页依赖 ${dependencies.length} 个接口，后端当前均未实现，因此不展示任何业务数据。`"
    />

    <div class="spec-grid">
      <article class="instrument-surface spec-panel">
        <div class="spec-head">
          <h2>依赖接口</h2>
          <span class="mono spec-count">{{ dependencies.length }} 项契约</span>
        </div>
        <div class="spec-body">
          <div class="table-wrap">
            <table class="dep-table">
              <thead>
                <tr>
                  <th scope="col">方法</th>
                  <th scope="col">路径</th>
                  <th scope="col">用途与所属阶段</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in dependencies" :key="item.id">
                  <td>
                    <span class="method-pill mono" :class="`is-${item.method.toLowerCase()}`">
                      {{ item.method }}
                    </span>
                  </td>
                  <td class="mono path">{{ item.path }}</td>
                  <td class="summary-cell">
                    <span class="summary-main">{{ item.summary }}</span>
                    <span class="stage">{{ item.stage }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </article>

      <article class="instrument-surface spec-panel">
        <div class="spec-head">
          <h2>接口落地后展示</h2>
          <span class="mono spec-count">{{ plannedFields.length }} 项字段</span>
        </div>
        <div class="spec-body">
          <dl class="fields">
            <div v-for="field in plannedFields" :key="field.label" class="field-row">
              <dt>{{ field.label }}</dt>
              <dd>{{ field.note }}</dd>
            </div>
          </dl>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.pending-page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.spec-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
  gap: 14px;
  align-items: stretch;
}

.spec-panel {
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.spec-head {
  padding: 13px 18px 11px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  border-bottom: 1px solid var(--hairline);
}

.spec-head h2 {
  font-size: 14.5px;
  font-weight: 600;
}

.spec-count {
  font-size: 10.5px;
  color: var(--ink-secondary);
  padding: 2px 6px;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
}

.spec-body {
  padding: 14px 18px 16px;
  flex: 1;
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
}

.dep-table th,
.dep-table td {
  padding: 10px 12px;
}

.method-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 42px;
  padding: 1.5px 5.5px;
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
  font-size: 12.5px;
  color: var(--ink-primary);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.summary-main {
  font-weight: 500;
  color: var(--ink-primary);
}

.stage {
  font-size: 11px;
  color: var(--ink-muted);
  white-space: nowrap;
}

.fields {
  display: flex;
  flex-direction: column;
}

.field-row {
  padding: 10px 0;
  border-bottom: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.field-row:first-child {
  padding-top: 0;
}

.field-row:last-child {
  border-bottom: none;
  padding-bottom: 0;
}

.field-row dt {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-primary);
}

.field-row dd {
  margin: 0;
  font-size: 12px;
  color: var(--ink-secondary);
  line-height: 1.5;
}

@media (max-width: 1040px) {
  .spec-grid {
    grid-template-columns: 1fr;
  }
}
</style>
