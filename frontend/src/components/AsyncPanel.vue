<script setup lang="ts">
import type { AsyncState } from '@/composables/useAsync'

/**
 * 统一呈现加载、失败、空、未实现四种状态（博朗工业设计仪器面板）。
 *
 * 彻底废除淡粉底 + 粗红左边框的模板报错框，改为亚光陶瓷白底叠 5px 信号橙斜纹警示带；
 * `unavailable` 明确说明接口尚未由后端实现，绝不渲染空白列表或伪造业务数据。
 */
defineProps<{
  state: AsyncState
  error?: string | null
  emptyText?: string
  unavailableText?: string
  hasData?: boolean
  keepData?: boolean
}>()

defineEmits<{ retry: [] }>()
</script>

<template>
  <div v-if="state === 'loading'" class="panel panel-loading" role="status">
    <span class="panel-stripe is-neutral" aria-hidden="true" />
    <div class="panel-inner">
      <p class="panel-body">{{ keepData && hasData ? '正在刷新后端数据…' : '正在读取后端数据…' }}</p>
    </div>
  </div>

  <div v-else-if="state === 'error'" class="panel panel-error" role="alert">
    <span class="panel-stripe is-hazard" aria-hidden="true" />
    <div class="panel-inner">
      <div class="panel-head">
        <span class="micro-label panel-code">SIGNAL LOST · REQUEST FAILED</span>
      </div>
      <p class="panel-title">读取失败</p>
      <p class="panel-body">{{ error ?? '后端返回了未知错误' }}</p>
      <button class="panel-action btn-secondary" type="button" @click="$emit('retry')">
        重新读取
      </button>
    </div>
  </div>

  <div v-else-if="state === 'unavailable'" class="panel panel-pending">
    <span class="panel-stripe is-pending" aria-hidden="true" />
    <div class="panel-inner">
      <div class="panel-head">
        <span class="micro-label">ENDPOINT NOT MOUNTED</span>
      </div>
      <p class="panel-title">接口尚未实现</p>
      <p class="panel-body">{{ unavailableText ?? '该接口已列入设计，但后端代码尚未落地。' }}</p>
    </div>
  </div>

  <div v-else-if="state === 'ready' && !hasData" class="panel panel-muted">
    <span class="panel-stripe is-neutral" aria-hidden="true" />
    <div class="panel-inner">
      <p class="panel-body">{{ emptyText ?? '暂无数据' }}</p>
    </div>
  </div>

  <div v-else-if="state === 'idle'" class="panel panel-muted">
    <span class="panel-stripe is-neutral" aria-hidden="true" />
    <div class="panel-inner">
      <p class="panel-body">尚未读取。</p>
    </div>
  </div>

  <slot
    v-if="
      hasData && (state === 'ready' || (keepData && (state === 'loading' || state === 'error')))
    "
  />
</template>

<style scoped>
.panel {
  display: flex;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-surface);
  box-shadow: var(--surface-highlight);
  overflow: hidden;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.panel-stripe {
  width: 5px;
  flex-shrink: 0;
  background: var(--bg-recessed);
}

.panel-stripe.is-hazard {
  background: repeating-linear-gradient(
    -45deg,
    var(--signal-orange),
    var(--signal-orange) 4px,
    rgba(217, 72, 30, 0.24) 4px,
    rgba(217, 72, 30, 0.24) 8px
  );
}

.panel-stripe.is-pending {
  background: var(--signal-orange);
  opacity: 0.72;
}

.panel-stripe.is-neutral {
  background: var(--ink-faint);
}

.panel-inner {
  padding: 13px 16px;
  flex: 1;
  min-width: 0;
}

.panel-head {
  margin-bottom: 4px;
}

.panel-code {
  color: var(--signal-orange);
}

.panel-title {
  font-weight: 600;
  font-size: 13.5px;
  color: var(--ink-primary);
}

.panel-body {
  margin-top: 3px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--ink-secondary);
}

.panel-action {
  margin-top: 10px;
  min-height: 28px;
  padding: 0 11px;
  font-size: 12px;
}
</style>
