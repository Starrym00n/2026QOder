<script setup lang="ts">
import { computed } from 'vue'

import type { InferenceInstance, InferenceResponse } from '@/api/types'
import { classColor } from '@/lib/inferenceOverlay'

/**
 * 实例清单：只展示识别结果中的实例框、置信度与掩膜位置；
 * 类别筛选由叠加视图工具条统一控制，这里保持只读表格。
 */
const props = defineProps<{
  result: InferenceResponse | null
  instances: readonly InferenceInstance[]
}>()

const total = computed(() => props.result?.instances.length ?? 0)

function formatBox(instance: InferenceInstance): string {
  return instance.bbox.map((value) => Math.round(value)).join(', ')
}

function formatMask(instance: InferenceInstance): string {
  return `${instance.mask.width}×${instance.mask.height} @ ${instance.mask.x},${instance.mask.y}`
}
</script>

<template>
  <article class="instrument-surface panel">
    <div class="panel-head">
      <h2>实例清单</h2>
      <span class="mono panel-api">mask · png</span>
    </div>

    <div class="panel-body">
      <div v-if="!result" class="empty-note">尚未执行识别。</div>
      <div v-else-if="total === 0" class="empty-note">未检出超过当前阈值的实例。</div>
      <div v-else-if="instances.length === 0" class="empty-note">
        已隐藏全部类别，可在上方图例重新开启。
      </div>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">类别</th>
              <th scope="col">置信度</th>
              <th scope="col">外接框 (x1, y1, x2, y2)</th>
              <th scope="col">掩膜 (宽×高 @ x,y)</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(item, index) in instances"
              :key="`${item.class_id}-${index}`"
              data-test="instance-row"
            >
              <td class="mono">{{ String(index + 1).padStart(2, '0') }}</td>
              <td>
                <span class="row-class">
                  <span class="chip-dot" :style="{ background: classColor(item.class_id) }" />
                  {{ item.class_name }}
                </span>
              </td>
              <td class="mono">{{ item.score.toFixed(3) }}</td>
              <td class="mono">{{ formatBox(item) }}</td>
              <td class="mono">{{ formatMask(item) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </article>
</template>

<style scoped>
.panel {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.panel-head {
  padding: 13px 18px 11px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  border-bottom: 1px solid var(--hairline);
}

.panel-head h2 {
  font-size: 14.5px;
  font-weight: 600;
}

.panel-api {
  font-size: 10.5px;
  color: var(--ink-secondary);
  padding: 2px 6px;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
}

.panel-body {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 13px;
  flex: 1;
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
}

.row-class {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.chip-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}

.empty-note {
  padding: 18px 12px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-secondary);
  font-size: 12px;
  text-align: center;
}

@media (max-width: 600px) {
  .table-wrap {
    margin: 0 -4px;
  }
}
</style>
