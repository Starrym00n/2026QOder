<script setup lang="ts">
import { computed } from 'vue'

/**
 * 推理状态与审核状态各自的取值（建筑刻度方标徽章）。
 *
 * 两套状态分开维护：推理成功不代表人工确认，界面不能合并成单一的“完成”。
 */
const INFERENCE_STATES = {
  pending: { label: '等待处理', tone: 'muted' },
  running: { label: '处理中', tone: 'active' },
  retry_wait: { label: '等待重试', tone: 'warn' },
  succeeded: { label: '识别完成', tone: 'ok' },
  failed: { label: '处理失败', tone: 'flag' },
  canceled: { label: '已取消', tone: 'muted' },
} as const

const REVIEW_STATES = {
  unreviewed: { label: '待复核', tone: 'muted' },
  confirmed: { label: '已确认', tone: 'ok' },
  rejected: { label: '已驳回', tone: 'flag' },
} as const

const props = defineProps<{
  kind: 'inference' | 'review'
  status: string
}>()

const entry = computed(() => {
  const table: Record<string, { label: string; tone: string }> =
    props.kind === 'inference' ? INFERENCE_STATES : REVIEW_STATES
  return Object.hasOwn(table, props.status)
    ? table[props.status]!
    : { label: `未知状态 ${props.status}`, tone: 'warn' }
})
</script>

<template>
  <span class="badge" :class="`tone-${entry.tone}`">{{ entry.label }}</span>
</template>

<style scoped>
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 9px;
  border: 1px solid currentColor;
  border-radius: var(--radius);
  font-size: var(--text-xs);
  font-weight: 700;
  line-height: 1.5;
  white-space: nowrap;
}

.badge::before {
  content: '';
  width: 6px;
  height: 6px;
  background: currentColor;
}

.tone-muted {
  color: var(--ink-3);
  background: var(--paper-2);
}

.tone-active {
  color: var(--flag-deep);
  background: var(--flag-tint);
}

.tone-ok {
  color: var(--ok);
  background: var(--ok-tint);
}

.tone-warn {
  color: var(--warn);
  background: var(--warn-tint);
}

.tone-flag {
  color: var(--danger);
  background: var(--danger-tint);
}
</style>
